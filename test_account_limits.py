"""T90. The proposed budget for the whole account. Invented prices only."""
from contextlib import redirect_stdout
from dataclasses import replace
from fractions import Fraction as F
from functools import lru_cache
import io
import unittest

import account_limits as al
import adaptive_risk as risk
import one_account as oa
from test_one_account import POLICY, books, crowded, data

RATE = F(10, 10000)                                          # One side at doubled costs: 2 bp of spread and 3 bp of slippage, twice.


@lru_cache(None)
def run(plan, world="rising", seed=2, busy=False, count=84):
    return oa.run(*(crowded(world, seed) if busy else data(world, seed, count)), POLICY, plan)


def after_trades(x, rest):
    """[(day, core before its trades, core after, swing after, worth before)] at each opening, from the movements alone."""
    tape, core, _, dates = rest
    price = {(d.day, b.security): (b.opening, b.close) for d in tape.days for b in d.bars}
    own, lots, cash, out = {}, {}, F(10000), []
    for day in x["days"]:
        i, today = dates.index(day), [f for f in x["fills"] if f[0] == day]
        value = lambda: sum((q*F(core[k][i][1], 100) for k, q in own.items()), F(0))
        swing = lambda: sum((q*price[day, k][0] for k, q in lots.items()), F(0))
        before, worth = value(), cash+value()+swing()
        for part, own_ in (("core", own), ("swing", lots)):
            for _, who, k, n, p, fee in today:
                if who == part and (part == "core" or n > 0):
                    own_[k], cash = own_.get(k, 0)+n, cash-n*p-fee
        out.append((day, before, value(), swing(), worth))
        for _, who, k, n, p, fee in today:
            if who == "swing" and n < 0:
                lots[k], cash = lots[k]+n, cash-n*p-fee
    return out


