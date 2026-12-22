"""Offline checks for story selection, provenance and historical comparisons."""
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import brief
import editorial
import market
import news
import research
import snapshots
from screening import saved_bars
from test_brief import render, headlines, MONDAY
from test_news import page, story, QUERY
from test_research import gap_run, EXAMPLE
from test_sec import collect, EVENT
from test_swing import sample, NOW, DAY


def issue(raw=None, edition="morning", **options):
    return brief.build(1, raw or gap_run(), NOW, MONDAY, edition, newsletter=True, **options)


def lead(doc):
    return doc["newsletter"]["stories"][0]


def events():
    return research.load_research(EXAMPLE)


class Writing(unittest.TestCase):
    def test_before_open_news_cannot_explain_prior_close(self):
        raw = gap_run()
        doc = issue(raw, events=events(), sec=collect(), speculate=True)
        self.assertIn("previous close came before", render(doc))
        self.assertIn("Leadership", lead(doc)["headline"])
        self.assertNotIn(EVENT, json.dumps(doc))
        self.assertIn("operating profit", render(doc))
        for bars in raw["bars"].values():
            for bar in bars:
                if bar[0] >= str(MONDAY):
                    bar[1:5] = [3455, 3456, 3350, 3400]
        self.assertEqual(doc, issue(raw, events=events(), sec=collect(), speculate=True))

    def test_evening_gap_and_timing_are_separate(self):
        doc = issue(edition="evening", events=events(), sec=collect(), speculate=True)
        self.assertIn("35 minutes before", render(doc))
        self.assertIn("39.58% higher", render(doc))
        self.assertIn("item code alone", render(doc))
        self.assertEqual(doc["status"], "PARTIAL")
        self.assertIsNone(lead(doc)["history"])
        self.assertNotIn("support continuation", render(doc))

    def test_late_item_and_after_close_not_cited_as_cause(self):
        claims = events()
        source = claims[0]["sources"][0]
        source["available_at"] = "2026-11-23T10:01:00-05:00"
        self.assertIn("cannot explain the initial gap", render(issue(edition="evening", events=claims)))
        source["available_at"] = "2026-11-23T16:00:01-05:00"
        self.assertNotIn("Jensen", render(issue(edition="evening", events=claims)))

    def test_disputed_evidence_cannot_prompt_causal_scenario(self):
        claims = events()
        claims[0]["sources"][0]["stance"] = "disputes"
        for edition in ("morning", "evening"):
            doc = issue(edition=edition, events=claims, speculate=True)
            self.assertIn("unresolved", render(doc))
            self.assertNotIn(claims[0]["reason"], render(doc))
            self.assertNotIn("timing fits", render(doc))

    def test_scenarios_switch_and_unchanged_base(self):
        for edition in ("morning", "evening"):
            doc = issue(edition=edition, events=events())
            self.assertFalse(lead(doc)["outlook"])
            self.assertNotIn("What could change", render(doc, True))
            del doc["newsletter"]
            self.assertEqual(doc, brief.build(1, gap_run(), NOW, MONDAY, edition, events=events()))
            active = issue(edition=edition, events=events(), speculate=True)
            self.assertTrue(lead(active)["outlook"])
            self.assertIn("What could change", render(active))

    def test_headline_conflict_and_late_revisions(self):
        src = headlines(story(1, "2026-11-23T13:00:00Z", headline="Questcorp Mining"),
                        story(2, "2026-11-23T13:21:00Z", headline="NVIDIA in talks with suppliers"),
                        story(2, "2026-11-23T14:00:01Z", headline="NVIDIA signs deal"))
        text = render(issue(news=src))
        self.assertNotIn("Questcorp", text)
        self.assertNotIn("signs deal", text)
        self.assertIn("withheld", text)
        self.assertIn("possibility", text)
        self.assertIn("retrospective", text)

    def test_topic_is_not_proof(self):
        src = headlines(story(1, "2026-11-23T11:30:00Z", headline="NVIDIA reviews recent cyber attacks"))
        off = issue(news=src)
        self.assertEqual(lead(off)["topic"], "security")
        self.assertNotIn("outage", render(off))
        self.assertIn("disclosed costs", render(issue(news=src, speculate=True)))

    def test_escaped_in_headline_context_and_links(self):
        src = headlines(story(1, "2026-11-23T11:30:00Z", headline="NVIDIA <script>evil</script>"))
        html = render(issue(news=src), html=True)
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn('href="https://example.org/story/1"', html)
        self.assertIn("default-src 'none'", html)

    def test_selection_cap_and_portfolio_ties(self):
        raw = sample(("AMD", "AAPL", "NVDA", "SOFI", "JPM", "SPY"))
        base = events()[0]
        claims = [dict(base, id=s, symbols=[s], themes=[], claim=f"Update on {s}.")
                  for s in raw["symbols"]]
        doc = issue(raw, events=claims, holdings="SOFI")
        self.assertEqual(len(doc["newsletter"]["stories"]), 3)
        self.assertEqual(lead(doc)["symbol"], "SOFI")
        self.assertNotIn("Watchlist appendix", render(doc))
        self.assertIn("Watchlist appendix", render(doc, details=True))
        self.assertEqual(len(doc["rows"]), 6)

    def test_shared_research_one_story(self):
        raw = sample(("SPY", "QQQ", "IWM", "AAPL"))
        doc = brief.build(1, raw, NOW, DAY, "morning", newsletter=True, events=events())
        self.assertEqual(len(doc["newsletter"]["stories"]), 1)
        self.assertIn("thematic", render(doc))
        self.assertEqual(render(doc).count("tanker attacks"), 1)

    def test_shared_topic_uses_relative_moves_and_cites_both(self):
        raw = sample(("SPY", "QQQ", "AAPL"))
        raw["bars"]["QQQ"][-1][4] = 4900
        doc = brief.build(1, raw, NOW, DAY, "evening", newsletter=True, events=events())
        self.assertIn("opposite directions", render(doc))
        self.assertIn("+2.00%", render(doc))
        self.assertIn("-2.00%", render(doc))
        self.assertEqual(len(lead(doc)["sources"]), 1)

    def test_unavailable_and_quiet_watchlists(self):
        doc = issue(selection="AMD")
        self.assertEqual(doc["newsletter"]["stories"], [])
        self.assertIn("No comparable prices", render(doc))
        doc = issue(sample(("AAPL", "AMD", "SOFI", "JPM")))
        self.assertEqual(len(doc["newsletter"]["stories"]), 1)
        self.assertNotIn("SPY", render(doc))

    def test_large_moves_compared_with_both_benchmarks(self):
        raw = sample(("SPY", "QQQ", "NVDA"))
        for sym, price in (("SPY", 4900), ("QQQ", 4750), ("NVDA", 4500)):
            raw["bars"][sym][-1][1:5] = [5000, 5100, 4400, price]
        doc = brief.build(1, raw, NOW, DAY, "evening", newsletter=True)
        self.assertIn("trailed SPY by 8.00", render(doc))
        self.assertIn("5.00 percentage points behind", render(doc))
        self.assertIn("both benchmarks", render(doc))

    def test_tiny_return_keeps_sign(self):
        self.assertEqual(editorial.percent(-0.0015), "-0.0015%")
        self.assertEqual(editorial.percent(-0.0), "0.00%")


