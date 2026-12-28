"""An earlier through-date also bounds the reported fall."""
from fractions import Fraction as F
import unittest

import fair_comparison as fc
from test_fair_comparison import DAYS, run


class Windows(unittest.TestCase):
    def test_later_crash_outside_the_report(self):
        got = fc.compare(run(100, 110, 1), run(100, 110, 2), DAYS[:2])
        self.assertEqual(got["through"], DAYS[1])
        self.assertEqual((got["fall"]["worst"], got["benchmark_fall"]["worst"]), (0, 0))

    def test_same_blank_fields_never_prove_a_match(self):
        for data in [dict(inputs={DAYS[0]: None}), dict(costs=(5, None)), dict(benchmark=" ")]:
            with self.subTest(data):
                a = run(100, **data)
                self.assertEqual(fc.compare(a, a, DAYS[:1])["state"], "not compared")

    def test_absent_against_null(self):
        self.assertTrue(fc.unequal(run(100, inputs={}), run(100, inputs={DAYS[0]: None})))

    def test_actual_deposit(self):
        data = dict(days=DAYS[:1], navs=[F(200), F(180)])
        a = fc.from_account(data, "small")
        self.assertEqual(a.capital, 200)
        with self.assertRaises(ValueError):
            fc.from_account(data, "small", capital=10000)
