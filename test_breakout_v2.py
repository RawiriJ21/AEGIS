from contextlib import redirect_stdout
from dataclasses import replace
import io
from pathlib import Path
from random import Random
from statistics import correlation, fmean
import unittest
from unittest.mock import patch

import breakout_lab as lab
import breakout_v2 as b2
import pair_study

N = b2.YEAR
FLAT = (1_000_000, 1_005_000, 995_000, 1_000_000)            # 100 dollars, with an ordinary range of exactly one dollar.
UP = ["rising"]


def walk(seed, days=700, size=0.02, holes=0.0, price=500_000):
    r, bars = Random(seed), []
    for _ in range(days):
        o = price*(1+r.gauss(0, size/2))
        path = [o]
        for _ in range(3):
            path.append(path[-1]*(1+r.gauss(0.0002, size/2)))
        bars.append(None if r.random() < holes else (round(o), round(max(path)), round(min(path)), round(path[-1])))
        price = path[-1]
    return bars


def broken(*after, first=(1_000_000, 1_010_000, 999_000, 1_009_000)):
    """A quiet year, a break above 100.50 that closes at 100.90, and what follows."""
    return [FLAT]*N+[first, *after]


def slow_signals(bars, lookback):
    out = {}
    for i, b in enumerate(bars):
        past = bars[max(0, i-lookback):i]
        far = bars[max(0, i-101):i]
        if b is None or len(past) < lookback or len(far) < 101 or None in past or None in far:
            continue
        top, bottom = max(x[1] for x in past), min(x[2] for x in past)
        calm = sum(max(y[1]-y[2], abs(y[1]-x[3]), abs(y[2]-x[3])) for x, y in zip(far, far[1:]))/100
        if b[3]-top >= 100:
            out[i] = (1, top, top-bottom, calm)
        elif bottom-b[3] >= 100:
            out[i] = (-1, bottom, top-bottom, calm)
    return out


def slow_trade(bars, i, states, rule, found):
    """A second calculation with its own order of thought: (status, entry, exit, price, end). Long and short are written apart."""
    sign, level, width, calm = found[i]
    day = price = None
    late = False
    if rule.entry == "open":
        if i+1 == len(bars):
            return ("no entry",)
        if bars[i+1] is None:
            return ("unknown",)
        day, price = i+1, bars[i+1][0]
    else:
        for k in range(i+1, i+6):
            if k >= len(bars):
                return ("no entry",)
            if bars[k] is None:
                return ("unknown",)
            back = bars[k][0] <= level if sign == 1 else bars[k][0] >= level
            touch = bars[k][2] <= level if sign == 1 else bars[k][1] >= level
            if back or touch:
                day, price, late = k, bars[k][0] if back else level, not back
                break
        if day is None:
            return ("no entry",)
    if sign == -1:
        for j in ([day-1, day] if late else [day-1]):
            if bars[j-1] is not None and bars[j][2] <= 0.9*bars[j-1][3]:
                return ("no entry",)
    if rule.exit == "target":
        stop, goal = (level-width, level+width) if sign == 1 else (level+width, level-width)
    else:
        stop, goal = (price-rule.width*calm if sign == 1 else price+rule.width*calm), None
    trip = 2*(max(100, price*0.0004)/2+price*0.0003)
    if stop <= 0 or abs(price-stop) < 5*trip-1e-9 or (price <= stop if sign == 1 else price >= stop):
        return ("no entry",)
    if goal is not None and (goal <= 0 or (price >= goal if sign == 1 else price <= goal)):
        return ("no entry",)
    closes = []
    for t in range(day, len(bars)):
        if bars[t] is None:
            return ("unknown",)
        o, h, l, c = bars[t]
        early = not (t == day and late)
        if sign == 1:
            if early and o <= stop:
                return "trade", day, t, price, o
            if early and goal is not None and o >= goal:
                return "trade", day, t, price, goal
            if l <= stop:
                return "trade", day, t, price, stop
            if goal is not None and h >= goal and (early or c >= goal):
                return "trade", day, t, price, goal
        else:
            if early and o >= stop:
                return "trade", day, t, price, o
            if early and goal is not None and o <= goal:
                return "trade", day, t, price, goal
            if h >= stop:
                return "trade", day, t, price, stop
            if goal is not None and l <= goal and (early or c <= goal):
                return "trade", day, t, price, goal
        if t-day+1 == rule.hold or t == len(bars)-1:
            return "trade", day, t, price, c
        closes.append(c)
        if goal is None:
            far = calm*(rule.falling_width if rule.falling_width and states[t] == "falling" else rule.width)
            stop = max(stop, max([price, *closes])-far) if sign == 1 else min(stop, min([price, *closes])+far)


