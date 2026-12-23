"""Independent checks of the strict first break. Made-up bars only. No archive, network or reserve."""
from collections import Counter
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from fractions import Fraction
from io import StringIO
import json
from pathlib import Path
import random
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import breadth
import execution_costs
import feeds
import indicators
import intraday_study
import setup_study
import test_breadth
from test_regime_reconciliation import calendar
from aegis import Bar
import regimes
from scripts import breakout_math
from swing import levels
from swing.scoring import regime

COSTS = execution_costs.assumptions(4, 3)
MIRROR = 20000


def idea(side, trigger, stop, target, bars, daily=None):
    """Levels in cents. The daily bar defaults to the exact minute aggregate."""
    o, h, l = daily or (bars[0][1], max(b[2] for b in bars), min(b[3] for b in bars))
    return dict(symbol="SIM", side=side, status="order_unknown", trigger=trigger/100, invalidation=stop/100,
                target=target/100 if target else None, open=o/100, high=h/100, low=l/100)


def engine(row, bars, expected=None):
    """Production result for the 30-minute control and the uncapped first break."""
    n = expected or len(bars)
    result = intraday_study.compare(row, bars, n, COSTS)
    result["setups"] = setup_study.evaluate(result, bars, COSTS)
    return {rule: setup_study._execution(result, rule) for rule in ("exit_30", "immediate")}


def reference(row, bars, expected, hold):
    """Written from the README, with separate long and short branches and exact fractions."""
    long = row["side"] == "long"
    trigger, stop, target, day_open, day_high, day_low = (
        round(row[k]*100) for k in ("trigger", "invalidation", "target", "open", "high", "low"))
    if [b[0] for b in bars] != list(range(expected)):
        return dict(status="unresolved")
    highest, lowest = max(b[2] for b in bars), min(b[3] for b in bars)
    if highest > day_high or lowest < day_low or bars[0][1] != day_open:
        return dict(status="unresolved")
    def reached(high, low):
        if long:
            return high > trigger, low <= stop, high >= target
        return low < trigger, high >= stop, low <= target
    if reached(highest, lowest) != reached(day_high, day_low):
        return dict(status="unresolved")
    signal = None
    for i, o, h, l, _, _ in bars:
        broke, stopped, hit = reached(h, l)
        past = o > trigger if long else o < trigger
        dead = o <= stop if long else o >= stop
        if dead or past:
            return dict(status="no_entry")
        if broke and stopped:
            return dict(status="unresolved")
        if stopped:
            return dict(status="no_entry")
        if broke:
            if hit:
                return dict(status="no_entry")
            signal = i
            break
    if signal is None or signal+1 == expected:
        return dict(status="no_entry")
    entry = bars[signal+1][1]
    if (long and not stop < entry < target) or (not long and not target < entry < stop):
        return dict(status="no_entry")
    last = min(expected, signal+1+hold) if hold else expected
    price = when = None
    for i, o, h, l, c, _ in bars[signal+1:last]:
        _, stopped, hit = reached(h, l)
        if (o <= stop) if long else (o >= stop):
            price = o
        elif (o >= target) if long else (o <= target):
            price = target
        elif stopped and hit:
            return dict(status="unresolved")
        elif stopped:
            price = stop
        elif hit:
            price = target
        if price is not None:
            when = i
            break
    if price is None:
        when, price = last-1, bars[last-1][4]
    gross = price-entry if long else entry-price
    # 4 bp full spread is 2 bp a side, plus 3 bp slippage a side.
    cost = Fraction(5, 10000)*(entry+price)
    risk = abs(entry-stop)
    return dict(status="modelled", entry=signal+1, exit=when, price=price,
                net=(gross-cost)/risk, double=(gross-2*cost)/risk)


