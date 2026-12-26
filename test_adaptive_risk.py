"""Synthetic boundaries and exhaustive integer checks for adaptive_risk."""
from dataclasses import replace
from datetime import date
from fractions import Fraction as F
from random import Random
import unittest

import adaptive_risk as ar

P = ar.preset("balanced")
S = ar.Setup("one", "issuer", "sector", 100, 100, 95, 10**7, 80, "rising", 180, 2000)
B = ar.Budget(10000, 10000)


def size(s=S, b=B, p=P, peak=10000, **more):
    return ar.reserve(p, b, s, peak=peak, **more)[0]


class Engine(unittest.TestCase):
    def test_hand_examples(self):
        self.assertEqual((size()["shares"], size()["planned"]), (9, F("46.755")))
        self.assertEqual(size(replace(S, stop=98))["shares"], 10)
        self.assertEqual(size(replace(S, stop=F("99.5")))["shares"], 0)
        self.assertEqual(size(p=replace(P, minimum=1))["shares"], 8)
        for n, group, wanted in [(22,"sector",3),(32,"other",7)]:
            lots = tuple(ar.Lot(str(i),group+str(i) if group=="other" else group,1,100,99) for i in range(n))
            self.assertEqual(size(b=ar.Budget(10000,10000-n*100,lots))["shares"], wanted)

    def test_nonmonotone_fee_floor(self):
        p = replace(P, minimum=1, spread=0, slippage=0)
        s = replace(S, stop=98)
        self.assertEqual(size(s, p=p, ceiling=5)["shares"], 0)
        self.assertEqual(size(s, p=p, ceiling=6)["shares"], 6)
        self.assertEqual(size(replace(s,low=99), p=p)["shares"], 0)

    def test_whole_account(self):
        a, after = ar.reserve(P,B,S,peak=10000)
        self.assertEqual(after.cash, B.cash)
        self.assertEqual(size(b=after)["shares"],0)
        self.assertEqual(a["after"]["reserved_cash"], F("901.755"))
        self.assertEqual(size(b=replace(B,cash=100))["shares"],0)
        self.assertEqual(size(replace(S, volume=100000))["shares"],1)
        self.assertEqual(size(replace(S, volume=99999))["shares"],0)
        self.assertEqual(size(b=replace(B,pauses=("weekly",)))["state"],"paused")
        self.assertEqual(size(replace(S,volume=None))["state"],"blocked")
        self.assertEqual(size(b=replace(B,lots=(ar.Lot("x","s",1,99,100),)))["state"],"blocked")

    def test_aggregate_equality(self):
        p = replace(P,spread=0,slippage=0)
        lots = tuple(ar.Lot(str(i),str(i),10,100,95) for i in range(3))
        r = size(b=ar.Budget(10000,7000,lots), p=p)
        self.assertEqual(r["shares"],10)
        self.assertEqual(r["after"]["risk"],200)
        self.assertEqual(r["after"]["shock"],800)
        self.assertIn("aggregate",r["reasons"])

    def test_evidence_cannot_raise_maximum(self):
        d = ar.preset("dynamic")
        r = size(p=d,evidence=(10,)*100)
        self.assertLessEqual(r["budget"],50)
        self.assertEqual(r["budget"],size(p=d)["budget"])
        self.assertLess(size(p=d,evidence=(-1,)*8)["budget"],r["budget"])
        self.assertLess(size(replace(S,vol_bp=800),p=d)["budget"],r["budget"])
        self.assertEqual(size(p=d,peak=12000)["shares"],0)
        self.assertLess(size(replace(S,regime="falling"),p=d)["budget"],r["budget"])

    def test_exact_inputs_and_versioning(self):
        for change in [dict(caps=(1,)),dict(caps=(100,)+P.caps[1:]),dict(scale=2),
                       dict(slippage=None),dict(minimum=-1),dict(scale=0.2)]:
            with self.assertRaises(ValueError):
                replace(P,**change)
        self.assertNotEqual(P.identity,replace(P,minimum=1).identity)
        self.assertNotEqual(P.identity,replace(P,method="adaptive").identity)
        for change in [dict(low=90),dict(volume=-1),dict(score=True),dict(sector=" ")]:
            with self.assertRaises(ValueError):
                replace(S,**change)

    def test_oracle(self):
        # Independent search. Integer cents, exact ticket minima, no production sizing helpers.
        rng = Random(2695)
        for _ in range(240):
            profile = rng.choice(tuple(ar.CAPS))
            minimum = rng.choice([0, 1, 3])
            p = ar.preset(profile,"fixed",minimum=minimum)
            price = rng.randint(25,200)
            stop = price-rng.randint(1,14)
            cash = rng.randint(100,1600)
            vol = rng.randint(0,2_000_000)
            trade, _, name, *_ = ar.CAPS[profile]
            def valid(q):
                value = price*q
                fees = F(value+q*stop,1000)+4*minimum
                loss = q*(price-stop)
                return (value <= name and loss+fees <= trade and value+fees <= cash
                        and value*1000 <= vol and loss >= 3*fees)
            expected = max([0]+[q for q in range(1, 61) if valid(q)])
            s = replace(S, low=price, high=price, stop=stop, volume=vol)
            self.assertEqual(size(s,replace(B,cash=cash),p)["shares"], expected)


class Pauses(unittest.TestCase):
    def test_friday_to_monday(self):
        fri, mon = date(2025,2,7), date(2025,2,10)
        x = ar.Circuit.start(10000).mark(P,fri,"open",9800)
        self.assertEqual(x.reasons(),("daily",))
        self.assertTrue(x.mark(P,fri,"close",10000).daily)
        x = x.mark(P,fri,"close",9600)
        self.assertEqual(set(x.reasons()),{"weekly","daily"})
        self.assertFalse(x.mark(P,mon,"open",9600).reasons())
        x = x.mark(P,mon,"open",9000).mark(P,mon,"close",10200)
        self.assertIn("drawdown",x.reasons())
        self.assertEqual(x.peak,10200)
        self.assertIn("drawdown",x.mark(P,date(2025,2,11),"open",10300).reasons())

    def test_week_anchor_and_calendar(self):
        day = date(2025,2,10)
        x = ar.Circuit.start(10000).mark(P,day,"open",10000).mark(P,day,"close",9700)
        with self.assertRaises(ValueError):
            x.mark(P,date(2025,2,12),"open",9600)
        y = x.mark(P,date(2025,2,11),"open",9600)
        self.assertEqual(y.reasons(),("weekly",))
        with self.assertRaises(ValueError):
            y.mark(P,date(2025,2,11),"open",9600)

    def test_drift_elsewhere_and_no_unlock_by_switch(self):
        old = ar.Lot("other","different",11,100,99)
        self.assertIn("issuer drift", size(b=replace(B,lots=(old,)))["reasons"])
        x = ar.Circuit.start(10000).mark(P,date(2025,2,7),"open",9000)
        y = x.mark(ar.preset("aggressive"),date(2025,2,7),"close",9900)
        self.assertIn("drawdown",y.reasons())