class Signals(unittest.TestCase):
    def test_a_second_calculation(self):
        total = 0
        for seed in range(12):
            bars = walk(seed, 420, holes=0.002 if seed % 3 == 0 else 0)
            for n in (20, 120, N):
                a, b = b2.signals(bars, n), slow_signals(bars, n)
                self.assertEqual(a.keys(), b.keys())
                for i in a:
                    self.assertEqual(a[i][:3], b[i][:3])
                    self.assertAlmostEqual(a[i][3], b[i][3], 6)
                total += len(a)
        self.assertGreater(total, 300)

    def test_a_full_cent_beyond_the_level_and_the_same_for_both_sides(self):
        for close, up in ((1_005_099, False), (1_005_100, True)):
            self.assertEqual(bool(b2.signals([FLAT]*N+[(1_000_000, 1_006_000, 999_000, close)], N)), up)
        for close, down in ((994_901, False), (994_900, True)):
            self.assertEqual(bool(b2.signals([FLAT]*N+[(1_000_000, 1_001_000, 994_000, close)], N)), down)

    def test_a_missing_day_starts_the_history_again(self):
        bars = [FLAT]*N+[None]+[FLAT]*(N-1)+[(1_000_000, 1_010_000, 999_000, 1_009_000)]
        self.assertEqual(b2.signals(bars, N), {})
        self.assertEqual(list(b2.signals(bars[:-1]+[FLAT, bars[-1]], N)), [2*N+1])

    def test_only_whole_numbers_that_fit(self):
        for bad in ((1.0, 2, 1, 1), (1, 2, 0, 1), (3, 2, 1, 2), (1, 2, 2, 2), (1, 2, 1), (True, 2, 1, 1)):
            with self.assertRaises(ValueError):
                b2.check([bad])


