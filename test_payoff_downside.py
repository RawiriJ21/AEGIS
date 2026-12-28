"""Generated cashflows, hand examples and an independent discrete tail calculation."""
from fractions import Fraction
from statistics import mean
import unittest

import payoff_downside as pd
from trade_ledger import Ledger
from test_trade_ledger import book, done, facts, unknown, DAYS, FREE

A, B, C = DAYS[:3]


def stats(ledger, case="baseline", side="all", costs=FREE):
    return pd.report(ledger, costs)["sections"][side]["cases"][case]["distribution"]


class Downside(unittest.TestCase):
    def test_crowded_date_gets_one_vote(self):
        s = stats(book([(A, -100), (A, 80), (A, 20), (B, 40), (C, -10)]))
        self.assertEqual((s["mean"], s["median"], s["worst"], s["worst_fill"]), (10, 0, -10, -100))
        self.assertEqual((s["positive"], s["flat"], s["negative"], s["mean_loss"]), (1, 1, 1, 10))
        self.assertEqual(s["without_one_best"], -5)
        self.assertIsNone(s["worst_tenth"])

    def test_fractional_tail_vs_explicit_mass_replication(self):
        for n in range(1, 104):
            values = sorted(Fraction((i*7) % 23 - 11, 3) for i in range(n))
            tenth = mean(sorted(values*10)[:n]) if n >= 10 else None
            self.assertEqual(pd._tail(values), tenth)

    def test_one_date_all_tied(self):
        d = stats(book([(A, 50)]))
        self.assertIsNone(d["mean_loss"])
        self.assertIsNone(d["without_one_best"])
        self.assertIsNone(d["without_security"]["SIM-0"]["mean"])
        tied = stats(book([(A, 12), (B, 12)]))
        self.assertEqual(tied["best_dates"], [A, B])
        self.assertEqual(tied["without_one_best"], 12)

    def test_omit_name_reweights_or_removes_date(self):
        ledger = Ledger()
        for day, name, value in ((A, 1, "105"), (A, 2, "99"), (B, 1, "106"), (C, 3, "100")):
            ledger.resolve(ledger.decide(**facts(day, name)), **done(day, exit=value))
        omitted = stats(ledger)["without_security"]
        self.assertEqual(omitted["SIM-1"], dict(dates=2, mean=-50))
        self.assertEqual(omitted["SIM-3"], dict(dates=2, mean=400))
        self.assertAlmostEqual(omitted["SIM-2"]["mean"], 1100/3, places=5)

    def test_costs_both_legs_and_carry_on_short(self):
        l = Ledger()
        l.resolve(l.decide(**facts(side="short")), **done(entry="10", exit="9", carry="0.02"))
        costs = dict(spread_bps=4, slippage_bps=3)
        for k, expected in (("baseline", 970.5), ("doubled", 941),
                            ("one_cent", 964.3), ("one_cent_doubled", 928.6)):
            self.assertEqual(stats(l, k, "short", costs)["mean"], expected)
        self.assertIsNone(stats(l, side="long"))

    def test_unknowns_suppress_tail_but_keep_justified_mean_bounds(self):
        l = book([(A, 100)])
        l.resolve(l.decide(**facts(n=2)), **unknown(limits=("98", "105")))
        c = pd.report(l, FREE)["sections"]["all"]["cases"]["baseline"]
        self.assertIsNone(c["distribution"])
        self.assertEqual(c["mean_bounds"], dict(worst=-50, best=300))
        l.decide(**facts(n=3))
        c = pd.report(l, FREE)["sections"]["all"]["cases"]["baseline"]
        self.assertIsNone(c["mean_bounds"])
        self.assertIsNone(c["distribution"])

    def test_shadow_capacity_no_entry_excluded(self):
        l = Ledger()
        l.shadow(l.decide(**facts(n=1, action="abstain")), **done(exit="500"))
        l.decide(**facts(n=2, action="capacity"))
        l.resolve(l.decide(**facts(n=3)), result="no_entry", recorded=A+"T16:00:00-05:00", reason="Gap")
        self.assertIsNone(stats(l))
        l.resolve(l.decide(**facts(n=4)), **done(exit="99"))
        self.assertEqual(stats(l)["mean"], -100)

    def test_guard_rule_stage_and_regime(self):
        for change in (dict(stage="forward"), dict(experiment="other"), dict(rule="v2"),
                       dict(regime_definition=pd.abstention.DEFINITION, regime="falling")):
            l = book([(A, 100)])
            l.decide(**facts(n=2, **change))
            with self.assertRaises(ValueError):
                pd.report(l)
        with self.assertRaises(ValueError):
            pd.report(Ledger())

    def test_demo_positive_mean_reverses_with_stress_and_omission(self):
        cases = pd.demo()["sections"]["all"]["cases"]
        d = cases["baseline"]["distribution"]
        self.assertEqual((d["positive"], d["negative"], d["dates"]), (10, 2, 12))
        self.assertAlmostEqual(d["mean"], (10*29.98 - 129.94 - 159.925)/12, places=5)
        self.assertAlmostEqual(d["worst_tenth"], (-159.925 - .2*129.94)/1.2, places=5)
        self.assertLess(d["without_one_best"], 0)
        self.assertLess(cases["doubled"]["distribution"]["mean"], 0)


