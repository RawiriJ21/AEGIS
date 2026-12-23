import contextlib
from datetime import date
import io
import json
from math import exp, log, sqrt
import random
from statistics import fmean
import unittest
from unittest.mock import patch

import confidence as c
import confidence_check as check
import payoffs
import regimes
import sessions
from test_trade_ledger import done, facts, unknown
from trade_ledger import Ledger

START, END = date(2023, 1, 3), date(2025, 6, 30)
PLAN = c.plan(START, END, 1, 7)
DAYS = [d for d in sessions.DAYS if START <= d <= END]


def random_blocks(rng, count, empty=0.0):
    rows = []
    for i in range(count):
        n = 0 if rng.random() < empty else rng.randrange(1, 15)
        rows.append([n, sum(rng.expovariate(1/40) for _ in range(n)), sum(rng.expovariate(1/35) for _ in range(n))])
    return rows


def book(rows, side="long"):
    ledger = Ledger()
    for n, (day, net) in enumerate(rows):
        sign = 1 if side == "long" else -1
        offset = "-05:00"
        key = ledger.decide(**facts(str(day), n, side, decided=f"{day}T12:00:00{offset}"))
        ledger.resolve(key, **done(str(day), exit=f"{100+sign*net/100:.4f}", entered=f"{day}T12:01:00{offset}",
                                   exited=f"{day}T12:31:00{offset}"))
    return ledger


