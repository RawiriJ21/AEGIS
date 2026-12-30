"""The shadow journal: complete before outcomes, unchanged afterwards, and recoverable. Invented data in temporary folders only."""
from contextlib import closing
from dataclasses import asdict, replace
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import payoffs
import sessions
import shadow_journal as sj
from shadow_setup import Bar, Plan
import shadow_setup
import snapshots

D = [str(d) for d in sessions.DAYS if date(2025, 3, 3) <= d <= date(2025, 3, 28)]
CODE = "a"*64
STRATEGY = dict(experiment="INVENTED", rule="demo.v1", adapter="table.v1", code=CODE, score_version="demo.score.v1", universe="Every invented share that is listed", hold=2, first=D[0])
UNIVERSE = ["SIM-A", "SIM-B", "SIM-C", "SIM-D"]


def at(day, minutes=60):
    return sessions.close(date.fromisoformat(day))+timedelta(minutes=minutes)


def plan(day, key, action="enter", side="long", **more):
    stop, target = ("95", "110") if side == "long" else ("105", "90")
    return Plan(**dict(dict(experiment="INVENTED", rule="demo.v1", security_id=key, session=day, as_of=at(day, 0).isoformat(), decided=at(day, 50).isoformat(), side=side, action=action, reason="Invented reason",
                            regime="mixed", score=5, score_version="demo.score.v1", stop=stop, target=target, hold=2), **more))


def made(day, plans=(), **more):
    named = {p.security_id for p in plans}
    return dict(dict(session=day, available=[dict(source="Invented daily bars", covers=day, available=at(day, 30).isoformat(), sha256="b"*64)], universe=UNIVERSE, changes={}, regime="mixed", plans=list(plans),
                     passed={k: ["no setup", "Nothing near its level"] for k in UNIVERSE if k not in named}), **more)


def bar(key, day, *ohlc, carry="0"):
    return Bar(key, day, *map(str, ohlc), carry)


class Case(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("socket.socket", side_effect=AssertionError("offline only")))
        self.base = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.now = at(D[0], -60)
        self.j = sj.Journal(self.base/"data", self.base/"drive", lambda: self.now)

    def begin(self, **more):
        return self.j.start(dict(STRATEGY, **more))

    def decide(self, n, plans=(), **more):
        self.now = at(D[n])
        return self.j.decide(dict(day=D[n]), lambda facts, now: made(D[n], plans, **more))

    def settle(self, n, bars, actions=(), when=None):
        self.now = when or at(D[n+2], 90)
        return self.j.settle(D[n], bars, actions=actions, evidence=dict(source="Invented daily bars", available=self.now.isoformat()))

    def month(self):
        """Three trades, one skipped winner, one empty session, one missed session and one unknown."""
        self.begin()
        self.decide(0, [plan(D[0], "SIM-A"), plan(D[0], "SIM-B", "abstain", "short", score=2)])
        self.decide(1)
        self.now = sj.next_open(date.fromisoformat(D[2]))
        self.j.miss("The computer was off")
        self.settle(0, [bar("SIM-A", D[1], 100, 111, 99, 108), bar("SIM-B", D[1], 100, 101, 89, 91)], when=self.now)
        self.decide(3, [plan(D[3], "SIM-A"), plan(D[3], "SIM-C")])
        self.decide(4, [plan(D[4], "SIM-D", "capacity")])
        self.settle(3, [bar("SIM-A", D[4], 100, 101, 94, 96), bar("SIM-C", D[4], 100, 111, 94, 100)])


