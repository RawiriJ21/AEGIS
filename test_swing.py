"""Synthetic price paths and private temporary snapshots only."""
from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
from datetime import timedelta
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import market
import sessions
import snapshots
from screening import build_report
from swing.levels import scenario
from swing.report import build_swing
from swing.scoring import WEIGHTS, regime, score
from swing.sizing import Budget
from test_market import DAY, NOW


def sample(symbols=("SPY", "AAPL"), count=50):
    end = sessions.DAYS.index(DAY) + 1
    dates = sessions.DAYS[end-count:end]
    series = {}
    for symbol in symbols:
        bars = [[str(day), 5000, 5100, 4900, 5000, 2_000_000] for day in dates]
        bars[-1][4] = 5100
        if symbol != "SPY":
            bars[-1][-1] *= 2
        series[symbol] = bars
    return dict(schema=1, source="market-history", started=NOW.isoformat(),
                symbols=list(symbols), bars=series, errors={})


def candidate():
    return build_report(1, sample(), NOW, details=True)["rows"][0]


class Scenarios(unittest.TestCase):
    def test_prior_range_excludes_today_and_cost_uses_upper_entry(self):
        row = candidate()
        row["bars"][-1].update(high=85, low=18)
        row["metrics"]["close"] = 50.75
        row["indicators"]["values"].update(ema20=50, atr14=1.001)
        plan, error = scenario(row)
        self.assertIsNone(error)
        self.assertEqual((plan["low20"], plan["high20"]), (4900, 5100))
        self.assertEqual((plan["entry_low"], plan["entry_high"], plan["atr"]), (5000, 5025, 101))
        self.assertEqual((plan["invalidation"], plan["risk"], plan["reward"]), (4899, 126, 75))
        self.assertEqual((plan["target1"], plan["target2"]), (5100, 5201))

    def test_breakout_uses_prior_range(self):
        row = candidate()
        row["metrics"]["close"] = 52
        plan, _ = scenario(row)
        self.assertEqual(plan["setup"], "breakout_retest")
        self.assertEqual((plan["entry_low"], plan["target1"], plan["target2"]), (5100, 5200, 5300))

    def test_invalid_scenarios_abstain(self):
        for close, atr in ((48, 1), (50, 0), (50, 60)):
            with self.subTest(close=close, atr=atr):
                row = candidate()
                row["metrics"]["close"] = close
                row["indicators"]["values"]["atr14"] = atr
                self.assertIsNone(scenario(row)[0])

    def test_market_regimes_and_missing_spy(self):
        row = candidate()
        self.assertEqual(regime(row), "bullish")
        row["metrics"].update(close=48, move_pct=0.25)
        self.assertEqual(regime(row), "mixed")
        row["metrics"]["move_pct"] = -1
        self.assertEqual(regime(row), "bearish")
        row["state"] = "manual_review"
        self.assertEqual(regime(row), "unknown")
        self.assertEqual(regime(None), "unknown")

    def test_rubric_is_auditable_and_bounded(self):
        row = candidate()
        row["indicators"]["values"].update(rsi14=60, macd=1, macd_histogram=0.1)
        plan, _ = scenario(row)
        plan.update(low5=4950, reward=300, risk=100)
        total, parts = score(row, plan, "bullish")
        self.assertEqual(total, 100)
        self.assertEqual({k: p["maximum"] for k, p in parts.items()}, WEIGHTS)
        for part in parts.values():
            self.assertEqual(part["points"], sum(x["points"] for x in part["checks"]))
        self.assertEqual(score(row, plan, "bearish")[0], 90)
        self.assertEqual(score(row, plan, "mixed")[0], 95)
        with self.assertRaises(ValueError):
            score(row, plan, "unknown")

    def test_exact_reward_thresholds_and_volume(self):
        row = candidate()
        plan, _ = scenario(row)
        for gain, points in ((99, 0), (100, 5), (149, 5), (150, 10), (200, 15), (300, 20)):
            plan.update(reward=gain, risk=100)
            self.assertEqual(score(row, plan, "mixed")[1]["reward_risk"]["points"], points)
        row["bars"][-1]["volume"] -= 1
        self.assertEqual(score(row, plan, "mixed")[1]["liquidity"]["points"], 15)


