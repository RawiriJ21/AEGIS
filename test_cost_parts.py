"""Each cost once. Amounts worked out by hand, invented trades only."""
from datetime import date
from fractions import Fraction as F
import itertools
from random import Random
import unittest

import adaptive_risk as risk
import cost_parts as cp

D, E = date(2025, 3, 3), date(2025, 3, 4)
POLICY = risk.revised("balanced", carry_close=True)


class Inside(unittest.TestCase):
    """100 shares, planned from 50.00. Half the spread is 1 cent, slippage 1.5 cents, commission 1.00."""
    def buy(self, **change):
        return cp.reported("B", D, "AAA", "buy", 100, F("50.025"), F(1), **dict(dict(reference=F(50), spread=F("0.01")), **change))

    def test_a_reported_price_is_not_charged_again(self):
        leg = self.buy()
        self.assertEqual(dict(leg.parts), dict(spread=1, slippage=F("1.5"), commission=1))
        self.assertEqual(leg.cash, -F("5003.50"))                # 5,002.50 for the shares, and 1.00 beside it.
        assumed = cp.Leg("B", D, "AAA", "buy", 100, F(50), F(50), leg.parts)
        self.assertEqual(assumed.cash, leg.cash)                 # The same trade told in the other way.

    def test_a_sale_is_the_mirror(self):
        leg = cp.reported("S", E, "AAA", "sell", 100, F("51.96"), F(1), reference=F(52), spread=F("0.01"))
        self.assertEqual((dict(leg.parts), leg.cash), (dict(spread=1, slippage=3, commission=1), F(5195)))

    def test_a_better_price_is_negative_slippage(self):
        self.assertEqual(dict(self.buy(spread=F("0.03")).parts)["slippage"], F("-0.5"))
        with self.assertRaisesRegex(ValueError, "never negative"):
            cp.Leg("B", D, "AAA", "buy", 1, F(50), F(50), (("spread", 0), ("slippage", -1), ("commission", 0)))

    def test_without_a_reference_the_cost_is_unknown_and_not_zero(self):
        book = cp.Costs()
        book.add(self.buy(reference=None, spread=None))
        got = book.explain()
        self.assertEqual((got["unmeasured"], got["cash"], got["commission"]), (["B"], -F("5003.50"), 1))
        self.assertNotIn("slippage", dict(book.legs["B"].parts))

    def test_a_part_cannot_be_inside_and_beside(self):
        for inside, parts in ((("spread",), dict(spread=1, slippage=F("1.5"), commission=1)), ((), dict(spread=1, slippage=F("1.5"), commission=1))):
            with self.assertRaisesRegex(ValueError, "not the distance"):
                cp.Leg("B", D, "AAA", "buy", 100, F(50), F("50.025"), tuple(parts.items()), inside)
        for parts, inside in (((("spread", 0), ("commission", 0)), ()), ((("spread", 0), ("slippage", 0), ("commission", 0)), ("commission",)), ((("spread", 0), ("spread", 0), ("slippage", 0), ("commission", 0)), ()), ((("spread", 0.0), ("slippage", 0), ("commission", 0)), ())):
            with self.assertRaises(ValueError):
                cp.Leg("B", D, "AAA", "buy", 100, F(50), F(50), parts, inside)


class Once(unittest.TestCase):
    def setUp(self):
        self.book = cp.Costs()
        self.book.add(cp.reported("B", D, "AAA", "buy", 100, F("50.025"), F(0), reference=F(50), spread=F("0.01")))

    def test_the_same_leg_twice(self):
        with self.assertRaisesRegex(ValueError, "already booked"):
            self.book.add(self.book.legs["B"])

    def test_a_statement_can_add_the_commission_once_and_the_spread_never(self):
        before = self.book.cash
        for part in ("spread", "slippage"):
            with self.assertRaisesRegex(ValueError, "already contains"):
                self.book.charge("B", part, F(1))
        self.book.charge("B", "commission", F(2))
        self.assertEqual((self.book.cash, self.book.totals()["commission"]), (before-2, 2))
        with self.assertRaisesRegex(ValueError, "already booked"):
            self.book.charge("B", "commission", F(2))
        for bad in (("X", "commission", 1), ("B", "tax", 1), ("B", "commission", 0), ("B", "commission", 1.0)):
            with self.assertRaises(ValueError):
                self.book.charge(*bad)

    def test_an_assumed_cost_is_not_charged_later_either(self):
        self.book.add(cp.assumed("A", D, "BBB", "buy", 10, F(20), POLICY))
        with self.assertRaisesRegex(ValueError, "already booked"):
            self.book.charge("A", "spread", F(1))

    def test_a_night_is_paid_for_once(self):
        days = [date(2025, 3, n) for n in (3, 4, 5, 6)]
        self.book.fund(days[1], days[2], F(3))
        for first, last in itertools.combinations(days, 2):
            if first < days[2] and days[1] < last:
                with self.assertRaisesRegex(ValueError, "already paid"):
                    self.book.fund(first, last, F(1))
        self.book.fund(days[0], days[1], F(1))
        self.book.fund(days[2], days[3], F(0))
        self.assertEqual(self.book.totals()["funding"], 4)
        with self.assertRaises(ValueError):
            self.book.fund(days[3], days[3], F(1))


class Whole(unittest.TestCase):
    def test_the_split_is_the_fee_of_the_risk_rules(self):
        for more in ({}, dict(commission=2), dict(commission=2, minimum=F(1)), dict(minimum=F(1)), dict(spread=5, slippage=0)):
            policy = risk.revised("balanced", **more)
            for value, times in itertools.product((0, F(1, 3), 100, F(999999, 7)), (1, 2)):
                self.assertEqual(sum(cp.split(policy, value, times).values()), policy.fee(value, times))
        self.assertEqual(cp.split(POLICY, 10_000), dict(spread=2, slippage=3, commission=0))      # By hand: 2 bp and 3 bp.

    def test_cash_is_explained_by_prices_and_costs_whatever_the_mixture(self):
        for seed in range(30):
            r, book = Random(seed), cp.Costs()
            cents = lambda a, b: F(r.randrange(a, b), 100)
            by_hand = F(0)
            for n in range(12):
                side, q, ref = r.choice(("buy", "sell")), F(r.randrange(1, 900), r.choice((1, 7))), cents(500, 20000)
                fee, sign = cents(0, 300), 1 if side == "buy" else -1
                if n % 3 == 0:
                    book.add(cp.assumed(f"L{n}", D, "AAA", side, q, ref, POLICY, 1+n % 2))
                    by_hand -= sign*q*ref+q*ref*F(5, 10000)*(1+n % 2)
                else:
                    fill = ref+sign*cents(-3, 9)
                    book.add(cp.reported(f"L{n}", D, "AAA", side, q, fill, fee, **(dict(reference=ref, spread=F(1, 100)) if n % 3 == 1 else {})))
                    by_hand -= sign*q*fill+fee
            book.fund(D, E, F(7, 3))
            self.assertEqual(book.explain()["cash"], by_hand-F(7, 3))


if __name__ == "__main__":
    unittest.main()
