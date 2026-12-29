"""The swing adapter against the existing backtest, on invented prices only."""
import atexit
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import date, timedelta
from fractions import Fraction as F
from functools import lru_cache
import io
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from backtest.report import backtest
import sessions
import shadow_journal as journal
import shadow_setup as setup
from swing import report as swing_report
import swing_adapter as sa

FIRST = "2025-02-03"
START = sessions.DAYS.index(date.fromisoformat(FIRST))
SINCE = str(sessions.DAYS[START-33])                         # The same first bar every day, so the backtest sees the same averages.
FOLDER = TemporaryDirectory()
atexit.register(FOLDER.cleanup)                             # Not per module: another module's tests may run in between, and the books are shared.


@lru_cache(None)
def book(seed):
    return sa.rehearse(Path(FOLDER.name)/str(seed), seed, FIRST, 55, since=SINCE)


@lru_cache(None)
def bars(seed=1):
    return sa.invented(seed, FIRST, 55)


def events(seed, kind="session"):
    return [r["event"] for r in book(seed).records() if r["event"]["kind"] == kind]


def facts(prices, n, earlier=()):
    day = sessions.DAYS[START+n]
    ready = sessions.volume_final(day)
    return dict(session=str(day), record=sa.snapshot(prices, day, ready), changes={}, earlier=list(earlier),
                closes=dict(available=ready.isoformat(), rows=[[b[0], b[4]] for b in prices["SPY"] if b[0] <= str(day)][-sa.CLOSES:])), ready+timedelta(minutes=5)


class Strategy(unittest.TestCase):
    def test_the_strategy_files_are_the_frozen_ones(self):
        self.assertRegex(sa.code(), "^[0-9a-f]{64}$")
        for change in (dict(files=dict(sa.RULES["files"], **{"swing/levels.py": "0"*64})), dict(calendar_to_2025="0"*64)):
            with patch.dict(sa.RULES, change), self.assertRaisesRegex(ValueError, "not the frozen"):
                sa.code()
        before = sa.code()
        with patch.dict(sa.RULES, dict(min_score=55)):
            self.assertNotEqual(sa.code(), before)

    def test_the_same_signals_and_trades_as_the_existing_backtest(self):
        """The backtest runs on its own. Only breakouts are taken out of it, because they are parked."""
        real, compared = swing_report.scenario, 0

        def without_breakouts(row, direction="long"):
            plan, why = real(row, direction)
            return (None, "parked") if plan and plan["setup"] == "breakout_retest" else (plan, why)

        for seed in (1, 2, 3, 4):
            prices = sa.invented(seed, FIRST, 55)
            last = sessions.DAYS[START+54+sa.HOLD]
            now = sessions.close(last)+timedelta(hours=2)
            record = sa.snapshot(prices, last, now, SINCE)
            mine, theirs, other_side = {}, {}, set()
            results = {}
            for e in events(seed, "results"):
                results.update(e["entered"])
            for e in events(seed):
                for p in e["plans"]:
                    if p["action"] == "enter":
                        mine[e["session"], p["security_id"], p["side"]] = (results[e["candidates"][p["security_id"]]], p)
                other_side |= {(e["session"], k) for k, v in e["passed"].items() if v[1].startswith("Already in a trade")}
            with patch.object(swing_report, "scenario", without_breakouts):
                for side in ("long", "short"):
                    for r in backtest(1, record, now, min_rr="1.5", min_score=60, hold=5, cost_bps=5, direction=side)["rows"]:
                        if r["signal_day"] <= str(sessions.DAYS[START+54]) and r["signal_day"] >= FIRST:
                            theirs[r["signal_day"], r["symbol"], side] = r
            self.assertEqual(set(mine) - set(theirs), set())
            # One share may not be long and short at once. The two backtests do not know of each other.
            self.assertLessEqual({k[:2] for k in set(theirs) - set(mine)}, other_side)
            for key, (outcome, plan) in mine.items():
                r = theirs[key]
                compared += 1
                self.assertEqual((r["score"], r["levels"]["entry_low"], r["levels"]["entry_high"], r["levels"]["invalidation"], r["levels"]["target1"]),
                                 (plan["score"], *(float(plan[k]) for k in ("entry_low", "entry_high", "stop", "target"))))
                self.assertEqual(r["outcome"] == "no_entry", outcome["result"] == "no_entry")
                if outcome["result"] == "traded":
                    self.assertEqual((r["entry"], r["exit"]), (float(outcome["entry"]), float(outcome["exit"])))
        self.assertGreater(compared, 40)

    def test_breakouts_stay_parked(self):
        found = [v for s in (1, 2, 3, 4) for e in events(s) for v in e["passed"].values() if "Breakout" in v[1]]
        self.assertTrue(found and all(v == [journal.INELIGIBLE, "Breakout setup. Breakouts are parked"] for v in found))
        self.assertEqual({p["note"].split(" · ")[0] for s in (1, 2, 3, 4) for e in events(s) for p in e["plans"]}, {"pullback", "breakdown retest"})

    def test_filters_and_their_reasons(self):
        seen = set()
        for s in (1, 2, 3, 4):
            for e in events(s):
                for p in e["plans"]:
                    c = {k: F(p[k]) for k in ("entry_low", "entry_high", "stop", "target")}
                    rr = (c["target"]-c["entry_high"])/(c["entry_high"]-c["stop"]) if p["side"] == "long" else (c["entry_low"]-c["target"])/(c["stop"]-c["entry_low"])
                    want = " and ".join(t for wrong, t in ((p["score"] < 60, "Score below 60"), (rr < F(3, 2), "Target 1 below 1.5R")) if wrong)
                    self.assertEqual((p["action"], p["reason"]), ("abstain", want) if want else ("enter", "Passed every rule"))
                    seen.add((p["side"], p["action"]))
        self.assertEqual(len(seen), 4)