class Comparisons(unittest.TestCase):
    def stats(self, data):
        return editorial.history(saved_bars(data, "AAPL", DAY))

    def test_known_median_and_dates(self):
        raw = sample()
        for b in raw["bars"]["AAPL"][1::2]:
            b[4] = 5100
        stats = self.stats(raw)
        self.assertEqual(stats["count"], 24)
        self.assertEqual(stats["eligible"], 47)
        self.assertEqual(stats["up"], 0)
        self.assertEqual(stats["median_pct"], -1.9608)
        self.assertEqual(stats["dates"][-1], raw["bars"]["AAPL"][-3][0])

    def test_separate_sign_and_exact_thresholds(self):
        raw = sample()
        for value, expected in [(5000, "a flat close"), (4950, "a loss of 1% to under 3%"),
                                (5150, "a gain of 3% to under 5%"), (4750, "a loss of at least 5%")]:
            raw["bars"]["AAPL"][-1][1:5] = [5000, 5300, 4600, value]
            self.assertEqual(self.stats(raw)["condition"], expected)

    def test_no_tendency_for_small_sample(self):
        raw = sample()
        for b in raw["bars"]["AAPL"][1:19:2]:
            b[4] = 5100
        small = self.stats(raw)
        self.assertEqual(small["count"], 9)
        self.assertNotIn("median_pct", small)
        raw["bars"]["AAPL"][19][4] = 5100
        self.assertIn("median_pct", self.stats(raw))

    def test_gaps_and_missing_days_break_both_legs(self):
        raw = sample()
        bars = raw["bars"]["AAPL"]
        self.assertEqual(self.stats(raw)["eligible"], 47)
        bars[12][1:5] = [6250, 6250, 5000, 5000]
        self.assertEqual(self.stats(raw)["eligible"], 45)
        bars.pop(33)
        self.assertEqual(self.stats(raw)["eligible"], 42)


