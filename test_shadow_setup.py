from dataclasses import replace
import unittest
from unittest.mock import patch

import payoffs
import shadow_setup
from shadow_setup import Bar, Plan, freeze, replay, demo
from trade_ledger import Ledger

P = Plan("fixture", "rule.v1", "SIM", "2025-03-07", "2025-03-07T21:00:00Z",
         "2025-03-07T21:02:00Z", "long", "enter", "Generated", "mixed", 7, "score.v1", "90", "110", 2)
B = Bar("SIM", "2025-03-10", "100", "108", "92", "105", "0.01")
C = replace(B, day="2025-03-11", carry="0.02")
NOW = "2025-03-11T20:00:00Z"


def run(p, *bars):
    batch = [p]
    ledger, reasons = replay(batch, freeze(batch), bars, recorded=NOW)
    return ledger.rows()[0]["outcome"], next(iter(reasons.values()))


class Zone(unittest.TestCase):
    """Optional: enter only inside a frozen zone, and treat a gap of 25% or more as unknown."""
    def test_only_an_open_inside_the_zone_enters(self):
        for sign in (1, -1):                                                              # The short is the exact mirror around 100.
            m = lambda x: f"{100+sign*(x-100):.2f}"
            low, high = sorted((m(98), m(101)), key=float)
            p = replace(P, side="long" if sign == 1 else "short", stop=m(90), target=m(110), entry_low=low, entry_high=high, close=m(100))
            for opening, want in ((97.99, "outside zone"), (98, "time exit"), (101, "time exit"), (101.01, "outside zone"), (89, "outside zone"), (111, "outside zone")):
                b = Bar("SIM", "2025-03-10", m(opening), *([m(opening)]*3), "0")
                with self.subTest(sign=sign, opening=opening):
                    self.assertEqual(run(replace(p, hold=1), b)[1], want)

    def test_large_gaps_are_unknown(self):
        p = replace(P, stop="60", target="140", entry_low="70", entry_high="130", close="100")
        quiet = replace(B, high="100", low="100", close="100")
        for bar, want in ((replace(quiet, opening="75", high="75", low="75", close="75"), "participation"), (replace(quiet, opening="125", high="125", low="125", close="125"), "participation")):
            self.assertEqual(run(p, bar, C)[0]["doubt"], want)
        after = replace(quiet, day="2025-03-11", opening="50", high="50", low="50", close="50")
        self.assertEqual((run(p, quiet, after)[1], run(p, quiet, after)[0]["doubt"]), ("gap review", "payoff"))
        self.assertEqual(run(p, quiet, replace(after, opening="75.01", high="75.01", low="75.01", close="75.01"))[1], "time exit")
        fallen = replace(quiet, low="80", close="80")                                     # Each gap is measured from the day before, not from the signal.
        self.assertEqual(run(p, fallen, replace(after, opening="62", high="62", low="62", close="62"))[1], "time exit")
        self.assertEqual(run(replace(p, entry_low=None, entry_high=None, close=None), quiet, after)[1], "gap stop")      # As before, without a zone.

    def test_a_plan_without_a_zone_is_saved_as_before(self):
        self.assertEqual(set(shadow_setup.row(P)), {"experiment", "rule", "security_id", "session", "as_of", "decided", "side", "action", "reason", "regime", "score", "score_version", "stop", "target", "hold"})
        z = replace(P, entry_low="98", entry_high="101", close="100")
        self.assertEqual(len({freeze([x]) for x in (P, z, replace(z, entry_low="97"), replace(z, entry_high="102"), replace(z, close="99"), replace(z, note="x"))}), 6)
        for bad in (dict(entry_low="98"), dict(entry_low="101", entry_high="98", close="100"), dict(entry_low="90", entry_high="98", close="100"), dict(entry_low="98", entry_high="110", close="100"), dict(note=""), dict(note="x"*501)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                replace(P, **bad)


class Setup(unittest.TestCase):
    def test_receipt_covers_decision_score_terms_and_whole_universe(self):
        second = replace(P, security_id="SIM-B", action="capacity")
        ref = freeze([P, second])
        self.assertEqual(ref, freeze([second, P]))
        for changes in (dict(stop="91"), dict(target="115"), dict(score=9), dict(hold=1),
                        dict(reason="Changed"), dict(action="abstain"), dict(rule="rule.v2")):
            with self.assertRaises(ValueError):
                replay([replace(P, **changes), second], ref, [], recorded=NOW)
        with self.assertRaises(ValueError):
            replay([P], ref, [], recorded=NOW)

    def test_no_repeated_names_or_conflicting_rules(self):
        for other in (P, replace(P, security_id="B", rule="other"), replace(P, security_id="C", regime="rising")):
            with self.assertRaises(ValueError):
                freeze([P, other])

    def test_early_or_late_decisions_reversed_prices_bad_holds(self):
        for change in (dict(decided="2025-03-07T20:59:59Z"), dict(decided="2025-03-10T13:30:00Z"),
                       dict(as_of="2025-03-07T21:00:01Z"), dict(side="short"), dict(hold=True), dict(hold=0)):
            with self.assertRaises(ValueError):
                replace(P, **change)

    def test_missing_first_vs_later_session(self):
        self.assertEqual(run(P, C)[0]["doubt"], "participation")
        self.assertEqual(run(P, B)[0]["doubt"], "payoff")

    def test_no_lookahead_after_first_exit(self):
        out, reason = run(P, replace(B, low="89"))
        self.assertEqual((out["exit"], reason, out["carry"]), ("90", "stop", "0.010000"))
        self.assertEqual(run(P, replace(B, low="89"), replace(C, high="140")), (out, reason))

    def test_short_mirror_and_ambiguous_bars(self):
        short = replace(P, side="short", stop="110", target="90")
        for p, target, stop in ((P, "110", "90"), (short, "90", "110")):
            both = replace(B, high="110", low="90")
            self.assertEqual(run(p, both)[0]["doubt"], "payoff")
            for level in (target, stop):
                self.assertEqual(run(p, replace(both, opening=level))[0]["result"], "no_entry")
            self.assertEqual(run(p, replace(B, high="110"))[1], "target" if p is P else "stop")
            self.assertEqual(run(p, replace(B, low="90"))[1], "stop" if p is P else "target")

    def test_gap_precedes_intraday_wicks(self):
        gap = replace(C, opening="85", low="80", high="120")
        short = replace(P, side="short", stop="110", target="90")
        for opening, expected in (("85", ("85", "90")), ("115", ("110", "115"))):
            for p, value in zip((P, short), expected):
                out, _ = run(p, B, replace(gap, opening=opening))
                self.assertEqual((out["exit"], out["exited"]), (value, "2025-03-11T13:30:00+00:00"))

    def test_time_exit_carry_and_dst(self):
        o, why = run(P, C, B)
        self.assertEqual((why, o["exit"], o["carry"]), ("time exit", "105", "0.030000"))
        self.assertEqual(o["entered"], "2025-03-10T13:30:00+00:00")
        self.assertEqual(o["exited"], "2025-03-11T20:00:00+00:00")

    def test_unknown_dates_and_duplicate_bars(self):
        for bars in ((B, B), (replace(B, day=P.session),), (replace(B, security_id="OTHER"),)):
            with self.assertRaises(ValueError):
                run(P, *bars)
        with self.assertRaises(ValueError):
            replace(B, close="120")
        with self.assertRaises(ValueError):
            replay([P], freeze([P]), [B], recorded="2025-03-11T19:59:59Z")

    def test_capacity_has_no_simulated_result(self):
        batch = [replace(P, action="capacity")]
        ledger, _ = replay(batch, freeze(batch), [], recorded=NOW)
        self.assertFalse(ledger.shadows())
        self.assertEqual(ledger.rows()[0]["state"], "capacity")

    def test_a_split_is_never_a_profit(self):
        """Two shares at 50 are worth one at 100. A short had looked like a 20% win."""
        short = replace(P, side="short", stop="110", target="80")
        half = replace(C, opening="50", high="51", low="49", close="50")
        self.assertEqual(run(short, B, half)[1], "gap target")           # What the bars alone say.
        for p in (P, short):
            settle = lambda *days: replay([p], freeze([p]), [B, half], recorded=NOW, actions=[("SIM", d) for d in days])
            for days, doubt in ((("2025-03-11",), "payoff"), (("2025-03-10",), "participation")):
                ledger, why = settle(*days)
                self.assertEqual((ledger.rows()[0]["outcome"]["doubt"], *why.values()), (doubt, "corporate action"))
        early = replay([P], freeze([P]), [replace(B, low="89")], recorded=NOW, actions=[("SIM", "2025-03-11")])
        self.assertEqual(list(early[1].values()), ["stop"])                # It was closed the day before.
        with self.assertRaisesRegex(ValueError, "unexpected instrument"):
            replay([P], freeze([P]), [B], recorded=NOW, actions=[("SIM", "2025-03-12")])

    def test_two_touches_leave_two_possible_exits(self):
        for p, worst, best in ((P, -1000, 1000), (replace(P, side="short", stop="110", target="80"), -1000, 2000)):
            out, _ = run(p, replace(B, high="112", low="79", carry="0"))
            self.assertEqual((out["result"], out["doubt"]), ("unknown", "payoff"))
            rows = [dict(decision=p.decision(), outcome=out)]
            self.assertEqual(payoffs.bounds([], rows, 1, False, dict(spread_bps=0, slippage_bps=0)), dict(worst=worst, best=best))

    def test_the_receipt_names_the_fill_model(self):
        ref = freeze([P])
        with patch.object(shadow_setup, "MODEL", "other.v2"), self.assertRaisesRegex(ValueError, "changed after freeze"):
            replay([P], ref, [B, C], recorded=NOW)

    def test_hypothetical_kept_apart(self):
        d = demo()
        ledger = Ledger(d["events"])
        self.assertEqual([r["state"] for r in ledger.rows()], ["traded", "abstained", "unknown"])
        self.assertEqual(next(iter(ledger.shadows().values()))["exit"], "90")
        self.assertTrue(all(r["decision"]["stage"] == "generated" for r in ledger.rows()))
