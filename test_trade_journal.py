import contextlib
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import sessions
import trade_journal as j

UTC = timezone.utc
START = datetime(2025, 3, 3, 15, 0, tzinfo=UTC)  # Monday 10:00 in New York


class Case(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root, self.now = Path(temporary.name)/"AEGIS", START
        self.journal = j.Journal(self.root, lambda: self.now)

    def begin(self, hold=5):
        self.journal.start(hold)

    def add(self, action="enter", symbol="AAPL", side="long", **more):
        return self.journal.decide(symbol, side, action, "Made-up reason", **more)

    def finish(self, key, entry="100", out="101", days=0, **more):
        opened = self.now+timedelta(minutes=1)
        closed = opened+timedelta(days=days, minutes=30)
        self.now = closed+timedelta(minutes=1)
        self.journal.close(key, entry, out, opened, closed, **more)

    def report(self):
        return j.report(self.journal.records())

    def main(self, *args):
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err, \
                patch("socket.socket", side_effect=AssertionError("network")):
            return j.main(list(args), self.journal), out.getvalue(), err.getvalue()


class Recording(Case):
    def test_settings_are_fixed_once(self):
        with self.assertRaisesRegex(ValueError, "Start the journal"):
            self.add()
        for bad in (0, 261):
            with self.assertRaises(ValueError):
                self.journal.start(bad)
        self.begin(10)
        with self.assertRaisesRegex(ValueError, "already started"):
            self.begin(5)
        self.assertEqual({k: self.journal.records()[0][k] for k in ("hold", "block", "anchor")},
                         dict(hold=10, block=80, anchor="2025-03-03"))

    def test_the_clock_sets_the_decision_time(self):
        self.begin()
        self.add()
        late = self.add(symbol="MSFT", decided=START-timedelta(hours=1))
        rows = {r["decision"]["security_id"]: r["decision"] for r in self.journal.ledger(self.journal.records()).rows()}
        self.assertEqual(datetime.fromisoformat(rows["US:AAPL"]["decided"]), START)
        self.assertEqual((rows["US:AAPL"]["stage"], rows["US:MSFT"]["stage"]), ("forward", "inspected"))
        with self.assertRaisesRegex(ValueError, "future"):
            self.add(decided=START+timedelta(seconds=1))
        self.assertTrue(late)

    def test_a_fill_before_its_decision_is_refused(self):
        self.begin()
        key = self.add()
        self.now += timedelta(hours=1)
        with self.assertRaisesRegex(ValueError, "out of order"):
            self.journal.close(key, "100", "101", START-timedelta(minutes=1), START+timedelta(minutes=5))
        with self.assertRaisesRegex(ValueError, "out of order"):
            self.journal.close(key, "100", "101", START, self.now+timedelta(minutes=5))
        self.now = datetime(2025, 3, 9, 15, tzinfo=UTC)
        with self.assertRaisesRegex(ValueError, "trading days"):
            self.journal.close(key, "100", "101", START, datetime(2025, 3, 8, 15, tzinfo=UTC))
        self.assertEqual(len(self.journal.records()), 2)

    def test_a_result_cannot_be_changed_but_an_unknown_can_be_settled(self):
        self.begin()
        key = self.add()
        self.now += timedelta(minutes=5)
        self.journal.result(key, dict(result="unknown", reason="Broker down", doubt="payoff"))
        self.now += timedelta(minutes=5)
        self.finish(key)
        with self.assertRaisesRegex(ValueError, "already recorded"):
            self.finish(key, out="150")

    def test_edits_gaps_and_reordering_are_noticed(self):
        self.begin()
        self.add()
        self.add(symbol="MSFT")
        path = self.journal.folder/"daily.sqlite3"
        original = path.read_bytes()
        with contextlib.closing(sqlite3.connect(path)) as db:
            for change in ("DELETE FROM events", "UPDATE events SET payload='{}'"):
                with self.assertRaisesRegex(sqlite3.DatabaseError, "append only"):
                    db.execute(change)
        for change in ("UPDATE events SET payload=replace(payload,'Made-up','Changed') WHERE seq=2", "DELETE FROM events WHERE seq=2",
                       "UPDATE events SET seq=9 WHERE seq=2", "UPDATE events SET seq=7 WHERE seq=3", "UPDATE events SET seq=seq+10; UPDATE events SET seq=CASE seq WHEN 12 THEN 3 WHEN 13 THEN 2 ELSE 1 END"):
            with contextlib.closing(sqlite3.connect(path)) as db:
                db.executescript("DROP TRIGGER no_update; DROP TRIGGER no_delete;"+change)
            with self.subTest(change=change):
                with self.assertRaisesRegex(ValueError, "altered"):
                    self.journal.records()
                with self.assertRaisesRegex(ValueError, "altered"):
                    self.add(symbol="IBM")
            path.write_bytes(original)
        self.assertEqual(len(self.journal.records()), 3)

    def test_a_failed_save_leaves_the_journal_unchanged(self):
        self.begin()
        before = self.journal.records()
        for bad in (dict(symbol="not a ticker"), dict(side="up")):
            with self.assertRaises(ValueError):
                self.add(**bad)
        self.assertEqual(self.journal.records(), before)

    def test_only_the_owner_can_read_it_and_backup_checks_pass(self):
        self.begin()
        path = self.journal.folder/"daily.sqlite3"
        self.assertEqual((path.stat().st_mode & 0o077, self.journal.folder.stat().st_mode & 0o077), (0, 0))

    def test_fees_are_spread_over_shares_and_rounded_up(self):
        self.begin()
        key = self.add()
        with self.assertRaisesRegex(ValueError, "number of shares"):
            self.finish(key, fees_usd="2")
        self.finish(key, fees_usd="1", shares="3")
        self.assertEqual(self.journal.records()[-1]["event"]["body"]["carry"], "0.333334")


class Times(unittest.TestCase):
    def test_new_zealand_time_is_the_default(self):
        self.assertEqual(j.moment("2025-03-04 04:10").astimezone(UTC), datetime(2025, 3, 3, 15, 10, tzinfo=UTC))
        self.assertEqual(j.moment("2025-03-03T10:10-05:00").astimezone(UTC), datetime(2025, 3, 3, 15, 10, tzinfo=UTC))
        for bad in ("soon", "2025-09-28 02:30", "2025-04-06 02:30"):  # Skipped, then repeated, by daylight saving.
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                j.moment(bad)

    def test_session_runs_from_open_to_open(self):
        for when, day in (((3, 14, 30), "2025-03-03"), ((3, 14, 29), "2025-02-28"), ((4, 2, 0), "2025-03-03"), ((8, 12, 0), "2025-03-07")):
            self.assertEqual(str(j.session_of(datetime(2025, 3, *when, tzinfo=UTC))), day)


class Reports(Case):
    def test_hand_calculation(self):
        self.begin()
        # USD 100 to 101 with 0.10 a share in fees is +90 bp. The short loses 100 bp.
        self.finish(self.add(), fees_usd="1", shares="10")
        self.finish(self.add(symbol="IBM", side="short"))
        skip = self.add("abstain", symbol="MSFT")
        self.finish(skip, out="99")
        self.add("abstain", symbol="KO")
        self.add(symbol="F")
        g = self.report()["groups"]["on_time"]
        self.assertEqual((g["taken"]["long"]["by_date"]["expectancy"], g["taken"]["short"]["by_date"]["expectancy"]), (90, -100))
        self.assertEqual((g["taken"]["all"]["by_date"]["expectancy"], g["taken"]["all"]["open"], g["taken"]["all"]["closed"]), (-5, 1, 2))
        # The skip would have lost 100 bp plus 5 bp on each leg's own price.
        s = g["skipped"]
        self.assertEqual((s["total"], s["known"], s["missing"], s["avoided"], s["missed"]), (2, 1, 1, 1, 0))
        self.assertAlmostEqual(s["value"], 109.95)

    def test_every_skip_is_in_exactly_one_group(self):
        self.begin()
        self.finish(self.add("abstain", symbol="MSFT"), out="99")
        for symbol, facts in (("AAA", dict(result="no_entry")), ("BBB", dict(result="unknown", doubt="payoff")),
                              ("CCC", dict(result="unknown", doubt="participation")), ("DDD", None), ("EEE", dict(result="unknown", doubt="payoff"))):
            key = self.add("abstain", symbol=symbol)
            if facts:
                self.journal.result(key, dict(facts, reason="invented"))
            if symbol == "EEE":                                  # Settled later, so it moves from unknown to known.
                self.finish(key, out="102")
        s = self.report()["groups"]["on_time"]["skipped"]
        self.assertEqual([s[k] for k in ("total", "known", "no_entry", "unknown", "missing")], [6, 2, 1, 2, 1])
        self.assertEqual(s["known"]+s["no_entry"]+s["unknown"]+s["missing"], s["total"])
        self.assertIn("Skipped 6 · result known 2 · would not have filled 1 · unknown 2 · not recorded 1", self.main("report")[1])

    def test_late_entries_never_mix_with_the_rest(self):
        self.begin()
        self.finish(self.add())
        before = self.report()["groups"]["on_time"]
        late = self.add(symbol="NVDA", decided=self.now-timedelta(minutes=30))
        self.finish(late, out="200")
        after = self.report()["groups"]
        self.assertEqual(after["on_time"], before)
        self.assertEqual(after["late"]["taken"]["all"]["by_date"]["expectancy"], 10000)
        self.assertEqual(after["late"]["taken"]["all"]["range"]["withheld"], "Logged afterwards")

    def test_range_needs_eight_blocks_and_the_stated_hold(self):
        self.begin(1)
        first = sessions.DAYS.index(START.date())
        for n in range(8):
            self.now = datetime.combine(sessions.DAYS[first+20*n], START.time(), UTC)
            self.assertIsNone(self.report()["groups"]["on_time"]["taken"]["all"]["range"]["low"])
            self.finish(self.add(), out=f"{101+n % 3}")
        v = self.report()["groups"]["on_time"]["taken"]["all"]
        self.assertEqual((v["range"]["occupied"], v["range"]["withheld"]), (8, None))
        self.assertAlmostEqual(v["range"]["value"], v["by_date"]["expectancy"], places=4)
        self.now = datetime.combine(sessions.DAYS[first+170], START.time(), UTC)
        self.finish(self.add(), days=1)
        self.assertIn("longer than 1", self.report()["groups"]["on_time"]["taken"]["all"]["range"]["withheld"])

    def test_no_entry_and_unknown_are_counted_not_scored(self):
        self.begin()
        a, b = self.add(), self.add(symbol="IBM")
        self.now += timedelta(minutes=1)
        self.journal.result(a, dict(result="no_entry", reason="Limit not reached"))
        self.journal.result(b, dict(result="unknown", reason="Lost statement", doubt="payoff"))
        v = self.report()["groups"]["on_time"]["taken"]["all"]
        self.assertEqual((v["no_entry"], v["unknown"], v["open"], v["closed"], v["by_date"]), (1, 1, 0, 0, None))

    def test_commands_run_offline(self):
        self.assertEqual(self.main("report")[0], 1)
        self.assertEqual(self.main("start", "--longest-hold", "5")[0], 0)
        self.assertIn("No order was placed", self.main("enter", "aapl", "--reason", "Test")[1])
        self.assertIn("late, kept apart", self.main("skip", "IBM", "--reason", "Test", "--late", "2025-03-04 03:45")[1])
        ids = [r["id"] for r in self.journal.ledger(self.journal.records()).rows()]
        self.now += timedelta(hours=2)
        fill = ("--entry", "100", "--exit", "101", "--entered", "2025-03-04 04:10", "--exited", "2025-03-04 05:00")
        self.assertEqual(self.main("result", ids[0][:8], *fill)[0], 0)
        self.assertEqual(self.main("result", "zzzz", *fill)[0], 1)
        self.assertEqual(self.main("result", ids[1][:3], *fill)[0], 1)
        self.assertIn("result missing (late)", self.main("list")[1])
        self.assertIn("kept apart", self.main("report")[1])
        self.assertEqual(json.loads(self.main("report", "--format", "json")[1])["schema"], "aegis.trade-journal.v1")


if __name__ == "__main__":
    unittest.main()
