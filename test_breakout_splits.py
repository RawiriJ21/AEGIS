"""T114. Splits in the second breakout engine and its journal. Invented prices only."""
from dataclasses import replace
from datetime import date, timedelta
from fractions import Fraction
import io
import json
from contextlib import redirect_stdout
from random import Random
import unittest

import breakout_journal as bj
import breakout_lab as lab
import breakout_v2 as b2
from sessions import BUFFER, DAYS, close
import test_breakout_journal as other
from test_breakout_journal import AT, FIRST
from test_breakout_v2 import FLAT, N, broken, slow_signals, slow_trade, walk

F = Fraction


def table(splits, days):
    """Shares that one share of the first session has become, for each session."""
    out, now = [], F(1)
    for i in range(days):
        now *= splits.get(i, 1)
        out.append(now)
    return out


def seen_from(bars, count, day):
    """Every price in the dollars of `day`, one at a time."""
    return [b and tuple(F(x)*count[i]/count[day] for x in b) for i, b in enumerate(bars)]


def slow_at(bars, count, i, lookback):
    """The signal of one evening, from the last year alone, in the dollars of that evening."""
    first = max(0, i-max(lookback, 101))
    return slow_signals(seen_from(bars[first:i+1], count[first:i+1], i-first), lookback).get(i-first)


def traded(bars, splits):
    """Prices as they would have been printed. Every price must stay a whole number."""
    count = table(splits, len(bars))
    out = [b and tuple(F(x)/count[i] for x in b) for i, b in enumerate(bars)]
    assert all(x.denominator == 1 for b in out if b for x in b)
    return [b and tuple(int(x) for x in b) for b in out]


def rounded(bars, splits):
    count = table(splits, len(bars))
    return [b and tuple(max(1, round(F(x)/count[i])) for x in b) for i, b in enumerate(bars)]