class OfflineReport(unittest.TestCase):
    def test_no_mutation_and_same_run_benchmark_even_if_filtered(self):
        record = sample()
        original = deepcopy(record)
        result = build_swing(1, record, NOW, DAY, "AAPL")
        self.assertEqual(record, original)
        self.assertEqual(result["regime"], "bullish")
        self.assertEqual(result["counts"], dict(requested=1, ranked=1, incomplete=0))
        self.assertEqual(result["rows"][0]["symbol"], "AAPL")
        self.assertEqual(result["rows"][0], build_swing(1, record, NOW)["rows"][0])

    def test_eligible_spy_also_gets_a_score(self):
        r = sample()
        r["bars"]["SPY"][-1][-1] *= 2
        self.assertEqual(build_swing(1, r, NOW)["counts"]["ranked"], 2)

    def test_high_score_does_not_hide_poor_reward_risk(self):
        row = build_swing(1, sample(), NOW, DAY, "AAPL")["rows"][0]
        self.assertEqual(row["score"], 70)
        self.assertLess(row["levels"]["reward_risk"], 1)
        self.assertIn("less than 1R", row["cautions"][0])

    def test_ties_then_descending_score(self):
        r = sample(("SPY", "JPM", "AAPL"))
        self.assertEqual([x["symbol"] for x in build_swing(1, r, NOW)["rows"]], ["AAPL", "JPM", "SPY"])
        r["bars"]["AAPL"][-1][-1] -= 1
        self.assertEqual([x["symbol"] for x in build_swing(1, r, NOW)["rows"]], ["JPM", "AAPL", "SPY"])

    def test_no_cross_run_benchmark_or_neutral_default(self):
        for r in (sample(("AAPL",)), sample()):
            if "SPY" in r["bars"]:
                r["bars"]["SPY"][-1][1:5] = [2500, 2600, 2400, 2500]
            doc = build_swing(1, r, NOW, DAY, "AAPL")
            self.assertEqual(doc["status"], "UNAVAILABLE")
            self.assertEqual(doc["rows"][0]["state"], "missing_benchmark")
            self.assertIsNone(doc["rows"][0]["score"])

    def test_short_history_and_manual_review_block_scoring(self):
        for n, expected in [(33, "insufficient_history"), (34, "ranked")]:
            doc = build_swing(1, sample(count=n), NOW, DAY, "AAPL")
            self.assertEqual(doc["rows"][0]["state"], expected)
        r = sample()
        r["bars"]["AAPL"][-1][1:5] = [3500, 3600, 3400, 3500]
        doc = build_swing(1, r, NOW)
        self.assertEqual(doc["status"], "PARTIAL")
        gap = next(x for x in doc["rows"] if x["symbol"] == "AAPL")
        self.assertEqual(gap["state"], "manual_review")
        self.assertEqual(gap["gaps"][0]["change_pct"], -30)
        self.assertIsNone(gap["levels"])
        self.assertIsNone(gap["score"])

    def test_unavailable_filtered_and_no_setup(self):
        r = sample(("AAPL", "SPY", "LMT"))
        r["bars"]["AAPL"][-1][1:5] = [4950, 5050, 4600, 4700]
        r["errors"]["LMT"] = "DNS lookup failed"
        doc = build_swing(1, r, NOW)
        self.assertEqual({x["state"] for x in doc["rows"]}, {"no_setup", "filtered", "excluded"})
        self.assertTrue(all(x["score"] is None for x in doc["rows"]))

    def test_replay_ignores_future_prices_and_volumes_for_spy_and_symbol(self):
        r = sample()
        past = DAY - timedelta(days=1)
        r["bars"]["AAPL"][-2][-1] *= 3
        expected = build_swing(1, r, NOW, past)
        self.assertEqual(expected["counts"]["ranked"], 1)
        for series in r["bars"].values():
            series[-1][1:] = [1500, 2500, 1000, 2000, 100_000_000]
        self.assertEqual(build_swing(1, r, NOW, past), expected)

    def test_stale_session_never_scores(self):
        doc = build_swing(1, sample(), NOW + timedelta(days=3))
        self.assertEqual(doc["status"], "UNAVAILABLE")
        self.assertEqual(doc["counts"]["ranked"], 0)


class SizingAndCLI(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "private"
        snapshots.save(sample(), self.root)
        self.no_net = patch("feeds.download", side_effect=AssertionError("network"))
        self.no_net.start()
        self.addCleanup(self.no_net.stop)

    def cli(self, *args):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr), patch("snapshots.save", side_effect=AssertionError):
            code = market.main(list(args), now=NOW, root=self.root)
        return code, stdout.getvalue(), stderr.getvalue()

    def test_position_limited_by_cash_and_risk(self):
        plan = dict(entry_high=5000, risk=250)
        for cash, risk, qty in (("100", "50", 1), ("5000", "10", 2), ("50", "2", 0), ("100.00", "5.00", 1)):
            self.assertEqual(Budget.parse(cash, risk, "0.6").shares(plan), qty)
        self.assertEqual(Budget.parse("100", "5", "0.5").shares(plan), 1)

    def test_invalid_budget(self):
        for values in (("0","0","1"), ("1","2","1"), ("2","1","0"), ("2","1","NaN"),
                       ("-5","1","1"), ("9.001","1","1"), ("200","1","1e6")):
            with self.assertRaises(ValueError):
                Budget.parse(*values)

    def test_size_privacy_and_single_symbol(self):
        with patch("market.ask_budget", return_value=Budget.parse("1234.56", "8.92", "0.612345")):
            code, out, err = self.cli("swing", "--symbols", "AAPL", "--size", "--format", "json")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(json.loads(out)["rows"][0]["whole_shares"], 2)
        for value in ("1234.56", "8.92", "0.612345"):
            self.assertNotIn(value, out)
        with patch("market.ask_budget", side_effect=AssertionError):
            self.assertEqual(self.cli("swing", "--size", "--symbols", "SPY")[0], 0)

    def test_offline_cli_and_json(self):
        args = ["swing", "--run", "1", "--as-of", str(DAY)]
        code, out, err = self.cli(*args, "--details")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Prior lows", out)
        self.assertIn("SPY bullish", out)
        code, raw, err = self.cli(*args, "--format", "json")
        self.assertEqual((code, err), (0, ""))
        doc = json.loads(raw)
        self.assertEqual(doc["schema"], "aegis.swing.v1")
        self.assertFalse(doc["backtested"])
        self.assertNotIn("bars", doc["rows"][0])
        self.assertEqual(json.loads(self.cli("scan", "--format", "json")[1])["schema"], "aegis.scan.v1")

    def test_no_hidden_prompt_on_invalid_or_piped_input(self):
        for args in (["refresh","--size"], ["swing","--size"], ["swing","--interval","1w"],
                     ["swing","--history","21"], ["swing","--size","--symbols","AAPL,SPY"]):
            with self.assertRaises(SystemExit):
                self.cli(*args)
        with patch("sys.stdin.isatty", return_value=False):
            code, out, err = self.cli("swing", "--size", "--symbols", "AAPL")
            self.assertEqual((code, out), (1, ""))
            self.assertIn("interactive", err)


if __name__ == "__main__":
    unittest.main()
