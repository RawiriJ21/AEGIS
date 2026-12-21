"""Coverage, chronological separation and robustness checks with generated prices."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import archive
import feeds
import intraday_study as study
import market
import snapshots
from test_archive import api_rows, record, response
import test_intraday as fx
from test_intraday_study import pages, REFRESH, RUN
from test_swing import sample

TWO = REFRESH.replace("--end "+fx.DAY, "--end 2026-11-24")
SPLIT = RUN.replace("--end "+fx.DAY, "--end 2026-11-24").replace("2:1", "2:1,3:2") + " --holdout 2026-11-24"


def idea(symbol, side, net):
    if isinstance(net, str):
        execution = dict(status=net)
    else:
        execution = dict(status="modelled", net_usd=net, net_r=net, beyond_trigger_at_entry=True)
    return dict(symbol=symbol, side=side, outcomes={k: dict(execution=execution) for k in study.RULES})


def day(date, *rows):
    return dict(session=date, rows=rows, partial=False, spy_regime="mixed")


class Sensitivity(unittest.TestCase):
    def test_remove_entire_best_day_and_stock_separately(self):
        doc = study.period([
            day("2025-10-06", idea("SOFI", "long", 4), idea("CLF", "short", -1)),
            day("2025-10-07", idea("SOFI", "long", -2), idea("AMD", "short", 1)),
            day("2025-10-08", idea("JPM", "long", "unresolved")),
            day("2025-10-09")])
        self.assertEqual(doc["empty_sessions"], 1)
        for result in doc["summary"]:
            self.assertEqual(result["dates"], dict(groups=2, best="2025-10-06", remaining=2, mean_without_best=-.5))
            self.assertEqual(result["symbols"], dict(groups=3, best="SOFI", remaining=2, mean_without_best=0))
        self.assertEqual(doc["sides"]["short"][0]["mean_net_r"], 0)
        self.assertEqual(doc["sides"]["long"][0]["unresolved"], 1)
        self.assertEqual(doc["regimes"]["mixed"]["sessions"], 4)

    def test_single_result_cannot_survive_removal(self):
        r = study.period([day("2025-10-07", idea("SOFI", "long", .971))])["summary"][0]
        for key in ("dates", "symbols"):
            self.assertEqual(r[key]["remaining"], 0)
            self.assertIsNone(r[key]["mean_without_best"])

    def test_empty_sample_has_no_best_or_mean(self):
        for r in study.period([day("2025-10-07", idea("JPM", "short", "no_entry"))])["summary"]:
            self.assertIsNone(r["dates"]["best"])
            self.assertEqual(r["symbols"]["groups"], 0)
            self.assertIsNone(r["mean_net_r"])

    def test_tied_totals_use_lexical_order(self):
        rows = [idea("TM", "long", -1), idea("AAPL", "short", -1)]
        r = study.period([day("2025-10-07", *rows)])["summary"][0]
        self.assertEqual(r["symbols"]["best"], "AAPL")
        self.assertEqual(r["symbols"]["mean_without_best"], -1)


class Validation(unittest.TestCase):
    def setUp(self):
        self.fx = fx.ImportReplay()
        self.addCleanup(self.fx.doCleanups)
        self.fx.setUp()

    def fetch(self, cmd, data):
        out = StringIO()
        with patch("market.paper_credentials", return_value=True), patch("feeds.download", side_effect=data) as req:
            with redirect_stdout(out), redirect_stderr(StringIO()):
                code = market.main(cmd.split(), root=self.fx.root, now=fx.NOW)
        self.assertEqual(code, 0)
        return out.getvalue().strip(), [parse_qs(urlsplit(c.args[1]).query) for c in req.call_args_list]

    def offline(self, cmd, expected=0):
        with patch("market.paper_credentials", side_effect=AssertionError), patch("feeds.download", side_effect=AssertionError):
            code, out = self.fx.cli(cmd)
        self.assertEqual(code, expected, out[:160])
        return out

    def test_exclusion_precedes_both_downloads(self):
        cmd = REFRESH.replace(" --symbols AMD", " --exclude nvda --format json")
        out, queries = self.fetch(cmd, pages())
        self.assertEqual(len(queries), 2)
        for q in queries:
            self.assertEqual(q["symbols"], ["AAPL,AMD"])
        self.assertEqual(json.loads(out)["excluded"], ["NVDA"])

    def test_exclusion_applies_to_old_pins_without_rewriting(self):
        self.fetch(REFRESH, pages())
        run = RUN.replace("AMD", "AMD,NVDA").replace("2:1", "1:1")
        before = self.offline(run+" --format json", 2)
        out = json.loads(self.offline(run+" --exclude NVDA --format json"))
        self.assertEqual(out["symbols"], ["AMD"])
        self.assertEqual(out["excluded"], ["NVDA"])
        self.assertEqual(list(out["days"][0]["coverage"]), ["AMD"])
        self.assertEqual(out["summary"][0]["unresolved"], 0)
        self.assertEqual(before, self.offline(run+" --format json", 2))

    def test_invalid_exclusions_block_before_credentials(self):
        for ex in ("AMD", "AAPL", "SPY", "BAD", "AMD,AMD"):
            self.offline(REFRESH+" --exclude "+ex, 1)
        for cmd in (fx.REPORT+" --exclude NVDA", "scan --exclude NVDA", TWO+" --holdout 2026-11-24"):
            with self.assertRaises(SystemExit):
                self.offline(cmd)

    def test_invalid_holdout_including_holiday(self):
        for boundary in ("2026-11-22", fx.DAY, "2026-11-26", "2026-11-29"):
            cmd = SPLIT.replace("--end 2026-11-24", "--end 2026-11-27").replace("--holdout 2026-11-24", "--holdout "+boundary)
            self.assertIn("holdout US session", self.offline(cmd, 1))

    def test_chronological_split_and_previous_market_state(self):
        self.fetch(TWO, pages()+pages("2026-11-24"))
        doc = json.loads(self.offline(SPLIT+" --format json"))
        self.assertEqual(doc["schema"], "aegis.intraday-holdout.v1")
        self.assertNotIn("summary", doc)
        self.assertEqual([d["spy_as_of"] for d in doc["days"]], ["2026-11-20", fx.DAY])
        early, late = doc["periods"]["in_sample"], doc["periods"]["holdout"]
        self.assertEqual((early["end"], late["start"]), (fx.DAY, "2026-11-24"))
        self.assertEqual(early["summary"][0]["modelled"], 1)
        self.assertEqual(late["empty_sessions"], 1)
        self.assertIsNone(late["summary"][0]["mean_net_r"])

    def test_replacing_future_pin_does_not_change_early_scores(self):
        self.fetch(TWO, pages()+pages("2026-11-24"))
        self.fetch(REFRESH.replace(fx.DAY, "2026-11-24"), pages("2026-11-24", price=80))
        original = json.loads(self.offline(SPLIT+" --format json"))
        revised = json.loads(self.offline(SPLIT.replace("3:2", "4:3")+" --format json", 2))
        self.assertEqual(original["periods"]["in_sample"], revised["periods"]["in_sample"])
        self.assertEqual(revised["periods"]["holdout"]["partial_sessions"], 1)

    def test_rendered_periods_match(self):
        self.fetch(TWO, pages()+pages("2026-11-24"))
        for fmt in ("html", "text"):
            out = self.offline(SPLIT.replace("AMD", "AMD,NVDA")+" --exclude NVDA --format "+fmt)
            for label in ("Development ·", "Holdout ·", "Excluded before ranking · NVDA",
                          "Without stock", "Short", "Long", "SPY mixed"):
                self.assertIn(label, out)
            if fmt == "html":
                self.assertEqual(out.count("<table>"), 6)

    def test_archive_additions_are_opt_in_and_voo_is_an_etf(self):
        names = ["SPY", "TM", "MA", "COST", "AMZN", "VOO"]
        raw = record(sample(names, count=80))
        self.assertFalse(set(names[1:]) & feeds.UNIVERSE.keys())
        cmd = f"history-refresh --symbols {','.join(names)} --start {raw['start']} --end {raw['end']}"
        self.fetch(cmd, [response(api_rows(raw))])
        _, data = snapshots.load(archive.SOURCE, 2, self.fx.root)
        h = archive.History(data)
        self.assertEqual(h.universe["VOO"], "ETF")
        _, queries = self.fetch(REFRESH.replace("--archive 1", "--archive 2").replace(" --symbols AMD", ""),
                                [response({}), response({})])
        for q in queries:
            self.assertEqual(q["symbols"], ["TM,MA,COST,AMZN"])