class NewsletterCLI(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        snapshots.save(gap_run(), self.root)

    def cli(self, cmd):
        output = StringIO()
        with redirect_stdout(output):
            status = market.main(cmd.split(), root=self.root, now=NOW)
        return status, output.getvalue()

    def test_summary_ingestion_opt_in_and_old_run_compatibility(self):
        item = story(1, "2026-11-23T13:00:00Z", headline="NVIDIA reviews providers",
                     summary="The provider investigated a possible ransomware incident.")
        with patch("feeds.download", return_value=page(item)), patch("market.paper_credentials", return_value=("a", "b")):
            self.assertEqual(self.cli(QUERY)[0], 0)
            self.assertIn("Provider summaries saved · 1", self.cli(QUERY + " --summaries")[1])
        self.assertNotIn("summary", news.load(self.root, "1", NOW)["articles"][0])
        cmd = "brief --run 1 --as-of 2026-11-23 --edition morning --format json --news "
        with patch("feeds.download") as call:
            self.assertNotIn("ransomware", self.cli(cmd + "2")[1])
            self.assertIsNone(lead(json.loads(self.cli(cmd + "1 --newsletter")[1]))["topic"])
            doc = json.loads(self.cli(cmd + "2 --newsletter")[1])
            self.assertEqual(lead(doc)["topic"], "security")
            self.assertNotIn("never store", json.dumps(doc))
            call.assert_not_called()

    def test_skip_long_or_malformed_abstract_keep_headline(self):
        for summary in ("a"*1601, "hi\0there", "<p>unsafe</p>", 123, None):
            item = news.article(story(summary=summary), ["NVDA"], summaries=True)
            self.assertNotIn("summary", item)
            self.assertIn("headline", item)

    def test_works_without_network_all_formats(self):
        with patch("feeds.download") as call:
            for fmt in ("html", "json", "text"):
                status, value = self.cli("brief --run 1 --as-of 2026-11-23 --edition evening "
                                         f"--newsletter --format {fmt}")
                self.assertEqual(status, 2)
                self.assertIn("aegis.newsletter.v1" if fmt == "json" else "EVENING NEWSLETTER", value)
            call.assert_not_called()

    def test_wrong_actions(self):
        for cmd in ("scan --newsletter", "news-refresh --newsletter", "brief --summaries", "scan --summaries"):
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                self.cli(cmd)
