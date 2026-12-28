"""T104. The budget for the whole account, by hand and a second way. Design arithmetic, no account."""
from contextlib import redirect_stdout
from fractions import Fraction as F
from io import StringIO
from pathlib import Path
from random import Random
import unittest

import account_budget as ab
import adaptive_risk as risk
import one_account as oa
import profile_overlay as po

FREE = lambda name="balanced": risk.preset(name, spread=0, slippage=0)
W = F(10000)


def costs(longs, shorts, fall, jump):
    """The loss again without the module's own rates. The preset costs 5 bp a side, doubled that is 10."""
    each = F(10, 10000)
    return longs*fall+longs*(1-fall)*each+shorts*jump+shorts*(1+jump)*each


class Loss(unittest.TestCase):
    def test_by_hand(self):
        p = risk.preset("balanced")
        self.assertEqual(ab.loss(p, F(5500), F(0)), 1100+F("4.4"))
        self.assertEqual(ab.loss(p, F(5500), F(1000)), 1100+F("4.4")+200+F("1.2"))
        self.assertEqual(ab.loss(p, F(0), F(1000), ab.Shock(F(0), F(2))), 2000+3)      # A short that triples costs twice its size, and closing three times as much.
        for s in ab.SHOWN.values():
            self.assertEqual(ab.loss(p, F(3000), F(700), s), costs(F(3000), F(700), s.fall, s.jump))

    def test_a_short_never_pays_for_a_long(self):
        p = FREE()
        for shock in ab.SHOWN.values():
            self.assertGreaterEqual(ab.loss(p, F(5000), F(1000), shock), ab.loss(p, F(5000), F(0), shock))
        self.assertGreater(ab.loss(p, F(5000), F(1000)), ab.loss(p, F(5000), F(0)))
        self.assertLess(ab.room(ab.Budget(F(12, 100)), p, W, F(5000), F(500)), ab.room(ab.Budget(F(12, 100)), p, W, F(5000), F(0)))

    def test_nonsense_is_refused(self):
        for bad in (lambda: ab.Shock(0.2), lambda: ab.Shock(F(1)), lambda: ab.Shock(F(1, 5), F(-1)), lambda: ab.Budget(0.08), lambda: ab.Budget(F(0)), lambda: ab.Budget(F(2)), lambda: ab.Budget(F(1, 10), F(1, 5)),
                    lambda: ab.loss(FREE(), F(-1), F(0)), lambda: ab.loss(FREE(), 1.0, F(0)), lambda: ab.room(ab.Budget(F(1, 10)), FREE(), W, F(0), F(0), "both"),
                    lambda: ab.loss(risk.preset("balanced", minimum=F(1)), F(1), F(0)), lambda: ab.fits(F(8, 100), F(9, 100)), lambda: ab.fits(0.08)):
            with self.assertRaises(ValueError):
                bad()


class Room(unittest.TestCase):
    def test_the_same_as_the_running_account_for_longs(self):
        """`one_account.spare` was written and checked for T90. Both must agree wherever both can answer."""
        p = risk.preset("balanced")
        for points in (4, 8, 12):
            plan = oa.Plan(40, budget=oa.Budget(stress=100*points))
            for core in (0, 1000, 3990, 6500):
                self.assertEqual(ab.room(ab.Budget(F(points, 100)), p, W, F(core), F(0)), oa.spare(p, plan, W, F(core), ()))

    def test_all_of_it_fits_and_one_dollar_more_does_not(self):
        rng, seen = Random(104), 0
        for _ in range(500):
            p, budget = risk.preset("balanced"), ab.Budget(F(rng.randint(4, 20), 100))
            longs, shorts, side = F(rng.randint(0, 5000)), F(rng.randint(0, 2000)), rng.choice(("long", "short"))
            left = ab.room(budget, p, W, longs, shorts, side)
            after = lambda x: costs(longs+x*(side == "long"), shorts+x*(side == "short"), F(1, 5), F(1, 5))+x*F(10, 10000)
            if after(F(0)) > budget.stress*W:
                self.assertEqual(left, 0)
                continue
            seen += left > 0
            self.assertEqual(after(left), budget.stress*W)
            self.assertGreater(after(left+1), budget.stress*W)
        self.assertGreater(seen, 200)

    def test_the_lower_of_the_last_close_and_now(self):
        """A jump at the open must not create room by itself."""
        p, d = po.Profile("balanced"), po.decide(po.Profile("balanced"))
        held = po.Holdings(F(12000), F(5500))
        high = ab.swing(ab.Budget(F(12, 100)), p, d, held, F(6500), FREE())[0]
        low = ab.swing(ab.Budget(F(12, 100)), p, d, held, F(6500), FREE(), equity=F(10000))[0]
        self.assertEqual((high, low), (F(1700), F(500)))
        self.assertEqual(ab.swing(ab.Budget(F(12, 100)), p, d, held, F(6500), FREE(), equity=F(20000))[0], high)
        self.assertEqual(ab.momentum(ab.Budget(F(12, 100)), p, d, held, F(6500), FREE(), equity=F(10000)), (F(6000), ("account budget",)))


