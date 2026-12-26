"""The second version of the decision rule against the registered one, and the invented results against their own truth."""
from contextlib import redirect_stdout
import io
import random
import unittest
from unittest.mock import patch

import sizing_calibration as sc
import sizing_study as st


def study(r, years, draw, truth):
    """Complete, sealed cells for the registered rule, and the moments of the same numbers."""
    (money, fall, time), bad = truth
    rows, stats = {}, {}
    for w in st.WORLDS:
        for e in st.EDGES:
            ids = st.registered("study", w, e, years)
            for m in st.METHODS:
                base = [[draw(r) for _ in range(years)] for _ in range(3)]
                for c in st.COSTS:
                    for x in st.ENDS:
                        a = (bad if bad is not None and (w, e) == sc.BAD else money)
                        gain, less, late = ([v+mean+r.gauss(0, 1) for v in col] for col, mean in zip(base, (a, fall, time)))
                        smaller = [0.0-v for v in gain]
                        deep = [5000.0]*years
                        row = dict(paths=ids, method=[0.0]*years, fixed=[0.0]*years, smaller=smaller, avoided=[1.0]*years, missed=[1.0]*years, added=[0.0]*years, fall=deep, fall_smaller=[5000+v for v in less], used=[0.2]*years, used_smaller=[0.2]*years,
                                   timing=[(5000+v-3, 5000+v+3) for v in late], fall_start=[(1.0, 1.0)]*years, tail=[(0.0, 0.0)]*years, days_under=[(1, 1)]*years, breaches=[(0, 0)]*years, fees=[(1.0, 1.0)]*years, trades=[(3, 3)]*years)
                        rows[m, w, e, c, x] = dict(row, seal=st.seal(row, (m, w, e, c, x)))
                        stats[m, w, e, c, x] = tuple(map(sc.moments, (gain, less, late)))
    return rows, stats


class Rule(unittest.TestCase):
    def test_the_same_verdicts_as_the_registered_rule(self):
        seen, claims, r = set(), 0, random.Random(3)
        with patch.object(st, "PATHS", 60):
            for truth in (*sc.TRUTHS.values(), ((-75, 0, 0), None), ((0, 100, 60), -90)):
                for draw in (lambda r: r.gauss(0, 30), lambda r: r.gauss(3, 20)-(300 if r.random() < 0.01 else 0)):
                    rows, stats = study(r, 60, draw, truth)
                    want, got = st.judge(rows, st.ENGINE), sc.decide(stats)
                    self.assertEqual({m: (v["verdict"], set(v["helps"]), set(v["harms"])) for m, v in want.items()}, got)
                    seen |= {v for v, *_ in got.values()}
                    claims += sum(len(h)+len(b) for _, h, b in got.values())
        self.assertEqual(seen, {"HARMFUL", "USEFUL", "ONLY SMALLER", "UNCLEAR"})
        self.assertGreater(claims, 100)

    def test_four_methods_share_the_doubt(self):
        """Luck alone gives this mean in 1% of studies: enough for one method, too much for the best of four."""
        for z, want in ((2.33, "UNCLEAR"), (2.75, "ONLY SMALLER")):
            cells = {k: ((400, 0.0, (50/z)*20, 0.0),)*3 for k in sc.CELLS}
            self.assertEqual({v for v, *_ in sc.decide(cells).values()}, {want})
            helped = sc.decide(cells, ((0, 300, 300), None))
            self.assertEqual({v for v, *_ in helped.values()}, {"UNCLEAR" if want == "UNCLEAR" else "USEFUL"})

    def test_a_shift_of_the_truth_equals_new_numbers(self):
        r = random.Random(4)
        for _ in range(50):
            x, shift = [r.expovariate(1) for _ in range(40)], r.uniform(-2, 2)
            for sign in (1, -1):
                self.assertAlmostEqual(sc.luck(sc.moments(x), 1, shift, sign), st.chance([sign*(v+shift) for v in x], 1), 12)
        self.assertEqual([sc.luck(sc.moments([5.0]*9), a) for a in (4, 5, 6)], [0, 1, 1])
        chances = {k: r.random()**6 for k in range(60)}
        self.assertEqual(sc.stepwise(chances, 0.05), st.holm(chances, 0.05))

    def test_the_real_rule_makes_the_same_false_claim(self):
        """No year of the sample held the rare gain. The registered rule calls a method harmful that is not."""
        r = random.Random(5)
        truth = ((-50, -50, 0), None)
        with patch.object(st, "PATHS", 100):
            rows, stats = study(r, 100, sc.SHAPES["rare gains"][1], truth)
            found = st.judge(rows, st.ENGINE)
        self.assertTrue(any(v["harms"] for v in found.values()))
        self.assertIn("harm", sc.wrong(sc.decide(stats), truth))


