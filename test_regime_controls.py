"""Basket, hedge and error-range checks for regimes.controls. Generated bars only."""
from collections import defaultdict
from contextlib import redirect_stdout
from decimal import Decimal as D
from fractions import Fraction as F
from io import StringIO
from math import exp, sqrt
import random
import unittest

from aegis import Bar
import regimes
from test_regime_reconciliation import Reconcile, World, calendar, exact, hand, run


class Controls(Reconcile):
    """A breaks down on 1 Feb 2021. B and C never signal."""

    def setUp(self):
        w = self.w = World("2020-01-02", "2021-04-30", "A", "B", "C")
        w.set("A", "2021-02-01", close=9900)
        for name, last in (("A", 9000), ("B", 9800), ("C", 10600), ("SPY", 38000)):
            start = 40000 if name == "SPY" else 10000
            w.set(name, "2021-02-02", opening=start)
            w.set(name, "2021-02-09", opening=last)
        # Keep B and C inside their channels at every close.
        self.a, self.b, self.c = (hand("short", 10000, x, 7) for x in (9000, 9800, 10600))

    def falling(self):
        return run(self.w.series(), 2021)["channel"]["controls"]["falling"]["short"]

    def test_basket_holds_every_stock_and_pick_is_the_difference(self):
        c = self.falling()
        self.assertEqual(c["members"], 3)
        self.near(c["basket"], (self.a+self.b+self.c)/3)
        self.near(c["selection"]["mean"], self.a-(self.a+self.b+self.c)/3)

    def test_basket_leaves_out_a_stock_with_a_holding_gap(self):
        self.w.missing = {("C", "2021-02-04")}
        c = self.falling()
        self.assertEqual(c["members"], 2)
        self.near(c["basket"], (self.a+self.b)/2)

    def test_hedge_pays_both_legs_and_doubling_costs_hurts(self):
        c = self.falling()
        # Short stock +1000 gross, long SPY -500 gross. Costs 15.2534 and 19.3390.
        self.near(c["hedged"]["mean"], hand("short", 10000, 9000, 7)+hand("long", 40000, 38000, 7))
        self.assertEqual(round(c["hedged"]["mean"], 4), 465.4075)
        self.near(c["hedged"]["mean"]-c["hedged_stressed"]["mean"],
                  D(5)*D("1.9")+D(5)*D("1.95")+D(800)*7/365)
        # The published 2x delta moves the other way on the same event.
        s = run(self.w.series(), 2021)["channel"]["groups"]["falling"]["short"]
        self.assertGreater(s["stressed_delta"], s["delta"])
        self.near(c["delta"]["mean"], D(str(s["delta"])))

    def test_unknowns_are_split_and_never_enter_the_controls(self):
        self.w.set("B", "2021-04-28", close=8000)
        self.w.set("C", "2021-02-01", close=9900)
        self.w.missing = {("C", "2021-02-04")}
        c = self.falling()
        self.assertEqual(c["unknown"], {"archive end": 1, "missing stock bar": 1})
        self.near(c["hedged"]["mean"], hand("short", 10000, 9000, 7)+hand("long", 40000, 38000, 7))
        doc = run(self.w.series(), 2021)
        with redirect_stdout(StringIO()) as out:
            regimes.fairer(doc["channel"]["controls"])
        self.assertIn("1 run past the archive end · 1 missing bars", out.getvalue())


