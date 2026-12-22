"""Independent reconciliation of regimes.report. Generated bars only, no provider or snapshot.

Expected values come from Decimal arithmetic on literal prices, or from the exact Fraction
replay at the bottom. Neither calls the functions under test.
"""
from collections import defaultdict
from datetime import date
from decimal import Decimal as D
from fractions import Fraction as F
from math import exp
import random
import unittest
from unittest.mock import patch

from aegis import Bar
import pair_study as ps
import pairs
import regimes
import sessions


class Data(dict):
    def __init__(self, series):
        super().__init__(started="2026-02-01T00:00:00+00:00")
        self.series = series


def calendar(first, last):
    return [d for d in sessions.DAYS if date.fromisoformat(first) <= d <= date.fromisoformat(last)]


def make(day, opening, close):
    return Bar(day, opening, max(opening, close), min(opening, close), close, 1000)


def run(series, *years):
    """The final grouped report for a small universe, with no pairs to fit."""
    with patch.multiple(pairs, PAIRS=(), YEARS=years, SYMBOLS=list(series)):
        return regimes.report(1, Data(series))


def hand(side, entry, last, days, times=1):
    """Net bp from first principles. 5 bp per side on value, then annual carry on entry value."""
    entry, last = D(entry), D(last)
    gross = (last-entry if side == "long" else entry-last)*10000/entry
    cost = 5*(entry+last)/entry + (500 if side == "long" else 300)*D(days)/365
    return gross-times*cost


class World:
    """Flat stocks and an SPY that loses one cent per close, so every tested close is falling."""

    def __init__(self, first, last, *names):
        self.days = calendar(first, last)
        self.closes = {"SPY": {d: 40000-i for i, d in enumerate(self.days)}}
        for name in names:
            self.closes[name] = dict.fromkeys(self.days, 10000)
        self.opens = {name: {} for name in self.closes}
        self.missing = set()

    def set(self, name, day, *, opening=None, close=None):
        day = date.fromisoformat(day)
        if opening is not None:
            self.opens[name][day] = opening
        if close is not None:
            self.closes[name][day] = close

    def series(self):
        return {name: [make(d, self.opens[name].get(d, c), c) for d, c in rows.items()
                       if (name, str(d)) not in self.missing] for name, rows in self.closes.items()}


class Reconcile(unittest.TestCase):
    def near(self, actual, expected):
        self.assertAlmostEqual(actual, float(expected), places=6)

    def test_handoff_arithmetic(self):
        self.assertEqual(round(hand("short", 100, 90, 7), 4), D("984.7466"))
        self.assertEqual(round(hand("short", 100, 90, 7, 2), 4), D("969.4932"))
        self.assertEqual(round(hand("short", 100, 95, 7), 4), D("484.4966"))
        self.assertEqual(hand("short", 100, 90, 7)-hand("short", 100, 95, 7), D("500.25"))


