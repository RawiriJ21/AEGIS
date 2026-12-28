"""A refused setup is weighed at most once."""
import unittest

import decision_record as dr
from test_decision_record import FREE, bar, ev, signal


class Decisions(unittest.TestCase):
    def setUp(self):
        self.row = dr._row(FREE, 1, signal(), ev.DAYS[0], ev.DAYS[1], "refused",
                           ("daily",), 100, [bar(100, 109, 100, 108)])

    def test_no_double_count(self):
        with self.assertRaises(ValueError):
            dr.report([self.row, dict(self.row)])

    def test_no_silent_omission(self):
        with self.assertRaises(ValueError):
            dr.report([dict(self.row, state="typo")])

    def test_iteration_does_not_lose_a_refusal(self):
        self.assertEqual(dr.report(iter([self.row]))["skipped"]["count"], 1)

    def test_known_market_reason_cannot_be_relabelled(self):
        with self.assertRaises(ValueError):
            dr.flags("halted", kind="cost")

    def test_two_extra_reasons_have_a_stable_primary(self):
        a, b = dr.Flag("unavailable", "no price"), dr.Flag("unavailable", "no history")
        self.assertEqual(dr.flags(a, b), dr.flags(b, a))

    def test_missing_price_without_another_reason(self):
        r = dr._row(FREE, 1, signal(), ev.DAYS[0], ev.DAYS[1], "refused", (), None, [])
        self.assertIsNone(r["net_r"])
        self.assertEqual(r["primary"].kind, "unavailable")
