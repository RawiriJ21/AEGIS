"""T100. The mathematics of Dynamic inside a profile. Worked out by hand, or a second way. No study seed."""
from fractions import Fraction as F
from itertools import product
from pathlib import Path
from statistics import fmean
import unittest
from unittest.mock import patch

import adaptive_risk as risk
import one_account as oa
import profile_overlay as po

FREE = lambda name="balanced": risk.preset(name, spread=0, slippage=0)


class Target(unittest.TestCase):
    def test_by_hand(self):
        for name, low, high in (("conservative", F(40, 300), F(40, 100)), ("balanced", F(55, 300), F(55, 100)), ("aggressive", F(70, 300), F(70, 100))):
            p = po.Profile(name, True)
            self.assertEqual((po.decide(p, 0).target, po.decide(p, 5).target), (low, high))
        self.assertEqual([po.decide(po.Profile("balanced", True), v).target*300 for v in range(6)], [55, 77, 99, 121, 143, 165])

    def test_off_unless_chosen(self):
        p = po.Profile("balanced")
        self.assertFalse(p.dynamic)
        for v in (None, 0, 5):
            self.assertEqual(po.decide(p, v), po.Decision(F(55, 100), None))
        for wrong in ("dynamic", "fixed", "", None):         # The swing preset of that name is something else.
            with self.assertRaises((ValueError, TypeError)):
                po.Profile(wrong)
        with self.assertRaises(ValueError):
            po.Profile("balanced", 1)

    def test_nothing_that_went_well_lifts_the_maximum(self):
        for name, votes in product(po.MOST, product(range(6), repeat=3)):
            p, last = po.Profile(name, True), None
            for v in votes:
                last = po.decide(p, v, last)
                self.assertLessEqual(last.target, p.most)
                self.assertGreaterEqual(last.target, p.most/3)
                self.assertEqual(last.target, po.decide(p, v).target)      # What was decided before leaves no trace.
        for v in (-1, 6, 2.0, True, "3"):
            with self.assertRaises(ValueError):
                po.factor(v)

    def test_a_missing_decision_is_carried_and_marked(self):
        p = po.Profile("balanced", True)
        first = po.decide(p, 2)
        gone = po.decide(p, None, first)
        self.assertEqual((gone.target, gone.votes, gone.carried), (first.target, 2, True))
        self.assertTrue(po.decide(p, None, gone).carried)
        self.assertFalse(po.decide(p, 4, gone).carried)
        for last in (None, po.decide(po.Profile("balanced"))):
            with self.assertRaises(ValueError):
                po.decide(p, None, last)

    def test_the_running_account_uses_the_same_shares(self):
        month = [0.01]*12
        falling = [0.01]*12+[-0.2]
        for name in po.MOST:
            for returns in (month, falling, month+[-0.05], month+[-0.08, 0.02]):
                level, index = 1.0, [1.0]
                for r in returns:
                    level *= 1+r
                    index.append(level)
                votes = sum(index[-1] >= sum(index[-n:])/n for n in (4, 6, 8, 10, 12))
                engine = F(po.MOST[name], 100)*F(round(oa.risk.F(po.steady(returns+[0.0])[-1])*10**6), 10**6)
                self.assertLessEqual(abs(engine-po.decide(po.Profile(name, True), votes).target), F(1, 10**6))

    def test_the_control_is_smaller_by_the_same_part_everywhere(self):
        self.assertEqual([po.control(po.Profile(n)) for n in po.MOST], [F(304, 1000), F(418, 1000), F(532, 1000)])


class Stress(unittest.TestCase):
    def test_the_example_from_the_review(self):
        for votes, loss in ((0, F(11, 300)), (5, F(11, 100))):
            held = po.Holdings(F(1), po.decide(po.Profile("balanced", True), votes).target)
            self.assertEqual(-po.stress(held, FREE())["together"], loss)

    def test_every_leg_by_hand(self):
        policy = risk.preset("balanced")                     # 4 bp spread and 3 bp slippage. Doubled: half of 8, and 6.
        rate = policy.fee(F(1), 2)
        got = po.stress(po.Holdings(F(10000), F(5500), F(1500), F(500)), policy)
        self.assertEqual((got["core"], got["longs"], got["shorts"]), (F(-11, 100), F(-3, 100), F(1, 100)))
        self.assertEqual(got["costs"], -F(6000, 10000)*rate)
        self.assertEqual(got["together"], F(-13, 100)-F(6000, 10000)*rate)
        self.assertEqual(got["without_shorts"], F(-14, 100)-F(6100, 10000)*rate)
        self.assertEqual(got["short_jump"], F(-1, 100)-F(600, 10000)*rate)
        self.assertGreater(rate, 0)

    def test_gross_and_net(self):
        held = po.Holdings(F(10000), F(5500), F(1500), F(500))
        self.assertEqual((held.gross, held.net), (F(3, 4), F(13, 20)))

    def test_swings_count_in_the_whole_account(self):
        alone, more = (po.stress(po.Holdings(F(1), F(55, 100), longs), FREE())["together"] for longs in (F(0), F(1, 5)))
        self.assertEqual(alone-more, F(4, 100))

    def test_a_short_that_rises_is_never_set_against_the_rest(self):
        a = po.stress(po.Holdings(F(1), F(1, 2), F(0), F(1, 5)), FREE())
        self.assertLess(a["without_shorts"], a["together"])
        self.assertEqual(a["short_jump"], F(-1, 25))

    def test_nonsense_is_refused(self):
        for bad in (dict(worth=F(0), core=F(0)), dict(worth=F(1), core=F(-1)), dict(worth=F(1), core=0.5)):
            with self.assertRaises(ValueError):
                po.Holdings(**bad)
        for fall in (0.2, F(1), F(-1, 5)):
            with self.assertRaises(ValueError):
                po.stress(po.Holdings(F(1), F(1, 2)), FREE(), fall)