class SharedDates(Reconcile):
    """A and B break down on 1 Feb 2021. A alone breaks down on 22 March."""

    def setUp(self):
        w = self.w = World("2020-01-02", "2021-04-30", "A", "B")
        for name, last in (("A", 9000), ("B", 10400), ("SPY", 38000)):
            w.set(name, "2021-02-02", opening=40000 if name == "SPY" else 10000)
            w.set(name, "2021-02-09", opening=last)
        w.set("A", "2021-02-01", close=9900)
        w.set("B", "2021-02-01", close=9900)
        w.set("A", "2021-03-22", close=9800)
        w.set("A", "2021-03-23", opening=10000)
        w.set("A", "2021-03-30", opening=10200)
        w.set("SPY", "2021-03-23", opening=40000)
        w.set("SPY", "2021-03-30", opening=42000)
        self.a, self.b, self.later = (hand("short", 10000, x, 7) for x in (9000, 10400, 10200))
        self.spy, self.spy_later = (hand("short", 40000, x, 7) for x in (38000, 42000))

    def test_dates_not_trades_are_weighted(self):
        doc = run(self.w.series(), 2021)
        self.assertEqual([(e["symbol"], e["signal"], e["entry"], e["exit"]) for e in doc["channel"]["events"]],
                         [("A", "2021-02-01", "2021-02-02", "2021-02-09"),
                          ("A", "2021-03-22", "2021-03-23", "2021-03-30"),
                          ("B", "2021-02-01", "2021-02-02", "2021-02-09")])
        s = doc["channel"]["groups"]["falling"]["short"]
        self.assertEqual((s["trades"], s["dates"], s["names"], s["unknown"]), (3, 2, 2, 0))
        net, spy = ((self.a+self.b)/2+self.later)/2, (self.spy+self.spy_later)/2
        self.near(s["net"], net)
        self.near(s["spy"], spy)
        self.near(s["delta"], net-spy)
        self.near(s["worst"], self.b)
        self.assertNotAlmostEqual(s["net"], float((self.a+self.b+self.later)/3), places=1)
        doubled = ((hand("short", 10000, 9000, 7, 2)+hand("short", 10000, 10400, 7, 2))/2
                   + hand("short", 10000, 10200, 7, 2))/2
        control = (hand("short", 40000, 38000, 7, 2)+hand("short", 40000, 42000, 7, 2))/2
        self.near(s["stressed"], doubled)
        self.near(s["stressed_delta"], doubled-control)
        for label in ("mixed", "rising", "DD20"):
            self.assertEqual(doc["channel"]["groups"][label]["short"]["signals"], 0)

    def test_dropping_each_stock_rebuilds_dates_and_benchmark(self):
        drops = run(self.w.series(), 2021)["channel"]["falling_short_omissions"]
        only_b, only_a = drops["symbol"]["A"], drops["symbol"]["B"]
        self.assertEqual((only_b["dates"], only_a["dates"]), (1, 2))
        self.near(only_b["net"], self.b)
        self.near(only_b["spy"], self.spy)
        self.near(only_a["net"], (self.a+self.later)/2)
        self.near(only_a["spy"], (self.spy+self.spy_later)/2)
        self.near(drops["signal"]["2021-02-01"]["delta"], self.later-self.spy_later)
        self.near(drops["signal"]["2021-03-22"]["delta"], (self.a+self.b)/2-self.spy)
        # A removal must equal a study that never contained the stock.
        series = self.w.series()
        del series["B"]
        self.assertEqual(only_a, run(series, 2021)["channel"]["groups"]["falling"]["short"])

    def test_loss_can_beat_spy(self):
        for name in ("A", "B"):
            self.w.set(name, "2021-02-01", close=10000)
        s = run(self.w.series(), 2021)["channel"]["groups"]["falling"]["short"]
        self.assertEqual(s["trades"], 1)
        self.near(s["net"], D("-215.8534246575"))
        self.near(s["spy"], D("-516.0034246575"))
        self.near(s["delta"], D("300.15"))

    def test_label_belongs_to_the_signal_close(self):
        before = run(self.w.series(), 2021)["channel"]
        for day in self.w.days:
            if day >= date(2021, 2, 3):
                self.w.set("SPY", str(day), close=60000)
        self.w.set("SPY", "2021-02-09", opening=60000)
        doc = run(self.w.series(), 2021)
        after = doc["channel"]
        self.assertIn("2021-02-01", doc["dates"]["falling"])
        # Rising from the session after entry, well before the exit.
        self.assertEqual(doc["dates"]["rising"][0], "2021-02-03")
        fixed = ("symbol", "signal", "regime", "side", "close", "low", "high", "entry", "exit", "stock")
        for old, new in zip(before["events"], after["events"], strict=True):
            if old["signal"] == "2021-02-01":
                self.assertEqual({k: old[k] for k in fixed}, {k: new[k] for k in fixed})
                self.near(new["spy"]["net_bp"], hand("short", 40000, 60000, 7))
            else:
                self.assertEqual((old["regime"], new["regime"]), ("falling", "rising"))
        self.assertEqual(after["groups"]["falling"]["short"]["trades"], 2)
        self.assertEqual(after["groups"]["rising"]["short"]["trades"], 1)


