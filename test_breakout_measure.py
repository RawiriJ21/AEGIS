"""One-cent spread stress and pre-entry classification. Made-up bars only."""
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from decimal import Decimal as D
from io import StringIO
from itertools import permutations
import json
from pathlib import Path
import random
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import breadth
import breakout_measure as bm
import execution_costs
import intraday_study
import setup_study
import test_breadth

COSTS = execution_costs.assumptions(4, 3)
MIRROR = 20000
LONG = (10003, 9953, 10053)


def mirrored(bars):
    return [[i, MIRROR-o, MIRROR-l, MIRROR-h, MIRROR-c, v] for i, o, h, l, c, v in bars]


def replay(bars, short=False, levels=LONG, expected=None, daily_open=None):
    """A long story, or its mirror image."""
    trigger, stop, target = levels
    if short:
        bars, (trigger, stop, target) = mirrored(bars), (MIRROR-x for x in levels)
    row = dict(symbol="SIM", side="short" if short else "long", status="order_unknown", trigger=trigger/100,
               invalidation=stop/100, target=target/100, open=(daily_open or bars[0][1])/100,
               high=max(b[2] for b in bars)/100, low=min(b[3] for b in bars)/100)
    row = intraday_study.compare(row, bars, expected or len(bars), COSTS)
    row["setups"] = setup_study.evaluate(row, bars, COSTS)
    return row


def quiet(i, price=10000):
    return [i, price, price+1, price-1, price, 100]


def filled(*bars, n=40, price=10000):
    return [*bars, *(quiet(i, price) for i in range(len(bars), n))]


def endings(bars, levels, hold=30):
    """Every result reachable by reordering the touches inside each minute. Long side only."""
    trigger, stop, target = levels
    def touches(b):
        return [name for name, hit in (("break", b[2] > trigger), ("stop", b[3] <= stop), ("target", b[2] >= target)) if hit]
    for i, b in enumerate(bars):
        if b[1] <= stop or b[1] > trigger:
            return {"no_entry"}
        seen = touches(b)
        if not seen:
            continue
        results = set()
        for order in permutations(seen):
            if "target" in order and order.index("target") < order.index("break"):
                continue  # Price passes the level on its way to the target.
            if order[0] == "stop" or len(order) > 1:
                results.add("no_entry")  # Cancelled first, or finished before the next minute.
            else:
                results |= held(bars, i+1, levels, hold, touches)
        return results
    return {"no_entry"}


def held(bars, entry, levels, hold, touches):
    trigger, stop, target = levels
    if entry == len(bars) or not stop < bars[entry][1] < target:
        return {"no_entry"}
    for b in bars[entry:entry+hold]:
        if b[1] <= stop or b[1] >= target:
            return {"stop" if b[1] <= stop else "target"}
        if out := {name for name in touches(b) if name != "break"}:
            return out
    return {"time"}