class Tightest(unittest.TestCase):
    def setUp(self):
        self.p, self.d = po.Profile("balanced"), po.decide(po.Profile("balanced"))

    def swing(self, stress, core, longs=0, shorts=0, cash=10000, policy=None, side="long"):
        return ab.swing(ab.Budget(F(stress, 100)), self.p, self.d, po.Holdings(W, F(core), F(longs), F(shorts)), F(cash), policy or FREE(), side)

    def test_each_limit_decides_somewhere(self):
        self.assertEqual(self.swing(12, 5500), (F(500), ("account budget",)))
        self.assertEqual(self.swing(30, 5500), (F(4000), ("swing limit",)))
        self.assertEqual(self.swing(30, 5500, cash=300), (F(300), ("cash",)))
        self.assertEqual(self.swing(30, 5500, longs=2500), (F(1500), ("swing limit",)))
        self.assertEqual(self.swing(30, 7000, cash=9000), (F(3000), ("cash",)))                  # More cash than the account can have is not believed.
        self.assertEqual(self.swing(11, 5500), (F(0), ("account budget",)))

    def test_more_than_the_budget_is_left_alone(self):
        """After prices moved. Nothing new, and nothing is sold."""
        self.assertEqual(self.swing(8, 5500), (F(0), ("account budget",)))
        got = ab.momentum(ab.Budget(F(8, 100)), self.p, self.d, po.Holdings(W, F(5000)), F(5000), FREE())
        self.assertEqual(got, (F(5000), ("account budget",)))

    def test_the_monthly_target_may_still_be_lower(self):
        got = ab.momentum(ab.Budget(F(8, 100)), self.p, self.d, po.Holdings(W, F(6000)), F(4000), FREE())
        self.assertEqual(got, (F(5500), ("profile",)))
        got = ab.momentum(ab.Budget(F(15, 100)), self.p, self.d, po.Holdings(W, F(1000)), F(9000), FREE())
        self.assertEqual(got, (F(5500), ("profile",)))
        got = ab.momentum(ab.Budget(F(8, 100)), self.p, self.d, po.Holdings(W, F(1000)), F(9000), FREE())
        self.assertEqual(got, (F(4000), ("account budget",)))
        got = ab.momentum(ab.Budget(F(15, 100)), self.p, self.d, po.Holdings(W, F(1000)), F(200), FREE())
        self.assertEqual(got, (F(1200), ("cash",)))

    def test_swing_positions_count_before_momentum(self):
        got = ab.momentum(ab.Budget(F(8, 100)), self.p, self.d, po.Holdings(W, F(1000), F(500), F(500)), F(8000), FREE())
        self.assertEqual(got, (F(3000), ("account budget",)))

    def test_a_bolder_swing_limit_never_serves_a_careful_profile(self):
        careful = po.Profile("conservative")
        for policy, left in (("conservative", 2000), ("aggressive", 2000)):
            got = ab.swing(ab.Budget(F(30, 100)), careful, po.decide(careful), po.Holdings(W, F(4000)), F(6000), FREE(policy))
            self.assertEqual(got, (F(left), ("swing limit",)))
        self.assertEqual(self.swing(30, 5500, policy=FREE("conservative"))[0], 2000)

    def test_a_short_puts_its_own_value_aside(self):
        held = po.Holdings(W, F(4000), F(1000), F(2000))
        self.assertEqual(ab.spendable(held, F(9000)), 3000)
        self.assertEqual(ab.spendable(held, F(100)), 100)
        self.assertEqual(ab.spendable(po.Holdings(W, F(9000), F(2000)), F(9000)), 0)
        self.assertEqual(self.swing(30, 5500, shorts=2000, side="short"), (F(2000), ("swing limit",)))

    def test_costs_are_paid_from_the_same_cash(self):
        p = risk.preset("balanced")
        got = ab.swing(ab.Budget(F(30, 100)), self.p, self.d, po.Holdings(W, F(5500)), F(300), p)[0]
        self.assertLessEqual(got+p.fee(got, 2), 300)
        self.assertGreater(got, 299)
        got = ab.momentum(ab.Budget(F(30, 100)), self.p, self.d, po.Holdings(W, F(1000)), F(300), p)[0]-1000
        self.assertLessEqual(got+p.fee(got, 2), 300)
        self.assertGreater(got, 299)