class YearBoundary(Reconcile):
    """Signal 22 Dec 2022, enter 23 Dec, exit 3 Jan 2023. Both holiday Mondays are closed."""

    def setUp(self):
        w = self.w = World("2021-01-04", "2023-02-28", "A", "B")
        for name, last in (("A", 9700), ("B", 9400)):
            w.set(name, "2022-12-22", close=9900)
            w.set(name, "2023-01-03", opening=last)
        w.set("SPY", "2022-12-23", opening=40000)
        w.set("SPY", "2023-01-03", opening=39000)

    def test_five_sessions_eleven_calendar_days_and_signal_year(self):
        doc = run(self.w.series(), 2022, 2023)["channel"]
        for event, last in zip(doc["events"], (9700, 9400), strict=True):
            self.assertEqual((event["signal"], event["entry"], event["exit"]),
                             ("2022-12-22", "2022-12-23", "2023-01-03"))
            self.near(event["stock"]["carry_bp"], D(300)*11/365)
            self.near(event["stock"]["net_bp"], hand("short", 10000, last, 11))
            self.near(event["spy"]["net_bp"], hand("short", 40000, 39000, 11))
        self.assertEqual({y: s["trades"] for y, s in doc["falling_short_years"].items()}, {"2022": 2, "2023": 0})
        self.assertEqual(list(doc["falling_short_omissions"]["year"]), ["2022"])

    def test_each_missing_holding_bar_is_one_unknown_without_a_benchmark(self):
        for gap in ("2022-12-23", "2022-12-28", "2023-01-03"):
            with self.subTest(gap=gap):
                self.w.missing = {("A", gap)}
                # Deeper closes inside the reserved slot must not become new events.
                self.w.set("A", "2022-12-27", close=9000)
                self.w.set("A", "2022-12-30", close=8000)
                doc = run(self.w.series(), 2022, 2023)["channel"]
                lost, = [e for e in doc["events"] if e["symbol"] == "A"]
                self.assertEqual(lost["unknown"], "missing stock bar")
                self.assertNotIn("stock", lost)
                self.assertNotIn("spy", lost)
                s = doc["groups"]["falling"]["short"]
                self.assertEqual((s["signals"], s["unknown"], s["trades"], s["dates"], s["names"]), (2, 1, 1, 1, 1))
                self.near(s["net"], hand("short", 10000, 9400, 11))
                self.near(s["spy"], hand("short", 40000, 39000, 11))
                self.assertEqual(doc["falling_short_years"]["2022"]["unknown"], 1)
                self.assertEqual(doc["falling_short_years"]["2023"]["unknown"], 0)

    def test_unknown_alone_leaves_no_estimate(self):
        self.w.missing = {("A", "2022-12-28"), ("B", "2023-01-03")}
        s = run(self.w.series(), 2022, 2023)["channel"]["groups"]["falling"]["short"]
        self.assertEqual((s["unknown"], s["trades"], s["dates"]), (2, 0, 0))
        self.assertEqual([s[k] for k in ("net", "spy", "delta", "stressed", "stressed_delta", "worst")], [None]*6)

    def test_slot_reopens_at_the_exit_close(self):
        self.w.set("A", "2022-12-30", close=9000)
        self.w.set("A", "2023-01-03", close=8000)
        events = [e for e in run(self.w.series(), 2022, 2023)["channel"]["events"] if e["symbol"] == "A"]
        self.assertEqual([(e["signal"], e["entry"]) for e in events],
                         [("2022-12-22", "2022-12-23"), ("2023-01-03", "2023-01-04")])

    def test_pairs_liquidate_at_the_final_annual_open_instead(self):
        days = calendar("2022-12-20", "2022-12-30")
        model = dict(alpha=0, beta=1, sigma=0.01)
        def play(signal):
            bars = {d: ((10000, 10000), (100*exp(0.022) if str(d) >= signal else 100, 100)) for d in days}
            return ps.replay(model, (100, 100), days, bars, dict.fromkeys(days, "falling"))
        trade, = play("2022-12-22")["trades"]
        self.assertEqual((trade["entry"], trade["exit"], trade["reason"]), ("2022-12-23", "2022-12-30", "year end"))
        # Flat prices. Two legs at half weight pay 10 bp, then seven days of blended 4% carry.
        self.near(trade["net_bp"], -10-D(400)*7/365)
        self.assertEqual(play("2022-12-28")["trades"][0]["held"], 1)
        self.assertEqual(play("2022-12-29")["signals"], 0)