class Truth(unittest.TestCase):
    def test_every_shape_has_a_mean_of_zero(self):
        for name, (_, draw) in sc.SHAPES.items():
            r = random.Random(name)
            x = [draw(r) for _ in range(200_000)]
            n, m, spread, _ = sc.moments(x)
            self.assertLess(abs(m), 4*spread/n**0.5, name)

    def test_what_counts_as_false(self):
        of = lambda verdict, helps=(), harms=(), truth="no difference": sc.wrong({"m": (verdict, set(helps), set(harms))}, sc.TRUTHS[truth])
        self.assertEqual(of("ONLY SMALLER"), set())
        self.assertEqual(of("HARMFUL", harms=[1]), {"harm"})
        self.assertEqual(of("UNCLEAR", harms=[1], truth="at the harm limit"), {"harm"})             # Exactly 50 is not over 50.
        self.assertEqual(of("ONLY SMALLER", truth="at the harm limit"), {"ONLY SMALLER"})
        self.assertEqual(of("USEFUL", [1], truth="at the help limit"), {"help", "USEFUL"})
        self.assertEqual(of("USEFUL", [1], truth="clear help"), set())
        self.assertEqual(of("USEFUL", [1], truth="help, and one bad market"), {"USEFUL"})
        self.assertEqual(of("ONLY SMALLER", truth="the same, and one bad market"), {"ONLY SMALLER"})
        self.assertEqual(of("UNCLEAR", truth="the same, and one bad market"), set())

    def test_the_bad_market_is_one_market_and_money_only(self):
        flat = {k: (sc.moments([0.0]*5+[1e-3]*5),)*3 for k in sc.CELLS}
        found = sc.decide(flat, ((0, 100, 60), -90))
        self.assertEqual({(v, tuple(h)) for v, _, h in found.values()}, {("HARMFUL", (sc.BAD,))})

    def test_bounds_by_hand(self):
        self.assertAlmostEqual(sc.upper(0, 300, 0.05), 1-0.05**(1/300))
        self.assertAlmostEqual(sc.upper(1, 2, 0.05), 0.95**0.5, 9)                                    # 1 - rate^2 = 0.05
        self.assertEqual(sc.upper(3, 3, 0.05), 1)
        self.assertAlmostEqual((1-sc.unseen())**400, 0.05/12)

    def test_the_recorded_run_is_closed_and_practice_repeats(self):
        with self.assertRaisesRegex(ValueError, "waits"):
            sc.noise("even", 0, "recorded")
        small = lambda k: sc.noise("rare losses", k, years=20)
        self.assertEqual(small(1), small(1))
        self.assertNotEqual(small(1), small(2))
        self.assertEqual(set(small(1)), set(sc.CELLS))
        self.assertFalse(set(sc.SEEDS.values()) & set(st.SEEDS.values()))

    def test_the_page(self):
        out = io.StringIO()
        with redirect_stdout(out):
            sc.main(["--repeats", "2"])
        self.assertIn("NOT shown to hold", out.getvalue())
        self.assertIn("PRACTICE", out.getvalue())


if __name__ == "__main__":
    unittest.main()
