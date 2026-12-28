"""Generated controls for independent paper accounts. Never read a real journal."""
from dataclasses import replace
from datetime import timedelta
from fractions import Fraction as F
import unittest

from adaptive_risk import preset
from risk_rehearsal import Asset, Bar, Day, Signal, Tape, demo, replay
from risk_comparison import compare, compare_fills, metrics
import sessions

P = preset("balanced")
D = preset("dynamic")


def simple():
    rows = demo(8).days
    days = [Day(row.day,(Bar("a",100,101,99,100,100000),)) for row in rows]
    a = Asset("a","id","s",days[0].day,sessions.close(days[0].day),"known")
    signal = Signal("a1","a",sessions.close(days[60].day),100,100,95,105,2,100,"rising")
    days[60] = replace(days[60],signals=(signal,))
    days[62] = replace(days[62],bars=(Bar("a",100,106,99,105,100000),))
    return Tape("fake",(a,),tuple(days))


def change(tape,i,**edits):
    days = list(tape.days)
    days[i] = replace(days[i],**edits)
    return replace(tape,days=tuple(days))


class Accounts(unittest.TestCase):
    def test_hand_ledger(self):
        for costs in (1,2):
            book = replay(simple(),P,costs=costs)
            pnl = 45-costs*F(1845,2000)
            self.assertEqual(book["days"][-1]["nav"],10000+pnl)
            self.assertEqual(book["outcomes"]["a1"]["net"],pnl)
            self.assertEqual(book["days"][1]["stress"]["20"],F("180.72"))
            self.assertEqual(book["days"][2]["cash"],9100-costs*F(900,2000))
            self.assertEqual(book["days"][2]["settling"],945-costs*F(945,2000))
            self.assertEqual(metrics(book)["sessions"],8)
            self.assertIsNone(metrics(book)["daily_sharpe"])

    def test_gap_and_no_exit_selection(self):
        t = simple()
        gap = change(t,62,bars=(Bar("a",70,106,60,90,2000),))
        r = replay(gap,P)
        self.assertEqual(r["outcomes"]["a1"]["exit"],70)
        self.assertIn("daily",r["days"][2]["pauses"])
        ambiguous = change(t,62,bars=(Bar("a",100,106,94,100,2000),))
        with self.assertRaisesRegex(ValueError,"Both boundaries"):
            compare(ambiguous,P)
        with self.assertRaisesRegex(ValueError,"Unfinished"):
            replay(replace(t,days=t.days[:62]),P)

    def test_missing_prices_and_coverage(self):
        t = simple()
        bad = replace(t.days[62].bars[0],volume=0)
        for tape in (change(t,62,bars=(bad,)),change(t,62,bars=()),
                     replace(t,days=t.days[:62]+t.days[63:]),replace(t,source=""),
                     change(t,60,signals=t.days[60].signals*2)):
            with self.assertRaises(ValueError):
                replay(tape,P)

    def test_future_labels_or_signals(self):
        t = simple()
        a = t.assets[0]
        for label in (replace(a,effective=t.days[61].day),replace(a,available=sessions.close(t.days[61].day))):
            with self.assertRaises(ValueError):
                replay(replace(t,assets=(label,)),P)
        s = t.days[60].signals[0]
        for time in (s.decided+timedelta(days=1),s.decided-timedelta(seconds=1),s.decided.replace(tzinfo=None)):
            with self.assertRaises(ValueError):
                replay(change(t,60,signals=(replace(s,decided=time),)),P)

    def test_prefix_unchanged_and_restart(self):
        t = simple()
        a = replay(t,D)
        ref = a["days"][1]
        check = (ref["day"],ref["receipt"])
        other = change(t,62,bars=(Bar("a",99,101,98,100,100000),))
        b = replay(other,D,checkpoint=check)
        self.assertEqual(a["decisions"],b["decisions"])
        self.assertNotEqual(a["receipt"],b["receipt"])
        for alter in (dict(policy=P),dict(policy=D,costs=2),dict(policy=D,capital=9999)):
            with self.assertRaisesRegex(ValueError,"Receipt"):
                replay(t,checkpoint=check,**alter)
        with self.assertRaisesRegex(ValueError,"Receipt"):
            replay(replace(t,days=t.days[:-1]),D,checkpoint=(a["days"][-1]["day"],a["receipt"]))

    def test_order_and_unused_reservation(self):
        t = simple()
        b = replace(t.assets[0],security="b",issuer="B")
        s = replace(t.days[60].signals[0],security="b",key="b1")
        rows = tuple(replace(d,bars=d.bars+(replace(d.bars[0],security="b"),)) for d in t.days)
        t = replace(t,assets=t.assets+(b,),days=rows)
        t = change(t,61,bars=(Bar("a",103,103,100,101,2000),t.days[61].bars[1]))
        policy = replace(P,caps=(50,50)+P.caps[2:])
        for order in ((s,t.days[60].signals[0]),(t.days[60].signals[0],s)):
            r = replay(change(t,60,signals=order),policy)
            self.assertEqual(r["decisions"]["a1"]["status"],"no entry")
            self.assertEqual(r["decisions"]["b1"]["quantity"],0)
            self.assertIn("aggregate",r["decisions"]["b1"]["plan"]["reasons"])

    def test_issuer_group(self):
        t = demo()
        r = replay(t,P)
        self.assertTrue(any("issuer already held" in d["plan"]["reasons"] for d in r["decisions"].values()))
        with self.assertRaisesRegex(ValueError,"sector"):
            replay(replace(t,assets=(replace(t.assets[0],sector="Z"),)+t.assets[1:]),D)

    def test_idle(self):
        result = compare(change(simple(),60,signals=()),P)
        for case in result["cases"][1].values():
            self.assertEqual(case["metrics"]["net"],0)
            self.assertIsNone(case["matched"])

    def test_reduction_and_capital_reuse(self):
        t = demo()
        x = compare(t,D)
        self.assertIsNone(x["probability"])
        for level in (1,2):
            group = x["cases"][level]
            self.assertEqual(len(group),5)
            for case in group.values():
                r,m = case["difference"],case["metrics"]
                self.assertEqual(r["avoided"]-r["missed"]+r["added"],m["net"]-group["fixed"]["metrics"]["net"])
                self.assertEqual(sum(d["delta"] for d in r["by_regime"].values()),r["delta"])
                for d in case["account"]["decisions"].values():
                    self.assertLessEqual(d["quantity"],d["plan"]["shares"])
            self.assertGreater(group["adaptive"]["difference"]["missed"],0)
            self.assertGreater(group["adaptive"]["difference"]["avoided"],0)
            self.assertGreater(group["fixed"]["metrics"]["paused_days"],0)

    def test_missed_winner(self):
        t = simple()
        a = replay(t,P)
        b = replay(t,replace(P,scale=0))
        d = compare_fills(a,b)
        self.assertEqual(d["largest_missed"],F("44.0775"))
        self.assertEqual(d["pure_skip_delta"],-d["missed"])
        self.assertEqual(d["missed_count"],1)

    def test_both_accounts_refuse_one_share_probe_still_reports_missed_gain(self):
        t = simple()
        zero = replace(P,scale=0)
        result = compare(t,zero)["cases"][1]["adaptive"]
        self.assertEqual(result["difference"]["missed"],0)
        self.assertEqual(result["one_share_skips"]["missed"],F("4.8975"))
        unclear = change(t,62,bars=(Bar("a",100,106,94,100,2000),))
        probe = compare(unclear,zero)["cases"][1]["fixed"]["one_share_skips"]
        self.assertEqual(probe["unknown"],["a1"])
        self.assertIsNone(probe["delta"])

    def test_only_earlier_same_trend_exits_count(self):
        report = replay(demo(64),D)
        seen = 0
        for d in report["decisions"].values():
            days = {o["day"] for o in report["outcomes"].values()
                    if o["day"]<=d["day"] and o["regime"]==d["regime"]}
            self.assertEqual(len(d["evidence"]),min(len(days),20))
            if len(days)>=8 and sum(d["evidence"])<=0:
                seen += 1
                self.assertEqual(d["plan"]["factors"]["evidence"],F(1,4))
        self.assertGreater(seen,0)

    def test_no_short_or_unpriced_manual_override(self):
        t = simple()
        signal = t.days[60].signals[0]
        for bad in (replace(signal,stop=102),replace(signal,score=101),replace(signal,regime="unknown")):
            with self.assertRaises(ValueError):
                replay(change(t,60,signals=(bad,)),D)