class Votes(unittest.TestCase):
    """Dynamic is off. If it is ever switched on, what it frees stays in cash."""
    def setUp(self):
        self.p = po.Profile("balanced", True)

    def test_freed_cash_is_kept(self):
        low = po.decide(self.p, 0)
        held = po.Holdings(W, low.target*W)
        kept = (F(55, 100)-low.target)*W
        got = ab.swing(ab.Budget(F(30, 100)), self.p, low, held, kept+100, FREE())
        self.assertEqual(got, (F(100), ("cash",)))

    def test_a_decision_of_another_profile_is_refused(self):
        wrong = po.decide(po.Profile("aggressive", True), 5)
        for f in (ab.swing, ab.momentum):
            with self.assertRaises(ValueError):
                f(ab.Budget(F(12, 100)), self.p, wrong, po.Holdings(W, F(1000)), F(9000), FREE())

    def test_old_votes_buy_nothing_and_may_still_sell(self):
        first = po.decide(self.p, 5)
        old = po.decide(self.p, last=first)
        ask = lambda core, age, d=old: ab.momentum(ab.Budget(F(30, 100)), self.p, d, po.Holdings(W, F(core)), F(10000-core), FREE(), age)
        self.assertEqual(ask(1000, 1), (F(5500), ("profile",)))
        self.assertEqual(ask(1000, 2), (F(1000), ("old votes",)))
        self.assertEqual(ask(6000, 2), (F(5500), ("profile",)))
        for age, d in ((0, old), (1, first), (-1, old), (True, old)):
            with self.assertRaises(ValueError):
                ask(1000, age, d)


