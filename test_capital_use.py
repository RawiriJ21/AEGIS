"""The research account against the frozen one, and each restriction by hand."""
from contextlib import redirect_stdout
from dataclasses import replace
from fractions import Fraction as F
import io
import random
import unittest

import adaptive_risk as risk
from capital_scan import generated, scan
import capital_second as second
import capital_use as use
import risk_rehearsal as rr
import risk_second
import sessions
from test_risk_rehearsal import simple

P = risk.revised("balanced", carry_close=True)


class Same(unittest.TestCase):
    """With nothing lifted it is the frozen account."""
    def test_the_same_signals(self):
        for seed, market in ((3, "neutral"), (4, "down")):
            bars = generated(20, seed, settle=True, market=market)
            table = use.raw(bars, 20)
            for relax in (False, True):
                mine, fates = use.signals(bars, table, frozenset(["relative volume"] if relax else []))
                frozen = scan(bars, 20, settle=True, relax_volume=relax)
                self.assertEqual((mine.assets[0].security, [(d.day, d.bars, d.signals) for d in mine.days]), ("AAPL", [(d.day, d.bars, d.signals) for d in frozen.tape.days]))
                self.assertEqual(sum(fates.values()), 200)
                self.assertEqual(fates["passed"], sum(r["action"] == "enter" and r["side"] == "long" for c in frozen.census for r in c["rows"]))
                self.assertEqual(fates["place taken by an earlier plan"], sum(r["action"] == "occupied" for c in frozen.census for r in c["rows"]))

    def test_the_same_trades_and_money(self):
        trades = 0
        for seed in range(5):
            bars = generated(20, seed, settle=True)
            tape = use.signals(bars, use.raw(bars, 20), frozenset(["relative volume"]))[0]
            for policy, costs in ((P, 1), (replace(P, minimum=F(1), commission=3), 2), (replace(P, caps=(50, 200, 1000, 2500, 5, 10, 1000, 800)), 1)):
                got, want = use.account(tape, policy, costs=costs), second.trades(tape, policy, costs)
                self.assertEqual((got["trades"], got["net"], got["use"]), want)
                trades += len(want[0])
        self.assertGreater(trades, 20)

    def test_the_same_in_a_crowded_market(self):
        """Many setups at once, two shares of one company, gaps, days that touch both exits, and tight pauses."""
        trades = 0
        for seed in range(12):
            tape = risk_second.market(seed, count=30, drift=(-0.004, 0, 0.003)[seed % 3], gap=0.05, wild=0.012, rate=0.7, both=True)
            tight = replace(P, ambiguity=("stop", "target")[seed % 2], caps=(50, 200, 1000, 2500, *((200, 400), (10, 25), (40, 60))[seed % 3], 1000, 800), carry_close=seed % 4 > 0)
            got, want = use.account(tape, tight), second.trades(tape, tight)
            self.assertEqual((got["trades"], got["net"], got["use"]), want)
            trades += len(want[0])
        self.assertGreater(trades, 100)

    def test_the_same_sizes(self):
        r, seen = random.Random(1), 0
        for _ in range(400):
            equity = F(r.randrange(1000, 20000))
            lots, names = [], r.sample("abcdef", r.randrange(4))
            for k in names:
                mark = F(r.randrange(2000, 20000), 100)
                lots.append(risk.Lot(k, r.choice("xy"), r.randrange(1, 8), mark, mark*F(r.randrange(80, 99), 100), r.random() < 0.5))
            low = F(r.randrange(2000, 20000), 100)
            high, stop, volume = low*F(r.randrange(1000, 1030), 1000), low*F(r.randrange(900, 999), 1000), F(r.choice((10**5, 10**8)))
            policy, most = replace(P, minimum=r.choice((F(0), F(1)))), r.choice((None, 3))
            cash = equity*F(r.randrange(5, 100), 100)
            setup = risk.Setup("k", "new", "x", low, high, stop, volume, 80, "mixed")
            want, _ = risk.reserve(policy, risk.Budget(equity, cash, tuple(lots)), setup, peak=equity, ceiling=most)
            s = rr.Signal("k", "k", None, low, high, stop, high*2, 5, 80, "mixed")
            self.assertEqual(use.largest(policy, equity, cash, tuple(lots), s, "new", "x", volume, high, low, frozenset(), most)[0], want["shares"])
            seen += want["shares"] > 0
        self.assertGreater(seen, 100)