def path(rng, n, start, step, trigger=None):
    """Coarse cents, so opens, gaps and exact touches land on the levels often."""
    bars, price = [], start
    for i in range(n):
        o = price+rng.choice((0, 0, 0, 0, 1, -1, step, -step))
        c = o+rng.randint(-step, step)
        h, l = max(o, c)+rng.randint(0, step//2), min(o, c)-rng.randint(0, step//2)
        bars.append([i, o, h, l, c, rng.randint(1, 900)])
        price = c
    return bars


def mirrored(bars):
    return [[i, MIRROR-o, MIRROR-l, MIRROR-h, MIRROR-c, v] for i, o, h, l, c, v in bars]


def compare(test, got, want):
    test.assertEqual(got["status"], want["status"])
    if want["status"] == "modelled":
        test.assertEqual((got["entry_minute"], got["exit_minute"], round(got["exit_reference"]*100)),
                         (want["entry"], want["exit"], want["price"]))
        test.assertAlmostEqual(got["net_r"], float(want["net"]), places=5)
        test.assertAlmostEqual((got["net_usd"]-got["costs_usd"])/got["risk_usd"], float(want["double"]), places=5)


class IndependentEngine(unittest.TestCase):
    def test_random_paths_match_a_second_engine_on_both_sides(self):
        rng, seen = random.Random(41), Counter()
        for case in range(4000):
            n, width = rng.choice((12, 31, 32, 45, 210)), rng.choice((4, 10, 25))
            bars = path(rng, n, 10000+rng.randint(-2, 2), rng.choice((2, 4, 9)))
            if rng.random() < .05:
                bars.pop(rng.randrange(n))
            daily = None
            if rng.random() < .1:
                o, h, l = bars[0][1], max(b[2] for b in bars), min(b[3] for b in bars)
                daily = rng.choice(((o+1, max(h, o+1), l), (o, h+rng.randint(1, 6), l), (o, max(o, h-1), l)))
            up = idea("long", 10003, 10003-width, 10003+width, bars, daily)
            flip = daily and (MIRROR-daily[0], MIRROR-daily[2], MIRROR-daily[1])
            down = idea("short", MIRROR-10003, MIRROR-10003+width, MIRROR-10003-width, mirrored(bars), flip)
            with self.subTest(case=case):
                results = []
                for row, series in ((up, bars), (down, mirrored(bars))):
                    got = engine(row, series, n)
                    for rule, hold in (("exit_30", 30), ("immediate", None)):
                        want = reference(row, series, n, hold)
                        if rule == "immediate" and got[rule]["status"] not in ("modelled", "unresolved"):
                            got[rule] = dict(status="no_entry")
                        compare(self, got[rule], want)
                    results.append(got["exit_30"])
                    seen[got["exit_30"]["status"], got["exit_30"].get("exit_reason")] += 1
                a, b = results
                # Same decision and the same gross cents. Only percentage costs differ, with the price.
                self.assertEqual([a.get(k) for k in ("status", "reason", "entry_minute", "exit_minute", "exit_reason")],
                                 [b.get(k) for k in ("status", "reason", "entry_minute", "exit_minute", "exit_reason")])
                if a["status"] == "modelled":
                    self.assertEqual((a["gross_usd"], a["risk_usd"]), (b["gross_usd"], b["risk_usd"]))
        for outcome in ("target", "stop", "gap_stop", "hold_limit", "time_exit"):
            self.assertGreater(seen["modelled", outcome], 30, outcome)
        self.assertGreater(seen["unresolved", None], 100)
        self.assertGreater(seen["no_entry", None], 100)


def quiet(i, price=10000):
    return [i, price, price+2, price-2, price, 100]


def after_break(*rest, n=60):
    """Break in minute 0, enter at 10005 in minute 1. Levels are 10003, 9953 and 10053."""
    bars = [[0, 10000, 10006, 9999, 10005, 100], [1, 10005, 10008, 10002, 10005, 100], *rest]
    return bars+[quiet(i, 10005) for i in range(len(bars), n)]


class Boundaries(unittest.TestCase):
    def both(self, bars, expected=None):
        """Run a long path and its mirror image, and require the same story."""
        got = []
        for side, series, t in (("long", bars, (10003, 9953, 10053)),
                                ("short", mirrored(bars), (9997, 10047, 9947))):
            got.append(engine(idea(side, *t, series), series, expected)["exit_30"])
        self.assertEqual(*[(g["status"], g.get("exit_reason"), g.get("exit_minute"), g.get("gross_usd"))
                           for g in got])
        return got[0]

    def test_gap_through_the_stop_fills_at_the_worse_open(self):
        r = self.both(after_break([2, 9940, 9945, 9930, 9940, 100]))
        self.assertEqual((r["exit_reason"], r["exit_reference"], r["gross_usd"]), ("gap_stop", 99.40, -.65))
        exact = self.both(after_break([2, 9953, 9960, 9930, 9940, 100]))
        self.assertEqual((exact["exit_reason"], exact["exit_reference"]), ("stop", 99.53))

    def test_gap_beyond_the_target_earns_only_the_target(self):
        r = self.both(after_break([2, 10090, 10099, 10080, 10090, 100]))
        self.assertEqual((r["exit_reason"], r["exit_reference"]), ("target", 100.53))

    def test_both_exits_in_one_minute_is_unknown_unless_the_open_decides(self):
        self.assertEqual(self.both(after_break([2, 10005, 10060, 9950, 10000, 100]))["status"], "unresolved")
        self.assertEqual(self.both(after_break([2, 9950, 10060, 9950, 10000, 100]))["exit_reason"], "gap_stop")
        self.assertEqual(self.both(after_break([2, 10055, 10060, 9950, 10000, 100]))["exit_reason"], "target")

    def test_cap_covers_thirty_bars_including_entry(self):
        def at(minute, bar):
            bars = after_break(n=60)
            bars[minute] = [minute, *bar, 100]
            return self.both(bars)
        r = at(30, (10005, 10011, 10003, 10010))
        self.assertEqual((r["exit_reason"], r["exit_minute"], r["exit_reference"]), ("hold_limit", 30, 100.10))
        self.assertEqual(at(30, (10005, 10055, 10004, 10010))["exit_reason"], "target")
        self.assertEqual(at(31, (10005, 10055, 10004, 10010))["exit_reason"], "hold_limit")
        self.assertEqual(at(31, (10005, 10055, 9900, 10010))["status"], "modelled")

    def test_early_close_and_last_minute_break(self):
        bars = [quiet(i) for i in range(200)]
        bars += [[200, 10000, 10006, 9999, 10005, 100], *(quiet(i, 10005) for i in range(201, 210))]
        r = self.both(bars)
        self.assertEqual((r["exit_reason"], r["exit_minute"]), ("time_exit", 209))
        last = [quiet(i) for i in range(209)]+[[209, 10000, 10006, 9999, 10005, 100]]
        self.assertEqual(self.both(last)["status"], "no_entry")
        self.assertEqual(self.both(bars, expected=390)["status"], "unresolved")

    def test_opening_break_enters_at_0931_and_gaps_are_not_chased(self):
        self.assertEqual(self.both(after_break())["entry_minute"], 1)
        beyond = [[0, 10004, 10006, 10003, 10005, 100], *(quiet(i, 10005) for i in range(1, 40))]
        self.assertEqual(self.both(beyond)["status"], "no_entry")
        # The same jump between two minutes is also skipped, although a next-open entry needs no fill at the level.
        jump = [quiet(0), [1, 10004, 10006, 10003, 10005, 100], *(quiet(i, 10005) for i in range(2, 40))]
        self.assertEqual(self.both(jump)["status"], "no_entry")
        at_level = [quiet(0), [1, 10003, 10006, 10001, 10005, 100], *(quiet(i, 10005) for i in range(2, 40))]
        self.assertEqual(self.both(at_level)["entry_minute"], 2)

    def test_false_break_is_still_entered_and_can_only_lose_to_the_stop(self):
        bars = [[0, 10000, 10006, 9990, 9992, 100], [1, 9992, 9994, 9940, 9945, 100]]
        r = self.both(bars+[quiet(i, 9945) for i in range(2, 40)])
        self.assertEqual((r["exit_reason"], r["beyond_trigger_at_entry"], r["gross_usd"]), ("stop", False, -.39))

    def test_missing_minutes_after_the_exit_still_hide_the_result(self):
        bars = after_break([2, 10005, 10055, 10004, 10050, 100])
        self.assertEqual(self.both(bars)["exit_reason"], "target")
        self.assertEqual(self.both(bars[:50]+bars[51:], expected=60)["status"], "unresolved")

    def test_open_conflict_is_unknown_and_the_guarded_replay_stays_separate(self):
        bars = after_break()
        row = idea("long", 10003, 9953, 10053, bars, (10001, 10010, 9995))
        got = intraday_study.compare(row, bars, len(bars), COSTS, compare_opens=True)
        got["setups"] = setup_study.evaluate(got, bars, COSTS)
        self.assertEqual(got["outcomes"]["immediate"]["execution"]["status"], "unresolved")
        self.assertEqual(got["open_check"]["outcomes"]["immediate"]["execution"]["status"], "modelled")
        self.assertEqual(got["setups"]["exit_30"]["status"], "unresolved")


class DailyRules(unittest.TestCase):
    def test_channel_mirrors_long_and_short(self):
        days = calendar("2020-01-02", "2021-12-31")
        rng = random.Random(6)
        flat = tuple(Bar(d, 10000, 10010, 9990, 10000, 1) for d in days)
        bars, price = [], 10000
        for d in days:
            o = price
            price = max(6000, min(14000, price+rng.randint(-150, 150)))
            bars.append(Bar(d, o, max(o, price)+rng.randint(0, 40), min(o, price)-rng.randint(0, 40), price, 1))
        flipped = tuple(Bar(b.session, MIRROR-b.opening, MIRROR-b.low, MIRROR-b.high, MIRROR-b.close, 1) for b in bars)
        labels = {d: "mixed" for d in days[210:]}
        up, _ = regimes.channel(dict(SPY=flat, SIM=tuple(bars)), labels)
        down, _ = regimes.channel(dict(SPY=flat, SIM=flipped), labels)
        self.assertGreater(len(up), 20)
        self.assertEqual({e["side"] for e in up}, {"long", "short"})
        self.assertEqual([(e["signal"], e.get("exit")) for e in up], [(e["signal"], e.get("exit")) for e in down])
        for a, b in zip(up, down, strict=True):
            self.assertNotEqual(a["side"], b["side"])
            if "stock" in a:
                gain = [(e["stock"]["exit_price"]-e["stock"]["entry_price"])*(1 if e["side"] == "long" else -1)
                        for e in (a, b)]
                self.assertEqual(*gain)
                self.assertAlmostEqual(a["stock"]["gross_bp"], 10000*gain[0]/a["stock"]["entry_price"])

    def test_swing_retest_levels_mirror(self):
        rng = random.Random(9)
        for _ in range(200):
            bars = []
            for _ in range(20):
                low = 9500+rng.randint(0, 400)
                bars.append(dict(low=low/100, high=(low+rng.randint(20, 300))/100))
            close = round(max(b["high"] for b in bars)*100)+rng.randint(1, 80)
            def row(prior, price):
                return dict(bars=prior+[{}], metrics=dict(close=price/100),
                            indicators=dict(values=dict(atr14=2.5, ema20=1)))
            up, _ = levels.scenario(row(bars, close))
            other = [dict(low=round(200-b["high"], 2), high=round(200-b["low"], 2)) for b in bars]
            down, _ = levels.scenario(row(other, MIRROR-close), "short")
            self.assertEqual((up["risk"], up["reward"]), (down["risk"], down["reward"]))
            for a, b in (("invalidation", "invalidation"), ("target1", "target1"), ("target2", "target2"),
                         ("entry_low", "entry_high"), ("entry_high", "entry_low")):
                self.assertEqual(up[a], MIRROR-down[b])


class Findings(unittest.TestCase):
    """Each test pins current behaviour described in BREAKOUT_AUDIT.md. A fix should change it on purpose."""
    def test_f1_half_cent_prints_break_longs_but_not_shorts(self):
        def broke(side, prices, trigger):
            b = feeds.make_bar(None, [*prices, 100])
            bars = [[0, b.opening, b.high, b.low, b.close, b.volume], *(quiet(i, b.close) for i in range(1, 40))]
            stop, target = (trigger-300, trigger+300) if side == "long" else (trigger+300, trigger-300)
            return engine(idea(side, trigger, stop, target, bars), bars)["exit_30"]["status"]
        self.assertEqual(broke("long", (52.90, 53.005, 52.90, 52.95), 5300), "modelled")
        self.assertEqual(broke("short", (47.10, 47.10, 46.995, 47.05), 4700), "no_entry")

    def test_f2_modelled_spread_can_be_below_one_cent(self):
        cheap = execution_costs.estimate(700, 700, 1, 690, COSTS)
        self.assertLess(cheap["spread_usd"], 0.01)
        self.assertAlmostEqual(cheap["spread_usd"], 0.0028)
        self.assertAlmostEqual(execution_costs.estimate(2500, 2500, 1, 2400, COSTS)["spread_usd"], 0.01)

    def test_f3_break_bar_reaching_the_stop_is_unknown_though_no_order_gives_an_entry(self):
        def first(high, low):
            bars = [[0, 10000, high, low, 10000, 100], *(quiet(i) for i in range(1, 40))]
            return engine(idea("long", 10003, 9953, 10053, bars), bars)["exit_30"]["status"]
        self.assertEqual(first(10060, 9999), "no_entry")   # target before entry
        self.assertEqual(first(10002, 9950), "no_entry")   # stop before the break
        self.assertEqual(first(10006, 9950), "unresolved") # either order is one of those two endings

    def test_f4_reversal_risk_can_be_a_few_cents(self):
        bars = [[0, 10000, 10006, 9990, 10002, 100], [1, 10006, 10006, 9990, 9995, 100],
                *(quiet(i, 9995) for i in range(2, 40))]
        row = intraday_study.compare(idea("long", 10003, 9953, 10053, bars), bars, 40, COSTS)
        r = setup_study.evaluate(row, bars, COSTS)["reversal"]
        self.assertEqual((r["status"], r["risk_usd"]), ("modelled", .01))
        self.assertGreater(r["costs_usd"]/r["risk_usd"], 9)


    def test_f5_spy_label_can_depend_on_where_the_archive_starts(self):
        start = datetime(2025, 1, 1, tzinfo=timezone.utc)
        def label(closes):
            candles = [indicators.Candle(start+timedelta(days=i), *[Decimal(c)]*3) for i, c in enumerate(closes)]
            values = indicators.latest(candles)
            move = closes[-1]-closes[-21]
            return regime(dict(state="qualified", metrics=dict(close=closes[-1], move_pct=move), indicators=dict(values=values)))
        recent = [100]*29+[102]
        self.assertEqual(label(recent), "bullish")
        self.assertEqual(label([200]*70+recent), "mixed")


class Interpretation(unittest.TestCase):
    """Fixtures from the review of c8683f8, long and short."""
    def replay(self, bars):
        for side, series, t in (("long", bars, (10003, 9953, 10053)),
                                ("short", mirrored(bars), (9997, 10047, 9947))):
            r = engine(idea(side, *t, series), series)["exit_30"]
            yield r, series, 1 if side == "long" else -1, t

    def test_entry_already_inside_is_not_a_retest_and_reward_exceeds_risk(self):
        bars = [[0, 10000, 10006, 9990, 9992, 100], [1, 9992, 9994, 9940, 9945, 100]]
        for r, series, sign, (trigger, stop, target) in self.replay(bars+[quiet(i, 9945) for i in range(2, 40)]):
            entry = round(r["entry_reference"]*100)
            self.assertFalse(r["beyond_trigger_at_entry"])
            self.assertTrue(all(sign*(p-trigger) < 0 for b in series[1:] for p in b[1:5]))
            self.assertTrue(breakout_math.seen_inside(series, 1, sign, trigger))
            self.assertIsNone(breakout_math.retested(series, r, sign, trigger))
            self.assertEqual((sign*(target-entry), sign*(entry-stop)), (61, 39))

    def test_retest_counts_only_entries_beyond_and_only_while_open(self):
        def result(*rest):
            found = {breakout_math.retested(s, r, sign, t[0]) for r, s, sign, t in self.replay(after_break(*rest))}
            self.assertEqual(len(found), 1)
            return found.pop()
        away = [1, 10005, 10008, 10004, 10006, 100]
        def path(*rest):
            bars = [[0, 10000, 10006, 9999, 10005, 100], away, *rest]
            bars += [quiet(i, 10010) for i in range(len(bars), 60)]
            found = {breakout_math.retested(s, r, sign, t[0]) for r, s, sign, t in self.replay(bars)}
            self.assertEqual(len(found), 1)
            return found.pop()
        self.assertTrue(result())                                       # 100.02 trades in the entry minute
        self.assertFalse(path())
        self.assertTrue(path([2, 10006, 10007, 10003, 10006, 100]))     # exactly at the level counts
        self.assertFalse(path([2, 10040, 10055, 10030, 10050, 100], [3, 10050, 10050, 9990, 10000, 100]))
        self.assertIsNone(path([2, 10040, 10055, 9999, 10050, 100]))    # target and level in one minute
        self.assertFalse(path([2, 10060, 10065, 9999, 10050, 100]))     # target gap leaves at the open
        self.assertTrue(path([2, 9950, 9960, 9940, 9950, 100]))         # gap stop went through the level


    def test_target_minute_opening_at_or_inside_the_level_is_a_retest(self):
        """The case from the review of 288de1b. Levels 100.00, 99.50 and 100.50."""
        first = [0, 9995, 10006, 9990, 10005, 100]
        entry = [1, 10005, 10010, 10002, 10005, 100]
        for opening, low, expected in ((9995, 9990, True), (10000, 9990, True), (10000, 10000, True),
                                       (10001, 9990, None), (10001, 10000, None), (10001, 10001, False),
                                       (10050, 9990, False), (10055, 9990, False)):
            bars = [first, entry, [2, opening, 10060, low, 10055, 100], *(quiet(i, 10050) for i in range(3, 40))]
            for side, series, t in (("long", bars, (10000, 9950, 10050)),
                                    ("short", mirrored(bars), (10000, 10050, 9950))):
                with self.subTest(opening=opening, low=low, side=side):
                    r = engine(idea(side, *t, series), series)["exit_30"]
                    self.assertEqual((r["exit_reason"], r["exit_minute"], r["beyond_trigger_at_entry"]), ("target", 2, True))
                    self.assertIs(breakout_math.retested(series, r, 1 if side == "long" else -1, t[0]), expected)


class Totals(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch("market.paper_credentials", return_value=("test", "hidden")))
        self.enterContext(patch("minute_bars.time.sleep"))
        start = breadth.DISCOVERY[0]
        warmup, days = breadth.window(start)
        self.enterContext(patch("breadth.window", return_value=(warmup, days[:4])))
        self.enterContext(patch("breadth.DISCOVERY", (start,)))

    def run_cli(self, *args):
        out = StringIO()
        with redirect_stdout(out), patch("sys.stderr", StringIO()):
            self.assertEqual(breadth.main(args, root=self.root, now=test_breadth.NOW), 0)
        return out.getvalue()

    def test_each_candidate_counts_once_and_text_matches_json(self):
        with patch("feeds.download", side_effect=test_breadth.fixture):
            self.run_cli("--refresh")
        with patch("feeds.download", side_effect=AssertionError("offline")):
            doc, text = json.loads(self.run_cli("--format", "json")), self.run_cli()
        block = text.split("\n\n")
        table = next(b for b in block if "2× mean" in b).splitlines()
        rows = {line.split()[0] if not line.startswith("New") else " ".join(line.split()[:2]): line.split()
                for line in table if line.split()[0] in ("Original", "New", "Pooled")}
        checked = 0
        for label, total in doc["totals"].items():
            c = total["control"]
            self.assertEqual(total["candidates"], c["modelled"]+c["skipped"]+c["unresolved"])
            trades = total["risk"]["trades"]
            self.assertEqual(len({(t["session"], t["symbol"]) for t in trades}), c["modelled"])
            cells = rows[label][-9:]
            self.assertEqual([int(x) for x in cells[:4]],
                             [total["candidates"], c["skipped"], c["unresolved"], c["modelled"]])
            if not c["modelled"]:
                continue
            checked += 1
            self.assertAlmostEqual(sum(t["base_r"] for t in trades), c["sum_net_r"], places=5)
            self.assertEqual(cells[-3:], [f"{c[k]:+.3f}" for k in ("sum_net_r", "mean_net_r", "mean_double_cost_r")])
            # Doubling costs lowers the mean by exactly the mean cost, on the same trades.
            self.assertLess(c["mean_double_cost_r"], c["mean_net_r"])
        self.assertGreaterEqual(checked, 2)


if __name__ == "__main__":
    unittest.main()