class Trades(unittest.TestCase):
    def first(self, bars, rule=b2.V2, state="rising"):
        got = b2.replay(bars, [state]*len(bars), rule)
        self.assertTrue(got)
        return got[0]

    def test_a_second_calculation(self):
        r, seen = Random(3), {}
        rules = [*b2.variants().values(), replace(b2.V2, long_in=b2.STATES, short_in=b2.STATES, falling_width=2), replace(b2.OLD, hold=40), replace(b2.OLD, entry="open"),
                 replace(b2.V2, short_in=b2.STATES, entry="retest", width=2, hold=9)]
        for seed in range(30):
            bars = walk(100+seed, 520, r.choice((0.001, 0.01, 0.02, 0.05)), 0.003 if seed % 4 == 0 else 0, r.choice((60_000, 500_000)))
            states = [r.choice(b2.STATES)]*len(bars)
            for i in range(1, len(bars)):
                states[i] = states[i-1] if r.random() < 0.97 else r.choice(b2.STATES)
            found = {n: slow_signals(bars, n) for n in (20, N)}
            for rule in rules:
                last = -1
                for t in b2.replay(bars, states, rule):
                    want = slow_trade(bars, t["signal"], states, rule, found[rule.lookback])
                    self.assertGreaterEqual(t["signal"], last)
                    self.assertIn(states[t["signal"]], rule.long_in if t["side"] == "long" else rule.short_in)
                    self.assertEqual(t["status"], want[0], t)
                    seen[t.get("reason")] = seen.get(t.get("reason"), 0)+1
                    if want[0] == "trade":
                        self.assertEqual((t["entry"], t["exit"], t["price"]), want[1:4])
                        self.assertAlmostEqual(t["end"], want[4], 4)
                        last = t["exit"]
        for reason in ("gap through the stop", "stop", "target", "time", "end of data", "missing bar", "never came back", "short restricted", "risk too small"):
            self.assertIn(reason, seen)

    def test_money_by_hand(self):
        # In at 101, ordinary range 1 dollar, stop 6 below. The close of 110 moves the stop to 104. The next day opens at 103.
        t = self.first(broken((1_010_000, 1_012_000, 1_009_000, 1_011_000), (1_011_000, 1_101_000, 1_011_000, 1_100_000), (1_030_000, 1_035_000, 1_020_000, 1_030_000)))
        self.assertEqual((t["reason"], t["price"], t["end"], t["days"]), ("gap through the stop", 1_010_000, 1_030_000, 3))
        paid = (1_010_000+1_030_000)*5/10000                 # Half of 4 bp and 3 bp, on each side.
        self.assertAlmostEqual(t["net_bp"], 10000*(20_000-paid)/1_010_000, 6)
        self.assertAlmostEqual(t["double_bp"], 10000*(20_000-2*paid)/1_010_000, 6)
        self.assertAlmostEqual(t["r"], (20_000-paid)/t["risk"], 9)
        self.assertAlmostEqual(t["risk"], 6*slow_signals(broken(FLAT), N)[N][3], 6)

    def test_a_large_opening_jump_is_not_skipped(self):
        t = self.first(broken((1_200_000, 1_210_000, 1_190_000, 1_200_000), FLAT))
        self.assertEqual((t["status"], t["price"], t["reason"]), ("trade", 1_200_000, "gap through the stop"))
        self.assertEqual(self.first(broken(*[(1_200_000, 1_210_000, 1_190_000, 1_200_000)]*6), replace(b2.V2, entry="retest"))["reason"], "never came back")

    def test_a_target_that_the_opening_has_passed_is_no_trade(self):
        # The level is 100.50 and the range one dollar, so the target is 101.50.
        rule = replace(b2.V2, exit="target")
        for opening, status in ((1_015_000, "no entry"), (1_014_900, "trade")):
            t = self.first(broken((opening, 1_020_000, 1_010_000, 1_012_000), FLAT), rule)
            self.assertEqual(t["status"], status)
        self.assertEqual((t["reason"], t["end"]), ("target", 1_015_000))

    def test_a_stop_that_is_only_touched_is_a_stop(self):
        rule = replace(b2.V2, exit="target")                 # Level 100.50, one dollar of range, stop 99.50.
        for low, reason in ((995_000, "stop"), (995_001, "end of data")):
            t = self.first(broken((1_005_000, 1_006_000, low, 1_005_000)), rule)
            self.assertEqual(t["reason"], reason)

    def test_what_came_before_an_entry_within_the_day_does_not_count(self):
        rule = replace(b2.V2, exit="target", entry="retest")
        # Opens past the target and comes back to the level. We are in at 100.50, and nothing was earned.
        t = self.first(broken((1_020_000, 1_021_000, 1_004_000, 1_010_000)), rule)
        self.assertEqual((t["price"], t["reason"], t["end"]), (1_005_000, "end of data", 1_010_000))
        # The high may have been before the entry. Only a close at the target proves it.
        for close, reason in ((1_014_900, "end of data"), (1_015_000, "target")):
            t = self.first(broken((1_010_000, 1_016_000, 1_004_000, close)), rule)
            self.assertEqual(t["reason"], reason)

    def test_the_day_of_the_exit_may_start_the_next_trade(self):
        bars = broken((1_010_000, 1_012_000, 1_009_000, 1_011_000), (1_011_000, 1_030_000, 940_000, 1_025_000), (1_025_000, 1_026_000, 1_024_000, 1_025_000))
        a, b = b2.replay(bars, ["rising"]*len(bars))
        self.assertEqual((a["reason"], a["exit"], b["signal"], b["entry"]), ("stop", N+2, N+2, N+3))

    def test_cost_is_never_under_one_cent_of_spread(self):
        self.assertAlmostEqual(b2.cost(70_000), 50+21)
        self.assertAlmostEqual(b2.cost(1_000_000), 200+300)
        self.assertAlmostEqual(b2.cost(1_000_000, 2), 1000)

    def test_a_stop_closer_than_five_round_trips_is_refused(self):
        def tiny(size):
            quiet = (1_000_000, 1_000_000+size, 1_000_000-size, 1_000_000)
            return [quiet]*N+[(1_000_000, 1_000_000+size+100, 1_000_000, 1_000_000+size+100), quiet, quiet]
        # Five round trips at 100 dollars are 0.50. One range of 2*size is the stop.
        self.assertEqual(self.first(tiny(2_490), replace(b2.V2, width=1))["reason"], "risk too small")
        self.assertEqual(self.first(tiny(2_510), replace(b2.V2, width=1))["status"], "trade")

    def test_no_short_after_a_fall_of_ten_percent(self):
        rule = replace(b2.V2, short_in=("falling",))
        fall = lambda low: broken((900_000, 905_000, 895_000, 900_000), (900_000, 905_000, 895_000, 900_000), first=(990_000, 990_000, low, 905_000))
        self.assertEqual(self.first(fall(900_000), rule, "falling")["reason"], "short restricted")
        t = self.first(fall(900_100), rule, "falling")
        self.assertEqual((t["status"], t["side"], t["price"]), ("trade", "short", 900_000))
        self.assertAlmostEqual(t["gross_bp"]-t["net_bp"], 10+300*t["days"]/252, 6)

    def test_the_market_decides_who_may_start(self):
        bars = broken(*[(1_010_000, 1_012_000, 1_009_000, 1_011_000)]*3)
        for state, count in (("rising", 1), ("mixed", 1), ("falling", 0), (None, 0)):
            self.assertEqual(len(b2.replay(bars, [state]*len(bars), b2.V2)), count)
        states = ["rising"]*(N+1)+["falling"]*3              # The state later on closes nothing.
        self.assertEqual(b2.replay(bars, states, b2.V2)[0]["reason"], "end of data")
        with self.assertRaises(ValueError):
            b2.replay(bars, ["up"]*len(bars))
        with self.assertRaises(ValueError):
            b2.replay(bars, UP)

    def test_a_missing_day_while_holding_is_unknown(self):
        t = self.first(broken((1_010_000, 1_012_000, 1_009_000, 1_011_000), None, FLAT))
        self.assertEqual((t["status"], t["reason"]), ("unknown", "missing bar"))
        self.assertNotIn("net_bp", t)

    def test_nothing_later_changes_the_past(self):
        for rule in b2.variants().values():
            bars = walk(8, 600)
            states = ["rising"]*300+["falling"]*300
            other = bars[:450]+walk(9, 150)
            a, b = (([t for t in b2.replay(x, states, rule) if t["last"] < 449]) for x in (bars, other))
            self.assertEqual(a, b)

    def test_the_draft_and_what_is_off(self):
        self.assertEqual(b2.V2, b2.Rule(("rising", "mixed"), (), 252, "open", "trail", 6, 0, 120))
        self.assertEqual(b2.OLD.hold, 5)
        self.assertIn("draft", b2.VERSION)

    def test_the_market_state_is_the_definition_of_the_project(self):
        closes = lab.invented("no edge", 4, 1, 3)[1]
        got = b2.market_states(closes)
        self.assertEqual(got[:219], [None]*219)
        for i in range(219, len(closes), 41):
            self.assertEqual(got[i], pair_study.regime(closes[i-219:i+1]))
        self.assertGreater(len(set(got[219:])), 1)


