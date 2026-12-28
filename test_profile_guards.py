"""T100. Design arithmetic only. No seeds, portfolio or trading link."""
from contextlib import redirect_stdout
from fractions import Fraction as F
from io import StringIO
import unittest
from unittest.mock import patch

import adaptive_risk as risk
import momentum_parts as mp
import one_account as oa
import profile_overlay as po


class Guards(unittest.TestCase):
    def setUp(self):
        self.p = po.Profile("conservative", True)
        self.policy = risk.preset("balanced")
        self.held = po.Holdings(F(10000), F(4000))

    def test_a_larger_profile_cannot_manufacture_cash(self):
        wrong = po.decide(po.Profile("aggressive", True), 5)
        with self.assertRaises(ValueError):
            po.swing_room(self.p, wrong, self.held, F(100), self.policy)
        with self.assertRaises(ValueError):
            po.decide(self.p, last=wrong)

    def test_invalid_flags_or_reconstructed_decisions_never_free_cash(self):
        low = po.decide(self.p, 0)
        for d, free in [(po.Decision(self.p.most, 0), True), (low, None), (low, 0),
                        (po.Decision(self.p.most, None), True)]:
            with self.subTest(d=d, free=free), self.assertRaises(ValueError):
                po.swing_room(self.p, d, self.held, F(100), self.policy, free)

    def test_a_fixed_profile_has_no_votes_to_carry(self):
        fixed = po.Profile("conservative")
        for d in (po.Decision(fixed.most, 5), po.Decision(fixed.most, None, True)):
            with self.assertRaises(ValueError):
                po.swing_room(fixed, d, self.held, F(6000), self.policy)
        self.assertGreater(po.swing_room(fixed, po.decide(fixed), self.held, F(6000), self.policy), 0)

    def test_cash_is_exact_and_never_below_zero(self):
        for cash in (100.0, F(-1), None):
            with self.assertRaises(ValueError):
                po.swing_room(self.p, po.decide(self.p, 5), self.held, cash, self.policy)

    def test_no_offset_means_covering_the_short_at_its_unchanged_price(self):
        held = po.Holdings(F(10000), F(0), shorts=F(1000))
        got = po.stress(held, self.policy)
        self.assertEqual(got["without_shorts"], -self.policy.fee(F(1000), 2)/10000)

    def test_a_short_can_more_than_double(self):
        held = po.Holdings(F(10000), F(0), shorts=F(1000))
        got = po.stress(held, self.policy, jump=F(2))
        self.assertEqual(got["short_jump"], (-2000-self.policy.fee(F(3000), 2))/10000)

    def test_every_valid_combination_respects_available_cash(self):
        for name in po.MOST:
            for votes in range(6):
                p = po.Profile(name, True)
                d = po.decide(p, votes)
                for amount in (0, 1, 2000, 6000):
                    held_back = (p.most-d.target)*10000
                    room = po.swing_room(p, d, self.held, F(amount), self.policy)
                    self.assertTrue(0 <= room <= max(0, amount-held_back))

    def test_no_independent_interval_for_reused_lenders(self):
        row = dict(year=0, worst=0, up=None, core=[0], all=[0], strain=0, costs=0, months=[1, 1.1, 1.05])
        data = {(name, k): row for name in po.MOST for k in (*po.plans(name), "Lent")}
        out = StringIO()
        with redirect_stdout(out):
            po.show({"demo": [data, data]})
        lines = [s for s in out.getvalue().splitlines() if "against Lent" in s]
        self.assertEqual(len(lines), 3)
        for line in lines:
            self.assertNotIn("±", line)
            self.assertIn("descriptive only", line)

    def test_a_rule_that_never_moves_has_no_timing_here_either(self):
        """The control of T98 follows the candidate of this page, not the S21 plan of another file."""
        real = po.plans
        for brake in (None, lambda seen: [0.5]*len(seen)):
            with patch.object(po, "plans", lambda name: {**real(name), "Dynamic": oa.Plan(po.MOST[name], swing=False, brake=brake)}):
                got = po.one(("crash", 401, 252))[1]
            for name in po.MOST:
                self.assertEqual(got[name, "Dynamic"]["months"], got[name, "Lent"]["months"])
        got = po.one(("crash", 401, 252))[1]
        self.assertNotEqual(got["balanced", "Dynamic"]["months"], got["balanced", "Lent"]["months"])       # S21 itself does move.
