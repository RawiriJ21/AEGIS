"""Generated watchlists and locally simulated news, filings and split records."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from datetime import date, datetime, timedelta
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import brief
import brief_output
import market
import news
import research
import snapshots
from test_archive import record
from test_news import story
from test_portfolio import D, book, signal
from test_research import gap_run, EXAMPLE
from test_sec import collect, EVENT
from test_splits import example, collect as split_collect, page
from test_swing import sample, NOW, DAY

MONDAY = date(2026, 11, 23)


def render(doc, html=False, details=False):
    out = StringIO()
    with redirect_stdout(out):
        brief_output.render(doc, details=details, html=html)
    return out.getvalue()


def headlines(*rows):
    items = [dict(news.article(r, ["NVDA"]), first_seen=NOW.isoformat()) for r in rows]
    return dict(symbols=["NVDA"], run=1, start="2026-11-19T00:00:00Z", end="2026-11-30T22:00:00Z",
                skipped=0, captured=NOW.isoformat(), articles=items)


class Editions(unittest.TestCase):
    def test_morning_never_reads_current_or_future_price_moves(self):
        raw = gap_run()
        before = brief.build(1, raw, NOW, MONDAY, "morning", speculate=True)
        self.assertEqual(before["price_session"], "2026-11-20")
        self.assertEqual(before["cutoff"], "2026-11-23T09:00:00-05:00")
        self.assertEqual(before["auckland"], "2026-11-24T03:00:00+13:00")
        for rows in raw["bars"].values():
            for bar in rows:
                if bar[0] >= str(MONDAY):
                    bar[1:] = [9000, 9300, 8300, 8400, 49000]
        self.assertEqual(before, brief.build(1, raw, NOW, MONDAY, "morning", speculate=True))

    def test_evening_isolated_from_future_bars(self):
        raw = gap_run()
        before = brief.build(1, raw, NOW, MONDAY, "evening", speculate=True)
        raw["bars"]["SPY"][-1][-1] = 1
        self.assertEqual(before, brief.build(1, raw, NOW, MONDAY, "evening", speculate=True))

    def test_morning_after_holiday_and_early_close(self):
        raw = gap_run()
        friday = date(2026, 11, 27)
        am = brief.build(1, raw, NOW, friday, "morning")
        self.assertEqual(am["price_session"], "2026-11-25")
        pm = brief.build(1, raw, NOW, friday, "evening")
        self.assertEqual(pm["cutoff"], "2026-11-27T13:00:00-05:00")
        self.assertEqual(pm["auckland"], "2026-11-28T07:00:00+13:00")

    def test_future_and_unscheduled_sessions_rejected(self):
        for day, edition in [(date(2026, 11, 26), "morning"), (date(2026, 12, 21), "morning"),
                             (date(2026, 12, 21), "evening"), (DAY, "noon")]:
            with self.assertRaises(ValueError):
                brief.build(1, sample(), NOW, day, edition)

    def test_cutoffs_enforced_with_one_hour_close_buffer(self):
        for edition, clock in [("morning", "2026-12-18T14:00:00Z"), ("evening", "2026-12-18T22:00:00Z")]:
            raw = sample()
            at = datetime.fromisoformat(clock)
            raw["started"] = at.isoformat()
            brief.build(1, raw, at, DAY, edition)
            before = at - timedelta(seconds=1)
            raw["started"] = before.isoformat()
            with self.assertRaisesRegex(ValueError, "09:00|publication buffer"):
                brief.build(1, raw, before, DAY, edition)

    def test_holding_highlight_and_review_exclusion(self):
        doc = brief.build(1, gap_run(), NOW, MONDAY, "evening", holdings="nvda", speculate=True)
        row = doc["rows"][0]
        self.assertTrue(row["held"])
        self.assertEqual(row["state"], "manual_review")
        self.assertEqual(doc["summary"]["comparable"], 1)
        self.assertIsNone(row["price"]["moves"]["1d"]["change_pct"])
        self.assertIsNone(row["scenario"])
        self.assertIn("NVDA opened", doc["summary"]["focus"][0])
        self.assertIn("corporate actions", render(doc))

    def test_holdings_must_be_selected_and_unique(self):
        for holdings in ("SPY", "NVDA,NVDA", "unknown"):
            with self.assertRaises(ValueError):
                brief.build(1, gap_run(), NOW, MONDAY, "morning", selection="NVDA", holdings=holdings)

    def test_market_comparison_outside_watchlist(self):
        raw = sample()
        raw["bars"]["AAPL"][-1][2:5] = [5300, 4900, 5200]
        doc = brief.build(1, raw, NOW, DAY, "evening", selection="AAPL")
        row, = doc["rows"]
        self.assertEqual(row["price"]["moves"]["1d"]["vs_spy_pp"], 2)
        self.assertEqual(row["price"]["position"], "above")
        self.assertEqual(doc["summary"]["advancing"], 1)
        self.assertIn("20-session range", render(doc))

    def test_unavailable_spy_is_not_a_zero_return(self):
        doc = brief.build(1, sample(("AAPL",)), NOW, DAY, "evening")
        self.assertEqual(doc["summary"]["spy_regime"], "unknown")
        self.assertIsNone(doc["rows"][0]["price"]["moves"]["1d"]["vs_spy_pp"])

    def test_missing_selection_cannot_create_prices(self):
        doc = brief.build(1, sample(), NOW, DAY, "evening", selection="AMD")
        self.assertEqual(doc["status"], "UNAVAILABLE")
        self.assertIsNone(doc["rows"][0]["price"])
        self.assertIn("No comparable closes", render(doc))

    def test_opt_in_scenarios_leave_observations_intact(self):
        events = research.load_research(EXAMPLE)
        off = brief.build(1, gap_run(), NOW, MONDAY, "morning", events=events)
        on = brief.build(1, gap_run(), NOW, MONDAY, "morning", events=events, speculate=True)
        self.assertNotIn(events[0]["reason"], json.dumps(off))
        self.assertIn(events[0]["reason"], render(on))
        self.assertIn("Counterpoint", render(on))
        for row in on["rows"]:
            row.pop("scenario")
        on["speculation"] = False
        self.assertEqual(off, on)


class Evidence(unittest.TestCase):
    def test_cutoff_inclusive_and_no_headline_revision_leak(self):
        src = headlines(story(1, at="2026-11-23T14:00:00Z"), story(2, at="2026-11-23T14:00:01Z"),
                        story(3, at="2026-11-23T21:00:01Z"), story(4, at="2026-11-20T21:00:00Z"))
        for edition, count in [("morning", 1), ("evening", 2)]:
            doc = brief.build(1, gap_run(), NOW, MONDAY, edition, news=src, selection="NVDA")
            self.assertEqual(doc["rows"][0]["news"]["count"], count)
            self.assertIn("retrospective", render(doc))
            self.assertNotIn("CEO update 3", render(doc))

    def test_instrument_conflicts_excluded_even_in_html(self):
        src = headlines(story(1, at="2026-11-23T12:00:00Z", headline="Questcorp Mining financing"))
        doc = brief.build(1, gap_run(), NOW, MONDAY, "morning", news=src)
        self.assertIn("1 withheld", render(doc))
        self.assertNotIn("Questcorp", render(doc, True, True))
        self.assertIn("outside_query", render(doc))

    def test_sec_new_filing_cannot_cross_cutoff(self):
        saved = collect()
        for edition in ("morning", "evening"):
            doc = brief.build(1, gap_run(), NOW, MONDAY, edition, sec=saved)
            self.assertEqual(EVENT in json.dumps(doc), edition == "evening")
            self.assertIn("operating margin 30.00%", render(doc))
            self.assertIn("www.sec.gov/Archives", render(doc, True))

    def test_split_basis_appears_only_when_visible(self):
        h, e = example()
        saved = split_collect(h, page([e]))
        before = date.fromisoformat(e["ex_date"])
        after = date.fromisoformat(e["process_date"])
        first = brief.build(1, h, NOW, before, "evening", split_run=saved)
        second = brief.build(1, h, NOW, after, "evening", split_run=saved)
        self.assertNotIn(e["id"], json.dumps(first))
        self.assertIn("10 for 1", render(second))
        self.assertEqual(second["status"], "PARTIAL")

    def test_html_treats_headlines_as_text(self):
        source = headlines(story(1, at="2026-11-23T12:00:00Z", headline='NVIDIA <script>alert("bad")</script>'))
        doc = brief.build(1, gap_run(), NOW, MONDAY, "morning", news=source)
        html = render(doc, True)
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("default-src 'none'", html)
        self.assertIn('href="https://example.org/story/1"', html)

    def test_changed_report_cannot_mutate_source(self):
        raw = gap_run()
        snapshot = deepcopy(raw)
        doc = brief.build(1, raw, NOW, MONDAY, "morning", events=research.load_research(EXAMPLE))
        render(doc, details=True)
        self.assertEqual(raw, snapshot)


class BriefCLI(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        snapshots.save(gap_run(), self.root)
        snapshots.save(record(gap_run()), self.root)

    def test_json_html_and_text_offline(self):
        with patch("feeds.download") as fetch, patch("market.paper_credentials") as prompt:
            for flag in ("--run", "--archive"):
                for fmt in ("text", "html", "json"):
                    args = f"brief {flag} 1 --edition morning --as-of 2026-11-23 --holdings NVDA --format {fmt}"
                    output = StringIO()
                    with redirect_stdout(output):
                        self.assertEqual(market.main(args.split(), root=self.root, now=NOW), 0)
                    value = output.getvalue()
                    if fmt == "json":
                        self.assertEqual(json.loads(value)["schema"], "aegis.brief.v1")
                    else:
                        self.assertIn("MORNING BRIEF", value)
                        self.assertEqual("<html" in value, fmt == "html")
            fetch.assert_not_called()
            prompt.assert_not_called()

    def test_combined_sources_in_local_html(self):
        snapshots.save(collect(), self.root)
        src = headlines(story(1, at="2026-11-23T12:00:00Z"))
        src.update(schema=1, source=news.SOURCE, pages=1)
        del src["articles"][0]["first_seen"]
        news.save(src, self.root, NOW)
        args = ("brief --run 1 --as-of 2026-11-23 --edition morning --format html "
                "--symbols NVDA,SPY --holdings NVDA --sec 1 --news 1 --speculate --research").split()
        out = StringIO()
        with redirect_stdout(out), patch("feeds.download") as fetch:
            self.assertEqual(market.main([*args, str(EXAMPLE)], root=self.root, now=NOW), 0)
        fetch.assert_not_called()
        for label in ("Curated research", "CEO update 1", "revenue $120", "Counterpoint", "Holding"):
            self.assertIn(label, out.getvalue())
        self.assertNotIn(EVENT, out.getvalue())

    def test_guards(self):
        cmd = "brief --edition morning --as-of 2026-11-23 --run 1"
        for args in ("brief", cmd+" --entry touch", cmd+" --archive 1", cmd+" --splits 1",
                     cmd+" --portfolio-usd 10000", "refresh --format html", "scan --edition evening",
                     "history-refresh --holdings AAPL", cmd+" --news 0"):
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                market.main(args.split(), root=self.root, now=NOW)

    def test_peak_risk_basis_moves_with_closed_equity(self):
        gain = dict(signal("AAPL"), outcome="target", entry=100, exit=120, net_r=10,
                    entry_day=str(D[1]), exit_day=str(D[1]))
        result = book([(gain, D[1]), (signal("AMD", 2), None), (signal("QQQ", 2), None)])
        self.assertEqual(result["peak_planned_loss_usd"], 104)
        basis = result["peak_risk_basis"]
        self.assertEqual(basis["equity_usd"], 10500)
        self.assertEqual(basis["limit_usd"], 105)
        self.assertLessEqual(basis["used_bps"], 100)