class Between(unittest.TestCase):
    def test_a_target_is_no_ceiling_between_rebalances(self):
        self.assertEqual(po.drifted(F(55, 100), F(1, 5)), F(66, 111))      # 66 of 111, so 59.5%.
        self.assertEqual(po.drifted(F(1, 2), F(1, 10), F(1, 10)), F(1, 2))
        self.assertLess(po.drifted(F(55, 100), F(-1, 5)), F(55, 100))

    def test_the_account_budget_still_decides(self):
        """The existing rule takes the lower of the two. Dynamic changes nothing in it."""
        policy, plan = risk.preset("balanced"), oa.Plan(55, budget=oa.Budget())
        seen = []
        for v in range(6):
            share = po.decide(po.Profile("balanced", True), v).target
            got = oa.allowed(policy, plan, share, F(10000), F(10000), F(0), (), False)
            seen.append(got)
            self.assertLessEqual(got, share)
            self.assertGreaterEqual(po.stress(po.Holdings(F(1), got), policy)["together"], F(-8, 100))
        self.assertEqual(seen[0], F(55, 300))
        self.assertEqual(seen[2], F(33, 100))
        self.assertTrue(seen[2] < seen[3] == seen[4] == seen[5])           # From three votes on the budget is what counts.
        room = lambda name, v: oa.allowed(policy, plan, po.decide(po.Profile(name, True), v).target, F(10000), F(10000), F(0), (), False)
        self.assertEqual({room(n, 5) for n in po.MOST}, {seen[5]})         # Three names, one portfolio.
        self.assertTrue(room("aggressive", 1) < room("aggressive", 2) == seen[5])
        self.assertLess(seen[5], F(40, 100))

    def test_what_was_taken_out_is_not_spent_on_swings(self):
        p, policy = po.Profile("balanced", True), FREE()
        low = po.decide(p, 0)
        held = po.Holdings(F(10000), low.target*10000)
        cash = held.worth-held.core
        kept = (F(55, 100)-low.target)*10000
        self.assertEqual(po.swing_room(p, low, held, cash, policy), min(cash-kept, F(4000)))
        self.assertEqual(po.swing_room(p, low, held, kept+100, policy), 100)
        self.assertEqual(po.swing_room(p, low, held, kept+100, policy, free=False), min(kept+100, F(4000)))
        self.assertEqual(po.swing_room(p, low, held, kept-100, policy), 0)
        full = po.decide(p, 5)
        self.assertEqual(po.swing_room(p, full, held, F(900), policy), 900)

    def test_swings_have_their_own_limit(self):
        p, policy = po.Profile("balanced", True), FREE()
        for longs, shorts, left in ((3000, 0, 1000), (2000, 1000, 1000), (4000, 0, 0), (5000, 0, 0)):
            held = po.Holdings(F(10000), F(0), F(longs), F(shorts))
            self.assertEqual(po.swing_room(p, po.decide(p, 5), held, F(10000), policy), left)


class Apart(unittest.TestCase):
    def test_nothing_uses_it(self):
        here = Path(__file__).parent
        users = [f.name for f in here.glob("*.py") if "profile_overlay" in f.read_text() and not f.name.startswith("test_") and f.name not in ("profile_overlay.py", "account_budget.py")]       # The budget page is a design too, and its own test shows that nobody uses it.
        self.assertEqual(users, [])
        self.assertIn("nothing approved", po.STATUS)

    def test_only_open_seeds(self):
        with patch.object(po.al, "prepare", side_effect=AssertionError("started")):
            for seed in (9000, 9600, 399, "400", 400.0):
                with self.assertRaises(ValueError):
                    po.one(("crash", seed, 63))

    def test_an_account_with_swings_holds_both(self):
        _, got = po.one(("rising", 400, 63))
        a, b = got["balanced", "fixed"], got["balanced", "fixed, swing"]
        self.assertEqual(len(a["core"]), len(a["all"]))      # The core at each close, all shares after each opening's trades.
        self.assertLess(abs(fmean(a["core"])-fmean(a["all"])), 0.003)
        self.assertGreater(fmean(b["all"])-fmean(b["core"]), 0.005)

    def test_every_account_keeps_to_its_profile(self):
        _, got = po.one(("crash", 401, 252))
        for name, most in po.MOST.items():
            self.assertEqual({round(x, 6) for x in got[name, "fixed"]["target"]}, {most/100})
            self.assertEqual({round(x, 6) for x in got[name, "76% of it"]["target"]}, {round(most*0.76/100, 6)})
            for k in ("Dynamic", "Dynamic, swing", "Lent"):
                x = got[name, k]["target"]
                self.assertTrue(most/300-1e-6 <= min(x) < max(x) <= most/100+1e-9)
            self.assertEqual(got[name, "Dynamic"]["target"], got[name, "Dynamic, swing"]["target"])
            self.assertNotEqual(got[name, "Dynamic"]["target"], got[name, "Lent"]["target"])


if __name__ == "__main__":
    unittest.main()
