"""Evidence must preserve identity and independence at the edition cutoff."""
from dataclasses import replace
from datetime import timedelta
import unittest

import company_evidence as ce
from test_company_evidence import by, NOW


class Editions(unittest.TestCase):
    def setUp(self):
        self.story = by["zztl-order"]

    def test_one_document_with_two_labels(self):
        x = self.story
        both = [x, replace(x, origin="other", url=x.url+"#copy")]
        self.assertEqual(ce.claims(both, NOW)[0]["state"], "one report")
        self.assertEqual(len(ce.to_research(both, NOW)[0]["sources"]), 1)

    def test_later_duplicates_cannot_break_an_earlier_edition(self):
        future = replace(self.story, received=NOW + timedelta(hours=1))
        self.assertEqual(ce.claims([self.story, future, future], NOW), ce.claims([self.story], NOW))

    def test_same_origin_must_keep_the_same_company(self):
        x = self.story
        with self.assertRaises(ValueError):
            ce.claims([x, replace(x, company="Another issuer", received=NOW)], NOW)

    def test_single_pass_items_keep_the_card_and_prior_edition(self):
        from test_company_evidence import DAY, ITEMS
        self.assertEqual(ce.edition(DAY, "evening", iter(ITEMS), NOW),
                         ce.edition(DAY, "evening", ITEMS, NOW))


class ResearchCutoffs(unittest.TestCase):
    def test_primary_wording_cannot_travel_back_on_an_earlier_source(self):
        import research
        from test_company_evidence import MORNING, EVENING, told
        first = replace(by["zztl-order"], text="Initial terms")
        primary = told(first, "2026-02-18T10:00", received="2026-02-18T11:00",
                       origin="issuer", kind="primary", url="https://issuer.example/a",
                       text="Revised terms")
        feed = ce.to_research(iter([first, primary]), EVENING)
        self.assertEqual(research.evidence_at(feed, first.symbol, MORNING), [])
        self.assertEqual(research.evidence_at(feed, first.symbol, primary.available), [])
        self.assertEqual(research.evidence_at(feed, first.symbol, primary.received)[0]["claim"], primary.text)
        self.assertEqual(ce.to_research([first, primary], MORNING)[0]["claim"], first.text)

    def test_late_withdrawal_does_not_erase_a_dispute_in_an_earlier_view(self):
        import research
        from test_company_evidence import MORNING, EVENING, told
        x = replace(by["zztl-order"], kind="primary")
        y = told(x, "2026-02-18T08:00", origin="wire-c", url="https://c.example/news",
                 stance="disputes", kind="report")
        gone = told(y, "2026-02-18T12:00", withdrawn=True)
        items = [x, y, gone]
        later = ce.to_research(items, EVENING)
        self.assertEqual(research.evidence_at(later, x.symbol, MORNING), [])
        self.assertEqual(research.evidence_at(later, x.symbol, EVENING)[0]["status"], "primary")
        early = ce.to_research(items, MORNING)
        self.assertEqual(research.evidence_at(early, x.symbol, MORNING)[0]["status"], "disputed")

    def test_a_withdrawn_url_needs_its_own_reissue(self):
        from test_company_evidence import EVENING, told
        x = replace(by["zztl-debt"], kind="report", origin="wire-a")
        gone = told(x, "2026-02-18T09:00", withdrawn=True)
        copy = told(x, "2026-02-18T10:00", origin="wire-b", kind="primary", url=x.url+"?copy")
        elsewhere = told(x, "2026-02-18T11:00", url="https://a.example/new")
        revived = told(x, "2026-02-18T11:00")
        for item in (elsewhere, revived):
            for order in ([x, gone, copy, item], [item, copy, gone, x]):
                row, = ce.claims(order, EVENING)
                self.assertEqual((row["state"], row["sources"]), ("one report", [item]))
        late = told(copy, "2026-02-18T13:00")
        self.assertEqual(ce.claims([x, gone, elsewhere, late], EVENING)[0]["state"], "one report")
        self.assertEqual(ce.claims([x, gone, revived, late], EVENING)[0]["state"], "verified")

    def test_conflicting_versions_of_one_page_survive_the_strict_reader(self):
        import json
        from fractions import Fraction
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import research
        x = by["zztl-debt"]
        other = replace(x, origin="wire-b", kind="report", value=x.value+Fraction(1))
        rows = ce.to_research([x, other], NOW)
        with TemporaryDirectory() as root:
            file = Path(root)/"events.json"
            file.write_text(json.dumps(rows))
            read = research.load_research(file)
        self.assertEqual(research.evidence_at(read, x.symbol, NOW)[0]["status"], "disputed")
        self.assertEqual(len(ce.claims([x, other], NOW)[0]["sources"]), 2)

    def test_each_cutoff_is_evaluated_once_across_all_companies(self):
        from unittest.mock import patch
        from test_company_evidence import DAY, EVENING, ITEMS
        records = [replace(x, company=f"Firm {n}", key=f"firm-{n}-{x.key}", symbol=f"F{n}")
                   for n in range(6) for x in ITEMS]
        with patch.object(ce, "usable", wraps=ce.usable) as weigh:
            doc = ce.edition(DAY, "evening", iter(records), NOW)
        self.assertEqual(weigh.call_count, 2)
        self.assertEqual(len(doc["companies"]), 6)
        for name, page in doc["companies"].items():
            self.assertEqual(page["card"], ce._plain(ce.card(name, records, EVENING)))

    def test_the_order_of_the_records_does_not_move_the_time_of_an_export(self):
        import research
        from test_company_evidence import MORNING, EVENING, told
        x = replace(by["zztl-order"], text="Initial terms")
        later = told(x, "2026-02-18T10:00", origin="issuer", kind="primary", url="https://issuer.example/a", text="Revised terms")
        for order in ([x, later], [later, x]):
            feed = ce.to_research(order, EVENING)
            self.assertEqual({s["available_at"] for s in feed[0]["sources"]}, {later.known.isoformat()})
            self.assertEqual(research.evidence_at(feed, x.symbol, MORNING), [])

    def test_random_histories_never_show_a_conclusion_early(self):
        """An evening export read at an earlier time shows either what was concluded then, or nothing."""
        from datetime import datetime, timezone
        from random import Random
        import research
        start, shown = datetime(2026, 3, 2, 12, tzinfo=timezone.utc), 0
        for seed in range(400):
            r, items, seen = Random(seed), [], set()
            for _ in range(r.randint(2, 9)):
                origin, at = r.choice(("pub-a", "pub-b", "pub-c")), start+timedelta(hours=r.randint(0, 14))
                got = at+timedelta(hours=r.choice((0, 0, 1, 5)))
                if (origin, at, got) in seen:
                    continue
                seen.add((origin, at, got))
                items.append(ce.Item("one", "Invented", "ZZTL", "event", r.choice(("First words", "Second words")), origin, r.choice(("primary", "report")),
                                     f"https://example.com/{r.choice(('a', 'b'))}", at, got, stance=r.choice(("supports",)*4+("disputes",)), withdrawn=r.random() < .25))
            late = ce.to_research(items, start+timedelta(hours=20))
            for hours in (3, 8, 13, 20):
                moment = start+timedelta(hours=hours)
                view = [(e["claim"], e["status"]) for e in research.evidence_at(late, "ZZTL", moment)]
                shown += bool(view)
                if view:
                    self.assertEqual(view, [(e["claim"], e["status"]) for e in research.evidence_at(ce.to_research(items, moment), "ZZTL", moment)], (seed, hours))
        self.assertGreater(shown, 100)