class ReviewOfTheReport(unittest.TestCase):
    """Added in the independent review. Each case once looked better than it was."""

    def test_a_crowded_bad_date_cannot_hide_behind_its_single_vote(self):
        # Ten fills lose 150 on one date. Eleven other dates gain 30 with one fill each.
        s = stats(book([(A, -150)]*10 + [(d, 30) for d in DAYS[1:]]))
        self.assertEqual((s["mean"], s["per_fill"]), (0, -90))
        self.assertTrue(s["sign_depends_on_weight"])
        self.assertEqual((s["fills"], s["largest_date_fills"], s["dates"]), (15, 10, 6))
        better = stats(book([(A, -150)]*10 + [(d, 40) for d in DAYS[1:]]))
        self.assertGreater(better["mean"], 0)
        self.assertLess(better["per_fill"], 0)
        self.assertTrue(better["sign_depends_on_weight"])
        self.assertFalse(stats(book([(A, 10), (A, 20), (B, 5)]))["sign_depends_on_weight"])
        self.assertFalse(stats(book([(A, -10), (A, -20), (B, -5)]))["sign_depends_on_weight"])

    def test_a_complete_part_names_an_incomplete_whole(self):
        ledger = book([(A, 300), (B, 200)])
        ledger.decide(**facts(B, 9, "short"))
        sections = pd.report(ledger, FREE)["sections"]
        self.assertEqual((sections["long"]["status"], sections["long"]["overall"]), ("known fills", "incomplete"))
        self.assertEqual((sections["all"]["status"], sections["short"]["status"]), ("incomplete", "incomplete"))
        self.assertEqual({s["overall"] for s in pd.report(book([(A, 1)]), FREE)["sections"].values()}, {"known fills"})

    def test_a_loser_left_out_is_noticed_with_the_frozen_roster(self):
        full, part = book([(A, 100), (B, 50), (C, -900)]), book([(A, 100), (B, 50)])
        roster = [r["id"] for r in full.rows()]
        self.assertGreater(stats(part)["mean"], 0)
        self.assertEqual(pd.report(part, FREE)["roster"], "not checked")
        self.assertEqual(pd.report(full, FREE, roster)["roster"], "complete")
        for ledger, ids in ((part, roster), (full, roster[:2]), (full, roster + roster[:1]), (full, [])):
            with self.assertRaisesRegex(ValueError, "frozen candidates"):
                pd.report(ledger, FREE, ids)

    def test_repeats_and_other_costs_are_named(self):
        ledger = book([(A, 100)])
        self.assertEqual((pd.report(ledger, FREE)["repeated"], pd.report(ledger, FREE)["standard_costs"], pd.report(ledger)["standard_costs"]), (0, False, True))
        ledger.resolve(ledger.decide(**facts(A, 0, decided=A+"T10:00:01-05:00")), **done())
        self.assertEqual(pd.report(ledger, FREE)["repeated"], 2)
