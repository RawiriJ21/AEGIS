"""T77. Invented events only. No study paths."""
from dataclasses import replace
from fractions import Fraction as F
import unittest

import sizing_second as audit
from test_risk_rehearsal import simple


class SecondCalculation(unittest.TestCase):
    def test_timeout_at_the_opening_price_is_still_a_close(self):
        tape = simple()
        days = list(tape.days)
        b = days[62].bars[0]
        days[62] = replace(days[62], bars=(replace(b, opening=F(103), high=F(104), close=F(103)),))
        result = audit.account(replace(tape, days=tuple(days)), {"a1": 9}, "stressed", "stop first")
        # Both tickets hit the dollar minimum. At the open the sale would cost 2.3175.
        self.assertEqual(result["fees"], 2)
        self.assertEqual(result["net"], 25)

    def test_an_unsupported_cost_is_refused_even_without_trades(self):
        with self.assertRaises(ValueError):
            audit.account(simple(), {}, "free", "stop first")

    def test_nonfinite_runner_results_never_agree(self):
        tape = simple()
        purchases = {name: {} for name in audit.NAMES}
        row = audit.cell(tape, purchases, "normal", "stop first")
        row.update(method=float("nan"), fees=(0, float("nan")))
        self.assertEqual(set(audit.differences(row, tape, purchases, "normal", "stop first")), {"method", "fees"})
