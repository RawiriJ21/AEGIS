"""The generator and marks of the persistence assessment, checked on their own. Small samples and other seeds than the recorded run."""
from collections import Counter
from math import sqrt
from pathlib import Path
import random
from statistics import fmean, pstdev
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent/"scripts"))
import confidence
import persistence_assessment as pa
import persistence_summary as ps


class Generator(unittest.TestCase):
    def test_conditions_really_last(self):
        """A shock that is quietly drawn again every day would make every method look good."""
        for ends in ("fixed", "random"):
            for length in (5, 60, 252):
                values, names = pa.conditions(random.Random(1), 60_000, length, ends)
                spells = list(Counter(names).values())[1:-1]
                self.assertTrue(length*0.8 < fmean(spells) < length*1.2, (ends, length, fmean(spells)))
                self.assertEqual(len(spells) if ends == "random" else {length}, len(spells) if ends == "random" else set(spells))
                self.assertTrue(all(values[i] == values[i-1] for i in range(1, 60_000) if names[i] == names[i-1]))
        x, names = pa.conditions(random.Random(2), 200_000, 20, "fading")
        self.assertIsNone(names)
        self.assertAlmostEqual(fmean(a*b for a, b in zip(x, x[20:])), 0.5, delta=0.06)      # Half gone after that time.

    def test_the_test_starts_anywhere_inside_a_condition(self):
        first = Counter(pa.conditions(random.Random(s), 300, 252, "fixed")[1].count(0) for s in range(2000))
        self.assertGreater(len(first), 200)

    def test_truth_is_exactly_zero_and_days_are_related(self):
        for case in (dict(), dict(length=20, lasts="lean"), dict(length=20), dict(hold=5), dict(regimes=True)):
            kept, benefit, share = [], [], []
            for s in range(150):
                rows, _ = pa.world(random.Random(9000+s), dict(pa.PLAIN, **case))
                kept += [k for _, k, *_ in rows if k is not None]
                benefit += [b for _, _, b, _ in rows]
                share += [x for *_, x in rows]
            for values in (kept, benefit):
                self.assertLess(abs(fmean(values)), 6*pstdev(values)/sqrt(len(values))*(4 if case.get("length", 1) > 1 else 2), case)
            self.assertAlmostEqual(fmean(share), 0.5, delta=0.05)
        rows = [r for s in range(200) for r in pa.world(random.Random(s), dict(pa.PLAIN, counts=(9,)))[0]]
        both = [(k, -b/x) for _, k, b, x in rows if k is not None and x]
        self.assertGreater(fmean(a*b for a, b in both)/pa.NOISE**2, 0.25)              # Kept and skipped trades of one day share the market.

    def test_the_true_value_is_exactly_zero(self):
        """Turn every random movement around and each result turns around exactly. So neither side has an edge, not even a small one."""
        class Mirror(random.Random):
            def gauss(self, *a):
                return -super().gauss(*a)
        for case in (dict(), dict(length=20), dict(length=20, hold=5), dict(length=20, ends="fixed", counts=(5,))):
            case = dict(pa.PLAIN, **case, lasts="shock")                                  # The habit of skipping does not follow the market here.
            (a, _), (b, _) = pa.world(random.Random(3), case), pa.world(Mirror(3), case)
            self.assertEqual([(i, k and -k, -x, s) for i, k, x, s in a], [(i, k, x, s) for i, k, x, s in b])

    def test_the_boundary_of_the_brier_score(self):
        for kind, column in (("brier", 1), ("ranking", 2)):
            values = [r[column] for s in range(300) for r in pa.guesses(random.Random(s), dict(pa.PLAIN, kind=kind))[0] if r[column] is not None]
            self.assertLess(abs(fmean(values)), 5*pstdev(values)/sqrt(len(values)))


