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

    def test_a_thin_day_cannot_hide_what_was_given_up(self):
        """One loss avoided alone on its day outweighs five missed winners on a busy one."""
        self.add(1, -100, "abstain")
        for i in range(2, 7):
            self.add(i, 30, "abstain", day=DAYS[1])
            self.add(i+10, 10, day=DAYS[1])
        c = self.section()["cases"]["baseline"]
        self.assertEqual((c["avoided_sum"], c["missed_sum"]), (100, 150))
        self.assertEqual((c["paired"]["delta"], c["paired"]["per_slot"], c["paired"]["sign_depends_on_weight"]), (42.5, -4.545455, True))
        self.setUp()
        self.add(1, -100, "abstain")
        self.add(2, 40)
        paired = self.section()["cases"]["baseline"]["paired"]
        self.assertEqual((paired["delta"], paired["per_slot"], paired["sign_depends_on_weight"]), (50, 50, False))

    def test_a_candidate_left_out_is_noticed_against_the_frozen_roster(self):
        keys = [self.add(1, -100, "abstain"), self.add(2, 400, "abstain"), self.add(3, 100)]
        self.assertEqual(ov.report(self.book, FREE)["roster"], "not checked")
        self.assertEqual(ov.report(self.book, FREE, keys)["roster"], "complete")
        self.assertEqual(self.section()["cases"]["baseline"]["paired"]["delta"], -100)
        self.setUp()
        self.add(1, -100, "abstain")
        self.add(3, 100)
        self.assertEqual(self.section()["cases"]["baseline"]["paired"]["delta"], 50)    # The missed winner is gone, and nothing shows it.
        for roster in (keys, keys[:1], [keys[0], keys[2], keys[2]], []):
            with self.subTest(roster=len(roster)), self.assertRaisesRegex(ValueError, "exactly the frozen candidates"):
                ov.report(self.book, FREE, roster)

    def test_repeats_and_other_costs_are_visible(self):
        self.add(1, -100, "abstain")
        self.add(1, -100, "abstain", decided=f"{DAYS[0]}T09:59:00-05:00")               # The same loss, avoided twice.
        self.add(2, 10)
        doc = ov.report(self.book, FREE)
        self.assertEqual((doc["repeated"], doc["standard_costs"]), (2, False))
        self.assertEqual((ov.demo()["repeated"], ov.demo()["standard_costs"]), (0, True))

    def test_cost_floor_and_carry(self):
        key = self.add(1, action="abstain", side="short")
        self.book.shadow(key, **done(entry="5", exit="5", carry="0.01"))
        cases = ov.report(self.book)["sections"]["all"]["cases"]
        self.assertEqual([cases[k]["paired"]["delta"] for k in
                          ("baseline", "doubled", "one_cent", "one_cent_doubled")], [30, 60, 46, 92])

    def test_a_complete_part_names_an_incomplete_whole(self):
        self.add(1, 300)
        self.add(2, -100, "abstain")
        self.assertEqual({s["overall"] for s in ov.report(self.book, FREE)["sections"].values()}, {"descriptive only"})
        self.add(3, action="abstain", side="short")
        sections = ov.report(self.book, FREE)["sections"]
        self.assertEqual((sections["long"]["status"], sections["long"]["overall"]), ("descriptive only", "incomplete"))
