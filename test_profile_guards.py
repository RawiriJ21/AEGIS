"""T100. Design arithmetic only. No seeds, portfolio or trading link."""
from contextlib import redirect_stdout
from fractions import Fraction as F
from io import StringIO
import unittest

import adaptive_risk as risk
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
