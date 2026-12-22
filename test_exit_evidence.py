"""Fictional positions and documentary events only."""
from dataclasses import replace
from datetime import date
from itertools import product
import json
from random import Random
import unittest

from exit_evidence import Evidence, Holding, audit, demo


START = date(2024, 1, 2)
END = date(2024, 1, 31)
LATER = date(2024, 2, 1)
LOT = Holding("security-1", 1000, 2, 1)
PAID = Evidence(LOT.security_id, "cash_paid", END, END, "fixture", 1400)


def check(*events, holdings=(LOT,), through=END):
    return audit(holdings, events, entered=START, through=through)


class ExitEvidence(unittest.TestCase):
    def test_demo_preserves_capital_and_never_counts_a_later_recovery_early(self):
        before, after = demo()
        self.assertEqual(before["strategy"]["confirmed_bp"], -200)
        self.assertEqual(before["benchmark"]["cost_cents"], 30000)
        self.assertEqual(before["benchmark"]["pending_cost_cents"], 10000)
        self.assertEqual(before["benchmark"]["proceeds_cents"], 20800)
        self.assertIsNone(before["benchmark"]["confirmed_bp"])
        self.assertIsNone(before["delta"]["confirmed_bp"])
        self.assertAlmostEqual(before["delta"]["zero_recovery_bp"], 10000*86/300, places=5)
        self.assertAlmostEqual(before["delta"]["cost_recovery_bp"], -10000*14/300, places=5)
        self.assertNotIn("sample final recovery", json.dumps(before))
        self.assertEqual(after["benchmark"]["proceeds_cents"], 24800)
        self.assertAlmostEqual(after["delta"]["confirmed_bp"], 10000*46/300, places=5)
        self.assertEqual(after["delta"]["scenario_min_bp"], after["delta"]["scenario_max_bp"])

    def test_late_notice_does_not_rewrite_an_earlier_report(self):
        delayed = replace(PAID, known=LATER)
        self.assertEqual(check(delayed), check())
        self.assertEqual(check(delayed, through=LATER)["strategy"]["confirmed_bp"], 4000)
        self.assertEqual(check(replace(PAID, occurred=LATER, known=LATER)), check())

    def test_nonfinal_evidence_never_fills_a_position(self):
        for reason in ("halt", "missing_bar", "delisted", "bankruptcy", "cash_announced", "stock_exchange"):
            with self.subTest(reason=reason):
                note = replace(PAID, kind=reason, cash_per_share=None)
                doc = check(note)
                self.assertEqual(doc["holdings"][0]["status"], reason)
                self.assertIsNone(doc["strategy"]["confirmed_bp"])
                self.assertEqual(doc["strategy"]["pending_cost_cents"], 2000)
                with self.assertRaises(ValueError):
                    check(replace(note, cash_per_share=1000))

    def test_documented_zero_is_distinct_from_no_evidence(self):
        zero = check(replace(PAID, kind="cancelled_zero", cash_per_share=0))
        self.assertEqual(zero["strategy"]["confirmed_bp"], -10000)
        self.assertEqual(zero["strategy"]["pending_cost_cents"], 0)
        self.assertIsNone(check()["strategy"]["confirmed_bp"])
        self.assertEqual(check()["holdings"][0]["status"], "no_evidence")

    def test_later_sale_after_halt_and_unordered_inputs(self):
        halt = replace(PAID, kind="halt", occurred=START, known=START, cash_per_share=None)
        sale = replace(PAID, kind="sale")
        self.assertEqual(check(sale, halt), check(halt, sale))
        self.assertEqual(check(sale, halt)["strategy"]["proceeds_cents"], 2800)

    def test_mismatched_identity_conflicting_sources_and_unusable_cash(self):
        with self.assertRaises(ValueError):
            check(PAID, replace(PAID, source="second source"))
        for change in (dict(security_id="unrelated"), dict(occurred=date(2023, 12, 29)),
                       dict(kind="last_close"), dict(source=" "), dict(known=START),
                       dict(kind="cancelled_zero"), dict(cash_per_share=0),
                       dict(cash_per_share=-1), dict(cash_per_share=True), dict(cash_per_share=1.5)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                check(replace(PAID, **change))

    def test_no_duplicate_security_or_invalid_long_baskets(self):
        for lots in ((), (LOT, LOT), (replace(LOT, strategy=0),), (replace(LOT, benchmark=0),),
                     (replace(LOT, strategy=-1),), (replace(LOT, entry_cents=0),),
                     (replace(LOT, benchmark=True),), (replace(LOT, security_id=""),)):
            with self.subTest(lots=lots), self.assertRaises(ValueError):
                check(holdings=lots)
        with self.assertRaises(ValueError):
            check(through=date(2023, 12, 29))

    def test_shared_unresolved_exposure_cancels_only_in_sensitivity(self):
        doc = check()
        self.assertIsNone(doc["delta"]["confirmed_bp"])
        self.assertEqual(doc["delta"]["scenario_min_bp"], 0)
        self.assertEqual(doc["delta"]["scenario_max_bp"], 0)

    def test_both_uniform_assumptions_can_hide_opposing_exposures(self):
        a = Holding("A", 100, 3, 1)
        b = Holding("B", 100, 1, 3)
        spread = check(holdings=(a, b))["delta"]
        self.assertEqual(spread["zero_recovery_bp"], spread["cost_recovery_bp"])
        self.assertEqual((spread["scenario_min_bp"], spread["scenario_max_bp"]), (-5000, 5000))

    def test_sensitivity_matches_exhaustive_shared_payouts(self):
        # Price the two baskets independently at all 32 corners on each generated book.
        rng = Random(1729)
        for _ in range(100):
            lots = [LOT] + [Holding(str(i), rng.randint(1, 20000), rng.randint(0, 9),
                                    rng.randint(1, 9)) for i in range(5)]
            result = check(PAID, holdings=lots)["delta"]
            estimates = []
            for recover in product((0, 1), repeat=5):
                payouts = [1400] + [h.entry_cents * flag for h, flag in zip(lots[1:], recover)]
                ratios = []
                for side in ("strategy", "benchmark"):
                    invested = sum(getattr(h, side)*h.entry_cents for h in lots)
                    cash = sum(getattr(h, side)*p for h, p in zip(lots, payouts))
                    ratios.append(cash/invested)
                estimates.append(10000*(ratios[0]-ratios[1]))
            self.assertAlmostEqual(result["scenario_min_bp"], min(estimates), places=5)
            self.assertAlmostEqual(result["scenario_max_bp"], max(estimates), places=5)
