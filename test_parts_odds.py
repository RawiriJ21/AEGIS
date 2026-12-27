"""T98. The odds of the rule, checked with spreads made by hand. No market is made here."""
import random
from statistics import fmean, stdev
import unittest

import momentum_parts as mp
import parts_odds as po


def rows(size, seed=3):
    """32 invented markets for each world. The second cost repeats the first."""
    draw = random.Random(seed)
    out = []
    for w in po.W:
        for s in mp.PRACTICE:
            x = [draw.gauss(40, size), draw.gauss(-70, size)]
            out.append([w, s, [x, list(x)]])
    return out


class Odds(unittest.TestCase):
    def test_what_the_practice_earned_is_taken_out(self):
        base = po.spreads(rows(10))
        for w in po.W:
            for j in (0, 1):
                values = [m[0][j] for m in base[w]]
                self.assertAlmostEqual(fmean(values), 0)
                self.assertAlmostEqual(stdev(values)**2, stdev([r[2][0][j] for r in rows(10) if r[0] == w])**2*32/31)

    def test_clear_truths_get_clear_answers(self):
        base = po.spreads(rows(0.5))
        for truth, expect in ((([0]*5, [0]*5), "UNCLEAR"), (([0, 3, 0, 0, 0], [0, 6, 0, 0, 0]), "USEFUL"), (([6]*5, [0]*5), "UNCLEAR"), (([-6, 3, 0, 0, 0], [6]*5), "NOT WORTH IT EVERYWHERE"),
                              (([0, 3, 0, 0, 0], [6, 0, 0, 0, 0]), "UNCLEAR"), (([-2, 3, -2, -2, -2], [0, 6, 0, 0, 0]), "USEFUL")):
            said, _ = po.odds(base, truth, 60, 40)
            self.assertGreaterEqual(said[expect], 0.9, truth)
            self.assertAlmostEqual(sum(said.values()), 1)

    def test_the_intervals_are_right_about_as_often_as_they_say(self):
        """Two families of ten, each right 95 times in 100, so at least 90 for both. Costs repeat each other here."""
        _, right = po.odds(po.spreads(rows(15)), ([1, -2, 0, 4, -5], [0, 1, 2, 3, 4]), 60, 400)
        self.assertGreater(right, 0.86)
        self.assertLess(right, 0.995)

    def test_a_rare_loss_is_part_of_the_truth(self):
        base = po.spreads(rows(0.01))
        said, right = po.odds(base, ([0]*5, [0]*5), 400, 40, (0.5, -2))
        self.assertEqual(said["NOT WORTH IT EVERYWHERE"], 0)
        self.assertGreater(right, 0.8)

    def test_only_open_seeds(self):
        for seed in (mp.CLOSED[0], mp.LENDERS[0]):
            with self.assertRaises(ValueError):
                po.gaps(("crash", seed))


if __name__ == "__main__":
    unittest.main()