class PreEntry(unittest.TestCase):
    def both(self, bars, **kw):
        long, short = (replay(bars, side, **kw) for side in (False, True))
        a, b = bm.classify(long), bm.classify(short)
        self.assertEqual([a.get(k) for k in ("status", "reason", "minute", "exit_reason")],
                         [b.get(k) for k in ("status", "reason", "minute", "exit_reason")])
        return a, long

    def test_break_minute_with_the_stop_is_no_entry(self):
        for minute in (0, 1, 12):
            for high in (10006, 10060):  # Without and with the target in the same minute.
                bars = filled(*(quiet(i) for i in range(minute)), [minute, 10000, high, 9950, 10000, 100])
                got, row = self.both(bars)
                self.assertEqual((got["status"], got["reason"], got["minute"]), ("no_entry", bm.CANCELLED, minute))
                self.assertEqual(got["baseline"], "unresolved")
                self.assertEqual(endings(bars, LONG), {"no_entry"})
                # The raw sequence and the baseline status are preserved.
                self.assertEqual(row["outcomes"]["immediate"]["sequence"]["status"], "order_unknown")
                self.assertEqual(row["setups"]["exit_30"]["status"], "unresolved")

    def test_double_touch_after_entry_stays_unknown(self):
        broke = [0, 10000, 10006, 9999, 10002, 100]
        for minute in (1, 2, 30):
            bars = filled(broke, *(quiet(i, 10002) for i in range(1, minute)), [minute, 10002, 10060, 9950, 10000, 100])
            got, _ = self.both(bars)
            self.assertEqual(got["status"], "unresolved")
            self.assertEqual(endings(bars, LONG), {"stop", "target"})
        # One minute after the cap, the trade has already closed.
        bars = filled(broke, *(quiet(i, 10002) for i in range(1, 31)), [31, 10002, 10060, 9950, 10000, 100])
        self.assertEqual(self.both(bars)[0]["exit_reason"], "hold_limit")

    def test_data_problems_stay_unknown(self):
        bars = filled([0, 10000, 10006, 9950, 10000, 100])
        self.assertEqual(self.both(bars)[0]["status"], "no_entry")
        for cut in (bars[:20]+bars[21:], bars[:-1], bars[1:]):
            self.assertEqual(self.both(cut, expected=40)[0]["status"], "unresolved")
        self.assertEqual(bm.classify(replay(bars, daily_open=10001))["status"], "unresolved")
        self.assertEqual(bm.classify(replay(bars, short=True, daily_open=10001))["status"], "unresolved")

    def test_random_paths_match_every_possible_order(self):
        rng, seen = random.Random(12), Counter()
        for case in range(3000):
            width, price, bars = rng.choice((5, 12, 30)), 10000, []
            for i in range(36):
                o = price+rng.choice((0, 0, 0, 1, -1, 4, -4))
                price = o+rng.randint(-5, 5)
                wick = 40 if rng.random() < .08 else 0
                bars.append([i, o, max(o, price)+rng.randint(0, 5)+wick, min(o, price)-rng.randint(0, 5)-wick, price, 100])
            levels = (10003, 10003-width, 10003+width)
            possible = endings(bars, levels)
            for short in (False, True):
                got = bm.classify(replay(bars, short, levels))
                with self.subTest(case=case, short=short):
                    if len(possible) > 1:
                        self.assertEqual(got["status"], "unresolved")
                    elif possible == {"no_entry"}:
                        self.assertEqual(got["status"], "no_entry")
                    else:
                        reason = {"gap_stop": "stop", "hold_limit": "time", "time_exit": "time"}.get(
                            got["exit_reason"], got["exit_reason"])
                        self.assertEqual({reason}, possible)
                seen["moved" if "baseline" in got else got["status"]] += 1
        self.assertTrue(all(seen[k] > 100 for k in ("moved", "unresolved", "no_entry", "modelled")), seen)


def by_hand(side, entry, last, stop, floor):
    """Decimal dollars, one leg at a time."""
    entry, last, stop = D(entry), D(last), D(stop)
    cost = D(0)
    for price in (entry, last):
        cost += max(price*D("0.0004"), D(floor))/2 + price*D("0.0003")
    gross = last-entry if side == "long" else entry-last
    return cost, (gross-cost)/abs(entry-stop), (gross-2*cost)/abs(entry-stop)


class OneCent(unittest.TestCase):
    def trade(self, side, entry, last, stop):
        cents = [round(D(x)*100) for x in (entry, last, stop)]
        return dict(side=side, stop=float(stop), entry_reference=float(entry), exit_reference=float(last),
                    **execution_costs.estimate(cents[0], cents[1], 1 if side == "long" else -1, cents[2], COSTS))

    def test_legs_are_charged_separately_on_both_sides(self):
        for side, entry, last, stop, raised in (
                ("long", "7.00", "7.10", "6.90", 2), ("short", "7.00", "6.90", "7.10", 2),
                ("long", "24.90", "25.10", "24.50", 1), ("short", "25.10", "24.90", "25.50", 1),
                ("long", "25.00", "25.00", "24.00", 0), ("short", "25.00", "25.00", "26.00", 0),
                ("long", "100.00", "101.00", "99.00", 0), ("short", "100.00", "99.00", "101.00", 0)):
            with self.subTest(side=side, entry=entry):
                t = self.trade(side, entry, last, stop)
                before = deepcopy(t)
                s = bm.one_cent(t, COSTS)
                cost, net, double = by_hand(side, entry, last, stop, "0.01")
                self.assertEqual(s["legs_raised"], raised)
                self.assertAlmostEqual(s["costs_usd"], float(cost), places=12)
                self.assertAlmostEqual(s["net_r"], float(net), places=12)
                self.assertAlmostEqual(s["double_r"], float(double), places=12)
                self.assertEqual(t, before)
                base, net, _ = by_hand(side, entry, last, stop, "0")
                self.assertAlmostEqual(t["costs_usd"], float(base), places=12)
                self.assertAlmostEqual(t["net_r"], float(net), places=6)
                (self.assertGreater if raised else self.assertAlmostEqual)(s["costs_usd"], t["costs_usd"])

    def test_one_raised_leg_does_not_raise_the_other(self):
        s = bm.one_cent(self.trade("long", "20.00", "40.00", "19.00"), COSTS)
        self.assertAlmostEqual(s["spread_usd"], 0.005+0.008)  # Half of 1c, then half of 1.6c.

    def test_stress_never_costs_less_than_the_baseline(self):
        rng = random.Random(4)
        for _ in range(500):
            entry = rng.randint(200, 6000)
            side = rng.choice(("long", "short"))
            stop = entry+(-50 if side == "long" else 50)
            t = self.trade(side, *(str(D(x)/100) for x in (entry, max(1, entry+rng.randint(-150, 150)), stop)))
            self.assertGreaterEqual(bm.one_cent(t, COSTS)["costs_usd"], t["costs_usd"]-1e-12)