class Choice(unittest.TestCase):
    def test_what_fits(self):
        p = FREE()
        self.assertEqual(ab.fits(F(8, 100), policy=p), F(40, 100))
        self.assertEqual(ab.fits(F(12, 100), F(4, 100), p), F(40, 100))
        self.assertEqual(ab.fits(F(1, 2), policy=p), 1)
        real = ab.fits(F(8, 100))
        self.assertEqual(ab.loss(risk.preset("balanced"), real, F(0)), F(8, 100))

    def test_the_matched_budgets_hold_the_profile_and_some_swings(self):
        for name, points in ab.MATCHED.items():
            for k in (F(3, 100), F(4, 100)):
                fits = ab.fits(F(points, 100), k)
                self.assertGreater(fits, F(po.MOST[name], 100)-F(1, 200))
            self.assertLess(ab.fits(F(points, 100), F(5, 100)), F(po.MOST[name], 100))

    def test_an_eight_percent_budget_makes_the_profiles_one(self):
        got = set()
        for name in po.MOST:
            p = po.Profile(name)
            got.add(ab.momentum(ab.Budget(F(8, 100)), p, po.decide(p), po.Holdings(W, F(0)), W, risk.preset(name)))
        self.assertEqual(len(got), 1)
        self.assertEqual(got.pop()[1], ("account budget",))

    def test_the_tables_and_practice(self):
        out = StringIO()
        with redirect_stdout(out):
            ab.main(["--table"])
        self.assertIn("nothing approved", out.getvalue())
        world, got = ab.one(("rising", 400, 63))
        self.assertEqual(set(got), {(n, k, c) for n in po.MOST for k in ab.plans(n) for c in (1, 2)})
        out = StringIO()
        with redirect_stdout(out):
            ab.show({world: [got, got]}, 63)
        text = out.getvalue()
        self.assertEqual(text.count("losses avoided"), 18)
        self.assertEqual(text.count("profits missed"), 18)
        for seed in (9000, 9600, 399, True):
            with self.assertRaises(ValueError):
                ab.one(("rising", seed, 63))

    def test_nothing_uses_it(self):
        here = Path(__file__).parent
        self.assertEqual([f.name for f in here.rglob("*.py") if "import account_budget" in f.read_text() and f.name != "test_account_budget.py"], [])


class Boundary(unittest.TestCase):
    def setUp(self):
        self.policy = risk.preset("balanced", spread=0, slippage=0)
        self.profile = po.Profile("balanced")
        self.decision = po.decide(self.profile)
        self.held = po.Holdings(F(10000), F(0))
        self.budget = ab.Budget(F(15, 100))

    def test_a_milder_scenario_cannot_raise_a_swing_limit(self):
        for side in ("long", "short"):
            args = self.profile, self.decision, self.held, self.held.worth, self.policy, side
            self.assertEqual(ab.swing(self.budget, *args)[0], 4000)
            with self.subTest(side=side), self.assertRaises(ValueError):
                ab.swing(ab.Budget(self.budget.stress, ab.Shock(F(1, 100), F(1, 100))), *args)

    def test_display_only_losses_work_but_cannot_approve_new_risk(self):
        for shock in [*ab.SHOWN.values(), ab.Shock(F(0))]:
            self.assertEqual(ab.loss(self.policy, F(500), F(300), shock), 500*shock.fall+300*shock.jump)
            if shock != ab.SHOCK:
                with self.subTest(shock=shock), self.assertRaises(ValueError):
                    ab.Budget(self.budget.stress, shock)

    def test_zero_stress_cost_gives_no_sizing_estimate(self):
        with self.assertRaises(ValueError):
            ab.fits(F(1, 10), policy=self.policy, shock=ab.Shock(F(0), F(1)))

    def test_a_bad_last_close_is_rejected_before_capping_it(self):
        for bad in (float("inf"), 12000.0, True, -1):
            for fn in (ab.momentum, ab.swing):
                with self.subTest(bad=bad, fn=fn), self.assertRaises(ValueError):
                    fn(self.budget, self.profile, self.decision, self.held, F(10000), self.policy, equity=bad)

    def test_careful_policy_also_caps_a_bolder_momentum_profile(self):
        p = po.Profile("aggressive")
        cap, _ = ab.momentum(ab.Budget(F(18, 100)), p, po.decide(p), self.held, F(10000),
                             risk.preset("conservative", spread=0, slippage=0))
        self.assertEqual(cap, 4000)

    def test_mixing_profiles_cannot_sell_or_discard_votes(self):
        p = po.Profile("aggressive", True)
        careful = risk.preset("conservative", spread=0, slippage=0)
        def ask(core, votes):
            return ab.momentum(self.budget, p, po.decide(p, votes), po.Holdings(F(10000), F(core)),
                               F(10000-core), careful)[0]
        self.assertEqual(ask(5000, 5), 5000)
        self.assertEqual(ask(0, 0), F(4000, 3))
        self.assertEqual(ask(5000, 0), F(7000, 3))


if __name__ == "__main__":
    unittest.main()
