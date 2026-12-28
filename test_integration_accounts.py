"""Independent checks of cash, missing prices and completeness. Invented USD."""
from dataclasses import replace
from datetime import date
from fractions import Fraction as F
import unittest

import account_join as aj
import cost_parts as cp
import one_account as oa
from test_one_account import POLICY

A, B = date(2025, 3, 3), date(2025, 3, 4)


class Accounts(unittest.TestCase):
    def test_cash_from_two_executions(self):
        c = cp.Costs()
        for day, side, price, ref in [(A, "buy", 101, 100), (B, "sell", 109, 110)]:
            c.add(cp.reported(side, day, "X", side, 2, price, 1, reference=ref, spread=F(1, 4)))
        c.fund(A, B, 1)
        # Two shares rose $8 each between actual fills. Two $1 fees and $1 interest.
        self.assertEqual(c.explain()["cash"], 2 * (109 - 101) - 2 - 1)
        self.assertEqual(c.totals()["slippage"], 3)

    def test_repeated_inside_part_cannot_balance_a_false_fill(self):
        with self.assertRaises(ValueError):
            cp.Leg("buy", A, "X", "buy", 1, 100, 102,
                   (("spread", 1), ("slippage", 0), ("commission", 0)), ("spread", "spread"))

    def test_no_reference_still_requires_commission(self):
        with self.assertRaises(ValueError):
            cp.Leg("buy", A, "X", "buy", 1, None, 100, (), cp.INSIDE)

    def test_incomplete_but_matching(self):
        e = aj.Evening(B, B, {}, (), *([F(0)] * 8))
        self.assertEqual(aj.compare([e], [replace(e, complete=False)])[0]["state"], "open")

    def test_both_stale(self):
        e = aj.Evening(B, A, {}, (), *([F(0)] * 8))
        self.assertEqual(aj.compare([e], [e])[0]["state"], "not compared")

    def test_one_interest_total_per_day(self):
        with self.assertRaises(ValueError):
            aj.rebuild([], [], None, [A, B], POLICY, interest=[(B, 1), (B, 1)])

    def split(self, ratio):
        return aj.rebuild([(A, "swing", "X", 1, 100)], [oa.Event(B, "X", "split", ratio=ratio)],
                          lambda _, d: (100, 100) if d == A else None, [A, B], POLICY)[-1]

    def test_no_quote_for_whole_split_still_records_shares(self):
        e = self.split(2)
        self.assertEqual(e.shares, {"swing X": 2})
        self.assertTrue(e.questions)

    def test_no_quote_to_pay_a_fraction(self):
        with self.assertRaisesRegex(ValueError, "opening"):
            self.split(F(3, 2))

    def test_declared_zero_assumed_spread_cannot_get_a_late_charge(self):
        c = cp.Costs()
        c.add(cp.Leg("buy", A, "X", "buy", 1, 100, 100,
                     (("spread", 0), ("slippage", 0), ("commission", 0))))
        with self.assertRaises(ValueError):
            c.charge("buy", "spread", 1)