class Plans(unittest.TestCase):
    def test_block_length_follows_the_longest_hold(self):
        self.assertEqual([c.plan(START, END, h, 0)["block"] for h in (1, 2, 3, 5, 10, 21)], [20, 20, 24, 40, 80, 168])

    def test_changed_or_invalid_plans_are_refused(self):
        self.assertNotEqual(PLAN["id"], c.plan(START, END, 1, 8)["id"])
        for change in (dict(block=10), dict(min_blocks=2), dict(anchor="2023-01-04"), dict(hold=2), dict(seed=1), dict(draws=99)):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "changed"):
                c.report(Ledger(), {**PLAN, **change})
        with self.assertRaises(ValueError):
            c.report(Ledger(), {})
        for bad in ((date(2023, 1, 1), END, 1, 0), (END, START, 1, 0), (START, END, 0, 0), (START, END, 1.0, 0), (START, END, 1, -1)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                c.plan(*bad)

    def test_unscheduled_or_out_of_calendar_fills_are_refused(self):
        for first, last in (("2023-03-04", "2023-03-04"), ("2023-03-04", "2023-03-06"),
                            ("2023-03-03", "2023-03-05"), ("2029-05-21", "2029-05-21")):
            ledger = Ledger()
            key = ledger.decide(**facts("2023-03-03"))
            ledger.resolve(key, **done(first, exited=f"{last}T10:31:00-05:00", recorded=f"{last}T17:00:00-05:00"))
            with self.subTest(first=first, last=last), self.assertRaisesRegex(ValueError, "scheduled"):
                c.report(ledger, PLAN)

    def test_longer_holds_than_planned_are_refused(self):
        # Friday to Monday touches two sessions.
        ledger = Ledger()
        key = ledger.decide(**facts("2023-03-03"))
        ledger.resolve(key, **done("2023-03-03", exited="2023-03-06T10:00:00-05:00", recorded="2023-03-06T18:00:00-05:00"))
        with self.assertRaisesRegex(ValueError, "longer than the plan"):
            c.report(ledger, PLAN)
        self.assertEqual(c.report(ledger, c.plan(START, END, 2, 7))["plan"]["block"], 20)


class Expectancy(unittest.TestCase):
    def test_student_t_values(self):
        for df, known in ((7, 2.3646), (10, 2.2281), (19, 2.0930), (30, 2.0423), (60, 2.0003)):
            self.assertAlmostEqual(regimes.quantile(df), known, delta=0.002)

    def test_agrees_with_the_regime_report_when_blocks_are_even(self):
        """An older, separate calculation of the same range."""
        rng = random.Random(1)
        for _ in range(100):
            each, count = rng.randrange(1, 9), rng.randrange(6, 30)
            days = [20*b+i for b in range(count) for i in rng.sample(range(20), each)]
            values = {str(d): (rng.expovariate(1/40), rng.expovariate(1/35)) for d in days}
            mine = c.expectancy(c.grouped([(int(d), *v) for d, v in values.items()], 20, 30))
            old = regimes.estimate({d: g-x for d, (g, x) in values.items()}, {d: int(d) for d in values})
            self.assertEqual(mine["occupied"], old["blocks"])
            for a, b in (("value", "mean"), ("low", "low"), ("high", "high")):
                self.assertAlmostEqual(mine[a], old[b], places=8) if old[b] is not None else self.assertIsNone(mine[a])

    def test_error_matches_leaving_out_each_block(self):
        rng = random.Random(3)
        for _ in range(100):
            rows = random_blocks(rng, rng.randrange(10, 40), empty=0.1)
            used = [r for r in rows if r[0]]
            def mean(some):
                return sum(r[1]-r[2] for r in some)/sum(r[0] for r in some)
            whole, n = mean(used), len(used)
            error = sqrt((n-1)/n*sum((mean(used[:i]+used[i+1:])-whole)**2 for i in range(n)))
            e = c.expectancy(rows)
            if n >= 8:
                self.assertAlmostEqual((e["high"]-e["low"])/2, regimes.quantile(n-1)*error, places=8)

    def test_hand_calculation(self):
        # Means 1 to 8, one date each. Mean 4.5, variance 6, so the error is sqrt(6/8).
        e = c.expectancy([[1, float(i), 0.0] for i in range(1, 9)])
        self.assertAlmostEqual(e["value"], 4.5)
        self.assertAlmostEqual(e["high"]-4.5, 2.3646*sqrt(6/8), delta=0.002)

    def test_eight_occupied_blocks_are_needed_and_empty_ones_do_not_count(self):
        rows = random_blocks(random.Random(2), 8)
        short = c.expectancy(rows[:7]+[[0, 0.0, 0.0]]*5)
        self.assertEqual((short["occupied"], short["empty"], short["low"]), (7, 5, None))
        self.assertIsNotNone(short["value"])
        self.assertIn("Fewer than 8", short["withheld"])
        full, padded = c.expectancy(rows), c.expectancy(rows+[[0, 0.0, 0.0]]*5)
        self.assertIsNone(full["withheld"])
        self.assertEqual([full[k] for k in ("value", "low", "high")], [padded[k] for k in ("value", "low", "high")])

    def test_dates_keep_equal_weight_when_blocks_are_uneven(self):
        rows = [[1, 100.0, 0.0]]+[[9, 0.0, 90.0]]*8
        self.assertAlmostEqual(c.expectancy(rows)["value"], (100-720)/73)


class ProfitFactor(unittest.TestCase):
    def test_second_bootstrap_agrees(self):
        """A plain version that builds every resample and measures it from scratch."""
        def measure(rows):
            used = [r for r in rows if r[0]]
            gain, loss = sum(r[1] for r in used), sum(r[2] for r in used)
            parts = [r[1]/gain-r[2]/loss for r in used]
            return log(gain/loss), sqrt(len(used)/(len(used)-1)*sum(x*x for x in parts))
        rng = random.Random(4)
        for seed in range(4):
            rows = random_blocks(rng, 40, empty=0.25)
            got, draw, ts = c.profit_factor(rows, seed), random.Random(seed), []
            centre, error = measure(rows)
            for _ in range(999):
                m, s = measure(draw.choices(rows, k=40))
                ts.append((m-centre)/s)
            ts.sort()
            self.assertAlmostEqual(got["value"], exp(centre))
            self.assertAlmostEqual(got["low"], exp(centre-ts[974]*error), places=7)
            self.assertAlmostEqual(got["high"], exp(centre-ts[24]*error), places=7)

    def test_twenty_occupied_blocks_are_needed(self):
        rows = random_blocks(random.Random(5), 20)
        less = c.profit_factor(rows[:19]+[[0, 0.0, 0.0]]*10, 1)
        self.assertEqual((less["occupied"], less["low"]), (19, None))
        self.assertIn("Fewer than 20", less["withheld"])
        self.assertIsNone(c.profit_factor(rows, 1)["withheld"])

    def test_empty_blocks_stay_in_the_draw(self):
        rows = random_blocks(random.Random(6), 25)
        a, b = c.profit_factor(rows, 1), c.profit_factor(rows+[[0, 0.0, 0.0]]*25, 1)
        self.assertEqual(a["value"], b["value"])
        self.assertEqual(b["empty"], 25)
        self.assertNotEqual((a["low"], a["high"]), (b["low"], b["high"]))

    def test_undefined_cases_are_withheld(self):
        wins = [[1, 10.0, 0.0]]*25
        self.assertEqual((c.profit_factor(wins, 1)["value"], c.profit_factor(wins, 1)["withheld"]), (None, "No losses"))
        rare = c.profit_factor(wins+[[1, 0.0, 5.0]], 1)
        self.assertIn("Too many resamples", rare["withheld"])
        self.assertEqual(rare["value"], 50)
        same = c.profit_factor([[2, 10.0, 5.0]]*25, 1)
        self.assertIn("No usable spread", same["withheld"])
        self.assertEqual(c.profit_factor([[0, 0.0, 0.0]]*25, 1)["withheld"], "No scored trade")

    def test_decimal_ratios_with_no_spread_do_not_create_precision(self):
        for blocks in ([[1, 3.2, 5.3]]*24, [[1, 3.2*i, 5.3*i] for i in range(1, 25)]):
            result = c.profit_factor(blocks, 1)
            self.assertAlmostEqual(result["value"], 3.2/5.3)
            self.assertEqual(result["withheld"], "No usable spread between blocks")
            self.assertIsNone(result["low"])
            self.assertIsNone(result["high"])

    def test_swapping_gains_and_losses_mirrors_the_range(self):
        rows = random_blocks(random.Random(8), 40)
        a, b = c.profit_factor(rows, 1), c.profit_factor([[n, x, g] for n, g, x in rows], 1)
        # The two ends use opposite tails of the same draws.
        self.assertAlmostEqual(a["low"]*b["high"], 1, places=9)
        self.assertAlmostEqual(a["high"]*b["low"], 1, places=9)


class Report(unittest.TestCase):
    def test_estimates_equal_m1_and_m1_is_unchanged(self):
        ledger = c.example()
        doc = c.report(ledger, PLAN)
        exact = payoffs.measure(ledger, START, END)
        self.assertEqual(doc["payoffs"], payoffs.plain(exact))
        for side in ("long", "short", "all"):
            for case, v in exact["blocks"][0][side]["cases"].items():
                got = doc["ranges"][0][side][case]
                self.assertAlmostEqual(got["expectancy"]["value"], float(v["by_date"]["expectancy"]), places=9)
                self.assertAlmostEqual(got["profit_factor"]["value"], float(v["by_date"]["profit_factor"]), places=9)
                self.assertEqual(got["expectancy"]["occupied"]+got["expectancy"]["empty"], doc["blocks"])
        # A fresh but identical plan and ledger must give the same draws.
        self.assertEqual(c.report(c.example(), c.plan(START, END, 1, 7)), doc)
        json.dumps(doc, allow_nan=False)

    def test_mirrored_trades_give_the_same_expectancy_range(self):
        rng = random.Random(9)
        rows = [(d, rng.gauss(5, 60)) for d in DAYS if rng.random() < 0.4]
        free = dict(spread_bps=0, slippage_bps=0)
        a = c.report(book(rows), PLAN, free)["ranges"][0]["long"]["baseline"]["expectancy"]
        b = c.report(book(rows, "short"), PLAN, free)["ranges"][0]["short"]["baseline"]["expectancy"]
        for k in ("value", "low", "high"):
            self.assertAlmostEqual(a[k], b[k], places=9)

    def test_unknown_results_stay_out_of_the_range_and_in_the_counts(self):
        ledger = book([(d, 10+i % 7) for i, d in enumerate(DAYS[:200])])
        before = c.report(ledger, PLAN)
        key = ledger.decide(**facts(str(DAYS[5]), 999, decided=f"{DAYS[5]}T12:00:00-05:00"))
        ledger.resolve(key, **unknown(str(DAYS[5])))
        after = c.report(ledger, PLAN)
        self.assertEqual(before["ranges"], after["ranges"])
        self.assertEqual(after["payoffs"]["blocks"][0]["all"]["states"]["unknown"], 1)

    def test_demo_is_offline(self):
        with patch("socket.socket", side_effect=AssertionError("network")), patch("builtins.open", side_effect=AssertionError("file")):
            for form in ("text", "json"):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(c.main(["--demo", "--format", form]), 0)
                if form == "text":
                    self.assertIn("misses about 1 time in 20", out.getvalue())
        self.assertEqual(json.loads(out.getvalue())["schema"], "aegis.confidence.v1")


class Coverage(unittest.TestCase):
    def test_generator_matches_its_stated_truth(self):
        for name, case in check.CASES.items():
            rng, gain, loss, dates = random.Random(name), 0, 0, 0
            for _ in range(60):
                for _, g, x in check.results(rng, case, 1000):
                    gain, loss, dates = gain+g, loss+x, dates+1
            mean, factor = check.truth(case)
            with self.subTest(name=name):
                self.assertAlmostEqual((gain-loss)/dates, mean, delta=4)
                self.assertAlmostEqual(gain/loss, factor, delta=0.1)

    def test_generator_has_the_stated_spread_and_overlap(self):
        for hold in (1, 5, 10):
            case = dict(trades=1, common=0.3, hold=hold, active=1.1)
            nets = [g-x-check.EDGE for i in range(40) for _, g, x in check.results(random.Random(f"{hold}/{i}"), case, 1000)]
            spread = fmean(x*x for x in nets)
            tie = fmean(a*b for a, b in zip(nets, nets[1:]))/spread
            with self.subTest(hold=hold):
                self.assertAlmostEqual(sqrt(spread), check.SPREAD, delta=3)
                self.assertAlmostEqual(tie, 0.3*(hold-1)/hold, delta=0.03)

    def test_a_range_that_is_too_narrow_would_fail(self):
        def covered():
            found = [check.trial(("independent", 24, f"t/{i}", False)) for i in range(600)]
            return fmean(low <= 5 <= high for _, low, high in found)
        self.assertGreater(covered(), 0.925)
        with patch("confidence.quantile", return_value=1.5):
            self.assertLess(covered(), 0.90)

    def test_pass_mark(self):
        good = dict(covered=0.95, required=True)
        self.assertTrue(check.passed([good, dict(covered=0.3, required=False)]))
        for bad in (0.929, 0.971, None):
            self.assertFalse(check.passed([good, dict(covered=bad, required=True)]))


if __name__ == "__main__":
    unittest.main()
