"""A redelivery is not a new witness. Invented sources only."""
from dataclasses import replace
from datetime import timedelta
import unittest

import market_facts as mf
import test_market_facts as fixtures


class Providers(unittest.TestCase):
    def setUp(self):
        north, _, register, self.now = mf.example()
        self.f = mf.closes(mf.NORTH, north, self.now, register)[0][0]

    def test_revision_cannot_change_company_or_origin_silently(self):
        for change in (dict(issuer="Different"), dict(origin="Other")):
            with self.subTest(change):
                r = mf.settle([self.f, replace(self.f, **change)], self.now)
                self.assertEqual(r[self.f.key]["state"], "unclear")

    def test_redelivery_order(self):
        late = replace(self.f, received=self.now + timedelta(hours=1))
        for pair in ([self.f, late], [late, self.f]):
            self.assertEqual(mf.settle(pair, self.now)[self.f.key]["timing"], "live")

    def test_retrospective_requires_explicit_use(self):
        r = mf.settle([self.f], self.now - timedelta(minutes=1))
        with self.assertRaises(ValueError):
            mf.value(r, *self.f.key[:3])
        self.assertEqual(mf.value(r, *self.f.key[:3], retrospective=True), self.f.value)

    def test_an_incomplete_statement_can_match_every_known_figure(self):
        sample = fixtures.Statement()
        sample.setUp()
        self.addCleanup(sample.doCleanups)
        self.addCleanup(sample.tearDown)
        state, _ = sample.compare(cash="7,108.00", total="10,198.00", complete=False)
        self.assertEqual(state, "not compared")


class Notices(unittest.TestCase):
    def setUp(self):
        import test_second_source
        self.case = test_second_source.Conflict()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.addCleanup(self.case.tearDown)

    def test_blank_and_same_source_cannot_support_a_review(self):
        import corporate_actions
        for change in [dict(source=" "), dict(document=""), dict(source=corporate_actions.SOURCE.upper()+" ")]:
            with self.subTest(change):
                self.assertEqual(self.case.review(**change)["state"], "no support")

    def test_changed_finding_cannot_discard_the_confirmed_notice(self):
        import second_source
        from test_second_source import OPEN
        c = self.case
        found = c.review()
        found["right"] = c.bad["id"]
        with self.assertRaisesRegex(ValueError, "review"):
            second_source.replay(found, "Reviewer", c.taken, c.held, OPEN, c.ids)
