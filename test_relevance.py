"""Synthetic news and market examples. No API keys or network requests."""
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import date
import io
import unittest

import news
import news_context
from news_relevance import relevance, classify
import scenarios
from screening import build_report
from test_news import story
from test_research import gap_run
from test_swing import sample, NOW, DAY


def archive(*headlines, symbol="NVDA"):
    articles = []
    for i, headline in enumerate(headlines, 1):
        ts = f"2026-11-23T14:{i:02}:00Z"
        row = story(i, ts, headline=headline, symbols=[symbol])
        articles.append(dict(news.article(row, [symbol]), first_seen=NOW.isoformat()))
    return dict(articles=articles, symbols=[symbol], skipped=0, run=1,
                start="2026-11-20T05:00:00Z", end="2026-11-24T04:59:59Z")


def replay(saved, details=False):
    record = gap_run()
    doc = build_report(4, record, NOW, date(2026, 11, 30), selection="NVDA")
    news_context.attach_news(doc, saved, details=details)
    scenarios.speculate(doc, record)
    return doc["news"]["windows"][0], doc["scenarios"][0]["evidence_check"]


class HeadlineChecks(unittest.TestCase):
    def test_qqq_collision_and_review_output(self):
        saved = archive("Questcorp Mining closes copper purchase", "New shares on CSE: QQQ",
                        "Quarterly copper guidance", symbol="QQQ")
        doc = build_report(1, sample(("QQQ",)), NOW, date(2026, 11, 23))
        for details in (False, True):
            news_context.attach_news(doc, saved, details=details)
            event = doc["news"]["windows"][0]
            self.assertEqual((event["count"], event["withheld_count"], event["conflicts"]), (0, 3, 2))
            self.assertEqual(event["stories"], [])
            out = io.StringIO()
            with redirect_stdout(out):
                news_context.render_news(doc, details)
            self.assertEqual("Questcorp Mining" in out.getvalue(), details)
            self.assertIn("0 matches", out.getvalue())
            self.assertIn("symbol conflicts 2", out.getvalue())

    def test_etf_vs_benchmark_headlines(self):
        for symbol, fund, index in [
            ("QQQ", "Invesco QQQ fund flows", "Nasdaq-100 falls"),
            ("IWM", "iShares Russell 2000 ETF adds holdings", "Russell 2000 edges higher"),
            ("SPY", "SPDR S&P 500 ETF Trust holdings", "S&P 500 opens flat"),
        ]:
            self.assertEqual(relevance(symbol, fund), "named")
            self.assertEqual(relevance(symbol, index), "index_context")
            self.assertEqual(relevance(symbol, f"{symbol} rises"), "tag_only")
            self.assertEqual(relevance(symbol, f"{symbol} ETF sees outflows"), "named")
        self.assertEqual(classify("QQQ", "Nasdaq 100 holds after Fed meeting"), ("index_context", None))
        self.assertEqual(relevance("QQQ", "Invesco QQQM ETF"), "tag_only")
        self.assertEqual(relevance("SPY", "Spy satellite launch"), "tag_only")

    def test_company_aliases_and_boundaries(self):
        for symbol, company in [("NVDA", "NVIDIA"), ("AAPL", "Apple"), ("SOFI", "SoFi"),
                                ("CLF", "Cleveland-Cliffs"), ("LMT", "Lockheed Martin"),
                                ("JPM", "J.P. Morgan"), ("AMD", "Advanced Micro Devices")]:
            self.assertEqual(relevance(symbol, company + " reports earnings"), "named")
            self.assertEqual(relevance(symbol, "$" + symbol + " reports earnings"), "named")
            self.assertEqual(relevance(symbol, "X" + symbol + " reports earnings"), "tag_only")

    def test_leadership_proposal_outranks_newer_testimony_before_truncation(self):
        saved = archive("Officials push for reinstatement of former NVIDIA CEO",
                        "NVIDIA adds a product", "NVIDIA opens a new site", "NVIDIA introduces model",
                        "Former NVIDIA CEO agrees to testify")
        event, check = replay(saved)
        self.assertEqual(event["count"], 5)
        self.assertEqual([s["id"] for s in event["stories"]], [1, 5, 4])
        self.assertIn("retrospective headline #1", check)
        self.assertIn("proposed", check)
        expanded, expanded_check = replay(saved, details=True)
        self.assertEqual(len(expanded["stories"]), 5)
        self.assertEqual(check, expanded_check)

    def test_title_without_leadership_action_does_not_imply_change(self):
        for headline in ("NVIDIA former CEO to testify", "AMD CEO comments on spending",
                         "CFO speaks at NVIDIA conference"):
            symbol = "AMD" if "AMD" in headline else "NVDA"
            self.assertEqual(classify(symbol, headline), ("named", None))

    def test_reinstating_dividends_is_not_a_leadership_event(self):
        self.assertEqual(classify("NVDA", "NVIDIA announces reinstatement of dividend"), ("named", None))
        self.assertEqual(classify("NVDA", "New executive returns as NVIDIA CEO"), ("named", "leadership"))

    def test_unmatched_earnings_story_cannot_drive_hypothesis(self):
        saved = archive("Unrelated mining company issues earnings guidance")
        for details in (True, False):
            window, check = replay(saved, details)
            self.assertEqual(window["count"], 0)
            self.assertIn("issuer and exchange", check)
            self.assertNotIn("guidance", check)

    def test_known_story_precedes_retrospective_and_late_story_stays_out(self):
        saved = archive("NVIDIA opens an office", "NVIDIA raises guidance", "NVIDIA stock split")
        saved["articles"][0]["first_seen"] = "2026-11-23T14:25:00Z"
        saved["articles"][2]["updated_at"] = "2026-11-23T14:30:00.000001+00:00"
        event, _ = replay(saved)
        self.assertEqual([s["id"] for s in event["stories"]], [1, 2])
        self.assertEqual(event["stories"][0]["timing"], "observed")

    def test_relevance_does_not_rewrite_archived_articles(self):
        saved = archive("NVIDIA reports quarterly earnings", "Other company news")
        original = deepcopy(saved)
        replay(saved, True)
        self.assertEqual(saved, original)


