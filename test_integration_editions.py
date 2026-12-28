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
