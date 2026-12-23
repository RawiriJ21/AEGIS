"""The paper experiment worked out twice. Invented data only. The full match needs the paper branches."""
from contextlib import redirect_stdout
import copy
from fractions import Fraction as F
from io import StringIO
import random
import unittest

import book_match as bm

try:
    import paper_journal
    import paper_rules
    from test_paper_findings import SECOND
    import test_paper_spinoffs
except ImportError:
    paper_journal = paper_rules = None


class Size(unittest.TestCase):
    def test_everything_is_spent_exactly(self):
        r = random.Random(5)
        for _ in range(500):
            held = [F(r.choice((0, r.randint(1, 400)))) for _ in range(r.randint(1, 8))]
            sold, cash, rate, idle = F(r.randint(0, 300)), F(r.randint(1, 500)), F(r.choice((0, 5, 10, 200)), 10_000), r.randint(0, 2)
            total, slots = sum(held)+sold+cash, len(held)+idle
            x = bm.size(total, sold, held, slots, rate)
            self.assertEqual(slots*x+rate*(sold+sum(abs(x-h) for h in held)), total)

    def test_nothing_left(self):
        with self.assertRaisesRegex(ValueError, "Not enough"):
            bm.size(F(1), F(100), [F(0)], 1, F(1, 10))


@unittest.skipIf(paper_rules is None, "The paper branches are not in this checkout")
class Matches(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.history = paper_journal.rehearse()[1]

    def test_18_the_rehearsal_matches_in_every_cost_case(self):
        got = bm.match(self.history)
        self.assertLess(got["worst"], bm.TOLERANCE)
        self.assertGreater(got["compared"], 7000)
        self.assertEqual({k: tuple(map(float, v)) for k, v in bm.CASES.items()}, {k: tuple(map(float, v)) for k, v in paper_rules.CASES.items()})
        self.assertEqual(bm.BOOKS, paper_rules.BOOKS)

    def test_17_a_missed_month_gives_one_longer_result(self):
        calc = bm.Calculation(bm.match(self.history)["log"])
        done = [e["session"] for e in self.history if e["kind"] == "rebalance"]
        pairs = paper_rules.report(self.history)["pairs"]
        self.assertEqual([p["months"] for p in pairs], [1, 2, 2])            # February and April were missed.
        for row, a, b in zip(pairs, done, done[1:]):
            for case in bm.CASES:
                m, n = (calc.days[b][f"{k}.{case}"]["equity"]/calc.days[a][f"{k}.{case}"]["equity"] for k in bm.BOOKS)
                self.assertAlmostEqual(float(m-n), row[case]["difference"], 9)

    def test_every_kind_of_company_event_matches(self):
        act = lambda into, ratio, cash=0, **spun: dict(into=into, ratio=ratio, cash=cash, evidence="invented", **(dict(spun=spun) if spun else {}))
        make = test_paper_spinoffs.Books()                                                       # Only for its short invented history.
        h = make.decided(SECOND)
        first = ({"0": act("0", [1, 1], SPUN=[1, 4]), "1": act("BUYER", [1, 2], 3_000_000), "2": act("2", [3, 1], 500_000, TWO=[1, 1], THREE=[2, 5]),
                  "5": act(None, [0, 1], 12_500_000), "6": act("6", [1, 10]), "8": act("BUYER2", [1, 1], 250_000, FOUR=[1, 3])},
                 {"0": 8_000_000, "SPUN": 9_000_000, "BUYER": 15_000_000, "2": 2_000_000, "TWO": 1_500_000, "THREE": 4_000_000, "6": 97_000_000,
                  "BUYER2": 7_000_000, "FOUR": 6_000_000, "9": 11_300_000, "450": 7_770_000}, ("1", "5", "8", "10"), ["10"])
        second = ({"3": act("4", [2, 3]), "7": act("PARTNER", [1, 1], 1_000_000), "9": act("BUYER3", [1, 1], LATE=[1, 5])},
                  {"4": 14_000_000, "BUYER3": 8_000_000}, ("3", "7", "9"), ["7", "9"])
        for actions, prices, gone, carried in (first, second):
            opens = {k: v for k, v in make.opens(**prices).items() if k not in gone}
            history = [*h, make.execute(h, SECOND, opens, actions)]
            with self.subTest(carried=carried):
                self.assertEqual(history[-1]["carried"], carried)
                self.assertLess(bm.match(history)["worst"], bm.TOLERANCE)

    def test_a_small_error_in_the_paper_result_stops_the_report(self):
        name, last, short = "momentum.original", 1, self.history[:2]
        self.assertLess(bm.match(short)["worst"], bm.TOLERANCE)
        for change in (lambda b: b.update(value=b["value"]*(1+3e-9)), lambda b: b.update(fees=b["fees"]+3e-9), lambda b: b.update(cash=b["cash"]+3e-9), lambda b: b.update(stuck=[min(b["holdings"])]),
                       lambda b: b["holdings"].update({min(b["holdings"]): b["holdings"][min(b["holdings"])]+3e-9})):
            bad = copy.deepcopy(short)
            change(bad[last]["books"][name])
            with self.assertRaisesRegex(ValueError, "The report is stopped"):
                bm.match(bad)
        bad = copy.deepcopy(short)
        bad[last]["books"][name]["holdings"].popitem()
        with self.assertRaisesRegex(ValueError, "different shares"):
            bm.match(bad)

    def test_command(self):
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(bm.main(["--rehearse"]), 0)
        self.assertIn("matched", out.getvalue())


if __name__ == "__main__":
    unittest.main()