class SharedExitChecks(unittest.TestCase):
    def row(self, symbol):
        return dict(exit_day=str(DAY), symbol=symbol, net_r=1.0)

    def test_close_changes_are_separate_from_trade_outcomes(self):
        record = sample(("SPY", "AMD", "NVDA", "QQQ"))
        record["bars"]["AMD"][-1][4] = 4900
        rows = [self.row("AMD"), self.row("NVDA"), dict(self.row("QQQ"), net_r=None)]
        doc = dict(through=str(DAY), rows=rows, rules=dict(entry_model="touch", valid_days=3))
        original = deepcopy(doc)
        scenarios.attach_exit_context(doc, record)
        group, = doc["shared_exits"]
        self.assertEqual(group["spy_pct"], 2.0)
        self.assertEqual(group["moves"]["AMD"]["vs_spy_pp"], -4.0)
        self.assertNotIn("QQQ", group["moves"])
        with redirect_stdout(io.StringIO()) as out:
            scenarios.render(doc)
        self.assertIn("after simulated exits", out.getvalue())
        doc.pop("shared_exits")
        self.assertEqual(doc, original)

    def test_never_pool_separate_entry_models(self):
        doc = dict(through=str(DAY), reports=[dict(rows=[self.row("AMD")]), dict(rows=[self.row("NVDA")])])
        scenarios.attach_exit_context(doc, sample())
        self.assertTrue(all(not r["shared_exits"] for r in doc["reports"]))

    def test_price_gap_or_missing_session_suppresses_comparison(self):
        record = sample(("SPY", "AMD", "NVDA"))
        record["bars"]["AMD"][-1][1:5] = [3750, 3900, 3650, 3700]
        record["bars"]["NVDA"].pop(-2)
        doc = dict(through=str(DAY), rows=[self.row("AMD"), self.row("NVDA")])
        scenarios.attach_exit_context(doc, record)
        moves = doc["shared_exits"][0]["moves"]
        self.assertTrue(all(m["change_pct"] is None and m["vs_spy_pp"] is None for m in moves.values()))