class Decisions(Case):
    def test_everything_is_frozen_before_the_outcome(self):
        self.month()
        records = self.j.records()
        start, first = records[0]["event"], records[1]["event"]
        self.assertEqual((start["strategy"], start["costs"], start["entry"], start["stage"]), (STRATEGY, payoffs.COSTS, shadow_setup.MODEL, "generated"))
        self.assertEqual({k: first["plans"][0][k] for k in ("score", "regime", "stop", "target", "hold", "reason", "side", "action")},
                         dict(score=5, regime="mixed", stop="95", target="110", hold=2, reason="Invented reason", side="long", action="enter"))
        self.assertEqual((first["universe"], first["passed"]["SIM-C"], first["available"][0]["covers"], first["decided"]), (UNIVERSE, ["no setup", "Nothing near its level"], D[0], at(D[0]).isoformat()))
        self.assertEqual([r["event"]["kind"] for r in records], ["start", "session", "session", "missed", "results", "session", "session", "results"])
        self.assertEqual(records[2]["event"]["plans"], [])                 # An empty session is a record of its own.
        self.assertEqual(self.j.verify(), dict(records=8, repeated=0, receipt=records[-1]["digest"], without_receipt=0))

    def test_a_candidate_cannot_be_left_out(self):
        self.begin()
        full = made(D[0], [plan(D[0], "SIM-A")])
        for change, words in ((dict(passed={k: v for k, v in full["passed"].items() if k != "SIM-B"}), "exactly one verdict"), (dict(passed=dict(full["passed"], **{"SIM-A": ["no setup", "x"]})), "exactly one verdict"),
                              (dict(passed=dict(full["passed"], OTHER=["no setup", "x"])), "exactly one verdict"), (dict(passed=dict(full["passed"], **{"SIM-B": ["skipped", "x"]})), "must be"),
                              (dict(passed=dict(full["passed"], **{"SIM-B": ["unknown", " "]})), "short text"), (dict(universe=UNIVERSE[::-1]), "sorted list"), (dict(universe=[]), "sorted list"),
                              (dict(plans=[plan(D[0], "SIM-A"), plan(D[0], "SIM-A", side="short")]), "exactly one verdict")):
            self.now = at(D[0])
            with self.subTest(change=str(change)[:60]), self.assertRaisesRegex(ValueError, words):
                self.j.decide({}, lambda f, now: dict(full, **change))
        self.decide(0, [plan(D[0], "SIM-A")])
        rest = {k: v for k, v in full["passed"].items() if k != "SIM-B"}
        for change in ({}, dict(changes={"SIM-B": ""}), dict(changes={"SIM-C": "gone"})):          # Dropped from the universe without a word.
            self.now = at(D[1])
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.j.decide({}, lambda f, now: dict(made(D[1]), **dict(dict(universe=["SIM-A", "SIM-C", "SIM-D"], passed=dict(rest, **{"SIM-A": ["no setup", "x"]})), **change)))
        self.j.decide({}, lambda f, now: made(D[1], universe=["SIM-A", "SIM-C", "SIM-D"], passed=dict(rest, **{"SIM-A": ["no setup", "x"]}), changes={"SIM-B": "Delisted on this day"}))
        self.assertEqual(len(self.j.records()), 3)

    def test_nothing_from_the_future_and_nothing_afterwards(self):
        with self.assertRaisesRegex(ValueError, "Start the journal"):
            self.decide(0)
        self.now = at(D[0], 0)
        with self.assertRaisesRegex(ValueError, "Start before the close"):
            self.begin()
        self.now = at(D[0], -60)
        self.begin()
        with self.assertRaisesRegex(ValueError, "already started"):
            self.begin(rule="demo.v2")
        early = dict(source="Invented", covers=D[0], available=at(D[0], 30).isoformat(), sha256="b"*64)
        for available, words in (([dict(early, covers=D[1])], "could not have been used"), ([dict(early, available=at(D[0], 61).isoformat())], "could not have been used"),
                                 ([dict(early, available=at(D[0], -1).isoformat())], "could not have been used"), ([dict(early, covers="2025-02-28")], "No input covers"), ([], "No input covers"),
                                 ([{k: v for k, v in early.items() if k != "sha256"}], "Every input needs"), ([dict(early, available="2025-03-03T17:00:00")], "exact time")):
            self.now = at(D[0])
            with self.subTest(available=available), self.assertRaisesRegex(ValueError, words):
                self.j.decide({}, lambda f, now: made(D[0], available=available))
        for p, words in ((plan(D[0], "SIM-A", decided=at(D[0], 29).isoformat()), "before its inputs"), (plan(D[0], "SIM-A", decided=at(D[0], 61).isoformat()), "later than now"),
                         (plan(D[0], "SIM-A", rule="demo.v2"), "does not belong"), (plan(D[0], "SIM-A", score_version="other"), "does not belong"), (plan(D[0], "SIM-A", regime="rising"), "does not belong"),
                         (plan(D[0], "SIM-A", hold=3), "does not belong"), (plan(D[1], "SIM-A"), "does not belong")):
            with self.subTest(words=words), self.assertRaisesRegex(ValueError, words):
                self.decide(0, [p])
        for now, words in ((at(D[0], -1), "after its close"), (sj.next_open(date.fromisoformat(D[0])), "before the next open")):
            self.now = now
            with self.subTest(now=now), self.assertRaisesRegex(ValueError, words):
                self.j.decide({}, lambda f, n: made(D[0]))
        with self.assertRaisesRegex(ValueError, "next session to record is 2025-03-03"):          # The next day cannot hide this one.
            self.decide(1)
        self.assertEqual(len(self.j.records()), 1)

    def test_a_slow_save_may_not_cross_the_open(self):
        self.begin()
        opening = sj.next_open(date.fromisoformat(D[0]))
        times = iter([opening-timedelta(seconds=1), opening])
        self.j.clock = lambda: next(times)
        with self.assertRaisesRegex(ValueError, "opened before the record was saved"):
            self.j.decide({}, lambda f, now: made(D[0]))
        self.assertEqual(len(self.j.records()), 1)

    def test_one_record_for_each_session(self):
        self.begin()
        self.decide(0, [plan(D[0], "SIM-A")])
        with self.assertRaisesRegex(ValueError, "next session to record is 2025-03-04"):
            self.decide(0, [plan(D[0], "SIM-A")])
        self.now = at(D[1])
        with self.assertRaisesRegex(ValueError, "can still be decided"):
            self.j.miss("too early to say")
        self.now = sj.next_open(date.fromisoformat(D[1]))
        self.j.miss("The computer was off")
        with self.assertRaises(ValueError):                                # A missed session cannot be filled in later.
            self.decide(1, [plan(D[1], "SIM-A")])

    def test_changed_costs_or_fill_rules_are_another_experiment(self):
        self.begin()
        for change in (patch.dict(payoffs.COSTS, slippage_bps=1), patch.object(shadow_setup, "MODEL", "other.v2")):
            with change, self.assertRaisesRegex(ValueError, "another experiment"):
                self.decide(0)

    def test_never_with_the_private_data(self):
        for root in (snapshots.ROOT, snapshots.ROOT/"x"):
            with self.assertRaisesRegex(ValueError, "Invented data only"):
                sj.Journal(root)