class ErrorRange(unittest.TestCase):
    position = {str(i): i for i in range(400)}

    def test_hand_worked_blocks(self):
        # Eight blocks. Sums of deviations are +3 or -3 each, plus a cancelling pair in the first.
        values = {str(20*b): 10+3*(-1)**b for b in range(8)} | {"1": 15, "19": 5}
        e = regimes.estimate(values, self.position)
        self.assertEqual((e["mean"], e["blocks"]), (10, 8))
        self.assertAlmostEqual(e["high"]-10, 2.364624*sqrt(8/7*72)/10, places=2)
        self.assertAlmostEqual(e["high"]+e["low"], 20)

    def test_repeats_inside_a_block_add_no_confidence(self):
        once = {str(20*b): (-1)**b for b in range(8)}
        five = {str(20*b+k): (-1)**b for b in range(8) for k in range(5)}
        a, b = (regimes.estimate(v, self.position) for v in (once, five))
        self.assertAlmostEqual(a["high"], b["high"])
        # The same forty values on separate blocks would look far more certain.
        apart = {str(20*k): (-1)**k for k in range(16)}
        self.assertLess(regimes.estimate(apart, self.position)["high"], a["high"])

    def test_sparse_and_empty_samples_have_no_range(self):
        few = regimes.estimate({str(20*b): b for b in range(7)}, self.position)
        self.assertEqual((few["mean"], few["low"], few["high"], few["blocks"]), (3, None, None, 7))
        self.assertEqual(regimes.estimate({}, self.position), dict(mean=None, low=None, high=None, blocks=0))

    def test_student_quantiles(self):
        # Published two-sided 95% values.
        for df, t in ((7, 2.3646), (10, 2.2281), (20, 2.0860), (60, 2.0003), (120, 1.9799)):
            self.assertAlmostEqual(regimes.quantile(df), t, places=2)


class Differential(unittest.TestCase):
    """Random histories with gaps against exact fractions."""

    def test_controls_match_exact_replay(self):
        days = calendar("2020-01-02", "2022-06-30")
        spot = {d: i for i, d in enumerate(days)}
        tested = [d for d in days if d.year > 2020]
        seen = 0
        for seed in range(4):
            rng = random.Random(100+seed)
            series = {}
            for name in ("SPY", "A", "B", "C"):
                price, rows = 20000.0, []
                for day in days:
                    opening = price*exp(rng.gauss(0, 0.004))
                    price = opening*exp(rng.gauss(-0.0006, 0.012))
                    o, c = round(opening), round(price)
                    if name == "SPY" or rng.random() > 0.01:
                        rows.append(Bar(day, o, max(o, c), min(o, c), c, 1000))
                series[name] = rows
            channel = run(series, 2021, 2022)["channel"]
            trend, _, events, _ = exact(series, (2021, 2022))
            books = {n: {b.session: b.opening for b in rows} for n, rows in series.items()}

            def leg(name, side, first, last, times=1):
                ratio = F(books[name][last], books[name][first])
                cost = 5+5*ratio+F(500 if side == "long" else 300, 365)*(last-first).days
                return 10000*(ratio-1)*(1 if side == "long" else -1)-times*cost

            for label in regimes.TRENDS:
                for side, other in (("short", "long"), ("long", "short")):
                    by_day, members = defaultdict(list), []
                    for name, day, direction, legs in events:
                        if legs and direction == side and trend[day] == label:
                            hold = days[spot[day]+1:spot[day]+7]
                            first, last = hold[0], hold[-1]
                            peers = [leg(n, side, first, last) for n in "ABC" if all(d in books[n] for d in hold)]
                            members.append(len(peers))
                            stock = leg(name, side, first, last)
                            by_day[day].append((stock-sum(peers)/len(peers), stock-leg("SPY", side, first, last),
                                                stock+leg("SPY", other, first, last),
                                                leg(name, side, first, last, 2)+leg("SPY", other, first, last, 2)))
                    actual = channel["controls"][label][side]
                    self.assertEqual(actual["members"], min(members, default=None))
                    self.assertEqual(actual["hedged"]["blocks"], len({tested.index(d)//20 for d in by_day}))
                    for i, key in enumerate(("selection", "delta", "hedged", "hedged_stressed")):
                        if by_day:
                            daily = [sum(x[i] for x in rows)/len(rows) for rows in by_day.values()]
                            self.assertAlmostEqual(actual[key]["mean"], float(sum(daily)/len(daily)), places=6)
                            seen += 1
        self.assertGreater(seen, 60)


if __name__ == "__main__":
    unittest.main()
