"""Your own trades: entries, moving stops and the table. Invented trades in temporary folders. The real journal is never opened."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta
import io
import json
from pathlib import Path
import stat
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from aegis import NY
import book_trades
import price_sources
from test_dashboard import Words
import trade_journal as tj
import trade_view as tv


def when(day, hour, minute=0):
    return datetime(2025, 3, day, hour, minute, tzinfo=NY)


class Own(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("socket.socket", side_effect=AssertionError("offline only")))
        self.enterContext(patch.object(tj.Journal, "__init__", self.only_here(tj.Journal.__init__)))
        self.base = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.now = when(3, 10)
        self.j = tj.Journal(self.base/"data", lambda: self.now)
        self.j.start(10)

    @staticmethod
    def only_here(real):
        def made(self, root=None, clock=None):
            if root is None:
                raise AssertionError("A test asked for the real journal")
            real(self, root, *([clock] if clock else []))
        return made

    def trade(self, side="long", share="AAA", entry="100", shares="10", stop="95", target="110", fee="1", **more):
        key = self.j.decide(share, side, "enter", "Invented reason")
        self.now += timedelta(minutes=10)
        self.j.opened(key, entry, self.now-timedelta(minutes=2), shares, stop, target, fees_usd=fee, **more)
        return key

    def prices(self, **values):
        return price_sources.compare([price_sources.typed(k, v, self.now) for k, v in values.items()], self.now)

    def view(self, **values):
        return tv.own(self.j.records(), self.now, self.prices(**values) if values else ())

    def test_open_trades_by_hand(self):
        self.trade()
        self.trade("short", "BBB", "50", "20", "52", "44", "1.50")
        a, b = self.view(AAA="103", BBB="51")["active"]
        # Long: 10 x $3 - 2 x $1. At the stop 10 x -$5 - $2, at the target 10 x $10 - $2.
        self.assertEqual((a["result"], a["percent"], a["at_stop"], a["at_target"], a["left"], a["to_stop"]), (28, 2.8, -52, 98, 9, 7.77))
        # Short: 20 x -$1 - 2 x $1.50.
        self.assertEqual((b["result"], b["percent"], b["at_stop"], b["at_target"], b["stop_note"]), (-23, -2.3, -43, 117, ""))
        self.assertEqual([r["stop_note"] for r in self.view(AAA="95", BBB="52.01")["active"]], ["Past your stop. Check now"]*2)

    def test_without_a_price_there_is_no_result_and_no_total(self):
        self.trade()
        self.trade(share="BBB", target=None)
        text = tv.page(json.loads(json.dumps(self.view(AAA="103"))))
        words = "".join(Words(text).words)
        for w in ("1 of 2", "No price source yet", "where there is one", tv.MINE, "+$28.00"):
            self.assertIn(w, words)
        self.assertNotIn(tv.LABEL, words)
        self.assertNotIn("INVENTED", words)
        self.assertIsNone(self.view()["active"][0]["result"])

    def test_the_stop_moves_and_history_stays(self):
        key = self.trade()
        self.j.move_stop(key, "101")
        r = self.view()["active"][0]
        self.assertEqual((r["stop"], r["at_stop"], r["stop_note"]), (101, 8, "moved"))
        self.j.move_stop(key, "93")
        p = tj.positions(self.j.records())[key]
        self.assertEqual((p["stop"], p["first_stop"], p["moved"], p["wider"]), ("93", "95", 2, 1))
        self.assertEqual(self.view()["active"][0]["stop_note"], "moved further away")
        for stop in ("93", "110", "111"):
            with self.subTest(stop), self.assertRaises(ValueError):
                self.j.move_stop(key, stop)
        short = self.trade("short", "BBB", "50", "20", "52", "44")
        self.j.move_stop(short, "51")
        self.assertEqual(tj.positions(self.j.records())[short]["wider"], 0)

    def test_a_finished_trade_uses_the_real_fills_and_the_first_stop(self):
        key = self.trade()
        entered = self.now-timedelta(minutes=2)
        self.j.move_stop(key, "99")
        self.now = when(5, 15)
        for change in (dict(entry="101"), dict(entered=entered+timedelta(minutes=1)), dict(shares="9"), dict(fees_usd="0.50")):
            a = dict(dict(entry="100", entered=entered, shares=None, fees_usd="2"), **change)
            with self.subTest(change), self.assertRaises(ValueError):
                self.j.close(key, a["entry"], "98.50", a["entered"], self.now, shares=a["shares"], fees_usd=a["fees_usd"])
        self.j.close(key, "100", "98.50", entered, self.now, fees_usd="2")
        doc = self.view()
        r, = doc["completed"]
        # 10 x -$1.50 - $2 = -$17. It risked 10 x $5 at the start.
        self.assertEqual((r["gross"], r["costs"], r["result"], r["percent"], r["r"], r["sessions"], r["how"]), (-15, 2, -17, -1.7, -0.34, 3, "At your stop or past it"))
        self.assertEqual(doc["active"], [])
        with self.assertRaisesRegex(ValueError, "still open"):
            self.j.move_stop(key, "97")

    def test_the_other_reports_still_read_the_journal(self):
        key = self.trade()
        entered = self.now-timedelta(minutes=2)
        self.now = when(5, 15)
        self.j.close(key, "100", "104", entered, self.now, fees_usd="2")
        doc = tj.report(self.j.records())
        # $40 - $2 on $1,000 is 380 bp, as in the table.
        self.assertAlmostEqual(float(doc["groups"]["on_time"]["taken"]["all"]["by_date"]["expectancy"]), 380, 3)
        self.assertEqual(self.view()["completed"][0]["percent"], 3.8)
        self.assertEqual(self.j.records()[-1]["details"], dict(shares="10", fees_usd="2"))
        self.trade(share="BBB", entry="20", stop="19", target="22")
        log, left = book_trades.events(self.j.records(), {True: [("2025-03-03", 200_000)]})
        self.assertEqual((left["open"], {e["security"] for e in log if "security" in e}), (1, {"US:AAA"}))

    def test_only_trades_you_made_are_in_the_table(self):
        self.j.decide("SKP", "long", "abstain", "Not today")
        self.j.decide("MIS", "long", "enter", "No entry saved")
        late = self.j.decide("LAT", "long", "enter", "Typed afterwards", decided=self.now-timedelta(minutes=5))
        self.j.close(late, "10", "11", self.now-timedelta(minutes=4), self.now)
        doc = self.view()
        self.assertEqual([(r["share"], r["state"]) for r in doc["other"]], [("MIS", "Entry missing"), ("LAT", "No share count")])
        self.assertEqual((doc["active"], doc["completed"], doc["unclear"]), ([], [], 2))
        text = "".join(Words(tv.page(json.loads(json.dumps(doc)))).words)
        self.assertNotIn("SKP", text)
        self.assertIn("logged afterwards", text)
        self.assertIn("may not suggest real trades yet", text)

    def test_wrong_entries_are_refused(self):
        key = self.j.decide("AAA", "long", "enter", "x")
        self.now += timedelta(minutes=10)
        good = dict(entry="100", entered=self.now-timedelta(minutes=2), shares="10", stop="95", target="110")
        for change in (dict(stop="100"), dict(target="99"), dict(shares="0"), dict(entry="-1"), dict(entered=self.now+timedelta(minutes=1)), dict(entered=self.now-timedelta(minutes=11))):
            with self.subTest(change), self.assertRaises(ValueError):
                self.j.opened(key, **dict(good, **change))
        with self.assertRaisesRegex(ValueError, "entry first"):
            self.j.move_stop(key, "96")
        self.j.opened(key, **good)
        with self.assertRaisesRegex(ValueError, "saved already"):
            self.j.opened(key, **good)
        skipped = self.j.decide("BBB", "long", "abstain", "x")
        with self.assertRaisesRegex(ValueError, "still open"):
            self.j.opened(skipped, **good)

    def test_the_commands(self):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            tj.main(["enter", "AAA", "--reason", "x"], self.j)
            key = self.j.records()[-1]["event"]["id"][:8]
            self.now += timedelta(minutes=10)
            at = (self.now-timedelta(minutes=2)).isoformat()
            self.assertEqual([tj.main(a, self.j) for a in (["filled", key, "--entry", "100", "--entered", at, "--shares", "10", "--stop", "95"], ["stop", key, "94"], ["stop", key, "101x"])], [0, 0, 1])
            page = self.base/"mine.html"
            args = ["--mine", str(page), "--price", "aaa=103"]
            self.assertEqual([tv.main(args, self.j.records(), self.now), tv.main(args, self.j.records(), self.now)], [0, 1])
            (self.base/"repo"/".git").mkdir(parents=True)
            self.assertEqual(tv.main(["--mine", str(self.base/"repo"/"x.html")], self.j.records(), self.now), 1)
            self.assertEqual(tv.main(["--demo", str(self.base/"y.html"), "--price", "AAA=1"]), 1)
        self.assertIn("you can lose more", out.getvalue())
        self.assertIn("Git repository", out.getvalue())
        self.assertEqual(stat.S_IMODE(page.stat().st_mode), 0o600)
        self.assertIn("Typed by you only, just now", page.read_text())

    def test_the_example_shows_every_situation(self):
        doc = tv.own(*tv.invented_own(self.base/"demo"), invented=True)
        self.assertEqual({r["share"]: (r["result"], r["stop_note"]) for r in doc["active"]}, dict(DDD=(63, "moved"), EEE=(-48.4, "Past your stop. Check now"), FFF=(None, ""), GGG=(14.5, "")))
        self.assertEqual([r["result"] for r in doc["completed"]], [82, -48, 11.5])
        text = "".join(Words(tv.page(doc)).words)
        self.assertIn("INVENTED EXAMPLE", text)
        for change in (dict(mine=False, invented=False), dict(mine=None, invented=False), dict(invented=None)):
            with self.assertRaises(ValueError):
                tv.page(dict(doc, **change))


if __name__ == "__main__":
    unittest.main()