class Lab(unittest.TestCase):
    def test_without_an_edge_nothing_is_earned(self):
        # Two earlier versions of the invented prices gave every rule an edge from nowhere: days of four big steps, and nights that told the rest of the day.
        with patch.object(b2, "variants", lambda: {"old": b2.OLD, "narrow": replace(b2.V2, width=1, long_in=b2.STATES)}):
            runs = [lab.one(("no edge", s))[1] for s in range(4)]
        for name in ("old", "narrow"):
            over = [t[3] for m in runs for t in m[name]["trades"]]
            self.assertGreater(len(over), 1500)
            self.assertTrue(-30 < fmean(over) < 0, (name, fmean(over)))

    def test_the_night_tells_nothing_about_the_day(self):
        series = lab.invented("no edge", 1, 30, 3)[0]
        night = [fmean(x[i][0]/x[i-1][3]-1 for x in series) for i in range(1, len(series[0]))]
        day = [fmean(x[i][3]/x[i][0]-1 for x in series) for i in range(1, len(series[0]))]
        self.assertLess(abs(correlation(night, day)), 0.15)

    def test_a_planted_edge_is_found_and_lost_by_the_old_idea(self):
        with patch.object(b2, "variants", lambda: {"old": b2.OLD, "v2": b2.V2}):
            runs = [lab.one(("late buyers", s))[1] for s in range(3)]
        mean = lambda k: fmean(t[3] for m in runs for t in m[k]["trades"])
        self.assertGreater(mean("v2"), 150)
        self.assertLess(mean("old"), 10)

    def test_invented_bars_are_bars_and_repeat(self):
        a, b = lab.invented("falls go on", 7, 3, 2), lab.invented("falls go on", 7, 3, 2)
        self.assertEqual(a, b)
        for bars in a[0]:
            b2.check(bars)
        self.assertNotEqual(a, lab.invented("falls go on", 8, 3, 2))

    def test_the_account_by_hand(self):
        flat = [(100, 100, 100, 100)]*(N+4)
        trade = dict(entry=N+1, exit=N+2, side="long", price=100, risk=10, end=110, gross_bp=1000, net_bp=990)
        path, used = lab.account([flat], [(0, trade)], N+4)
        # 0.25% at risk with a stop 10% away is 2.5% of the money. It earns 9.9% of that.
        self.assertEqual([round(v, 9) for v in path], [1, 1, 1, 1+0.025*0.099, 1+0.025*0.099])
        self.assertAlmostEqual(used, 0.025/4)
        tight = dict(trade, risk=1)
        self.assertAlmostEqual(lab.account([flat], [(0, tight)], N+4)[0][-1], 1+0.05*0.099)
        many = [(s, trade) for s in range(30)]
        self.assertAlmostEqual(lab.account([flat]*30, many, N+4)[0][-1], 1+20*0.025*0.099)

    def test_the_command(self):
        with redirect_stdout(io.StringIO()) as out, patch.object(lab, "WORLDS", {"no edge": (0, 0, 0)}), patch.object(lab, "STOCKS", 6):
            self.assertEqual(lab.main(["--markets", "2"]), 0)
        self.assertIn("no real price", out.getvalue())
        self.assertIn("longs started in falling", out.getvalue())

    def test_no_file_no_network_and_the_first_engine_is_not_touched(self):
        for module in (b2, lab):
            text = Path(module.__file__).read_text()
            for word in ("snapshots", "feeds", "urllib", "sqlite", "open(", "import setup_study", "import intraday"):
                self.assertNotIn(word, text)


if __name__ == "__main__":
    unittest.main()