class Methods(unittest.TestCase):
    def test_blocks(self):
        case = dict(pa.PLAIN, sessions=410, length=60)
        names = [i//60 for i in range(410)]
        cut = pa.edges(case, names)
        self.assertEqual((cut["M2"][:2], cut["1x"][:2], cut["2x"][:2], cut["4x"][:2], cut["conditions"]), ([0, 20], [0, 60], [0, 120], [0, 240], [0, 60, 120, 180, 240, 300, 360, 410]))
        self.assertTrue(all(c[-1] == 410 for c in cut.values()))
        self.assertEqual(pa.edges(dict(case, length=5), [i//5 for i in range(410)])["conditions"][:3], [0, 20, 40])    # Short ones are joined.
        self.assertEqual(pa.edges(dict(case, length=5, hold=5), None)["M2"][:2], [0, 40])
        self.assertIsNone(pa.edges(case, None)["conditions"])

    def test_ranges_are_those_of_m2(self):
        rng = random.Random(4)
        values = [(i, rng.gauss(0, 1)) for i in range(400) if rng.random() < 0.7]
        got = pa.ranges(values, pa.edges(dict(pa.PLAIN, length=40), [i//40 for i in range(400)]), 400)
        for name, size in (("M2", 20), ("1x", 40), ("conditions", 40)):
            want = confidence.expectancy(confidence.grouped([(i, x, 0.0) for i, x in values], size, 400//size))
            self.assertAlmostEqual(got[name][0], want["low"])
            self.assertAlmostEqual(got[name][1], want["high"])
        self.assertEqual((got["2x"], got["4x"]), (None, None))              # Five blocks and three. Fewer than eight.
        self.assertEqual(got["widest"], (min(got[k][0] for k in ("M2", "1x", "conditions")), max(got[k][1] for k in ("M2", "1x", "conditions"))))

    def test_a_constant_edge_moves_the_range_by_that_edge(self):
        rows, names = pa.world(random.Random(8), dict(pa.PLAIN, length=5))
        cut, kept = pa.edges(pa.PLAIN, names), [(i, k) for i, k, *_ in rows if k is not None]
        a, b = pa.ranges(kept, cut, 400), pa.ranges([(i, k+pa.EDGE) for i, k in kept], cut, 400)
        self.assertAlmostEqual(b["M2"][0]-a["M2"][0], pa.EDGE)

    def test_withheld_tests_are_neither_passes_nor_failures(self):
        good = {"kept false": .02, "kept cover": .95, "benefit false": .02, "benefit cover": .95}
        for change, want in (({}, "PASS"), (dict(shown=499), "WITHHELD"), ({"benefit false": .036}, "FAIL"), ({"kept false": .0351}, "FAIL"), ({"kept cover": .929}, "FAIL"), ({"benefit cover": .971}, "SAFE"), ({"benefit false": .035}, "PASS")):
            self.assertEqual(pa.verdict(pa.PLAIN, {"shown": 10_000, **good, **change}), want)

    def test_the_registered_cases(self):
        every = pa.cases()
        self.assertEqual((len(every), len({n for n, _ in every}), pa.SEED, pa.RUNS, pa.FALSE, pa.COVER), (214, 214, 20261227, 10_000, 0.035, (0.93, 0.97)))


class Recorded(unittest.TestCase):
    def test_the_document_says_what_the_run_found(self):
        found = ps.load()
        self.assertEqual([ps.validated(found, "money", s, m) for s in (160, 400, 800) for m in ("M2", "1x", "2x", "4x")], [1]*12)
        self.assertEqual([ps.validated(found, "money", s, "conditions") for s in (160, 400, 800)], [0, 0, 0])            # Fading ones are withheld.
        self.assertEqual(([ps.validated(found, "brier", s, "M2") for s in (160, 400, 800)], ps.validated(found, "brier", 800, "4x"), ps.validated(found, "ranking", 800, "M2")), ([5, 5, 5], 20, 252))
        lean = [found[n]["M2"]["verdict"] for n, c in pa.cases() if c["kind"] == "money" and c["lasts"] == "lean"]
        self.assertEqual(set(lean), {"PASS"})

    def test_nothing_is_validated_in_the_code(self):
        import calibration
        self.assertEqual(calibration.VALIDATED, 0)


if __name__ == "__main__":
    unittest.main()
