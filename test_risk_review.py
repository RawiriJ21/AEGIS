"""Versioned T65 checks. Original R1 tests and the independent calculator stay unchanged."""
from dataclasses import replace
from fractions import Fraction as F
import unittest

import adaptive_risk as r
from risk_rehearsal import Bar, replay
from risk_review import report, nearest, refused
from test_risk_rehearsal import simple, change


def size(policy, setup, book=None, history=()):
    return r.reserve(policy,book or r.Budget(10000,10000),setup,
                     peak=max(10000,book.equity if book else 0),evidence=history)[0]


B = r.revised("balanced")
S = r.Setup("key","B","sector B",100,100,98,10**8,100,"rising",100,0)


class Review(unittest.TestCase):
    def test_other_exposures_keep_own_room(self):
        for mark,want in [(99,9),(100,9),(101,10)]:
            cash = F("8999.50")
            lot = r.Lot("A","sector A",10,mark,98)
            book = r.Budget(cash+10*mark,cash,(lot,))
            self.assertEqual(size(B,S,book)["shares"],want)
            self.assertFalse(size(B,replace(S,issuer="a"),book)["shares"])
            self.assertFalse(size(B,replace(S,issuer="Ａ"),book)["shares"])

    def test_case_and_overlap_keep_aggregate_checks(self):
        lots = tuple(r.Lot(str(i),"SECTOR  B",10,100,99) for i in range(3))
        book = r.Budget(10000,7000,lots)
        self.assertIn("sector",size(B,S,book)["reasons"])
        other = replace(S,sector="different")
        self.assertEqual(size(B,other,book)["shares"],9)
        self.assertFalse(size(B,other,replace(book,lots=lots+(r.Lot("x","z",10,100,99),)))["shares"])

    def test_placeholder_evidence_stops(self):
        for invalid in ("UNKNOWN","other","N/A","—","Unclassified","None"):
            with self.assertRaises(ValueError):
                size(B,replace(S,sector=invalid))
            with self.assertRaises(ValueError):
                size(B,replace(S,issuer=invalid))

    def test_losing_date_cannot_release_and_flat_does_not_help(self):
        policy = r.revised("dynamic","evidence")
        setup = replace(S,stop=95)
        prior = (-500,)+(21,)*19
        for extra in ((),(-1,),(-1,0),(-1,)*3):
            d = size(policy,setup,history=prior+extra)
            self.assertEqual((d["budget"],d["shares"]),(25,4))
        self.assertEqual(size(policy,setup,history=prior+(-1,1))["budget"],50)
        self.assertEqual(size(policy,setup,history=prior+(1,-1))["budget"],50)
        self.assertEqual(r.evidence_brake((-1,)*8+(1,)),F(1,4))

    def test_near_drawdown_explain_whole_share_floor(self):
        d = size(r.revised("dynamic","drawdown"),replace(S,stop=95),r.Budget(9050,9050))
        self.assertEqual(d["budget"],F("4.525"))
        self.assertIn("trade budget below one share",d["reasons"])

    def test_identity_and_legacy(self):
        self.assertNotEqual(B.identity,r.preset("balanced").identity)
        self.assertNotEqual(B.identity,replace(B,carry_close=True).identity)
        self.assertNotEqual(B.identity,replace(B,ambiguity="target").identity)
        with self.assertRaises(ValueError):
            replace(B,ambiguity="best")
        t = simple()
        with self.assertRaisesRegex(ValueError,"Receipt"):
            d = replay(t,r.preset("balanced"))["days"][0]
            replay(t,B,checkpoint=(d["day"],d["receipt"]))

    def test_ambiguity_is_paired_everywhere(self):
        t = change(simple(),62,bars=(Bar("a",100,106,94,100,2000),))
        result = report(t,B,grid=(0,1))
        for end,cases in result["scenarios"].items():
            for methods in cases.values():
                for item in methods.values():
                    self.assertEqual(item["metrics"]["ambiguous_fills"],1)
                    out = item["account"]["outcomes"]["a1"]
                    self.assertEqual(out["exit"],95 if end=="stop" else 105)
        with self.assertRaises(ValueError):
            report(change(t,62,bars=()),B,grid=(0,1))

    def test_ticket_sign_at_planned_size(self):
        t = simple()
        signal = replace(t.days[60].signals[0],target=101)
        t = change(t,60,signals=(signal,))
        p = replace(B,minimum=1)
        account = replay(t,replace(p,scale=0),100000)
        result = refused(t,p,1,account)
        self.assertLess(1-p.fee(100)-p.fee(101),0)
        self.assertGreater(result["rows"][0]["net_r"],0)
        self.assertEqual(result["missed_count"],1)
        self.assertEqual(result["avoided_count"],0)

    def test_no_hypothetical_size_no_estimate(self):
        t = simple()
        account = replay(t,B,10)
        result = refused(t,B,1,account)
        self.assertIn("a1",result["unknown"])
        self.assertIsNone(result["delta_r"])

    def test_optional_open_after_close_pause(self):
        t = simple()
        s = t.days[60].signals[0]
        t = change(t,62,bars=(Bar("a",70,101,60,90,2000),),
                   signals=(replace(s,key="again",decided=s.decided+(t.days[62].day-t.days[60].day)),))
        off = replay(t,B)
        on = replay(t,replace(B,carry_close=True))
        self.assertIn("daily",off["days"][2]["close_hits"])
        self.assertEqual(off["decisions"]["again"]["status"],"entered")
        self.assertEqual(on["days"][3]["paused_candidates"],["again"])
        self.assertFalse(on["days"][4]["next_reservation_pauses"])

    def test_control_can_be_nonmonotone(self):
        data = {0:{"mean_exposure":0},F(1,2):{"mean_exposure":F(3,10)},1:{"mean_exposure":F(1,10)}}
        self.assertEqual(nearest(data,F(29,100))[0],F(1,2))
        self.assertEqual(nearest(data,F(1,5))[0],F(1,2))
