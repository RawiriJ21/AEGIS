from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import random
from statistics import fmean, stdev
import unittest

import feasibility as f
from regimes import quantile


class Feasibility(unittest.TestCase):
    def test_known_t_values(self):
        # Nine blocks: published t(8) at 0.975 and 0.80 are 2.3060 and 0.8889.
        self.assertAlmostEqual(f.detectable(146, 9), 146*(1+0.8889/2.3060), delta=0.5)

    def test_stated_power_is_close_on_generated_means(self):
        rng, n, sd = random.Random(4), 20, 100
        half = quantile(n-1)*sd/n**0.5
        edge, hits = f.detectable(half, n), 0
        for _ in range(4000):
            x = [rng.gauss(edge, sd) for _ in range(n)]
            hits += fmean(x) > quantile(n-1)*stdev(x)/n**0.5
        self.assertAlmostEqual(hits/4000, 0.8, delta=0.03)

    def test_blocks_needed_is_the_first_sufficient_count(self):
        n = f.blocks_needed(146, 9, 30)
        noise = 146/quantile(8)*3
        def smallest(k):
            return f.detectable(noise/k**0.5*quantile(k-1), k)
        self.assertLessEqual(smallest(n), 30)
        self.assertGreater(smallest(n-1), 30)

    def test_cli_and_bad_input(self):
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(f.main(["--range", "146", "--blocks", "9", "--edge", "30"]), 0)
        self.assertIn("Do not run", out.getvalue())
        with redirect_stdout(StringIO()) as out:
            f.main(["--range", "20", "--blocks", "40", "--edge", "60"])
        self.assertIn("Worth running", out.getvalue())
        for args in ("0", "9", "30"), ("10", "1", "30"), ("10", "9", "0"):
            with self.assertRaises(SystemExit), redirect_stderr(StringIO()):
                f.main([x for pair in zip(("--range", "--blocks", "--edge"), args) for x in pair])


if __name__ == "__main__":
    unittest.main()