class OneTradePerShare(unittest.TestCase):
    def setUp(self):
        """A session with an entered plan, and the same share offered again on the next day."""
        self.n, self.plan = next((n, p) for n, e in enumerate(events(1)) for p in e["plans"] if p["action"] == "enter" and p["side"] == "long")

    def path(self, *days):
        """Bars after the signal, as (open, high, low, close) in USD."""
        d = [str(x) for x in sessions.DAYS[START+self.n+1:START+self.n+1+len(days)]]
        return [[x, *(round(v*100) for v in b), 1] for x, b in zip(d, days) if b], d[-1]

    def test_until_the_exit(self):
        p = self.plan
        low, high, stop, target = (float(p[k]) for k in ("entry_low", "entry_high", "stop", "target"))
        mid = round((low+high)/2, 2)
        quiet = (mid, mid+.01, mid-.01, mid)
        for days, open_still in (([quiet], True), ([quiet]*4, True), ([quiet]*5, False), ([(mid, target, mid, mid)], False), ([(mid, mid, stop, mid)], False), ([(high+.5, high+.5, high+.5, high+.5)], False),
                                 ([(mid, target, stop, mid)], False), ([None], True), ([quiet, None, quiet], True), ([quiet, (mid*.7, mid*.7, mid*.7, mid*.7)], True), ([None]*5, False)):
            with self.subTest(days=days):
                self.assertEqual(sa._running(p, *self.path(*days)), open_still)

    def test_blocked_shares_are_named_and_one_missed_move_counts_once(self):
        prices, (n, p) = bars(), next((n, p) for n, e in enumerate(events(1)) for p in e["plans"] if p["action"] == "abstain")
        f, now = facts(prices, n)
        name = p["security_id"]
        f["record"] = sa.snapshot(prices, sessions.DAYS[START+n], sessions.volume_final(sessions.DAYS[START+n]), SINCE)
        ago = lambda action: [dict(p, action=action, session=str(sessions.DAYS[START+n-1]))]
        with patch.object(sa, "_running", lambda *a: True):
            f["earlier"] = ago("abstain")
            self.assertIn("skipped setup of", sa.adapter(f, now)["passed"][name][1])
            f["earlier"] = ago("enter")
            self.assertIn("Already in a trade", sa.adapter(f, now)["passed"][name][1])
            f["earlier"] = ago("capacity")
            self.assertNotIn(name, sa.adapter(f, now)["passed"])
            n2, p2 = next((n, p) for n, e in enumerate(events(1)) for p in e["plans"] if p["action"] == "enter")
            f2, now2 = facts(prices, n2)
            f2["record"] = sa.snapshot(prices, sessions.DAYS[START+n2], sessions.volume_final(sessions.DAYS[START+n2]), SINCE)
            f2["earlier"] = [dict(p2, action="abstain", session=str(sessions.DAYS[START+n2-1]))]
            self.assertNotIn(p2["security_id"], sa.adapter(f2, now2)["passed"])           # A skipped setup never blocks a real entry.


