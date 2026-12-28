"""T101. Independently check how the buyer is identified after delivery."""
import unittest

import test_received_shares as ex


class Evidence(unittest.TestCase):
    def setUp(self):
        self.x = ex.Review()
        self.x.setUp()
        self.addCleanup(self.x.doCleanups)
        self.x.deal()

    def test_conflicting_id_at_current_name_cannot_clear_a_split(self):
        self.x.rename("BUY", "NEW", "2027-01-30", ex.A, ex.B)
        self.x.split("NEW", ex.C)
        self.assertIsNotNone(self.x.got()[0])

    def test_intermediate_name_stays_protected_until_it_is_left(self):
        self.x.rename("BUY", "NEW", "2027-01-22", ex.A, ex.B)
        self.x.rename("NEW", "END", "2027-01-27", ex.B, ex.C, n=6)
        self.x.split("NEW", ex.D, "2027-01-25")
        self.assertIsNotNone(self.x.got(dict(self.x.IDS, END="CIK-4"))[0])

    def test_record_order_cannot_choose_between_two_security_ids(self):
        self.x.rename("BUY", "NEW", "2027-01-22", ex.A, ex.B)
        for n in (1, 9):
            with self.subTest(n=n):
                other = self.x.rename("BUY", "NEW", "2027-01-22", ex.C, ex.D, n=n)
                why, _ = self.x.got(dict(self.x.IDS, NEW="CIK-4"))
                self.x.feed.drop(other)
                self.assertIsNotNone(why)

    def test_matching_duplicates_are_harmless(self):
        for n in (1, 9):
            self.x.rename("BUY", "NEW", "2027-01-22", ex.A, ex.B, n=n)
        self.assertEqual(self.x.got(dict(self.x.IDS, NEW="CIK-4")), (None, "NEW"))

    def test_missing_arrival_on_the_day_the_old_company_leaves(self):
        self.x.rename("BUY", "END", "2027-01-20", ex.C, ex.D)
        self.assertIsNotNone(self.x.got()[0])
        self.x.rename("OLD", "BUY", "2027-01-20", ex.A, ex.A, n=6)
        self.assertEqual(self.x.got(), (None, "BUY"))

    def test_a_stranger_arriving_under_the_wrong_id_does_not_resolve_it(self):
        self.x.rename("BUY", "END", "2027-01-20", ex.C, ex.D)
        self.x.rename("OLD", "BUY", "2027-01-20", ex.B, ex.B, n=6)
        self.assertIsNotNone(self.x.got()[0])
