"""The design for rare years, checked with exact chances and handmade numbers. Nothing is drawn, and no year is opened."""
from contextlib import redirect_stdout
from functools import lru_cache
from io import StringIO
from itertools import permutations, product
from math import comb
from unittest.mock import patch
import unittest

import sizing_calibration as sc
import sizing_rare as sr
import sizing_study as st


def shape(mean, spread, n):
    return tuple([mean+spread, mean-spread]*(n//2))


class Bound(unittest.TestCase):
    def test_the_chance_of_a_wrong_bound_is_never_above_its_promise(self):
        """Every possible result of 60 pairs, with its exact chance. A test that sees no bad year fails here."""
        n, chance = 60, 0.05
        for good, bad in ((30, -sr.REACH), (0, -3000), (sr.REACH, -sr.REACH), (90, -200)):
            bounds = [sr.at_least([bad]*k+[good]*(n-k), chance) for k in range(n+1)]
            for q in (0.001, 0.005, 0.01, 0.02, 0.04, 0.0487, 0.1, 0.5, 0.95):
                truth = q*bad+(1-q)*good
                wrong = sum(comb(n, k)*q**k*(1-q)**(n-k) for k in range(n+1) if bounds[k] > truth+1e-9)
                self.assertLessEqual(wrong, chance, (good, bad, q))

    def test_the_old_test_breaks_that_promise(self):
        n, q, good = 400, 0.01, 30.0
        self.assertLess(sc.luck(sc.moments([good+0.1, good-0.1]*(n//2)), 0), 1e-9)      # No bad year was drawn, so it is sure of a gain.
        self.assertGreater((1-q)**n, 0.0179)                 # That happens in 1.8% of studies, and the true average is zero or less.
        self.assertLess(sr.at_least([good]*n, 1e-4), q*-3000+(1-q)*good)

    def test_the_other_direction_is_its_mirror(self):
        x = [40, -700, 20, 9]*50
        self.assertEqual(sr.at_least(x, 0.01, -1), sr.at_least([-v for v in x], 0.01))

    def test_help_is_clipped_and_harm_is_not(self):
        even = sr.at_least([sr.CLIP]*400, 0.01)
        self.assertEqual(sr.at_least([sr.REACH]*400, 0.01), even)
        self.assertLess(sr.at_least([sr.CLIP]*399+[-5000], 0.01), even-10)

    def test_a_missing_or_too_large_pair_is_refused(self):
        for x in (float("nan"), float("inf"), None, True, sr.REACH+1, -sr.REACH-1):
            with self.subTest(x=x), self.assertRaises(ValueError):
                sr.at_least([0, x], 0.05)

    def test_more_pairs_and_more_doubt_bring_it_closer(self):
        self.assertLess(sr.at_least([0]*100, 0.01), sr.at_least([0]*1000, 0.01))
        self.assertLess(sr.at_least([0]*100, 0.001), sr.at_least([0]*100, 0.01))


class Mixes(unittest.TestCase):
    def test_no_permitted_mix_is_worse(self):
        values = [-900, -40, 30, 5, -2500, -10, 0, -300, 70, 80]
        bounds = dict(zip(sr.strata(), values))
        got = sr.worst(bounds)
        self.assertAlmostEqual(got, self.brute(bounds))
        self.assertAlmostEqual(got, -0.05*(2500+900+300))
        for steps in product((0, 0.5, 1), repeat=len(sr.KINDS)):
            shares = [s*most for s, (most, _) in zip(steps, sr.KINDS.values())]
            if sum(shares) <= sr.MOST:
                for hows in product(("hard", "extreme"), repeat=len(sr.KINDS)):
                    self.assertGreaterEqual(sum(p*bounds[k, h] for p, k, h in zip(shares, sr.KINDS, hows)), got-1e-9)

    @staticmethod
    def brute(bounds):
        """Every corner: fill the kinds in every order, with either severity, and stop anywhere."""
        best = 0.0
        for order in permutations(sr.KINDS):
            left, total = sr.MOST, 0.0
            for k in order:
                p = min(sr.KINDS[k][0], left)
                left, total = left-p, total+p*min(bounds[k, "hard"], bounds[k, "extreme"])
                best = min(best, total)
        return best

    def test_all_kinds_together_keep_to_the_total(self):
        self.assertAlmostEqual(sr.worst({s: -1000 for s in sr.strata()}), -1000*sr.MOST)
        harm = {"market jumps": -3000, "one held company falls": -2000, "crash with rebounds": -1000}
        self.assertAlmostEqual(sr.worst({s: harm.get(s[0], 0) for s in sr.strata()}), -0.05*(3000+2000+1000))      # Only half of the crashes still fit.

    def test_rare_years_that_only_help_add_nothing(self):
        self.assertEqual(sr.worst({s: 500 for s in sr.strata()}), 0)

    def test_ordinary_harm_needs_no_rare_event(self):
        for base in (-50, -60):
            for shock in (0, 30, -30):
                with self.subTest(base=base, shock=shock):
                    self.assertEqual(sr.breaking(base, [shock]), 0.0)

    def test_breaking_point(self):
        self.assertAlmostEqual(sr.breaking(0, [-10_000]*3), 0.005)      # Thena's example: ruin in 0.5% of years uses up the whole margin.
        self.assertAlmostEqual(sr.breaking(10, [-3000]), 0.02)
        self.assertEqual(sr.breaking(-60, [-3000]), 0)
        self.assertIsNone(sr.breaking(0, [10]))
        self.assertIsNone(sr.breaking(100, [-120]))


class Reach(unittest.TestCase):
    def test_no_pair_can_go_beyond_it(self):
        """Every corner: method and smaller size, with the event and without it, from ruin to a gain without limit."""
        ends = [sr.counted(x) for x in (-10_000, 0, sr.GAIN, 90_000)]
        pairs = [(a-b)-(c-d) for a in ends for b in ends for c in ends for d in ends]
        self.assertEqual((min(pairs), max(pairs)), (-sr.REACH, sr.REACH))
        falls = (0, 10_000)                                  # A fall from a peak is at most the whole peak, so falls stay inside.
        self.assertLess(max((a-b)-(c-d) for a in falls for b in falls for c in falls for d in falls), sr.REACH)

    def test_a_loss_counts_in_full_and_a_gain_up_to_a_quarter(self):
        self.assertEqual([sr.counted(x) for x in (-10_000, -9_999, 0, 2_499, 2_500, 2_501)], [-10_000, -9_999, 0, 2_499, 2_500, 2_500])
        for x in (-10_001, float("nan"), float("inf"), None, True):
            with self.subTest(x), self.assertRaises(ValueError):
                sr.counted(x)

    def test_the_worst_unseen_loss_is_not_missed_too_often(self):
        """Every pair that is seen helps, and the unseen ones lose all that is possible. With the earlier reach of 12,500 this went wrong 400 times too often."""
        def too_often(reach, family):
            with patch.object(sr, "REACH", reach):
                bound = sr.at_least([sr.CLIP]*sr.PAIRS, sr.doubt(family))
            return (1-(sr.CLIP-bound)/(sr.CLIP+25_000))**sr.PAIRS/sr.doubt(family)
        for family in sr.questions():
            self.assertLessEqual(too_often(sr.REACH, family), 1.0001)
            self.assertGreater(too_often(12_500, family), 400)


class Verdict(unittest.TestCase):
    N = 400

    def setUp(self):
        for name, value in (("YEARS", self.N), ("PAIRS", self.N), ("REACH", 2000), ("at_least", lru_cache(None)(sr.at_least))):
            change = patch.object(sr, name, value)
            change.start()
            self.addCleanup(change.stop)

    def study(self, money=0, fall=0, timing=0, spread=60, rare=(0, 0, 0)):
        """All methods alike, all hosts alike."""
        keys = [(m, w, e, c, x) for m in st.METHODS for w, e in sr.HOSTS for c in st.COSTS for x in st.ENDS]
        calm = dict(zip(sr.SIDES, (shape(v, spread, self.N) for v in (money, fall, timing))))
        event = dict(zip(sr.SIDES, (shape(v, 0, self.N) for v in rare)))
        return {k: dict(calm) for k in keys}, {(k, *s): dict(event) for k in keys for s in sr.strata()}, {m: (0.2, 0.2) for m in st.METHODS}

    def verdicts(self, *study):
        return {r["verdict"] for r in sr.judge(*study).values()}

    def test_impossible_results_block_the_verdict(self):
        with patch.object(sr, "REACH", 25000):
            for side, maximum in (("money", 12500), ("fall", 10000), ("timing", 10000)):
                for paired in (False, True):
                    limit = maximum*(1+paired)
                    for sign in (1, -1):
                        self.assertTrue(sr.possible(side, sign*limit, paired))
                        self.assertFalse(sr.possible(side, sign*(limit+1), paired))
                    ordinary, rare, use = self.study()
                    sample = rare if paired else ordinary
                    key = next(iter(sample))
                    sample[key][side] = (limit+1,)+sample[key][side][1:]
                    self.assertEqual(sr.judge(ordinary, rare, use)[key[0][0] if paired else key[0]]["verdict"], "UNCLEAR")

    def test_true_is_not_full_exposure(self):
        ordinary, rare, use = self.study()
        use["adaptive"] = (True, True)
        self.assertEqual(sr.judge(ordinary, rare, use)["adaptive"]["verdict"], "UNCLEAR")

    def test_the_four_verdicts(self):
        self.assertEqual(self.verdicts(*self.study()), {"ONLY SMALLER"})
        self.assertEqual(self.verdicts(*self.study(fall=120, timing=90)), {"USEFUL"})
        self.assertEqual(self.verdicts(*self.study(money=-120)), {"HARMFUL"})
        self.assertEqual(self.verdicts(*self.study(spread=600)), {"UNCLEAR"})

    def test_a_rare_loss_takes_away_every_good_verdict(self):
        self.assertEqual(self.verdicts(*self.study(rare=(-900, 0, 0))), {"UNCLEAR"})
        self.assertEqual(self.verdicts(*self.study(fall=120, timing=90, rare=(-900, 0, 0))), {"UNCLEAR"})
        self.assertEqual(self.verdicts(*self.study(fall=120, timing=90, rare=(0, 0, -900))), {"UNCLEAR"})

    def test_harm_must_hold_without_any_rare_year_and_with_the_kindest_mix(self):
        self.assertEqual(self.verdicts(*self.study(money=-120, rare=(1500, 0, 0))), {"UNCLEAR"})
        self.assertEqual(self.verdicts(*self.study(rare=(-1500, 0, 0))), {"UNCLEAR"})

    def test_one_stratum_in_one_cell_is_enough(self):
        ordinary, rare, use = self.study()
        k = ("drawdown", *sr.HOSTS[1], "stressed", "stop first")
        rare[(k, "one held company falls", "extreme")] = dict(rare[(k, "one held company falls", "hard")], money=shape(-1200, 0, self.N))
        got = sr.judge(ordinary, rare, use)
        self.assertEqual({m: r["verdict"] for m, r in got.items()}, {m: "UNCLEAR" if m == "drawdown" else "ONLY SMALLER" for m in st.METHODS})

    def test_a_missing_or_short_or_impossible_stratum_is_named(self):
        for change, word in ((lambda r, k: r.pop(k), "missing or short"), (lambda r, k: r[k].update(fall=r[k]["fall"][:-1]), "missing or short"), (lambda r, k: r[k].pop("timing"), "missing or short"),
                             (lambda r, k: r[k].update(money=(2001,)+r[k]["money"][1:]), "beyond the reach"), (lambda r, k: r[k].update(money=(float("nan"),)+r[k]["money"][1:]), "beyond the reach")):
            ordinary, rare, use = self.study()
            change(rare, (("adaptive", *sr.HOSTS[0], "normal", "stop first"), "market jumps", "hard"))
            got = sr.judge(ordinary, rare, use)
            self.assertEqual(got["adaptive"]["verdict"], "UNCLEAR")
            self.assertIn(word, got["adaptive"]["why"][0])
            self.assertEqual(got["evidence"]["verdict"], "ONLY SMALLER")
        ordinary, rare, use = self.study()
        del ordinary["adaptive", *sr.HOSTS[0], "normal", "stop first"]
        self.assertEqual(sr.judge(ordinary, rare, use)["adaptive"]["verdict"], "UNCLEAR")

    def test_a_control_with_other_use_proves_nothing(self):
        for pair in ((0.2, 0.18), (0.2, 0.0), (0.0, 0.0), (float("nan"), 0.2)):
            ordinary, rare, use = self.study(money=-120)
            use["volatility"] = pair
            self.assertEqual(sr.judge(ordinary, rare, use)["volatility"]["verdict"], "UNCLEAR")

    def test_one_lucky_year_cannot_carry_a_claim(self):
        x = [51.076, 49.076]*200+[53.0]
        self.assertLessEqual(sc.luck(sc.moments(x), 50), 0.05)
        self.assertFalse(sr._steady(x, 50, 0.05))
        self.assertFalse(sr._steady([-v for v in x], 50, 0.05, -1))
        self.assertTrue(sr._steady([60.0, 62.0]*200, 50, 0.05))

    def test_other_methods_or_strata_are_refused(self):
        ordinary, rare, use = self.study()
        for bad in ((dict(ordinary, other=1), rare, use), (ordinary, dict(rare, other=1), use), (ordinary, rare, dict(use, other=(1, 1)))):
            with self.assertRaises(ValueError):
                sr.judge(*bad)


class Plan(unittest.TestCase):
    def test_the_error_is_shared_out_completely(self):
        used = sum(sr.doubt(f)*n for f, n in sr.questions().items())
        asked = {"harm": 2*4*3*3*2, "help": 4*3, "nowhere worse": 4}
        self.assertAlmostEqual(used+sum(sr.levels()[f]*n for f, n in asked.items()), st.ALPHA)
        self.assertEqual(sr.questions()["harm"], 2*4*3*3*2*10)

    def test_the_planned_numbers(self):
        self.assertAlmostEqual(sr.allowance(sr.PAIRS, 300)*100*sr.MOST, 33.1, delta=0.1)
        self.assertLess(sr.needed(33.1, 160), sr.YEARS)
        self.assertIsNone(sr.needed(50, 100))

    def test_it_prints_a_plan_and_starts_nothing(self):
        out = StringIO()
        with redirect_stdout(out), patch("random.Random", side_effect=AssertionError("It must draw nothing")):
            self.assertEqual(sr.main(["--plan"]), 0)
        self.assertIn("NOT RUN", out.getvalue())
        with redirect_stdout(out), patch("sys.stderr", out), self.assertRaises(SystemExit):
            sr.main(["--run"])


if __name__ == "__main__":
    unittest.main()