class Data(unittest.TestCase):
    def test_missing_and_odd_data_is_unknown_not_quiet(self):
        prices = deepcopy(bars())
        today = str(sessions.DAYS[START+5])
        prices["AAPL"] = [b for b in prices["AAPL"] if b[0] != today]                    # Not downloaded.
        for b in prices["AMD"]:
            if b[0] >= today:
                b[1:5] = [x//2 for x in b[1:5]]                                          # Looks like a split.
        prices["CLF"] = [b for b in prices["CLF"] if b[0] >= str(sessions.DAYS[START-20])]
        f, now = facts(prices, 5)
        made = sa.adapter(f, now)
        self.assertEqual({k: made["passed"][k][0] for k in ("AAPL", "AMD")}, dict.fromkeys(("AAPL", "AMD"), journal.UNKNOWN))
        self.assertIn(made["passed"]["CLF"][0], (journal.UNKNOWN, journal.INELIGIBLE))   # Too short a history.
        self.assertEqual(set(made["passed"]) | {p.security_id for p in made["plans"]}, set(prices))

    def test_no_spy_no_plans(self):
        prices = deepcopy(bars())
        f, now = facts(prices, 1)
        f["record"]["bars"]["SPY"] = f["record"]["bars"]["SPY"][:-1]
        made = sa.adapter(f, now)
        self.assertEqual(made["plans"], [])
        self.assertIn("Need valid SPY", " ".join(v[1] for v in made["passed"].values()))

    def test_one_unreadable_row_stops_one_share_and_not_the_day(self):
        """Until the review of #180 one impossible price in one share left the whole session without a decision."""
        clean, now = facts(bars(), 5)
        want = sa.adapter(clean, now)
        for at, value in ((2, 1), (5, 0), (4, "x"), (1, -3)):                             # A high below the low, no volume, text, a negative price.
            f, now = facts(deepcopy(bars()), 5)
            f["record"]["bars"]["AMD"][-9][at] = value
            given = deepcopy(f)
            made = sa.adapter(f, now)
            with self.subTest(at=at):
                self.assertEqual(made["passed"]["AMD"][0], journal.UNKNOWN)
                self.assertIn("unusable prices", made["passed"]["AMD"][1])
                self.assertEqual({k: v for k, v in made["passed"].items() if k != "AMD"}, {k: v for k, v in want["passed"].items() if k != "AMD"})
                self.assertEqual([p for p in made["plans"] if p.security_id != "AMD"], [p for p in want["plans"] if p.security_id != "AMD"])
                self.assertEqual(f, given)                                               # What is saved is what came.
        f, now = facts(deepcopy(bars()), 5)
        f["record"]["bars"]["SPY"][-9][5] = 0
        self.assertEqual(sa.adapter(f, now)["plans"], [])                                # Without the market nothing can be scored.

    def test_nothing_is_decided_on_unfinished_volume(self):
        """The screen needs 1.5 times the usual volume, and a day's volume grows until midnight in New York."""
        f, now = facts(bars(), 5)
        final = sessions.volume_final(sessions.DAYS[START+5])
        sa.adapter(f, final)
        early = dict(f, record=dict(f["record"], started=(final-timedelta(seconds=1)).isoformat()))
        for changed, when in ((early, final-timedelta(seconds=1)), (early, now)):         # Decided too early, or in time with prices from too early.
            with self.assertRaisesRegex(ValueError, "volume of .* is final from"):
                sa.adapter(changed, when)

    def test_the_future_and_gaps_in_the_label_are_refused(self):
        for change, words in ((lambda f: f["record"]["bars"]["AAPL"].append([str(sessions.DAYS[START+6]), 1, 1, 1, 1, 1]), "later session"), (lambda f: f["closes"]["rows"].pop(3), "without a gap"),
                              (lambda f: f["closes"]["rows"][-1].__setitem__(1, 1), "disagree"), (lambda f: f["record"].update(started=(sessions.close(sessions.DAYS[START+5])+timedelta(minutes=30)).isoformat()), "newer than this snapshot")):
            f, now = facts(bars(), 5)
            change(f)
            with self.subTest(words=words), self.assertRaisesRegex(ValueError, words):
                sa.adapter(f, now)


class Results(unittest.TestCase):
    def test_everything_is_repeated_and_reconciled(self):
        counts = {}
        for s in (1, 2, 3, 4):
            self.assertEqual(sa.verify(book(s))["repeated"], 55)
            for k, n in sa.reconcile(book(s))["counts"].items():
                counts[k] = counts.get(k, 0)+n
            self.assertEqual(book(s).report()["opportunity"]["roster"], "complete")
        self.assertGreater(counts["same trade"], 20)

    def test_costs_by_hand(self):
        """Every part again from the four prices: 2 bp for half the spread and 3 bp slippage on each leg, and 3% a year on a short."""
        rows, shorts = [r for s in (1, 2, 3, 4) for r in sa.reconcile(book(s))["rows"]], 0
        for r in rows:
            legs = F(r["entry"])+F(r["exit"])
            self.assertEqual((r["spread"], r["slippage"]), (legs*2/10000, legs*3/10000))
            self.assertEqual(r["net"], r["gross"]-legs*5/10000-r["carry"])
            self.assertTrue(r["carry"] == 0 if r["side"] == "long" else 0 <= r["carry"] < F(r["entry"])*F(3, 100)*9/365)
            shorts += r["side"] == "short"
        self.assertGreater(shorts, 0)
        self.assertTrue({r["side"] for r in rows if r["action"] == "enter"} == {"long", "short"})

    def test_borrowing_counts_every_night(self):
        plan = setup.Plan("INVENTED-SWING", sa.RULE, "X", "2025-02-06", sessions.close(date(2025, 2, 6)).isoformat(), "2025-02-06T22:00:00+00:00", "short", "enter", "x", "mixed", 60, "v", "110", "80", 2, "95", "100", "96")
        record = dict(bars={"X": [["2025-02-07", 9600, 10000, 9600, 10000, 1], ["2025-02-10", 9600, 9600, 9600, 9600, 1]]})
        self.assertEqual([b.carry for b in sa.held(record, [plan])], ["0", setup._usd(F(100)*F(3, 100)*3/365)])          # Friday to Monday is three nights.

    def test_a_disagreement_is_found(self):
        with TemporaryDirectory() as folder:
            b = sa.rehearse(folder, 2, FIRST, 12)
            sa.reconcile(b)
            with patch.object(sa, "simulate", lambda *a, **k: (dict(outcome="target", ambiguous=False, gross_r=F(1), net_r=F(1), exit_day="2025-02-04", entry=1, exit=1), None)), self.assertRaisesRegex(ValueError, "disagree"):
                sa.reconcile(b)

    def test_what_each_reason_gives_up(self):
        """The same sums from the reconciled rows, which come from another path."""
        for s in (1, 2, 3, 4):
            got, rows = sa.sacrifices(book(s)), [r for r in sa.reconcile(book(s))["rows"] if r["action"] == "abstain"]
            total = sum((g["benefit_bp"] for g in got["reasons"].values()), F())
            self.assertEqual(total, -sum((10000*r["net"]/F(r["entry"]) for r in rows), F()))
            self.assertEqual(sum(len(g["winners"]) for g in got["reasons"].values()), sum(r["net"] > 0 for r in rows))
            self.assertEqual(sum(g["skipped"] for g in got["reasons"].values()), sum(p["action"] == "abstain" for e in events(s) for p in e["plans"]))

    def test_other_earlier_plans_are_noticed(self):
        with TemporaryDirectory() as folder:
            real = sa.earlier
            with patch.object(sa, "earlier", lambda h, d: [] if len(h) > 5 else real(h, d)):
                b = sa.rehearse(folder, 1, FIRST, 8)
            b.verify(sa.adapter, sa.code())                                              # The journal alone cannot see it.
            with self.assertRaisesRegex(ValueError, "other earlier plans"):
                sa.verify(b)

    def test_the_demo_answers_the_four_questions(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(sa.main(["--demo"]), 0)
        for words in ("INVENTED PRICES", "1 Trade", "2 Enter", "3 Exit", "4 Nothing", "NO TRADE TODAY", "gave up", "No calibrated probability"):
            self.assertIn(words, out.getvalue())


if __name__ == "__main__":
    unittest.main()
