"""Fictional positions and documentary events only."""
from dataclasses import replace
from datetime import date
from itertools import product
import json
from random import Random
import unittest

from exit_evidence import Evidence, Holding, RecoveryScenario, audit, demo


START = date(2024, 1, 2)
END = date(2024, 1, 31)
LATER = date(2024, 2, 1)
LOT = Holding("security-1", 1000, 2, 1)
PAID = Evidence(LOT.security_id, "cash_paid", END, END, "fixture", 1400)


def check(*events, holdings=(LOT,), through=END, scenarios=()):
    return audit(holdings, events, entered=START, through=through, scenarios=scenarios)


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

    def test_halted_winner_in_strategy_does_not_settle_from_announcement(self):
        lots = [Holding("A", 10000, 1, 0), Holding("B", 10000, 0, 1)]
        events = [Evidence("A", "halt", END, END, "halt"),
                  Evidence("A", "cash_announced", END, END, "terms"),
                  Evidence("B", "sale", END, END, "sale", 10000)]
        missing = check(*events, holdings=lots)["delta"]
        self.assertEqual(missing["scenario_min_bp"], -10000)
        self.assertIsNone(missing["scenario_max_bp"])
        self.assertEqual(missing["missing_max_ids"], ["A"])
        cap = RecoveryScenario("A", END, END, "terms", 18000)
        doc = check(*events, holdings=lots, scenarios=[cap])
        self.assertEqual(doc["delta"]["scenario_max_bp"], 8000)
        self.assertEqual(doc["delta"]["cost_recovery_bp"], 0)
        self.assertEqual(doc["holdings"][0]["scenario"]["upper_cents"], 18000)
        self.assertIsNone(doc["holdings"][0]["cash_per_share_cents"])
        self.assertIsNone(doc["delta"]["confirmed_bp"])

    def test_halted_winner_mainly_in_benchmark_needs_a_lower_spread_endpoint(self):
        lots = [Holding("A", 10000, 1, 3), Holding("B", 10000, 3, 1)]
        events = [Evidence("A", "halt", END, END, "halt"), Evidence("B", "sale", END, END, "sale", 10000)]
        missing = check(*events, holdings=lots)["delta"]
        self.assertIsNone(missing["scenario_min_bp"])
        self.assertEqual(missing["missing_min_ids"], ["A"])
        self.assertEqual(missing["scenario_max_bp"], 5000)
        cap = RecoveryScenario("A", START, END, "last valid price", 18000)
        delta = check(*events, holdings=lots, scenarios=[cap])["delta"]
        self.assertEqual((delta["scenario_min_bp"], delta["scenario_max_bp"]), (-4000, 5000))

    def test_upper_values_obey_cutoff_and_final_cash_takes_precedence(self):
        cap = RecoveryScenario(LOT.security_id, END, LATER, "delayed terms", 1800)
        self.assertEqual(check(scenarios=[cap]), check())
        self.assertEqual(check(scenarios=[replace(cap, as_of=LATER, known=END)]), check())
        self.assertEqual(check(PAID, through=LATER, scenarios=[cap]), check(PAID, through=LATER))
        self.assertEqual(check(through=LATER, scenarios=[cap])["holdings"][0]["scenario"]["known"], str(LATER))

    def test_upper_values_require_one_dated_source_and_whole_cents(self):
        cap = RecoveryScenario(LOT.security_id, END, END, "terms", 1800)
        for change in (dict(source=" "), dict(security_id="other"), dict(known=START),
                       dict(as_of=None), dict(upper_cents=True), dict(upper_cents=1.5), dict(upper_cents=-1)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                check(scenarios=[replace(cap, **change)])
        with self.assertRaises(ValueError):
            check(scenarios=[cap, cap])

    def test_both_uniform_assumptions_can_hide_opposing_exposures(self):
        a = Holding("A", 100, 3, 1)
        b = Holding("B", 100, 1, 3)
        missing = check(holdings=(a, b))["delta"]
        self.assertIsNone(missing["scenario_min_bp"])
        self.assertIsNone(missing["scenario_max_bp"])
        caps = [RecoveryScenario(k, END, END, "terms", 100) for k in ("A", "B")]
        spread = check(holdings=(a, b), scenarios=caps)["delta"]
        self.assertEqual(spread["zero_recovery_bp"], spread["cost_recovery_bp"])
        self.assertEqual((spread["scenario_min_bp"], spread["scenario_max_bp"]), (-5000, 5000))

    def test_sensitivity_matches_exhaustive_shared_payouts(self):
        # Price the two baskets independently at all 32 corners on each generated book.
        rng = Random(1729)
        for _ in range(100):
            lots = [LOT] + [Holding(str(i), rng.randint(1, 20000), rng.randint(0, 9),
                                    rng.randint(1, 9)) for i in range(5)]
            caps = [RecoveryScenario(h.security_id, START, END, "fixture", rng.randint(0, 40000))
                    for h in lots[1:]]
            result = check(PAID, holdings=lots, scenarios=caps)["delta"]
            estimates = []
            for recover in product((0, 1), repeat=5):
                payouts = [1400] + [s.upper_cents * flag for s, flag in zip(caps, recover)]
                ratios = []
                for side in ("strategy", "benchmark"):
                    invested = sum(getattr(h, side)*h.entry_cents for h in lots)
                    cash = sum(getattr(h, side)*p for h, p in zip(lots, payouts))
                    ratios.append(cash/invested)
                estimates.append(10000*(ratios[0]-ratios[1]))
            self.assertAlmostEqual(result["scenario_min_bp"], min(estimates), places=5)
            self.assertAlmostEqual(result["scenario_max_bp"], max(estimates), places=5)