class Report(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch("market.paper_credentials", return_value=("test", "hidden")))
        self.enterContext(patch("minute_bars.time.sleep"))
        start = breadth.DISCOVERY[0]
        warmup, days = breadth.window(start)
        self.enterContext(patch("breadth.window", return_value=(warmup, days[:4])))
        self.enterContext(patch("breadth.DISCOVERY", (start,)))

    def run_cli(self, *args, code=0):
        out = StringIO()
        with redirect_stdout(out), redirect_stderr(StringIO()):
            self.assertEqual(breadth.main(args, root=self.root, now=test_breadth.NOW), code)
        return out.getvalue()

    def test_baseline_report_is_unchanged_and_measure_is_offline(self):
        def fixture(host, url, paper):
            raw = json.loads(test_breadth.fixture(host, url, paper))
            for symbol, bars in raw.get("bars", {}).items():
                # AMD reaches the level and the stop in the first regular minute, which leaves it unknown.
                if symbol == "AMD" and len(bars) == 390:
                    bars[0]["l"] = 45
            return json.dumps(raw).encode()
        with patch("feeds.download", side_effect=fixture):
            text = self.run_cli("--refresh")
        with patch("feeds.download", side_effect=AssertionError("offline")):
            plain = json.loads(self.run_cli("--format", "json"))
            self.assertEqual(self.run_cli(), text)
            doc = json.loads(self.run_cli("--measure", "--format", "json"))
            shown = self.run_cli("--measure")
            m = doc.pop("measure")
            self.assertEqual(doc["windows"][0].pop("measure"), m)
            self.assertEqual(doc, plain)
            for flags in (("--measure", "--reserve"), ("--measure", "--audit"), ("--measure", "--refresh")):
                if flags[1] == "--reserve":
                    self.run_cli(*flags, code=1)
                else:
                    with self.assertRaises(SystemExit):
                        self.run_cli(*flags)
        control = plain["totals"]["Pooled"]["control"]
        v = m["all"]
        self.assertGreater(v["moved"], 0)
        self.assertEqual(v["baseline"], dict(no_entry=control["skipped"], unknown=control["unresolved"]))
        self.assertEqual(v["corrected"], dict(no_entry=control["skipped"]+v["moved"], unknown=control["unresolved"]-v["moved"]))
        self.assertEqual(v["candidates"], v["trades"]+sum(v["corrected"].values()))
        self.assertEqual((v["trades"], v["spread_4bp"]["mean_r"], v["spread_4bp"]["double_r"]),
                         (control["modelled"], control["mean_net_r"], control["mean_double_cost_r"]))
        for key in ("candidates", "trades", "moved", "raised"):
            self.assertEqual(v[key], m["long"][key]+m["short"][key])
        self.assertIn("Baseline reports are unchanged", shown)
        self.assertIn("stress case", shown)

    def test_reserve_is_refused_before_any_folder_is_read(self):
        with patch("breadth.private_folder", side_effect=AssertionError("read a folder")):
            for blocked in ("reserve", "refresh", "audit", "matched", "ex_tech", "tech_audit"):
                flags = dict(reserve=False, refresh=False) | {blocked: True}
                with self.subTest(blocked=blocked), self.assertRaisesRegex(ValueError, "Measurement requires"):
                    breadth.study(self.root, flags.pop("reserve"), flags.pop("refresh"), None, measure=True, **flags)

    def test_no_trades_has_no_estimate(self):
        empty = bm.summarize([dict(rows=[])], COSTS)
        self.assertEqual((empty["candidates"], empty["spread_one_cent"]["mean_bp"]), (0, None))


if __name__ == "__main__":
    unittest.main()
