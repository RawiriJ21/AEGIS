"""T70–72. Hand calculations and adverse inputs for the independent checker."""
from dataclasses import replace
from fractions import Fraction as F
import unittest
from unittest.mock import patch

import adaptive_risk as risk
import capital_second as check
from capital_scan import generated, scan
import risk_rehearsal as rr
from test_risk_rehearsal import simple

P = risk.revised("balanced",carry_close=True)


class Integrity(unittest.TestCase):
    def test_minimum_on_each_ticket(self):
        for times in (1,2):
            actual, net, _ = check.trades(simple(),replace(P,minimum=F(1)),times)
            # Eight shares at 100, exit 105. Two dollar minimums plus 5 bp each side.
            expected = 40-times*F("2.82")
            self.assertEqual(actual,{"a1":(8,expected)})
            self.assertEqual(net,expected)

    def test_mixed_commission_threshold(self):
        # One side below a dollar, the other above.
        p = replace(P,commission=12,minimum=F(1))
        actual,net,_ = check.trades(simple(),p)
        self.assertEqual(actual["a1"],(8,40-F("0.82")-1-F("1.008")))
        self.assertEqual(net,actual["a1"][1])

    def test_same_quantity_is_not_an_explanation(self):
        with self.assertRaisesRegex(ValueError,"Equal quantities"):
            check.split({"x":(2,11)},{"x":(2,10)})

    def test_omitted_winner_new_loss_partial_reduction(self):
        actual = check.split({"A":(5,-11),"B":(4,8)},{"A":(2,-5),"C":(8,-6)})
        self.assertEqual(actual,dict(avoided=6,missed=8,added=-6))

    def test_smaller_cannot_exceed_initial_scale_or_hide_bad_match(self):
        p = replace(P,scale=F(1,2))
        best = check.nearest(simple(),p,F(1,2))
        self.assertLessEqual(best["scale"],p.scale)
        self.assertFalse(best["comparable"])
        self.assertEqual(best["gap"],F(1,2)-best["actual"])
        self.assertFalse(check.nearest(simple(),p,0)["comparable"])

    def test_tie_uses_lower_scale_even_when_larger_wins(self):
        with patch.object(check,"trades",side_effect=lambda t,p,c: ({},p.scale,p.scale)):
            match = check.nearest(None,P,F(21,40))
            self.assertEqual(match["scale"],F(1,2))
            self.assertTrue(match["comparable"])

    def test_two_flat_histories_give_unknown_correlation(self):
        t = simple()
        other = replace(t.assets[0],security="b",issuer="id2")
        days = tuple(replace(d,bars=d.bars+(replace(d.bars[0],security="b"),),
                             signals=d.signals+tuple(replace(s,key="b1",security="b") for s in d.signals))
                     for d in t.days)
        tape = replace(t,assets=(*t.assets,other),days=days)
        p = risk.revised("dynamic",carry_close=True)
        actual,net,_ = check.trades(tape,p)
        book = rr.replay(tape,p)
        self.assertEqual(set(actual),{"a1","b1"})
        self.assertEqual(net,book["days"][-1]["nav"]-10000)
        self.assertIsNone(book["decisions"]["b1"]["inputs"]["correlation_bp"])

    def test_boundary_applies_to_exit_only_sessions(self):
        for column, factor in ((2,5),(3,3)):
            prices = generated(1,settle=True)
            prices["AMD"][-2][4] = 100*(prices["AMD"][-2][4]//100)
            prev = prices["AMD"][-2][4]
            prices["AMD"][-2][3] = min(prices["AMD"][-2][3],prev)
            prices["AMD"][-1][column] = prev*factor//4
            scan(prices,1)
            with self.assertRaisesRegex(ValueError,"Unresolved large move for AMD"):
                scan(prices,1,settle=True)
