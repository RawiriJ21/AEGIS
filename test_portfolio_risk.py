"""Offline risk checks using synthetic observations only."""
from contextlib import redirect_stdout
from dataclasses import replace
from datetime import date
from io import StringIO
import json
from math import sqrt
from statistics import covariance, stdev
import unittest

from portfolio_risk import Position, Observation, audit, demo, main

BEFORE = date(2024, 7, 8)
DAYS = [date(2024, 7, d) for d in (1, 2, 3, 5)]
BOOK = [Position("A", 300), Position("B", 100)]
A = [1, 4, 2, 9]
B = [-5, 2, 1, 0]


def sample(key, series):
    return [Observation(key, d, d, x) for d, x in zip(DAYS, series, strict=True)]


ROWS = sample("A", A) + sample("B", B)


def check(book=BOOK, rows=ROWS, cash=0):
    return audit(book, rows, before=BEFORE, lookback=4, cash_cents=cash)


class RiskTests(unittest.TestCase):
    def test_portfolio_covariance_and_stress(self):
        doc = check()
        self.assertEqual((doc["first"], doc["last"]), ("2024-07-01", "2024-07-05"))
        self.assertEqual(doc["weights"], {"A": .75, "B": .25})
        self.assertAlmostEqual(doc["effective_names"], 1.6)
        r = doc["risk"]
        diag = (.75*stdev(A))**2 + (.25*stdev(B))**2
        actual = diag + 2*.75*.25*covariance(A, B)
        full = .75*stdev(A) + .25*stdev(B)
        self.assertAlmostEqual(r["vol_bp"], sqrt(actual))
        self.assertAlmostEqual(r["zero_corr_bp"], sqrt(diag))
        self.assertAlmostEqual(r["halfway_bp"], sqrt((actual + full**2)/2))
        self.assertAlmostEqual(r["perfect_corr_bp"], full)
        self.assertAlmostEqual(r["diversification_ratio"], full/sqrt(actual))
        self.assertAlmostEqual(r["pairs"]["mean"], covariance(A, B)/stdev(A)/stdev(B))
        self.assertAlmostEqual(r["contributions"]["A"]["share"],
                               (.75**2*stdev(A)**2 + .75*.25*covariance(A, B))/actual)

    def test_cash_scales_volatility_only(self):
        cash, base = check(cash=400), check()
        self.assertEqual(cash["cash_weight"], .5)
        self.assertEqual(cash["effective_names"], base["effective_names"])
        for metric in ("vol_bp", "perfect_corr_bp", "halfway_bp", "zero_corr_bp"):
            self.assertAlmostEqual(2*cash["risk"][metric], base["risk"][metric])
        self.assertEqual(cash["risk"]["contributions"]["B"]["share"],
                         base["risk"]["contributions"]["B"]["share"])

    def test_single_name_no_pair(self):
        r = check(BOOK[:1], ROWS[:4])["risk"]
        self.assertEqual(r["pairs"]["count"], 0)
        self.assertIsNone(r["pairs"]["highest"])
        self.assertIsNone(r["pairs"]["mean"])
        self.assertAlmostEqual(r["contributions"]["A"]["share"], 1)
        self.assertAlmostEqual(r["vol_bp"], stdev(A))

    def test_negative_contribution_is_retained(self):
        r = check(rows=sample("A", A)+sample("B", [-x for x in A]))["risk"]
        self.assertAlmostEqual(r["pairs"]["mean"], -1)
        self.assertAlmostEqual(r["contributions"]["A"]["share"], 1.5)
        self.assertAlmostEqual(r["contributions"]["B"]["share"], -.5)

    def test_cancellation_suppresses_unstable_ratios(self):
        for eps in (0, 1e-14):
            xs = [-3*x for x in A]
            xs[0] += eps
            r = check(rows=sample("A", A)+sample("B", xs))["risk"]
            self.assertAlmostEqual(r["vol_bp"], 0)
            self.assertIsNone(r["contributions"])
            self.assertIsNone(r["diversification_ratio"])
            self.assertGreater(r["halfway_bp"], 0)

    def test_missing_and_constant_series_keep_capital_evidence(self):
        doc = check(rows=sample("A", [.1]*4)+sample("B", B)[1:])
        self.assertEqual(doc["missing"], {"B": ["2024-07-01"]})
        self.assertEqual(doc["flat"], ["A"])
        self.assertIsNone(doc["risk"])
        self.assertEqual(doc["total_cents"], 400)
        self.assertIsNone(check(rows=ROWS[4:])["risk"])

    def test_late_values_cannot_fill_a_gap_or_replace_prior_values(self):
        late = replace(ROWS[0], known=BEFORE, return_bp=9000)
        current = Observation("A", BEFORE, BEFORE, 6000)
        future = date(2024, 7, 9)
        extra = [late, current, Observation("B", future, future, -7000)]
        self.assertEqual(check(), check(rows=ROWS + extra))
        doc = check(rows=ROWS[1:]+extra)
        self.assertIsNone(doc["risk"])
        self.assertEqual(doc["missing"], {"A": ["2024-07-01"]})

    def test_prior_value_known_later_but_before_decision(self):
        self.assertEqual(check(), check(rows=[replace(ROWS[0], known=DAYS[-1])] + ROWS[1:]))

    def test_bad_dates_and_duplicates(self):
        holiday = date(2024, 7, 4)
        for item in (ROWS[0], replace(ROWS[1], known=DAYS[0]), replace(ROWS[0], security_id="C"),
                     Observation("A", holiday, holiday, 1)):
            with self.assertRaises(ValueError):
                check(rows=ROWS+[item])
        for day, length in ((holiday, 4), (BEFORE, True), (BEFORE, 1), (BEFORE, 50000)):
            with self.assertRaises(ValueError):
                audit(BOOK, ROWS, before=day, lookback=length)

    def test_invalid_returns_and_positions(self):
        for value in (True, float("nan"), float("inf"), -10001, "3"):
            with self.assertRaises(ValueError):
                check(rows=[replace(ROWS[0], return_bp=value)]+ROWS[1:])
        for bad in ([], BOOK+BOOK, [Position("", 1)], [Position("A", True)],
                    [Position("A", 0)], [Position("A", -1)], [Position("A", 1.1)]):
            with self.assertRaises(ValueError):
                check(book=bad)
        with self.assertRaises(ValueError):
            check(cash=-100)

    def test_order_independence_and_closest_pair(self):
        three = BOOK+[Position("C", 200)]
        obs = ROWS+sample("C", [x+9 for x in B])
        doc = check(three, obs)
        self.assertEqual(doc, check(reversed(three), reversed(obs)))
        pairs = doc["risk"]["pairs"]
        self.assertEqual(pairs["count"], 3)
        self.assertEqual(pairs["highest"]["ids"], ["B", "C"])
        self.assertEqual(pairs["highest_by_name"]["C"]["peer"], "B")

    def test_demo_targets_and_reconciliation(self):
        cases = demo()
        self.assertAlmostEqual(cases["Equal"]["risk"]["vol_bp"], 100/sqrt(5))
        self.assertAlmostEqual(cases["Shared factor"]["risk"]["vol_bp"], 100*sqrt(.92))
        self.assertAlmostEqual(cases["Move together"]["risk"]["vol_bp"], 100)
        self.assertAlmostEqual(cases["60% in A"]["risk"]["contributions"]["A"]["share"], .9)
        self.assertAlmostEqual(cases["A 3x volatility"]["risk"]["contributions"]["A"]["share"], 9/13)
        for report in cases.values():
            r = report["risk"]
            self.assertAlmostEqual(sum(v["bp"] for v in r["contributions"].values()), r["vol_bp"])
            self.assertAlmostEqual(sum(v["share"] for v in r["contributions"].values()), 1)

    def test_cluster_of_three_stands_out_against_two_unrelated_holdings(self):
        r = demo()["A-C correlated"]["risk"]
        self.assertAlmostEqual(r["pairs"]["mean"], .27)
        self.assertAlmostEqual(r["pairs"]["highest"]["rho"], .9)
        self.assertAlmostEqual(sum(r["contributions"][k]["share"] for k in "ABC"), 8.4/10.4)
        for key in "ABC":
            self.assertIn(r["pairs"]["highest_by_name"][key]["peer"], "ABC")

    def test_cli_outputs(self):
        with redirect_stdout(StringIO()) as output:
            main(["--demo", "--format", "json"])
        self.assertEqual(json.loads(output.getvalue()), dict(synthetic=True, cases=demo()))
        with redirect_stdout(StringIO()) as output:
            main(["--demo", "--details"])
        self.assertIn("synthetic only", output.getvalue())
        self.assertIn("69.2%", output.getvalue())
        self.assertIn("Risk share", output.getvalue())