class Engine(unittest.TestCase):
    def test_a_second_calculation_of_the_signals(self):
        r, total, after = Random(1), 0, 0
        for seed in range(8):
            splits = {r.randrange(1, 420): r.choice((F(2), F(3, 2), F(1, 10), F(21, 20), F(7))) for _ in range(2)}
            bars = rounded(walk(seed, 420, holes=0.002 if seed % 4 == 0 else 0), splits)
            count = table(splits, len(bars))
            for n in (20, N):
                got = b2.signals(bars, n, splits)
                for i in range(n, len(bars)):
                    want = slow_at(bars, count, i, n)
                    self.assertEqual(i in got, want is not None)
                    if want:
                        self.assertEqual(got[i][:3], want[:3])
                        self.assertAlmostEqual(float(got[i][3]), float(want[3]), 6)
                        total, after = total+1, after+(i > min(splits))
        self.assertGreater(total, 100)
        self.assertGreater(after, 50)

    def test_a_second_calculation_of_the_trades(self):
        r, crossed, short = Random(2), 0, 0
        for seed in range(24):
            rule = r.choice((b2.V2, replace(b2.V2, long_in=b2.STATES, short_in=b2.STATES), replace(b2.V2, width=3, short_in=b2.STATES, falling_width=2), replace(b2.OLD, entry="open"), replace(b2.OLD, entry="open", hold=30)))
            splits = {r.randrange(N, 520): r.choice((F(2), F(3, 2), F(1, 10), F(5, 4))) for _ in range(6)}
            bars = rounded(walk(300+seed, 520, r.choice((0.01, 0.02)), 0.002 if seed % 5 == 0 else 0, 700_000), splits)
            count, states = table(splits, len(bars)), [r.choice(b2.STATES)]*520
            for t in b2.replay(bars, states, rule, splits=splits):
                i = t["signal"]
                day = min(i+1, len(bars)-1)
                sign, *rest = slow_at(bars, count, i, rule.lookback)
                want = slow_trade(seen_from(bars, count, day), i, states, rule, {i: (sign, *(x*count[i]/count[day] for x in rest))})
                self.assertEqual(t["status"], want[0], (seed, t))
                if t["status"] != "trade":
                    continue
                self.assertEqual((t["entry"], t["exit"]), want[1:3])
                self.assertAlmostEqual(float(t["end"]), float(want[4]), 5)
                each = count[t["exit"]]/count[t["entry"]]
                sold = float(want[4]/each)
                paid = max(100, want[3]*0.0004)/2+want[3]*0.0003+float(each)*(max(100, sold*0.0004)/2+sold*0.0003)
                sign = 1 if t["side"] == "long" else -1
                paid += float(want[3])*0.03*t["days"]/252 if sign < 0 else 0
                self.assertAlmostEqual(t["net_bp"], 10000*(sign*(float(want[4])-float(want[3]))-paid)/float(want[3]), 5)
                crossed, short = crossed+(each != 1), short+(sign < 0)
        self.assertGreater(crossed, 12)
        self.assertGreater(short, 8)

    def test_a_split_is_no_gain_and_no_loss(self):
        """The same company with and without splits. At these prices a cent never decides."""
        found = 0
        for seed in range(12):
            bars = [tuple(60*(x//60) for x in b) for b in walk(500+seed, 520, 0.015, price=60_000_000)]
            for splits in ({300: F(2)}, {290: F(3), 330: F(2)}, {310: F(3, 2)}, {280: F(1, 10)}, {N: F(2)}, {N+1: F(5)}):
                a = b2.replay(bars, UP(bars), b2.V2)
                b = b2.replay(traded(bars, splits), UP(bars), b2.V2, splits=splits)
                self.assertEqual([(t["status"], t["signal"], t.get("entry"), t.get("exit"), t.get("reason")) for t in a], [(t["status"], t["signal"], t.get("entry"), t.get("exit"), t.get("reason")) for t in b])
                for x, y in zip(a, b):
                    if x["status"] == "trade":
                        self.assertAlmostEqual(x["net_bp"], y["net_bp"], 6)
                        self.assertAlmostEqual(x["r"], y["r"], 9)
                        found += 1
        self.assertGreater(found, 60)

    def test_without_the_ratio_the_stop_sells_at_a_price_that_means_nothing(self):
        """What the engine would believe if somebody only confirmed the move."""
        rows = broken(*[(1_010_000, 1_015_000, 1_008_000, 1_012_000)]*3, *[(505_000, 508_000, 503_000, 506_000)]*3)
        wrong = b2.replay(rows, UP(rows))[0]
        right = b2.replay(rows, UP(rows), splits={N+4: F(2)})[0]
        self.assertEqual((wrong["reason"], right["reason"]), ("gap through the stop", "end of data"))
        self.assertLess(wrong["net_bp"], -4900)
        self.assertGreater(right["net_bp"], 0)

    def test_a_split_on_the_last_day_of_a_trade(self):
        rows = broken(*[(1_010_000, 1_015_000, 1_008_000, 1_012_000)]*2, *[(505_000, 508_000, 503_000, 506_000)]*2)
        t = b2.replay(rows, UP(rows), replace(b2.V2, hold=3), splits={N+3: F(2)})[0]
        self.assertEqual((t["reason"], t["exit"], t["end"], t["gross_bp"]), ("time", N+3, 1_012_000, float(F(20_000_000, 1_010_000))))

    def test_two_shares_pay_two_cents(self):
        """At 6 and 3 dollars the spread is one cent a share."""
        rows = [tuple(x*6//100 for x in b) for b in broken(*[(1_010_000, 1_015_000, 1_008_000, 1_012_000)]*2)]
        rows += [tuple(x//2 for x in rows[-1])]
        t = b2.replay(rows, UP(rows), splits={len(rows)-1: F(2)})
        self.assertEqual([x["status"] for x in t], ["trade"])
        price, end = rows[N+1][0], 2*rows[-1][3]
        paid = F(100, 2)+F(price*3, 10000)+2*(F(100, 2)+F(rows[-1][3]*3, 10000))
        self.assertAlmostEqual(t[0]["net_bp"], float(10000*(end-price-paid)/price), 8)

    def test_a_later_split_changes_nothing_before_it(self):
        for seed in range(6):
            bars = walk(700+seed, 480, 0.015)
            i = 400
            later = bars[:i]+[tuple(max(1, x//3) for x in b) for b in bars[i:]]
            self.assertEqual({k: v for k, v in b2.signals(bars, N).items() if k < i}, {k: v for k, v in b2.signals(later, N, {i: F(3)}).items() if k < i})
            whole = lambda rows, **more: [t for t in b2.replay(rows, UP(rows), **more) if t["last"] < i and t["status"] == "trade"]
            self.assertEqual(whole(bars), whole(later, splits={i: F(3)}))

    def test_a_split_after_a_fall_does_not_hold_back_a_short(self):
        """And a real fall of 10% on the evening of the signal does, with or without a split."""
        rule = replace(b2.V2, long_in=(), short_in=b2.STATES)
        quiet = [FLAT]*N+[(995_000, 996_000, 990_000, 991_000), (990_000, 991_000, 985_000, 986_000)]
        self.assertEqual(b2.replay(quiet, UP(quiet), rule)[0]["status"], "trade")
        halves = quiet[:N]+[tuple(x//2 for x in b) for b in quiet[N:]]
        self.assertEqual(b2.replay(halves, UP(halves), rule, splits={N: F(2)})[0]["status"], "trade")
        fell = [FLAT]*N+[(995_000, 996_000, 899_000, 991_000), (990_000, 991_000, 985_000, 986_000)]
        for rows, splits in ((fell, {}), (fell[:N]+[tuple(x//2 for x in b) for b in fell[N:]], {N: F(2)}), (fell[:N+1]+[tuple(x//2 for x in fell[N+1])], {N+1: F(2)})):
            self.assertEqual(b2.replay(rows, UP(rows), rule, splits=splits)[0]["reason"], "short restricted")

    def test_what_cannot_be_worked_out_is_refused(self):
        rows = [FLAT]*300
        for bad in ({0: F(2)}, {300: F(2)}, {5: 2}, {5: F(1)}, {5: F(0)}, {5: F(-2)}, {True: F(2)}):
            with self.subTest(bad), self.assertRaisesRegex(ValueError, "split needs"):
                b2.replay(rows, UP(rows), splits=bad)
        rows = broken((1_010_000, 1_015_000, 1_000_000, 1_012_000))
        rows += [tuple(x//2 for x in rows[-1])]*2
        with self.assertRaisesRegex(ValueError, "next opening"):
            b2.replay(rows, UP(rows), replace(b2.V2, entry="retest"), splits={len(rows)-2: F(2)})

    def test_the_account_holds_more_shares_and_the_same_money(self):
        series = [[(100, 100, 100, 100)]*N+[(100, 100, 100, 100), (100, 110, 100, 110), (55, 60, 55, 60), (60, 60, 60, 60)]]
        t = dict(entry=N, exit=N+3, price=100, end=F(120), risk=10, side="long", gross_bp=2000.0, net_bp=1990.0)
        path, used = lab.account(series, [(0, t)], N+4, {0: {N+2: F(2)}})
        money = min(lab.RISK*100/10, lab.MOST)
        for got, want in zip(path[1:], (1, 1+money*0.1, 1+money*0.2, 1+money*0.199)):
            self.assertAlmostEqual(got, want, 12)
        self.assertAlmostEqual(used, (money+money*1.1/(1+money*0.1)+money*1.2/(1+money*0.2))/4, 12)


def UP(bars):
    return ["rising"]*len(bars)


class Saved(unittest.TestCase):
    """The four shares of the journal's own tests, that rise a little each day."""
    setUp, bar, warm, begin, tonight, what = (getattr(other.Evening, x) for x in ("setUp", "bar", "warm", "begin", "tonight", "what"))

    def split(self, n, new=2, old=1, **more):
        return {**dict(new=new, old=old, effective=str(DAYS[AT+n]), source="Notice of the company, invented", read=(close(DAYS[AT+n])+BUFFER).isoformat()), **more}

    def part(self, n, new=2, old=1):
        return tuple(x*old//new for x in self.bar(bj.WARM+n))

    def test_an_open_trade_goes_through_a_split(self):
        self.begin()
        for n in range(3):
            self.tonight(n)
        before = self.j.report()
        e = self.tonight(3, bars=dict(A=self.part(3)), splits=dict(A=self.split(3)))
        self.assertEqual((e["blind"], e["splits"]["A"]["new"]), ([], 2))
        self.assertEqual(self.what(e)["A"], "position open")
        self.tonight(4, bars=dict(A=self.part(4)))
        doc = self.j.report()
        self.assertEqual((doc["splits"], before["splits"]), (1, 0))
        for name in ("v2", "all"):
            a = doc["accounts"][name]
            self.assertEqual((a["complete"], a["trades"], a["open"], a["lost_sight"]), (True, 4, 4, []))
            self.assertGreater(a["value"], before["accounts"][name]["value"])
        self.assertIsNone(doc["until_the_gap"])
        json.dumps(doc)

    def test_the_account_is_that_of_the_same_company_without_a_split(self):
        values = []
        for split in (False, True):
            self.setUp()
            self.begin()
            for n in range(6):
                more = dict(bars=dict(A=self.part(n))) if split and n >= 3 else {}
                self.tonight(n, **more, **(dict(splits=dict(A=self.split(3))) if split and n == 3 else {}))
            values.append(self.j.report()["accounts"]["v2"]["value"])
        self.assertAlmostEqual(*values, 9)

    def test_what_was_saved_before_a_split_stays_true(self):
        self.begin()
        for n in range(2):
            self.tonight(n)
        old = bj.Seen(self.j.log.events()).signals()
        self.tonight(2, bars=dict(A=self.part(2, 3, 2)), splits=dict(A=self.split(2, 3, 2)))
        new = bj.Seen(self.j.log.events()).signals()
        self.assertEqual(old, {i: new[i] for i in old})
        a = next(s for s in new[bj.WARM+2] if s["share"] == "A")
        top = self.bar(bj.WARM+1)[1]
        self.assertEqual((a["close"], a["level"]), (self.part(2, 3, 2)[3], round(top*2/3, 4)))
        self.assertIsInstance(a["level"], float)

    def test_a_split_on_the_day_of_the_entry(self):
        self.begin()
        self.tonight(0)
        self.tonight(1, bars=dict(A=self.part(1)), splits=dict(A=self.split(1)))
        seen = bj.Seen(self.j.log.events())
        trades = {seen.names[n]: t for n, t in seen.trades(b2.V2) if "entry" in t}
        self.assertEqual({k: t["status"] for k, t in trades.items()}, dict.fromkeys("ABCD", "trade"))
        self.assertEqual(trades["A"]["price"], self.part(1)[0])
        self.assertAlmostEqual(trades["A"]["risk"]*2, trades["B"]["risk"], 0)
        self.assertEqual(self.j.report()["accounts"]["v2"]["trades"], 4)

    def test_a_split_that_the_prices_do_not_show(self):
        """The wrong day, or a source that has already adjusted its prices."""
        self.begin()
        for more in (dict(splits=dict(A=self.split(0, 5, 4))), dict(splits=dict(A=self.split(0, 21, 20)))):
            with self.subTest(more), self.assertRaisesRegex(ValueError, "do not show that split"):
                self.tonight(0, **more)
        with self.assertRaisesRegex(ValueError, "moved by more than 35%"):
            self.tonight(0, splits=dict(A=self.split(0)))
        with self.assertRaisesRegex(ValueError, "moved by more than 35%"):          # Two for one is not three for one.
            self.tonight(0, bars=dict(A=self.part(0)), splits=dict(A=self.split(0, 3)))
        self.tonight(0, bars=dict(A=self.part(0, 5, 4)), splits=dict(A=self.split(0, 5, 4)))

    def test_a_split_on_a_day_of_a_large_move_needs_a_second_word(self):
        self.begin()
        fell = tuple(x//4 for x in self.bar(bj.WARM))
        more = dict(bars=dict(A=fell), splits=dict(A=self.split(0)))
        with self.assertRaisesRegex(ValueError, "moved by more than 35%"):
            self.tonight(0, **more)
        self.assertEqual(self.tonight(0, **more, confirmed=dict(A="Second source, invented"))["bars"]["A"], list(fell))

    def test_the_evidence_is_whole_and_of_that_day(self):
        self.begin()
        half = dict(bars=dict(A=self.part(0)))
        later = (close(FIRST)+BUFFER+timedelta(minutes=6)).isoformat()
        for bad in (dict(new=2, old=1), {**self.split(0), "note": "x"}, self.split(0, 0), self.split(0, 2, 2), self.split(0, 2.0), self.split(0, True, 2), self.split(0, 20000), self.split(0, source=" "),
                    self.split(0, read="yesterday"), self.split(0, read=later), self.split(0, effective=str(DAYS[AT+1])), self.split(0, effective=str(DAYS[AT-1])), "2:1"):
            with self.subTest(bad), self.assertRaises(ValueError):
                self.tonight(0, **half, splits=dict(A=bad))
        with self.assertRaisesRegex(ValueError, "two different whole numbers"):
            self.tonight(0, splits=dict(A=self.split(0, 2, 2)))
        with self.assertRaisesRegex(ValueError, "belong to one share"):
            self.tonight(0, splits=dict(Z=self.split(0)))
        with self.assertRaisesRegex(ValueError, "belong to one share"):
            self.tonight(0, **half, splits=dict(A=self.split(0)), breaks=dict(A="invented"))
        self.assertEqual(len(self.j.log.events()), 1)

    def test_a_split_on_a_day_without_a_price(self):
        """The year starts again after the gap, and the next price is still compared in the right shares."""
        self.begin()
        self.tonight(0, bars=dict(A=None), splits=dict(A=self.split(0)))
        with self.assertRaisesRegex(ValueError, "moved by more than 35%"):
            self.tonight(1)
        self.assertEqual(self.tonight(1, bars=dict(A=self.part(1)))["blind"], ["A"])

    def test_a_split_on_an_evening_that_was_saved_late(self):
        self.begin()
        self.tonight(0)
        self.tonight(1)
        self.tonight(2, "late", reason="The computer was off", wait=timedelta(hours=20), bars=dict(A=self.part(2)), splits=dict(A=self.split(2)))
        self.tonight(3, bars=dict(A=self.part(3)))
        doc = self.j.report()["accounts"]["v2"]
        self.assertEqual((doc["complete"], doc["trades"]), (True, 4))

    def test_a_split_in_the_year_before(self):
        bars, day = self.warm(), DAYS[AT-bj.WARM+100]
        bars["A"] = [tuple(2*x for x in b) if i < 100 else b for i, b in enumerate(bars["A"])]
        given = self.split(0, effective=str(day), read=(self.now-timedelta(hours=1)).isoformat())
        with self.assertRaisesRegex(ValueError, "A has a move"):
            self.begin(bars=bars)
        for bad in ([given, given], [given, {**given, "effective": str(DAYS[AT-bj.WARM])}], [given, {**given, "effective": str(FIRST)}], [given, {**given, "effective": "2026-12-25"}]):
            with self.subTest(bad), self.assertRaisesRegex(ValueError, "own session in the year before"):
                self.begin(bars=bars, splits=dict(A=bad))
        with self.assertRaisesRegex(ValueError, "in the future"):
            self.begin(bars=bars, splits=dict(A=[{**given, "read": (self.now+timedelta(hours=1)).isoformat()}]))
        with self.assertRaisesRegex(ValueError, "belong to one share"):
            self.begin(bars=bars, splits=dict(Z=[given]))
        with self.assertRaisesRegex(ValueError, "do not show that split|A has a move"):
            self.begin(splits=dict(A=[given]))
        self.begin(bars=bars, splits=dict(A=[given]))
        e = self.tonight(0)
        same = {s["share"]: (s["what"], s["level"], s["calm"]) for s in e["signals"]}
        self.assertEqual((e["blind"], same["A"][0], float(same["A"][1])), ([], "eligible", float(same["B"][1])))
        self.assertEqual(same["A"], same["B"])


class Market(unittest.TestCase):
    def test_a_year_with_splits_gives_the_year_without(self):
        """A whole invented market, saved evening by evening in memory, once as it is and once with a split in every third share."""
        first, sessions, shares = DAYS.index(date(2027, 5, 4)), 150, 12
        series, market, _ = lab.invented("late buyers", 5, shares, 4)
        series = [[tuple(600*max(1, x//6) for x in b) for b in rows] for rows in series]          # A hundred times the price, so that no cent decides.
        skip, r, docs = 252, Random(9), []
        turns = {n: {skip+bj.WARM+r.randrange(sessions): F(*r.choice(((2, 1), (3, 1), (3, 2))))} for n in range(0, shares, 3)}
        turns[1] = {skip+100: F(2)}
        for given in ({}, turns):
            rows = [traded(s, given.get(n, {})) for n, s in enumerate(series)]
            names, level = [f"S{n:02}" for n in range(shares)], [round(1000*m) for m in market]
            word = lambda n, i, each: dict(new=each.numerator, old=each.denominator, effective=str(DAYS[first-skip-bj.WARM+i]), source="invented", read=(close(DAYS[first-1])+BUFFER if i < skip+bj.WARM else close(DAYS[first-skip-bj.WARM+i])+BUFFER).isoformat())
            events, everyone = [], dict.fromkeys(names, "invented")
            memory = bj.Journal.__new__(bj.Journal)
            memory.log = type("Memory", (), dict(append=lambda self, make, **more: events.append(json.loads(json.dumps(make(events, memory.now)))) or events[-1]))()
            memory.now = close(DAYS[first])-timedelta(hours=5)
            memory.begin(DAYS[first], {k: rows[n][skip:skip+bj.WARM] for n, k in enumerate(names)}, level[skip:skip+bj.WARM], "invented", everyone,
                         {names[n]: [word(n, i, each) for i, each in s.items() if i < skip+bj.WARM] for n, s in given.items()})
            for j in range(sessions):
                i, day = skip+bj.WARM+j, DAYS[first+j]
                memory.now = close(day)+BUFFER+timedelta(minutes=5)
                memory.evening(day, {k: rows[n][i] for n, k in enumerate(names)}, level[i], "invented", memory.now.isoformat(), confirmed=everyone, splits={names[n]: word(n, i, s[i]) for n, s in given.items() if i in s})
            docs.append(bj.report(events))
        a, b = docs
        self.assertEqual((a["signals"], a["splits"], b["splits"]), (b["signals"], 0, 4))
        self.assertGreater(a["accounts"]["v2"]["trades"], 5)
        for name in ("v2", "all"):
            self.assertTrue(b["accounts"][name]["complete"])
            self.assertEqual(a["accounts"][name]["trades"], b["accounts"][name]["trades"])
            self.assertAlmostEqual(a["accounts"][name]["value"], b["accounts"][name]["value"], 6)
        with redirect_stdout(io.StringIO()) as said:
            bj.show(b)
        self.assertIn("4 splits carried", said.getvalue())


if __name__ == "__main__":
    unittest.main()