class Labels(unittest.TestCase):
    def test_trends_partition_and_drawdown_overlaps_each(self):
        days = calendar("2020-01-02", "2022-12-30")
        tested = [d for d in days if d.year > 2020]
        # Peak 40000 in 2020. Exactly 20% down, one cent above, then a long base and a slow recovery.
        levels = [32000, 32001]+[30000]*208+[30100]*60+[33000]*60
        closes = [40000]*(len(days)-len(tested))+levels+[41000]*(len(tested)-len(levels))
        series = {"SPY": [make(d, c, c) for d, c in zip(days, closes, strict=True)]}
        dates = {k: set(v) for k, v in run(series, 2021, 2022)["dates"].items()}
        trends = [dates[k] for k in ("falling", "mixed", "rising")]
        self.assertEqual(set.union(*trends), {str(d) for d in tested})
        self.assertEqual(sum(map(len, trends)), len(tested))
        name = lambda n: str(tested[n])
        for n, trend, deep in ((0, "falling", True), (1, "falling", False), (2, "falling", True),
                               (210, "mixed", True), (269, "rising", True), (270, "rising", False)):
            with self.subTest(session=name(n)):
                self.assertIn(name(n), dates[trend])
                self.assertEqual(name(n) in dates["DD20"], deep)
        self.assertEqual(dates["DD20"], {name(0), *map(name, range(2, 270))})


def exact(series, years):
    """Second implementation in Fractions, working outward from each date rather than each slot."""
    spy = series["SPY"]
    days = [b.session for b in spy]
    close = [b.close for b in spy]
    trend, deep = {}, set()
    for i, day in enumerate(days):
        if day.year in years:
            now, then = F(sum(close[i-199:i+1]), 200), F(sum(close[i-219:i-19]), 200)
            trend[day] = ("rising" if close[i] > now and now > then else
                          "falling" if close[i] < now and now < then else "mixed")
            if F(close[i], max(close[:i+1])) <= F(4, 5):
                deep.add(day)
    benchmark = {b.session: b for b in spy}
    busy, found, blocked = {}, [], 0
    for i, day in enumerate(days):
        for name in series.keys()-{"SPY"} if day in trend else ():
            if i < busy.get(name, 0):
                continue
            stock = {b.session: b for b in series[name]}
            window = [stock.get(d) for d in days[i-20:i+1]]
            if None in window:
                blocked += 1
                continue
            *prior, bar = window
            side = ("short" if all(bar.close < b.low for b in prior) else
                    "long" if all(bar.close > b.high for b in prior) else None)
            if side is None:
                continue
            busy[name] = i+6
            legs = None
            hold = days[i+1:i+7]
            if len(hold) == 6 and all(d in stock for d in hold):
                legs = []
                for book in (stock, benchmark):
                    ratio = F(book[hold[-1]].opening, book[hold[0]].opening)
                    gross = 10000*(ratio-1)*(1 if side == "long" else -1)
                    cost = 5+5*ratio+F(500 if side == "long" else 300, 365)*(hold[-1]-hold[0]).days
                    legs.append((gross-cost, gross-2*cost))
            found.append((name, day, side, legs))
    return trend, deep, found, blocked


