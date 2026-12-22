"""Small runs only. The full 600-market check is a manual command."""
from contextlib import redirect_stdout
from io import StringIO
import random
from statistics import fmean
import unittest

import range_coverage as rc


class RangeCoverage(unittest.TestCase):
    def test_markets_repeat_from_a_seed(self):
        a, b, other = rc.market(5, 3), rc.market(5, 3), rc.market(6, 3)
        self.assertEqual(a, b)
        self.assertNotEqual(a["S0"], other["S0"])
        self.assertEqual([x.session for x in a["SPY"]], list(rc.DAYS))
        for x in a["S1"]:
            self.assertTrue(0 < x.low <= min(x.opening, x.close) <= max(x.opening, x.close) <= x.high)

    def test_prices_are_a_fair_game(self):
        # Mean gross growth over many short paths is one, within five standard errors.
        rng = random.Random(3)
        size, n = 0.02, 40
        ends = []
        for _ in range(4000):
            log = sum(rng.gauss(0, size)-size**2/2 for _ in range(n))
            ends.append(rc.exp(log))
        self.assertLess(abs(fmean(ends)-1), 5*size*n**0.5/4000**0.5)
        vol = rc.volatility(rng)
        self.assertAlmostEqual(fmean(vol), 1)
        self.assertEqual(len(vol), len(rc.DAYS))

    def test_trial_reports_centred_ranges(self):
        rows = rc.trial((1, 12))
        self.assertTrue(rows)
        for regime, side, name, blocks, mean, covered, width in rows:
            self.assertIn(regime, ("falling", "mixed", "rising"))
            self.assertIn(name, ("hedged", "pick"))
            self.assertGreaterEqual(blocks, 8)
            self.assertEqual(covered, abs(mean) <= width)

    def test_cli(self):
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(rc.main(["--markets", "2"]), 0)
        self.assertIn("No edge by construction", out.getvalue())


if __name__ == "__main__":
    unittest.main()