class Lifted(unittest.TestCase):
    def fates(self, **row):
        base = dict(security="AMD", failed=(), side="long", setup="pullback", gone=False, score=70, spare=5, enough=True)
        return lambda *lifted: use.judged(dict(base, **row), frozenset(lifted))[0]

    def test_a_filter_lifts_only_itself(self):
        both = self.fates(failed=("low relative volume", "price below minimum"))
        self.assertEqual([both(), both("relative volume"), both("price and turnover"), both("relative volume", "price and turnover")], ["filtered"]*3+["enter"])
        low = self.fates(score=56)
        self.assertEqual([low(), low("market points"), low("score and target"), low("relative volume")], ["abstain", "enter", "enter", "abstain"])
        poor = self.fates(enough=False)
        self.assertEqual([poor(), poor("market points"), poor("score and target")], ["abstain", "abstain", "enter"])
        everything = tuple(use.LIMITS)
        self.assertEqual([self.fates(setup="breakout_retest")(*everything), self.fates(gone=True)(*everything)], ["parked", "no setup"])     # Breakouts stay parked here too.

    def size(self, lifted=(), lots=(), low=F(99), stop=F(95), cash=F(10000), equity=F(10000), volume=F(10**9)):
        off = {x for k in lifted for x in use.MONEY[k]}
        s = rr.Signal("k", "k", None, low, F(100), stop, F(200), 5, 80, "mixed")
        return use.largest(P, equity, cash, lots, s, "new", "x", volume, F(100), low, off)

    def test_each_limit_of_the_money_by_hand(self):
        # Costs are 10 bp a side at double rates. Risk of one share at 100 with a stop at 95: 5 + 0.10 + 0.095 = 5.195, and 50 / 5.195 = 9.6.
        self.assertEqual(self.size(), (9, ["trade"]))
        self.assertEqual(self.size(["risk of a trade"]), (10, ["issuer"]))
        self.assertEqual(self.size(["risk of a trade", "company and sector"])[1], ["shock"])      # 800 / (20 + 0.10 + 0.08) = 39.6
        self.assertEqual(self.size(["risk of a trade", "company and sector"])[0], 39)
        self.assertEqual(self.size(["risk of a trade", "company and sector", "joint fall"])[0], 99)
        self.assertEqual(self.size(["risk of a trade", "company and sector", "joint fall", "cash"], volume=F(200_000)), (2, ["liquidity"]))
        self.assertEqual(self.size(cash=F(350)), (3, ["cash"]))
        self.assertEqual(self.size(["cash"], cash=F(350)), (9, ["trade"]))
        self.assertEqual(self.size(low=F(95)+F(1, 2)), (0, ["floor"]))                             # 0.50 to the stop is less than three times 0.19.
        self.assertEqual(self.size(["cost floor"], low=F(95)+F(1, 2)), (9, ["trade"]))
        full = (risk.Lot("other", "x", 24, F(100), F(99)),)
        self.assertEqual(self.size(lots=full), (1, ["sector"]))

    def tape(self, opening):
        t = simple()
        day = t.days[61]
        o = F(opening)
        b = day.bars[0]
        return replace(t, days=(*t.days[:61], replace(day, bars=(replace(b, opening=o, low=min(b.low, o), high=max(b.high, o)),)), *t.days[62:]))

    def test_the_zone(self):
        s = next(s for d in simple().days for s in d.signals)
        inside = use.account(simple(), P)
        self.assertEqual(inside["at"], {"entered": 1})
        above = self.tape(s.high+1)
        self.assertEqual(sum(use.account(above, P)["at"].values()), 1)
        self.assertEqual(use.account(above, P)["trades"], {})
        self.assertEqual(use.account(above, P, frozenset(["entry zone"]))["at"], {"entered": 1})
        self.assertEqual(use.account(self.tape(s.low-F(1, 2)), P)["at"], {"opened below the zone": 1})
        beyond = self.tape(s.target+1)
        self.assertEqual(use.account(beyond, P, frozenset(["entry zone"]))["trades"], {})             # Never above the target or below the stop.

    def test_money_from_a_sale_buys_nothing_that_evening(self):
        t = simple()                                         # a1 is sold on day 62. That evening another share is offered.
        other = replace(t.assets[0], security="b", issuer="id2")
        days = [replace(d, bars=(*d.bars, replace(t.days[0].bars[0], security="b"))) for d in t.days]
        s = next(s for d in t.days for s in d.signals)
        days[62] = replace(days[62], signals=(replace(s, key="b1", security="b", decided=sessions.close(days[62].day)),))
        got = use.account(replace(t, assets=(*t.assets, other), days=tuple(days)), P, frozenset(["risk of a trade", "company and sector", "joint fall"]))
        self.assertEqual({k: q for k, (q, _) in got["trades"].items()}, {"a1": 99})
        self.assertEqual(got["bound"], {"cash": 2})

    def test_a_pause_can_be_lifted(self):
        bars, found = generated(40, 4, settle=True, market="down"), []
        tight = replace(P, caps=(50, 200, 1000, 2500, 1, 2, 1000, 800))
        tape = use.signals(bars, use.raw(bars, 40), frozenset(["relative volume", "score and target"]))[0]
        for lifted in (frozenset(["entry zone"]), frozenset(["entry zone", "loss pause"])):
            found.append(len(use.account(tape, tight, lifted)["trades"]))
        self.assertLess(*found)


class Effect(unittest.TestCase):
    def test_avoided_missed_and_what_came_later(self):
        a = dict(trades={"loser": (2, F(-9)), "loser too": (2, F(-1)), "winner": (1, F(7)), "smaller": (4, F(8)), "same": (1, F(1))}, net=F(6))
        b = dict(trades={"smaller": (2, F(4)), "same": (1, F(1)), "later": (3, F(-2))}, net=F(3))
        self.assertEqual(use.compare(a, b), dict(avoided=10, missed=11, added=-2, effect=-3, skipped=3, later=1, resized=1, losers=2, winners=1))
        with self.assertRaisesRegex(ValueError, "Unexplained"):
            use.compare(a, dict(b, net=F(4)))

    def test_later_prices_change_no_earlier_row(self):
        bars = generated(12, 5)
        early = use.raw({k: v[:-4] for k, v in bars.items()}, 8)
        self.assertEqual(use.raw(bars, 12)[:8], early)

    def test_the_smaller_account_is_really_smaller(self):
        bars = generated(30, 5, settle=True)
        lifted = frozenset(["relative volume"])
        tape = use.signals(bars, use.raw(bars, 30), lifted)[0]
        full = use.account(tape, P, lifted)
        half = use.smaller(tape, P, lifted, full["use"]/2, 1)
        self.assertLess(abs(half["use"]-full["use"]/2), full["use"]/4)

    def test_the_page(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(use.main(["--seeds", "2", "--days", "20"]), 0)
        self.assertTrue(all(name in out.getvalue() for name in use.LIMITS))
        self.assertIn("no evidence of an edge", out.getvalue())


if __name__ == "__main__":
    unittest.main()
