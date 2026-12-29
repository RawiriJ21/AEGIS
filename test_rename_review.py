"""A settled duplicate may go. A missing link is never evidence of ticker continuity."""
import unittest

import test_notice_order as cases

ex = cases.ex


class LastNotice(unittest.TestCase):
    def setUp(self):
        self.x = cases.Order()
        self.x.setUp()
        self.addCleanup(self.x.doCleanups)

    def pick(self, *notes):
        return self.x.ask(*notes, held={}, ids={"AAA": "CIK-1", "ZZZ": "CIK-2"},
                          fresh={"CIK-1": "AAA", "CIK-2": "ZZZ"})[-1]

    def test_single_notice_for_a_new_pick(self):
        r = self.x.rename(ex.A, ex.B, ex.T)
        self.assertEqual(self.pick()["renamed"]["CIK-1"], "NEW")
        result = self.pick(r)
        self.assertEqual(set(result["unsure"]), {"CIK-1"})
        self.assertIsNone(result["renamed"]["CIK-1"])
        self.assertFalse(result["withheld"])

    def test_leaving_out_both_copies_is_not_a_settlement(self):
        for order in ((1, 9), (9, 1)):
            self.x.feed.rows.clear()
            good, bad = [self.x.rename(ex.A, c, ex.T, n=n) for c, n in zip((ex.B, ex.C), order)]
            self.assertEqual(self.pick(bad)["renamed"]["CIK-1"], "NEW")
            self.assertIn("CIK-1", self.pick(good, bad)["unsure"])

    def test_a_held_share_stops_the_rebalance(self):
        r = self.x.rename(ex.A, ex.B)
        found = self.x.ask(r, held={"CIK-1": cases.place()}, ids={"AAA": "CIK-1"})[-1]
        with self.assertRaises(ValueError):
            cases.ca.require(found)

    def test_a_buyer_is_protected_too(self):
        self.x.add("stock_merger", "AAA", "2027-01-20", acquirer_symbol="BUY",
                   acquirer_cusip=ex.A, acquirer_rate=1, acquiree_rate=1)
        r = self.x.rename(ex.A, ex.B, old="BUY")
        self.assertTrue(self.x.ask(r, held={"CIK-1": cases.place()}, ids={"AAA": "CIK-1", "BUY": "CIK-4"})[0])

    def test_a_rename_into_our_name_cannot_be_erased_either(self):
        r = self.x.rename(ex.A, ex.B, ex.T, old="STR", new="AAA")
        self.assertIn("CIK-1", self.pick(r)["unsure"])

    def test_unrelated_future_and_older_notices_do_not_block_a_pick(self):
        for day in ("2027-02-03", "2027-01-22"):
            self.x.feed.rows.clear()
            r = self.x.rename(ex.A, ex.B, day)
            self.assertEqual(self.pick(r)["unsure"], {})
