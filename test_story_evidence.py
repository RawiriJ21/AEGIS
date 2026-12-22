"""Offline reproductions of the newsletter chronology and gap arithmetic."""
from datetime import date
import json
import unittest

import brief
import news
from test_brief import headlines, render
from test_editorial import issue, lead, events
from test_news import story
from test_research import gap_run
from test_sec import collect
from test_swing import NOW
from test_splits import example, collect as splits, page


def article(summary="", at="2026-11-23T11:31:37Z", title="NVIDIA reviews leadership transition"):
    item = story(1, at, headline=title, summary=summary)
    src = headlines(item)
    src["articles"][0].update(news.article(item, ["NVDA"], summaries=True))
    src["run"] = 3
    return src


class Chronology(unittest.TestCase):
    def test_cross_source_order_in_all_editions(self):
        sec = collect()
        filing = next(f for f in sec["issuers"]["NVDA"]["filings"] if f["form"] == "8-K")
        filing["accepted"] = "2026-11-23T13:57:54Z"
        src = article("The board is considering the proposal.")
        for edition in ("morning", "evening"):
            doc = issue(edition=edition, news=src, sec=sec, events=events())
            rows = lead(doc)["timeline"]
            self.assertEqual([r["kind"] for r in rows], ["news", "research", "sec"])
            self.assertEqual(rows[0]["qualifier"], "tentative")
            self.assertEqual(rows[1]["qualifier"], "primary")
            self.assertEqual(rows[2]["qualifier"], "metadata")
            for html in (True, False):
                value = render(doc, html)
                self.assertLess(value.index("06:31 EST"), value.index("08:55 EST"))
                self.assertLess(value.index("08:55 EST"), value.index("08:57 EST"))
                self.assertIn("considering the proposal", value)
                self.assertIn("item code alone", value)

    def test_late_revision_hidden_from_morning(self):
        src = article("The report was unconfirmed.", "2026-11-23T14:00:01Z")
        self.assertNotIn("unconfirmed", json.dumps(issue(news=src)))
        doc = issue(edition="evening", news=src)
        self.assertEqual(lead(doc)["timeline"][0]["qualifier"], "contested")

    def test_first_report_date_does_not_backdate_dispute(self):
        claims = events()
        sources = claims[0]["sources"]
        sources.append(dict(sources[0], available_at="2026-11-23T13:59:59Z",
                            url="https://example.org/dispute", origin="other", stance="disputes"))
        doc = issue(events=claims)
        item, = lead(doc)["timeline"]
        self.assertEqual(item["qualifier"], "disputed")
        self.assertEqual(item["at"], "2026-11-23T13:59:59Z")

    def test_new_source_on_existing_claim_uses_update_date(self):
        claims = events()
        sources = claims[0]["sources"]
        sources.append(dict(sources[0], available_at="2026-11-20T19:00:00Z",
                            url="https://example.org/earlier", origin="earlier"))
        doc = issue(events=claims, edition="evening")
        item, = lead(doc)["timeline"]
        self.assertEqual(item["label"], "Research update")
        self.assertEqual(item["local"], "23 Nov 08:55 EST")
        self.assertNotIn("timing fits", render(doc))

    def test_revised_older_story_uses_revision_time(self):
        src = article()
        src["articles"][0]["created_at"] = "2026-11-18T12:15:00Z"
        doc = issue(news=src)
        event, = lead(doc)["timeline"]
        self.assertIn("revised an earlier story", event["text"])
        self.assertIn("06:31 EST", event["local"])

    def test_summary_subscription_not_required(self):
        doc = issue(news=article())
        text = render(doc)
        self.assertIn("PRICES COMPLETE", text)
        self.assertIn("News run 3", text)
        self.assertIn("1 of 2 selected symbols (NVDA)", text)
        self.assertIn("0 of 1 featured", text)
        self.assertNotIn("Read provider summary", render(doc, True))

    def test_long_summary_is_preserved_and_escaped(self):
        summary = "Research & development. " * 16 + "The company denied the report."
        doc = issue(news=article(summary))
        html = render(doc, True)
        self.assertIn("<details><summary>Read provider summary</summary>", html)
        self.assertIn("Research &amp; development.", html)
        self.assertNotIn("Research & development.", html)
        self.assertIn("denial or qualification", render(doc))
        self.assertIn(summary, render(doc, details=True))
        self.assertNotIn(summary, render(doc))

    def test_month_does_not_suggest_a_proposal(self):
        src = article("The company held its last meeting in May.")
        self.assertEqual(lead(issue(news=src))["timeline"][0]["qualifier"], "reported")

    def test_abstract_matches_title_only_once(self):
        title = "NVIDIA appoints new directors"
        doc = issue(news=article(title, title=title))
        self.assertEqual(render(doc, True).count(title), 1)

    def test_ticker_conflict_never_reaches_timeline(self):
        src = article("A ransomware outage was reported.", title="Questcorp Mining raises capital")
        doc = issue(news=src)
        self.assertNotIn("ransomware", json.dumps(doc))
        self.assertNotIn("Questcorp", render(doc, True))


class GapMath(unittest.TestCase):
    def prices(self, previous, opening, closing):
        raw = gap_run()
        for bar in raw["bars"]["NVDA"]:
            if bar[0] < "2026-11-23":
                bar[1:5] = [previous] * 4
            else:
                bar[1:5] = [opening, max(opening, closing), min(opening, closing), closing]
        return issue(raw, "evening")

    def test_replay_values_dont_change_screen_returns(self):
        doc = self.prices(16467, 22645, 20371)
        text = render(doc)
        for word in ("37.52% higher", "+23.71%", "-10.04%", "63.2%", "$195.56"):
            self.assertIn(word, text)
        self.assertIsNone(doc["rows"][0]["price"]["moves"]["1d"]["change_pct"])
        self.assertIsNone(lead(doc)["history"])
        self.assertEqual(doc["summary"]["comparable"], 1)
        self.assertEqual(doc["status"], "PARTIAL")

    def test_negative_gap_uses_lower_side(self):
        text = render(self.prices(10000, 7000, 8000))
        for word in ("-20.00%", "+14.29%", "66.7%", "$85.00", "below it"):
            self.assertIn(word, text)

    def test_half_cent_midpoint(self):
        text = render(self.prices(10000, 12501, 11000))
        self.assertIn("$112.505", text)

    def test_known_split_suppresses_raw_loss_language(self):
        h, e = example()
        e["process_date"] = e["ex_date"]
        saved = splits(h, page([e]))
        doc = brief.build(1, h, NOW, date.fromisoformat(e["ex_date"]),
                          "evening", split_run=saved, newsletter=True)
        text = render(doc)
        self.assertIn("split record", text)
        self.assertNotIn("close-to-close return", text)
        self.assertNotIn("midpoint", text)
        self.assertNotIn("90.00% lower", text)
