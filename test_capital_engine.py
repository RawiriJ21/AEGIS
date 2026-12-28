"""Causal checks and independent dollar examples for the single account."""
from dataclasses import replace
from fractions import Fraction as F
import unittest

import adaptive_risk as risk
import capital_audit as audit
import capital_engine as engine
from capital_scan import generated, scan, NAMES
import risk_rehearsal as rr
from test_risk_rehearsal import simple

P = risk.revised("balanced",carry_close=True)


class SingleAccount(unittest.TestCase):
    def test_open_is_never_required_for_a_close(self):
        tape = simple()
        first = replace(tape,days=tape.days[:61])
        now = rr.at_close(first,P)
        self.assertEqual(now["decisions"]["a1"]["status"],"pending")
        self.assertEqual(now["receipt"],rr.replay(tape,P)["days"][0]["receipt"])
        with self.assertRaises(ValueError):
            rr.replay(first,P)
        with self.assertRaises(ValueError):
            rr.at_close(first,risk.preset("balanced"))

    def test_open_position_and_sale_reconcile(self):
        tape = simple()
        first = rr.at_close(replace(tape,days=tape.days[:62]),P)
        self.assertEqual(first["holdings"][0]["remaining"],1)
        self.assertEqual(first["latest"]["nav"],10000-F(9,20))
        self.assertEqual(first["realised"],0)
        end = rr.at_close(replace(tape,days=tape.days[:63]),P)
        self.assertEqual(end["latest"]["settling"],945-F(945,2000))
        self.assertEqual(end["commitments"].cash,9100-F(9,20))
        self.assertEqual(end["realised"],45-F(1845,2000))

    def test_dated_census_and_untouched_cash(self):
        b = engine.decision(scan(generated(1),1),P)
        self.assertEqual(b["decision"],"stay in cash")
        self.assertEqual(b["cash"],10000)
        self.assertFalse(b["orders_enabled"])
        self.assertIsNone(b["probability"])
        self.assertEqual([r["security"] for r in b["rows"]],list(NAMES))

    def test_three_proposals_share_one_budget(self):
        b = engine.decision(scan(generated(5),5),P)
        offers = [r for r in b["rows"] if r.get("shares")]
        self.assertEqual([r["shares"] for r in offers],[4,4,10])
        committed = b["if_all_fill"]
        gross = sum(r["shares"]*r["high"] for r in offers)
        self.assertEqual(sum(committed["sectors"].values()),gross)
        self.assertEqual(sum(committed["issuers"].values()),gross)
        stops = sum(r["shares"]*r["stop"] for r in offers)
        self.assertEqual(committed["free_cash"],10000-gross-(gross+stops)/1000)
        self.assertEqual(committed["risk"],gross-stops+(gross+stops)/1000)
        self.assertEqual(b["current"]["risk"],0)

    def test_minimums_are_paid_twice(self):
        sig = simple().days[60].signals[0]
        pay = engine.economics(replace(P,minimum=F(1)),sig,1)[2]["high"]
        self.assertEqual(pay["stop_loss"],9+F(195,1000))
        self.assertEqual(pay["target_gain"],1-F(205,1000))
        bad = engine.economics(replace(P,minimum=F(2)),sig,1)[2]["high"]
        self.assertIsNone(bad["binary_break_even"])

    def test_commitment_is_not_a_fill(self):
        b = engine.decision(scan(generated(6),6),P)
        self.assertEqual([v["security"] for v in b["positions"]],["AMD"])
        self.assertEqual(b["opening_outcomes"]["no entry"],2)
        self.assertEqual(b["positions"][0]["remaining"],4)
        self.assertIn("Hold AMD",engine.render(b))

    def test_prefix_frozen_before_bad_future(self):
        prices = generated(6)
        prices["AMD"][-1][4] = 0
        self.assertEqual(engine.decision(scan(prices,5),P),engine.decision(scan(generated(5),5),P))
        with self.assertRaisesRegex(ValueError,"OHLCV"):
            scan(prices,6)

    def test_hidden_history_is_bound_even_if_the_decision_is_identical(self):
        prices = generated(1)
        before = engine.decision(scan(prices,1),P)
        prices["LMT"][0][-1] += 1
        after = engine.decision(scan(prices,1),P)
        self.assertEqual(before["rows"],after["rows"])
        self.assertNotEqual(before["receipt"],after["receipt"])

    def test_no_incomplete_or_suspect_roster(self):
        for which in ("gap","price","date"):
            prices = generated(1)
            if which=="gap":
                del prices["AAPL"]
            elif which=="price":
                prices["JPM"][-1][1:5] = [100]*4
            else:
                prices["AMD"][-1][0] = prices["AMD"][-2][0]
            with self.assertRaises(ValueError):
                scan(prices,1)

    def test_ambiguous_exit_blocks_a_new_decision(self):
        prices = generated(6)
        prices["AMD"][-1][2:4] = [22400,20700]
        b = engine.decision(scan(prices,6),P)
        self.assertEqual(b["decision"],"withheld")
        self.assertNotIn("rows",b)
        low,high = b["scenarios"]
        self.assertLess(low["realised"],0)
        self.assertGreater(high["realised"],0)
        self.assertNotIn("reserve",engine.render(b))

    def test_inadequate_cash(self):
        b = engine.decision(scan(generated(5),5),P,10)
        self.assertEqual(b["decision"],"stay in cash")
        self.assertEqual(b["reasons"]["no capacity"],3)

    def test_control_never_feeds_a_reservation(self):
        with self.assertRaisesRegex(ValueError,"Controls"):
            engine.decision(scan(generated(2),2,relax_volume=True),P)
        with self.assertRaisesRegex(ValueError,"observation"):
            engine.decision(scan(generated(2,settle=True),2,settle=True),P)

    def test_empty_control_is_uninformative(self):
        report = audit.audit(generated(1,settle=True),1,P,10000)
        self.assertFalse(any(r["effect"]["informative"] for r in report["comparisons"]))
        self.assertIn("no changed fills",audit.summary(report))

    def test_two_directions_of_exposure(self):
        def fixture(pnl):
            return dict(capital=100,costs=1,days=[dict(day=1,nav=100+sum(pnl.values()))],
                        decisions={k:dict(security=k,day=1,regime="mixed") for k in pnl},
                        outcomes={k:dict(net=v,shares=1) for k,v in pnl.items()})
        before,after = fixture({"x":-13,"y":8}),fixture({"z":-7})
        t = audit.contrast(before,after)
        self.assertEqual((t["avoided"],t["missed"],t["added"],t["delta"]),(13,8,-7,-2))
        after["days"][0]["nav"] += 1
        with self.assertRaisesRegex(ValueError,"Unexplained"):
            audit.contrast(before,after)

    def test_falling_pause_measures_both_sides(self):
        report = audit.audit(generated(40,market="down",settle=True),40,
                             risk.revised("dynamic",carry_close=True),10000)
        self.assertEqual(report["regimes"],{"falling":40})
        self.assertEqual(len(report["comparisons"]),16)
        for pair in report["comparisons"]:
            if pair["control"]=="pause falling":
                self.assertEqual(pair["reference"]["fills"],0)
                t = pair["effect"]
                self.assertGreater(t["avoided"],0)
                self.assertGreater(t["missed"],0)
                self.assertEqual(t["delta"],-pair["selected"]["net"])