class Arithmetic(unittest.TestCase):
    def test_each_exposure_counts_once(self):
        plan, lots = oa.Plan(70, budget=oa.Budget()), (risk.Lot("a", "s", 5, F(100), F(90)), risk.Lot("b", "s", 5, F(100), F(90), True))
        used = (2000+500+500)*(F(1, 5)+F(4, 5)*RATE)+500*RATE             # Core, a held lot and a planned one. Only the planned one still has to be bought.
        self.assertEqual(oa.spare(POLICY, plan, F(10000), F(2000), lots), (800-used)/(F(1, 5)+F(9, 5)*RATE))
        self.assertEqual(oa.spare(POLICY, plan, F(10000), F(4000), lots), 0)

    def test_the_largest_core_is_that_of_the_formula(self):
        plan = oa.Plan(70, budget=oa.Budget())
        fits = oa.allowed(POLICY, plan, F(7, 10), F(10000), F(10000), F(0), (), False)
        self.assertEqual(fits, F(8, 100)/(F(1, 5)+F(9, 5)*RATE))
        self.assertAlmostEqual(float(fits), 0.396, 3)
        swing = (risk.Lot("a", "s", 5, F(100), F(90)),)                   # USD 500 take 1 of the 8 points.
        self.assertAlmostEqual(float(oa.allowed(POLICY, plan, F(7, 10), F(10000), F(10000), F(0), swing, False)), 0.3466, 3)

    def test_the_answers_to_a_breach(self):
        allowed = lambda breach, share, core, below=False: oa.allowed(POLICY, oa.Plan(70, budget=oa.Budget(breach=breach, fall=1000)), share, F(10000), F(10000), F(core), (), below)
        self.assertLess(allowed("reset", F(7, 10), 5000), F(4, 10))
        self.assertEqual(allowed("hold", F(7, 10), 5000), F(1, 2))
        self.assertEqual(allowed("hold", F(3, 10), 5000), F(3, 10))       # A smaller part that the plan itself wants is always possible.
        for breach in ("reset", "hold"):
            self.assertEqual(allowed(breach, F(7, 10), 2000, True), F(1, 5))
            self.assertEqual(allowed(breach, F(1, 10), 2000, True), F(1, 10))
            self.assertEqual(allowed(breach, F(7, 10), 0, True), 0)

    def test_a_budget_needs_clear_terms(self):
        for bad in (dict(stress=0), dict(stress=10001), dict(stress=8.0), dict(stress=True), dict(breach="sell"), dict(fall=0), dict(fall=10000), dict(fall=0.1)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                oa.Budget(**bad)
        with self.assertRaises(ValueError):
            oa.Plan(70, budget=800)
        with self.assertRaisesRegex(ValueError, "proportion"):
            oa.run(*data(), replace(POLICY, minimum=F(1)), oa.Plan(70, budget=oa.Budget()))


class Account(unittest.TestCase):
    def test_without_a_binding_budget_nothing_changes(self):
        for world, busy in (("rising", False), ("crash", True)):
            a, b = (run(oa.Plan(70, budget=k), world, 1, busy) for k in (None, oa.Budget(stress=10000)))
            self.assertEqual((a["navs"], a["fills"]), (b["navs"], b["fills"]))
            self.assertFalse(any(b["blocked"]) or a["cut"])

    def test_no_purchase_leaves_more_at_risk_than_the_budget(self):
        """Counted again from the movements. Prices may carry the account over it later, purchases never."""
        near = swings = 0
        for part, stress in ((70, 800), (35, 800), (70, 1200), (20, 600)):
            for world in oa.WORLDS:
                plan, rest = oa.Plan(part, budget=oa.Budget(stress=stress)), crowded(world, 1)
                x = oa.run(*rest, POLICY, plan)
                bought = {(f[0], f[1]) for f in x["fills"] if f[3] > 0}
                for n, (day, before, core, swing, worth) in enumerate(after_trades(x, rest)):
                    strain = (core+swing)*(F(1, 5)+F(4, 5)*RATE)
                    self.assertAlmostEqual(float(strain/worth), float(x["strain"][n]), 12)
                    if (day, "core") in bought or (day, "swing") in bought:
                        self.assertLessEqual(strain, worth*F(stress, 10000))
                        near = max(near, float(strain/worth)/stress*10000)
                        swings += (day, "swing") in bought
                self.assertEqual(books(x, rest[0], rest[1], rest[3])[0], x["navs"][1:])
        self.assertGreater(near, 0.99)
        self.assertGreater(swings, 20)

    def test_the_core_goes_first_and_leaves_nothing_for_new_swing_trades(self):
        full, less = (run(oa.Plan(p, budget=oa.Budget()), busy=True, seed=1) for p in (70, 35))
        self.assertGreater(len(less["trades"]), 3*max(1, len(full["trades"])))

    def test_a_breach_alone_sells_nothing(self):
        x = run(oa.Plan(70, budget=oa.Budget()), "rising", 2)
        self.assertGreater(max(x["strain"]), F(8, 100))      # Prices carried it over the budget.
        months = {day for day, *_ in x["cut"]}
        self.assertEqual({f[0] for f in x["fills"] if f[1] == "core"}, months)
        self.assertEqual(len(months), 5)

    def test_hold_never_makes_the_core_smaller(self):
        over = 0
        for world, seed in (("rising", 2), ("rising", 3), ("crash", 2)):
            rest = data(world, seed)
            for breach in ("hold", "reset"):
                x = oa.run(*rest, POLICY, oa.Plan(70, swing=False, budget=oa.Budget(breach=breach)))
                for day, before, core, _, worth in after_trades(x, rest)[1:]:
                    if any(f[0] == day for f in x["fills"]) and before*F(1, 5) > worth*F(8, 100):
                        over += 1
                        (self.assertGreater if breach == "hold" else self.assertLess)(core, before*F(999, 1000) if breach == "hold" else before)
                        self.assertLessEqual(core, before)
        self.assertGreater(over, 3)

    def test_below_the_line_nothing_is_increased_and_it_ends_by_itself(self):
        rest = data("crash", 3, 252)
        x = oa.run(*rest, POLICY, oa.Plan(70, budget=oa.Budget(stress=10000, fall=1000)))
        self.assertTrue(any(x["blocked"]) and not x["blocked"][-1])
        changed = 0
        for blocked, (day, before, core, _, worth) in zip(x["blocked"], after_trades(x, rest)):
            if blocked:
                self.assertLessEqual(core, before+F(1, 100))
                self.assertFalse([f for f in x["fills"] if f[0] == day and f[1] == "swing" and f[3] > 0])
                changed += core < before
        self.assertGreater(changed, 0)

    def test_the_line_is_measured_from_the_highest_close_of_the_whole_account(self):
        """The evening before or the opening itself. No new swing trade then, although every share is on offer every day."""
        only, stopped, free = {"evening": 0, "opening": 0}, 0, 0
        for world, fall in (("rising", 100), ("long fall", 300), ("crash", 200)):
            rest = crowded(world, 1)
            x = oa.run(*rest, POLICY, oa.Plan(50, budget=oa.Budget(stress=10000, fall=fall)))
            for n, (day, _, _, _, worth) in enumerate(after_trades(x, rest)):
                line = max(x["navs"][:n+1])*(1-F(fall, 10000))
                evening, opening = x["navs"][n] <= line, worth <= line
                self.assertEqual(x["blocked"][n], evening or opening)
                only["evening"] += evening and not opening
                only["opening"] += opening and not evening
                bought = any(f[0] == day and f[1] == "swing" and f[3] > 0 for f in x["fills"])
                self.assertFalse(bought and x["blocked"][n])
                stopped, free = stopped+x["blocked"][n], free+bought
        self.assertGreater(min(*only.values(), stopped, free), 0, (only, stopped, free))

    def test_a_brake_may_still_lower_the_core_below_the_line(self):
        rest, lower = data("long fall", 3), lambda r: [0.2]*len(r)
        first = oa.Plan(70, budget=oa.Budget(stress=10000, fall=100))
        x = oa.run(*rest, POLICY, replace(first, brake=lower))
        self.assertTrue(any(x["blocked"]))
        for day, before, core, _, worth in after_trades(x, rest):
            self.assertLessEqual(core, worth*F(15, 100))


class Gaps(unittest.TestCase):
    def test_everything_opens_lower_once_and_in_both_parts(self):
        tape, core, market, dates = al.prepare("opens 20% lower", 2, 84)
        old_tape, old, old_market, _ = oa.prepare("rising", 2, 84)
        n = oa.WARM+42
        self.assertEqual(core["AAPL"][n-1], old["AAPL"][n-1])
        self.assertEqual(core["AAPL"][n][1], round(old["AAPL"][n][1]*0.8))
        self.assertEqual(market[-1][4], round(old_market[-1][4]*0.8))
        shown = {(d.day, b.security): b for d in tape.days for b in d.bars}
        for j in (n-1, n, len(dates)-1):
            self.assertEqual(shown[dates[j], "AAPL"].close, F(core["AAPL"][j][4], 100))
        self.assertFalse(any(d.signals for d in tape.days if d.day >= dates[n]))
        self.assertTrue(any(d.signals for d in tape.days if d.day < dates[n]))

    def test_the_budget_is_no_guarantee(self):
        """At 20% it loses about 8%, at 35% far more, and nobody can sell in between."""
        for name, low, high in (("opens 20% lower", 0.06, 0.10), ("opens 35% lower", 0.11, 0.17)):
            x = al.figures(oa.run(*al.prepare(name, 2, 84), POLICY, al.PLANS["8%"]))
            self.assertTrue(low < -x["day"] < high, x["day"])


class Report(unittest.TestCase):
    def test_changes_in_profit_are_not_changes_in_loss(self):
        for a, b, expected in ((10, 13, (0, 0, 3, 0)), (-10, -13, (0, 0, 0, 3)),
                               (-8, 4, (8, 0, 4, 0)), (8, -4, (0, 8, 0, 4))):
            rows = [{("a", 1): dict(end=a/100), ("b", 1): dict(end=b/100)}]*2
            self.assertEqual(al.attribution(rows, "a", "b", 1),
                             dict(zip(("avoided", "missed", "extra_profit", "extra_loss"), expected)))
            self.assertAlmostEqual(al.sides(rows, "a", "b", 1)[2], b-a)

    def test_both_sides(self):
        rows = [{("a", 1): dict(end=0.10), ("b", 1): dict(end=v)} for v in (0.13, 0.06, 0.10)]
        up, down, gap, luck = al.sides(rows, "a", "b", 1)
        self.assertAlmostEqual(up, 1)
        self.assertAlmostEqual(down, 4/3)
        self.assertAlmostEqual(gap, -1/3)
        self.assertAlmostEqual(luck, 1.96*(37/3)**0.5/3**0.5)

    def test_time_below_the_highest_close(self):
        x = dict(navs=[F(v) for v in (100, 90, 95, 100, 99, 101)], use=[F(1, 2)]*5, joint=[F(1, 10)]*5, core=F(1), swing=F(0), fees=F(0), trades={}, paused=0, strain=[F(1, 10)]*5, blocked=[False, True, False, False, False])
        got = al.figures(x)
        self.assertEqual((got["under"], got["longest"], got["blocked"]), (0.6, 2, 0.2))
        self.assertAlmostEqual(got["day"], -0.1)

    def test_the_comparison_uses_other_markets_for_its_constant_part(self):
        text = io.StringIO()
        with redirect_stdout(text):
            found, part = al.compare(2, 63, 100)
        self.assertTrue(38 <= part <= 41)
        self.assertEqual({len(v) for v in found.values()}, {2})
        self.assertTrue(all(x[k, 2]["fees"] > 1.5*x[k, 1]["fees"] > 0 for v in found.values() for x in v for k in al.PLANS))
        for row in ("8% against no budget", "8% against always the same part", "2x costs"):
            self.assertIn(row, text.getvalue())
        with self.assertRaises(ValueError):
            al.main(["--compare", "2", "--first", "1"])


if __name__ == "__main__":
    unittest.main()
