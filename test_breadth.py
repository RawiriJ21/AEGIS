"""Offline fixtures for fixed, resumable cross-stock validation."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, time, timedelta, timezone
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import aegis
import archive
import breadth
import feeds
import sessions
import snapshots
from test_archive import response
from test_splits import page

NOW = datetime(2026, 12, 15, tzinfo=timezone.utc)
ACTIVE = ("AMD", "MSFT", "META", "PLTR", "ORCL")


def fixture(host, url, paper):
    if url.startswith("/v1/corporate-actions?"):
        return page([])
    query = parse_qs(urlsplit(url).query)
    symbols = query["symbols"][0].split(",")
    start = datetime.fromisoformat(query["start"][0])
    end = datetime.fromisoformat(query["end"][0])
    if query["timeframe"] == ["1Day"]:
        dates = [d for d in sessions.DAYS if start.date() <= d <= end.date()]
        bars = [dict(t=datetime.combine(d, time(), aegis.NY).isoformat(),
                     o=52, h=55, l=45, c=50, v=2000000) for d in dates]
        return response({s: bars for s in symbols})
    pre = start.astimezone(aegis.NY).hour == 4
    bars = []
    for i in range(295 if pre else 0, int((end-start).total_seconds()//60)+1):
        high = 54 if i == 0 else 55 if i == 1 else 53
        bars.append(dict(t=(start+timedelta(minutes=i)).isoformat(), o=52, h=high,
                         l=45 if i == 2 else 51 if pre else 51.5, c=52, v=9000))
    return response({s: bars for s in symbols if s in ACTIVE})


class Breadth(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.key = self.enterContext(patch("market.paper_credentials", return_value=("test", "hidden")))
        self.get = self.enterContext(patch("feeds.download", side_effect=fixture))
        self.enterContext(patch("minute_bars.time.sleep"))

    def command(self, *args, code=0):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            result = breadth.main(args, root=self.root, now=NOW)
        self.assertEqual(result, code, err.getvalue())
        self.assertNotIn("hidden", out.getvalue()+err.getvalue())
        return out.getvalue(), err.getvalue()

    def short(self, reserve=False):
        start = (breadth.RESERVE if reserve else breadth.DISCOVERY)[0]
        warmup, days = breadth.window(start)
        self.enterContext(patch("breadth.window", return_value=(warmup, days[:4])))
        self.enterContext(patch("breadth.DISCOVERY", (start,)))
        return self.root / "breadth-v1" / start

    def test_frozen_dates_and_separate_names(self):
        dates = set()
        for start in breadth.DISCOVERY + breadth.RESERVE:
            warmup, days = breadth.window(start)
            self.assertEqual(len(days), 20)
            self.assertEqual(sessions.DAYS.index(days[0])-sessions.DAYS.index(warmup), 30)
            self.assertFalse(dates.intersection(days))
            self.assertFalse(any("2025-11-10" <= str(d) <= "2025-12-31" for d in days))
            dates.update(days)
        self.assertEqual(len(dates), 80)
        discovery = breadth.panels(False)
        self.assertEqual(len(set(discovery["Pooled"])), 24)
        self.assertEqual(len(set(breadth.panels(True)["Pooled"])-set(discovery["Pooled"])), 6)
        self.assertFalse(set(archive.PANELS["Reserve"]).intersection(discovery["Pooled"]))
        self.assertNotIn("ORCL", feeds.UNIVERSE)
        self.assertNotIn("Reserve", self.command("--plan")[0])
        self.assertIn("ORCL", self.command("--plan", "--reserve")[0])
        self.command(code=1)
        self.get.assert_not_called()
        self.key.assert_not_called()
        self.assertEqual(list(self.root.iterdir()), [])

    def test_rank_again_and_replay(self):
        folder = self.short()
        self.command("--refresh")
        self.key.assert_called_once()
        self.assertEqual(self.get.call_count, 10)
        for c in self.get.call_args_list[2:]:
            q = parse_qs(urlsplit(c.args[1]).query)
            self.assertEqual(q["limit"], ["2000"])
            self.assertEqual(q["adjustment"], ["raw"])
            self.assertEqual(q["feed"], ["sip"])
            self.assertEqual(q["symbols"], [",".join(breadth.panels(False)["Pooled"])])
        self.get.reset_mock()
        self.key.reset_mock()
        result = self.command("--format", "json")[0]
        self.assertEqual(result, self.command("--refresh", "--format", "json")[0])
        self.get.assert_not_called()
        self.key.assert_not_called()
        by_group = json.loads(result)["pooled_by_group"]
        self.assertEqual([v["trades"] for v in by_group.values()], [4, 4, 4, 0])
        self.assertEqual(by_group["Original"]["stocks"], ["AMD"])
        self.assertIsNone(by_group["New C"]["sum_r"])
        scores = json.loads(result)["totals"]
        pooled = scores.pop("Pooled")
        self.assertEqual([v["control"]["modelled"] for v in scores.values()], [4]*4)
        self.assertEqual(pooled["control"]["modelled"], 12)
        self.assertEqual(pooled["risk"]["pairs"], 12)
        self.assertEqual(len(pooled["risk"]["stocks"]), 3)
        self.assertEqual(pooled["partial"], 4)
        self.assertIsNone(pooled["risk"]["without_opening_r"])
        self.assertIsNone(scores["Original"]["without_best_r"])
        self.assertEqual(list(self.root.iterdir()), [folder.parent])
        self.assertFalse((folder.parent / breadth.RESERVE[0]).exists())

    def test_missing_minutes_count_as_unknown(self):
        self.short()

        def incomplete(host, url, paper):
            raw = fixture(host, url, paper)
            if "1Min" in url:
                bars = json.loads(raw)["bars"]
                if len(bars["AMD"]) == 390:
                    bars["AMD"].pop()
                    return response(bars)
            return raw

        self.get.side_effect = incomplete
        doc = json.loads(self.command("--refresh", "--format", "json")[0])
        self.assertEqual(doc["totals"]["Original"]["incomplete"], 4)
        self.assertEqual(doc["pooled_by_group"]["Original"]["unknown"], 4)
        self.assertIsNone(doc["pooled_by_group"]["Original"]["sum_r"])
        self.assertEqual(doc["totals"]["Pooled"]["control"]["modelled"], 8)

    def test_resume_after_failed_regular_download(self):
        self.short()

        def interrupt(host, url, paper):
            if self.get.call_count == 4:
                raise feeds.RateLimit("rate limited")
            return fixture(host, url, paper)
        self.get.side_effect = interrupt
        self.assertIn("rate limited", self.command("--refresh", code=1)[1])
        self.command(code=1)
        self.assertEqual(self.get.call_count, 4)
        self.get.reset_mock()
        self.get.side_effect = fixture
        self.command("--refresh")
        self.assertEqual(self.get.call_count, 7)
        self.assertIn("1Min", self.get.call_args_list[0].args[1])

    def test_integrity_and_duplicate_fail_closed(self):
        folder = self.short()
        self.command("--refresh")
        self.get.reset_mock()
        self.key.reset_mock()
        with snapshots.database(folder, True, history=True) as db, db:
            db.execute("UPDATE runs SET digest='broken'")
        self.assertIn("integrity", self.command("--refresh", code=1)[1])
        with snapshots.database(folder, True, history=True) as db, db:
            db.execute("INSERT INTO runs(source,payload,digest) SELECT source,payload,digest FROM runs")
        self.assertIn("Multiple", self.command(code=1)[1])
        self.get.assert_not_called()
        self.key.assert_not_called()

    def test_reserve_alone_and_no_trades(self):
        folder = self.short(True)
        with patch(__name__ + ".ACTIVE", ()):
            result = json.loads(self.command("--reserve", "--refresh", "--format", "json")[0])
        self.assertEqual(list(folder.parent.iterdir()), [folder])
        self.assertTrue(result["reserve"])
        self.assertIn("Reserve", result["groups"])
        self.assertNotIn("New C", result["groups"])
        self.assertIsNone(result["totals"]["Pooled"]["control"]["mean_net_r"])
        self.assertIn("PARTIAL", self.command("--reserve")[0])

    def test_offline_audit_splits_rank_and_retains_strict(self):
        folder = self.short()

        def different_opens(host, url, paper):
            raw = fixture(host, url, paper)
            if "1Min" in url:
                bars = json.loads(raw)["bars"]
                if len(bars["AMD"]) == 390:
                    bars["AMD"][0]["o"] = 52.01
                    bars["META"][0]["o"] = 53.01
                    bars["PLTR"][1]["h"] = 53
                    bars["PLTR"][3]["h"] = 55
                    return response(bars)
            return raw

        self.get.side_effect = different_opens
        before = json.loads(self.command("--refresh", "--format", "json")[0])
        self.key.reset_mock()
        self.get.reset_mock()
        doc = json.loads(self.command("--audit", "--format", "json")[0])
        a = doc.pop("audit")
        self.assertEqual(doc["windows"][0].pop("audit"), a)
        self.assertEqual(before, doc)
        self.assertEqual(a["pooled"]["trades"], 4)
        self.assertEqual(a["pooled"]["unknown"], 8)
        self.assertEqual(a["price_conflicts"], 8)
        self.assertEqual(a["rechecked"]["trades"], 4)
        self.assertEqual(a["exploratory"]["unknown"], 4)
        self.assertEqual(a["exploratory"]["trades"], 8)
        self.assertEqual(a["reasons"]["The two opens disagree at the trigger."], 4)
        self.assertEqual(a["dropped"]["trades"], 4)
        self.assertLess(a["dropped"]["sum_r"], 0)
        self.assertEqual(sum(a["coverage"].values()), 96)
        self.assertIn("Rechecked", self.command("--audit")[0])
        self.assertFalse((folder.parent / breadth.RESERVE[0]).exists())
        self.key.assert_not_called()
        self.get.assert_not_called()

    def test_audit_rejects_refresh_and_reserve(self):
        with self.assertRaises(SystemExit):
            self.command("--audit", "--refresh")
        self.command("--audit", "--reserve", code=1)
        self.command("--audit", code=1)
        self.key.assert_not_called()
        self.get.assert_not_called()
        self.assertFalse(list(self.root.iterdir()))

    def test_matched_offline_discovery_only(self):
        folder = self.short()
        self.command("--refresh")
        self.key.reset_mock()
        self.get.reset_mock()
        self.command("--matched", "--reserve", code=1)
        with self.assertRaises(SystemExit):
            self.command("--matched", "--refresh")
        before = json.loads(self.command("--audit", "--format", "json")[0])
        doc = json.loads(self.command("--matched", "--format", "json")[0])
        data = doc["audit"].pop("matched")
        self.assertEqual(doc["windows"][0]["audit"].pop("matched"), data)
        self.assertEqual(doc, before)
        self.assertEqual(data["strict"], data["exploratory"])
        s = data["strict"]["summary"]
        self.assertEqual((s["pooled_n"], s["dropped_n"], s["days"]), (12, 4, 4))
        self.assertEqual(s["delta"], 0)
        self.assertIn("Matched ranking", self.command("--matched")[0])
        self.assertFalse((folder.parent / breadth.RESERVE[0]).exists())
        self.key.assert_not_called()
        self.get.assert_not_called()

    def test_tech_audit_reranks_without_changing_default(self):
        folder = self.short()
        with patch(__name__ + ".ACTIVE", ("AAPL", "AMD", "BAC", "CLF", "CVX", "JPM")):
            before = self.command("--refresh", "--format", "json")[0]
        self.get.reset_mock()
        self.key.reset_mock()
        doc = json.loads(self.command("--ex-tech", "--format", "json")[0])
        self.assertEqual(len(doc["groups"]["Reranked"]), 17)
        self.assertEqual(set(doc["groups"]["Pooled"])-set(doc["groups"]["Reranked"]), set(doc["excluded"]))
        self.assertEqual(doc["total"], doc["windows"][0]["comparison"])
        scores = doc["total"]["scores"]
        self.assertEqual([scores[k]["trades"] for k in ("pooled", "removed", "retained", "added", "reranked")],
                         [12, 8, 4, 8, 12])
        self.assertEqual({s for _, s in doc["total"]["changes"]["added"]}, {"CLF", "CVX"})
        self.assertEqual(scores["pooled"]["sum_r"], json.loads(before)["totals"]["Pooled"]["control"]["sum_net_r"])
        self.assertIn("Breakout concentration", self.command("--ex-tech")[0])
        self.assertEqual(self.command("--format", "json")[0], before)
        self.assertFalse((folder.parent / breadth.RESERVE[0]).exists())
        self.key.assert_not_called()
        self.get.assert_not_called()

    def test_tech_comparison_no_replacements_no_trades(self):
        self.short()
        self.command("--refresh")
        total = json.loads(self.command("--ex-tech", "--format", "json")[0])["total"]
        self.assertEqual(total["scores"]["removed"]["trades"], 12)
        self.assertEqual(total["scores"]["added"]["candidates"], 0)
        self.assertIsNone(total["scores"]["reranked"]["mean_r"])
        self.assertEqual(total["concentration"]["reranked"], [])

    def test_tech_mode_is_offline_only(self):
        self.command("--ex-tech", "--reserve", code=1)
        with self.assertRaises(SystemExit):
            self.command("--ex-tech", "--refresh")
        self.key.assert_not_called()
        self.get.assert_not_called()
        self.assertFalse(list(self.root.iterdir()))

    def test_tech_audit_preserves_strict_rechecks_both_groups_offline(self):
        folder = self.short()

        def different_opens(host, url, paper):
            raw = fixture(host, url, paper)
            if "1Min" in url:
                bars = json.loads(raw)["bars"]
                if len(bars["AMD"]) == 390:
                    for symbol in ("BAC", "AMD"):
                        bars[symbol][0]["o"] = 52.01
                    return response(bars)
            return raw

        with patch(__name__ + ".ACTIVE", ("AAPL", "AMD", "BAC", "CVX")):
            self.get.side_effect = different_opens
            self.command("--refresh")
        self.get.reset_mock()
        self.key.reset_mock()
        original = json.loads(self.command("--ex-tech", "--format", "json")[0])["total"]
        doc = json.loads(self.command("--tech-audit", "--format", "json")[0])
        total = doc["total"]
        self.assertEqual(total, doc["windows"][0]["comparison"])
        self.assertEqual(total["strict"]["scores"]["Tech"], original["scores"]["removed"])
        self.assertEqual(total["strict"]["scores"]["Other"], original["scores"]["retained"])
        self.assertEqual(total["strict"]["matched"]["Tech"]["days"], 0)
        for name in ("Tech", "Other"):
            self.assertEqual(total["coverage"][name]["conflicts"], 4)
            self.assertEqual(total["coverage"][name]["replays"], {"modelled": 4})
            self.assertEqual(total["exploratory"]["scores"][name]["unknown"], 0)
        matched = total["exploratory"]["matched"]
        self.assertEqual(matched["Tech"]["days"], 4)
        self.assertEqual(matched["Tech"]["delta"], 0)
        self.assertEqual(matched["Ex both"]["left_n"], 4)
        self.assertEqual(matched["Ex both"]["right_n"], 4)
        self.assertIn("Tech audit", self.command("--tech-audit")[0])
        self.assertFalse((folder.parent / breadth.RESERVE[0]).exists())
        self.get.assert_not_called()
        self.key.assert_not_called()

    def test_tech_audit_closed_to_reserve_refresh_and_empty_cache(self):
        self.command("--tech-audit", "--reserve", code=1)
        self.command("--tech-audit", code=1)
        with self.assertRaises(SystemExit):
            self.command("--tech-audit", "--refresh")
        self.assertFalse(list(self.root.iterdir()))
        self.get.assert_not_called()
        self.key.assert_not_called()

    def test_tech_audit_empty_comparison_keeps_missing_estimates(self):
        self.short()
        self.command("--refresh")
        doc = json.loads(self.command("--tech-audit", "--format", "json")[0])
        self.assertIsNone(doc["total"]["strict"]["matched"]["Tech"]["delta"])
        self.assertEqual(doc["total"]["strict"]["scores"]["Other"]["candidates"], 0)
        self.assertIn("—", self.command("--tech-audit")[0])