def tally(events):
    by_day = defaultdict(list)
    for _, day, _, legs in events:
        if legs:
            by_day[day].append(legs)
    result = dict(signals=len(events), trades=sum(map(len, by_day.values())), dates=len(by_day))
    result["unknown"] = result["signals"]-result["trades"]
    for key, leg, level in (("net", 0, 0), ("spy", 1, 0), ("stressed", 0, 1)):
        result[key] = (sum(sum(x[leg][level] for x in rows)/len(rows) for rows in by_day.values())/len(by_day)
                       if by_day else None)
    result["delta"] = result["net"]-result["spy"] if by_day else None
    return result


class Differential(unittest.TestCase):
    """Random walks with gaps. Every grouped figure must match the exact replay."""

    def compare(self, actual, events):
        for key, value in tally(events).items():
            if isinstance(value, F):
                self.assertAlmostEqual(actual[key], float(value), places=6, msg=key)
            else:
                self.assertEqual(actual[key], value, key)

    def test_random_histories(self):
        days = calendar("2020-01-02", "2022-06-30")
        covered = defaultdict(int)
        for seed in range(6):
            rng = random.Random(seed)
            series = {}
            for name, drift in (("SPY", (-0.0012, 0.0012)[seed % 2]), ("A", -0.001), ("B", 0.001), ("C", 0)):
                price, rows = 20000.0, []
                for i, day in enumerate(days):
                    # The benchmark changes direction so each trend label occurs.
                    lean = drift*(-1 if name == "SPY" and i > 380 else 1)
                    opening = price*exp(rng.gauss(0, 0.004))
                    price = opening*exp(rng.gauss(lean, 0.012))
                    o, c = round(opening), round(price)
                    pad = rng.randrange(0, 60)
                    if name == "SPY" or rng.random() > 0.006:
                        rows.append(Bar(day, o, max(o, c)+pad, min(o, c)-pad, c, 1000))
                series[name] = rows
            with self.subTest(seed=seed):
                doc = run(series, 2021, 2022)
                trend, deep, events, blocked = exact(series, (2021, 2022))
                buckets = {k: {d for d, t in trend.items() if t == k} for k in ("falling", "mixed", "rising")}
                buckets["DD20"] = deep
                self.assertEqual(sum(doc["channel"]["missing_checks"].values()), blocked)
                for label, dates in buckets.items():
                    self.assertEqual(doc["dates"][label], sorted(map(str, dates)))
                    for side in ("short", "long"):
                        chosen = [e for e in events if e[1] in dates and e[2] == side]
                        self.compare(doc["channel"]["groups"][label][side], chosen)
                        covered[label, side] += tally(chosen)["trades"]
                        covered["unknown"] += tally(chosen)["unknown"]
                shorts = [e for e in events if e[1] in buckets["falling"] and e[2] == "short"]
                for year, actual in doc["channel"]["falling_short_years"].items():
                    self.compare(actual, [e for e in shorts if str(e[1].year) == year])
                drops = doc["channel"]["falling_short_omissions"]
                for field, key in (("symbol", lambda e: e[0]), ("signal", lambda e: str(e[1])),
                                   ("year", lambda e: str(e[1].year))):
                    self.assertEqual(set(drops[field]), {key(e) for e in shorts if e[3]})
                    for removed, actual in drops[field].items():
                        self.compare(actual, [e for e in shorts if key(e) != removed])
        # An empty comparison would pass silently.
        self.assertEqual(len(covered), 9)
        self.assertTrue(all(covered.values()), dict(covered))


if __name__ == "__main__":
    unittest.main()