class Results(Case):
    def test_skipped_trades_and_unknowns_stay_apart(self):
        self.month()
        first, second = [r["event"] for r in self.j.records() if r["event"]["kind"] == "results"]
        self.assertEqual(([o["exit"] for o in first["entered"].values()], [o["exit"] for o in first["hypothetical"].values()]), (["110"], ["90"]))
        self.assertEqual(sorted(o["result"] for o in second["entered"].values()), ["traded", "unknown"])
        ledger, roster = self.j.ledger()
        self.assertEqual((sorted(r["state"] for r in ledger.rows()), len(ledger.shadows()), len(roster)), (["abstained", "capacity", "traded", "traded", "unknown"], 1, 5))

    def test_the_reports_use_exactly_the_frozen_candidates(self):
        self.month()
        doc = self.j.report()
        self.assertEqual(doc["counts"], dict(sessions=4, empty=1, missed=[D[2]], waiting=0, verdicts={"enter": 3, "abstain": 1, "capacity": 1, "no setup": 11}, late_receipts=0))
        self.assertEqual((doc["promotion"], doc["probability"], doc["through"]), (False, "No calibrated probability", D[4]))
        self.assertEqual((doc["opportunity"]["roster"], doc["opportunity"]["sections"]["all"]["status"]), ("complete", "incomplete"))   # The unknown trade blocks the comparison.
        m1, m3 = doc["m1"]["blocks"][0]["all"], doc["m3"]["blocks"][0]["all"]
        self.assertEqual((m1["states"]["unknown"], m1["states"]["abstained"], m3["cases"]["baseline"]["skips"]["missed"]), (1, 1, 1))
        # Two known fills on two dates, by hand: +10% and -5%, less 5 bp of each leg's own price (half of 4 for the spread, 3 slippage).
        by_hand = ((1000-5*(1+1.10))+(-500-5*(1+0.95)))/2
        self.assertAlmostEqual(m1["cases"]["baseline"]["by_date"]["expectancy"], by_hand, places=5)

    def test_results_only_once_they_are_final(self):
        self.begin()
        self.decide(0, [plan(D[0], "SIM-A")])
        bars = [bar("SIM-A", D[1], 100, 101, 99, 100), bar("SIM-A", D[2], 100, 101, 99, 100)]
        with self.assertRaisesRegex(ValueError, "once they are final"):
            self.settle(0, bars, when=at(D[2], 59))
        self.now = at(D[2], 60)
        for evidence, words in ((dict(source="x", available=at(D[2], 59).isoformat()), "once they are final"), (dict(source="x", available=at(D[2], 61).isoformat()), "once they are final"), (dict(source="x"), "evidence")):
            with self.assertRaisesRegex(ValueError, words):
                self.j.settle(D[0], bars, actions=[], evidence=evidence)
        self.settle(0, bars, when=at(D[2], 60))
        with self.assertRaisesRegex(ValueError, "already complete"):
            self.settle(0, bars)
        with self.assertRaisesRegex(ValueError, "no plans"):
            self.settle(5, bars)

    def test_only_an_unknown_result_can_be_completed(self):
        self.begin()
        self.decide(0, [plan(D[0], "SIM-A"), plan(D[0], "SIM-B", "abstain")])
        win = bar("SIM-A", D[1], 100, 111, 99, 108)
        self.settle(0, [win])                                              # The skipped share has no bars yet.
        with self.assertRaisesRegex(ValueError, "Nothing new"):
            self.settle(0, [win], when=self.now+timedelta(minutes=1))
        b = bar("SIM-B", D[1], 100, 101, 94, 96)
        with self.assertRaisesRegex(ValueError, "The first one stands"):
            self.settle(0, [bar("SIM-A", D[1], 100, 104, 94, 96), b], when=self.now+timedelta(minutes=1))
        self.settle(0, [win, b], when=self.now+timedelta(minutes=2))
        last = self.j.records()[-1]["event"]
        self.assertEqual((last["entered"], [o["exit"] for o in last["hypothetical"].values()]), ({}, ["95"]))
        self.assertEqual(self.j.report()["opportunity"]["sections"]["all"]["status"], "descriptive only")
        self.j.verify()

    def test_a_quick_exit_gets_no_head_start(self):
        """Later sessions with finished trades wait for the ones before them. Choosing by what is already known would favour quick targets."""
        self.begin()
        self.decide(0, [plan(D[0], "SIM-A")])
        self.decide(1, [plan(D[1], "SIM-B")])
        self.settle(1, [bar("SIM-B", D[2], 100, 111, 99, 108)])
        self.assertEqual((self.j.through(), self.j.ledger()[1], self.j.report()["m1"]), (None, [], None))
        self.settle(0, [bar("SIM-A", D[1], 100, 101, 94, 96)], when=self.now)
        self.assertEqual((self.j.through(), len(self.j.ledger()[1])), (D[1], 2))

    def test_a_corporate_action_leaves_an_unknown(self):
        self.begin()
        self.decide(0, [plan(D[0], "SIM-A", side="short")])
        self.settle(0, [bar("SIM-A", D[1], 100, 101, 99, 100), bar("SIM-A", D[2], 50, 51, 49, 50)], actions=[("SIM-A", D[2])])
        self.assertEqual([o["result"] for o in self.j.records()[-1]["event"]["entered"].values()], ["unknown"])
        self.j.verify()


