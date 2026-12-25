"""Tests use invented fills and exact examples independent of the paired arithmetic."""
import unittest

import opportunity_value as ov
from test_trade_ledger import facts, done, unknown, DAYS, FREE
from trade_ledger import Ledger


class Opportunities(unittest.TestCase):
    def setUp(self):
        self.book = Ledger()

    def add(self, i, bp=None, action="enter", day=DAYS[0], side="long", **kw):
        key = self.book.decide(**facts(day, i, side, action=action, **kw))
        if bp is not None:
            settle = self.book.shadow if action == "abstain" else self.book.resolve
            settle(key, **done(day, exit=f"{100+(bp if side == 'long' else -bp)/100:.2f}"))
        return key

    def section(self):
        return ov.report(self.book, FREE)["sections"]["all"]

    def test_win_rate_is_not_the_objective(self):
        demo = ov.demo()
        self.assertFalse(demo["promotion"])
        self.assertEqual(demo["probability"], "No calibrated probability")
        cases = demo["sections"]["all"]["cases"]
        self.assertEqual(len(cases), 4)
        c = cases["baseline"]
        self.assertEqual((c["known_baseline"]["win_rate"], c["known_kept"]["win_rate"]), (.75, 1))
        self.assertEqual((c["avoided_sum"], c["largest_missed"]), (109.95, 389.8))
        self.assertEqual(c["paired"]["delta"], -69.9625)
        self.assertEqual(cases["doubled"]["paired"]["delta"], -64.925)

    def test_equal_dates_fixed_slots_and_control(self):
        self.add(1, -100, "abstain")
        self.add(2, 40)
        for i in range(3, 7):
            self.add(i, 20, day=DAYS[1])
        p = self.section()["cases"]["baseline"]["paired"]
        # First day -30 -> +20. Second day +20 -> +20.
        self.assertEqual((p["baseline"], p["filtered"], p["delta"]), (-5, 20, 25))
        self.assertEqual((p["random_delta"], p["over_random"]), (7.5, 17.5))
        self.assertEqual(p["omit_day"], [0, 50])

    def test_all_skipped_is_idle_and_not_a_control(self):
        self.add(1, 0, "abstain")
        self.add(2, -60, "abstain")
        c = self.section()["cases"]["baseline"]
        self.assertIsNone(c["known_kept"])
        self.assertEqual(c["skipped_flat"], 1)
        self.assertEqual(c["paired"]["delta"], 30)
        self.assertIsNone(c["paired"]["random_delta"])

    def test_missing_unknown_and_capacity_are_not_zero(self):
        self.add(1, -80, "abstain")
        self.add(2, 20)
        key = self.add(3, action="abstain")
        self.assertEqual(self.section()["counts"]["skip_missing"], 1)
        self.book.shadow(key, **unknown())
        self.add(4)
        s = self.section()
        self.assertEqual(s["unresolved"], 2)
        self.assertTrue(all(c["paired"] is None for c in s["cases"].values()))
        self.setUp()
        self.add(1, -80, "abstain")
        self.add(2, action="capacity")
        self.assertIsNone(self.section()["cases"]["baseline"]["paired"])

    def test_unfilled_skip_does_not_create_savings(self):
        self.add(1, 20)
        key = self.add(2, action="abstain")
        self.book.shadow(key, result="no_entry", reason="No trigger", recorded=DAYS[0]+"T16:00:00-05:00")
        self.assertEqual(self.section()["status"], "no executable skips")
        self.assertIsNone(self.section()["cases"]["baseline"]["paired"])

    def test_same_day_different_side_not_a_control(self):
        self.add(1, -40, "abstain", side="short")
        self.add(2, 10)
        doc = ov.report(self.book, FREE)
        self.assertIsNone(doc["sections"]["all"]["cases"]["baseline"]["paired"]["over_random"])
        self.assertEqual(doc["sections"]["short/unlabelled"]["cases"]["baseline"]["avoided_sum"], 40)

    def test_no_mixed_rules_stages_or_labels(self):
        self.add(1, 10)
        original = self.book.events()
        for kw in (dict(rule="v2"), dict(stage="forward"), dict(regime="falling", regime_definition=ov.abstention.DEFINITION)):
            self.book = Ledger(original)
            self.add(2, -10, "abstain", **kw)
            with self.assertRaises(ValueError):
                self.section()

    def test_cost_floor_and_carry(self):
        key = self.add(1, action="abstain", side="short")
        self.book.shadow(key, **done(entry="5", exit="5", carry="0.01"))
        cases = ov.report(self.book)["sections"]["all"]["cases"]
        self.assertEqual([cases[k]["paired"]["delta"] for k in
                          ("baseline", "doubled", "one_cent", "one_cent_doubled")], [30, 60, 46, 92])