class Safety(Case):
    def rewrite(self, change):
        """An attacker who can edit the file, mends every digest and removes the triggers."""
        with closing(sqlite3.connect(self.j.folder/"daily.sqlite3")) as db, db:
            for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type='trigger'").fetchall():
                db.execute(f"DROP TRIGGER {name}")
            rows = [json.loads(p) for p, in db.execute("SELECT payload FROM events ORDER BY seq")]
            change(rows)
            db.execute("DELETE FROM events")
            previous = ""
            for n, body in enumerate(rows, 1):
                body["previous"] = previous
                text = sj.encode(body)
                previous = sha256(text.encode()).hexdigest()
                db.execute("INSERT INTO events VALUES (?,?,?)", (n, text, previous))

    def test_a_rewritten_or_shortened_journal_is_noticed_by_its_receipts(self):
        self.month()
        original = (self.j.folder/"daily.sqlite3").read_bytes()
        for change, words in ((lambda rows: rows[1]["event"]["plans"].pop(), "rewritten"), (lambda rows: rows.pop(), "Records were lost"), (lambda rows: rows[1]["event"]["plans"][0].update(score=9), "rewritten"),
                              (lambda rows: rows.clear(), "Records were lost")):
            with self.subTest(words=words):
                (self.j.folder/"daily.sqlite3").write_bytes(original)
                self.rewrite(change)
                with self.assertRaisesRegex(ValueError, words):
                    self.j.records()
                with self.assertRaises(ValueError):
                    self.decide(5)
        shutil.rmtree(self.j.folder)
        with self.assertRaises(sj.Missing):
            self.j.records()
        with self.assertRaises(ValueError):                                # Nor can a new one be started over it.
            self.begin()

    def test_without_receipts_a_rewrite_must_still_follow_from_its_inputs(self):
        self.month()
        shutil.rmtree(self.j.receipts)
        self.rewrite(lambda rows: next(iter(rows[4]["event"]["entered"].values())).update(exit="140"))
        self.j.records()
        with self.assertRaisesRegex(ValueError, "does not follow from its inputs"):
            self.j.verify()

    def test_plain_damage_and_changed_inputs(self):
        self.month()
        for statement, words in (("UPDATE events SET payload=replace(payload,'SIM-C','SIM-X') WHERE seq=2", "append only"), ("DELETE FROM events WHERE seq=2", "append only"), ("UPDATE inputs SET payload=x''", "append only")):
            with closing(sqlite3.connect(self.j.folder/"daily.sqlite3")) as db, self.assertRaisesRegex(sqlite3.Error, words):
                db.execute(statement)
        with closing(sqlite3.connect(self.j.folder/"daily.sqlite3")) as db, db:
            db.execute("DROP TRIGGER events_update")
            db.execute("UPDATE events SET payload=replace(payload,'SIM-C','SIM-X') WHERE seq=2")
        with self.assertRaisesRegex(ValueError, "damaged or edited"):
            self.j.records()

    def test_the_adapter_must_repeat_its_decisions(self):
        def adapter(facts, now):
            return made(facts["day"], [plan(facts["day"], "SIM-A", score=facts["score"])])
        self.begin()
        for n in (0, 1):
            self.now = at(D[n])
            self.j.decide(dict(day=D[n], score=n), adapter)
        self.assertEqual(self.j.verify(adapter, CODE)["repeated"], 2)
        with self.assertRaisesRegex(ValueError, "not the frozen adapter"):
            self.j.verify(adapter, "c"*64)
        with self.assertRaisesRegex(ValueError, "does not repeat"):
            self.j.verify(lambda f, now: made(f["day"]), CODE)

    def test_a_crash_between_the_record_and_its_receipt(self):
        self.begin()
        with patch.object(self.j, "_slip", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.decide(0, [plan(D[0], "SIM-A")])
        self.assertEqual((len(self.j.records()), self.j.verify()["without_receipt"]), (2, 1))
        with self.assertRaisesRegex(ValueError, "Receipts are missing"):
            self.decide(1)
        self.assertEqual((self.j.recover(), self.j.recover()), ((False, [2]), (False, [])))
        self.decide(1)
        self.assertEqual(self.j.report()["counts"]["late_receipts"], 1)    # It stays visible that this one came afterwards.

    def test_a_crash_while_the_receipt_is_written(self):
        """The receipt exists as a file and is still empty. That must not look like a damaged one, or nothing could be read or repaired."""
        self.begin()
        code = f"""
import os, sys
sys.path[:0] = [{str(Path(__file__).resolve().parent)!r}]
import shadow_journal as sj, test_shadow_journal as t
journal = sj.Journal({str(self.base/'data')!r}, {str(self.base/'drive')!r}, lambda: t.at(t.D[0]))
real = os.fsync
def die(handle):
    if any(p.suffix in ('.part', '.json') and os.path.sameopenfile(handle, os.open(p, os.O_RDONLY)) for p in journal.receipts.iterdir()):
        os.ftruncate(handle, 0)
        os._exit(9)
    real(handle)
sj.os.fsync = die
journal.decide(dict(day=str(t.D[0])), lambda f, now: t.made(t.D[0]))
"""
        self.assertEqual(subprocess.run([sys.executable, "-B", "-c", code], capture_output=True).returncode, 9)
        self.assertEqual((len(self.j.records()), self.j.recover()), (2, (False, [2])))
        self.decide(1)
        self.j.verify()

    def test_a_full_drive_for_the_receipts(self):
        self.begin()
        real = os.fsync
        def full(handle):
            real(handle)
            raise OSError(28, "No space left on device")
        with patch.object(sj.os, "fsync", full), self.assertRaises(OSError):
            self.j._slip(2, dict(self.j.records()[0], digest="a"*64))
        self.assertEqual([p.name for p in self.j.receipts.iterdir() if not p.name.startswith("000001-")], [])
        path, = self.j.receipts.iterdir()
        text = path.read_bytes()
        with self.assertRaises(FileExistsError):                          # A receipt is never replaced.
            self.j._slip(1, self.j.records()[0])
        self.assertEqual(path.read_bytes(), text)
        self.decide(0)
        self.j.verify()

    def test_a_crash_in_the_middle_of_a_save(self):
        self.begin()
        self.decide(0, [plan(D[0], "SIM-A")])
        before = [r["digest"] for r in self.j.records()]
        code = f"""
import os, sys
sys.path[:0] = [{str(Path(__file__).resolve().parent)!r}]
import shadow_journal as sj, snapshots, test_shadow_journal as t
from contextlib import contextmanager
real = snapshots.database
@contextmanager
def small(*a, **k):
    with real(*a, **k) as db:
        db.execute("PRAGMA cache_size=1")
        yield db
snapshots.database = small
n = [0]
def clock():
    n[0] += 1
    if n[0] == 2:
        os._exit(9)
    return t.at(t.D[1])
sj.Journal({str(self.base/'data')!r}, {str(self.base/'drive')!r}, clock).decide(dict(filler=os.urandom(400000).hex()), lambda f, now: t.made(t.D[1]))
"""
        self.assertEqual(subprocess.run([sys.executable, "-B", "-c", code], capture_output=True).returncode, 9)
        with self.assertRaises(sj.Interrupted):
            self.j.records()
        self.assertEqual(self.j.recover(), (True, []))
        self.assertEqual([r["digest"] for r in self.j.records()], before)
        self.decide(1)
        self.j.verify()

    def test_an_old_copy_is_not_taken_for_the_journal(self):
        self.begin()
        self.decide(0)
        copy = self.j.copy(self.base/"copy")
        self.assertEqual(copy.verify()["records"], 2)
        with self.assertRaisesRegex(ValueError, "already a journal"):
            self.j.copy(self.base/"copy")
        self.decide(1)
        with self.assertRaisesRegex(sj.Missing, "old copy"):
            copy.records()

    def test_the_clock_may_not_go_back(self):
        self.begin()
        self.decide(0)
        self.now = at(D[0], -30)
        with self.assertRaisesRegex(ValueError, "moved back"):
            self.j.miss("x")


class SameMoment(Case):
    def test_two_results_at_one_moment_cannot_make_the_journal_unreadable(self):
        self.begin()
        self.decide(0, [plan(D[0], "SIM-A"), plan(D[0], "SIM-B")])
        a, b = bar("SIM-A", D[1], 100, 111, 99, 108), bar("SIM-B", D[1], 100, 111, 99, 108)
        self.settle(0, [a])
        with self.assertRaisesRegex(ValueError, "same moment"):
            self.settle(0, [a, b])
        self.assertEqual(self.j.report()["m1"]["blocks"][0]["all"]["states"]["unknown"], 1)
        self.settle(0, [a, b], when=self.now+timedelta(microseconds=1))
        self.assertEqual(self.j.report()["m1"]["blocks"][0]["all"]["states"]["traded"], 2)
        self.j.verify()


class Uncertainty(Case):
    """Found in review on 26 December 2026: a saved split could be left out later, and an unknown result became a profit."""
    BARS = [bar("SIM-A", D[1], 100, 111, 99, 109), bar("SIM-A", D[2], 109, 110, 108, 109)]

    def again(self, bars, actions=()):
        self.now += timedelta(minutes=5)
        self.j.settle(D[0], bars, actions=actions, evidence=dict(source="Invented daily bars", available=self.now.isoformat()))

    def results(self):
        return {r["decision"]["security_id"]: r["outcome"]["result"] for r in self.j.ledger()[0].rows()}

    def test_a_saved_split_cannot_be_left_out(self):
        self.begin()
        self.decide(0, [plan(D[0], "SIM-A"), plan(D[0], "SIM-B")])
        self.settle(0, self.BARS, actions=[("SIM-A", D[1])])
        other = [bar("SIM-B", D[1], 100, 111, 99, 109)]
        for actions in ((), [("SIM-A", D[2])], [("SIM-B", D[1])]):
            with self.subTest(actions=actions), self.assertRaisesRegex(ValueError, "stays unknown"):
                self.again([*self.BARS, *other], actions)
        self.assertEqual(self.results(), {"SIM-A": "unknown", "SIM-B": "unknown"})
        self.again([*self.BARS, *other], [("SIM-A", D[1])])
        self.assertEqual(self.results(), {"SIM-A": "unknown", "SIM-B": "traded"})
        self.j.verify()

    def test_a_saved_price_cannot_be_swapped_to_settle_a_doubt(self):
        self.begin()
        self.decide(0, [plan(D[0], "SIM-A")])
        self.settle(0, [bar("SIM-A", D[1], 100, 111, 94, 100)])                 # Both levels were touched.
        for bars in ([bar("SIM-A", D[1], 100, 111, 96, 100)], self.BARS, []):
            with self.subTest(bars=len(bars)), self.assertRaisesRegex(ValueError, "stays unknown"):
                self.again(bars)
        self.assertEqual(self.results(), {"SIM-A": "unknown"})

    def test_a_missing_price_can_still_be_added(self):
        self.begin()
        self.decide(0, [plan(D[0], "SIM-A", target="120")])
        self.settle(0, self.BARS[:1])
        self.again(self.BARS)
        self.assertEqual(self.results(), {"SIM-A": "traded"})
        self.j.verify()


if __name__ == "__main__":
    unittest.main()
