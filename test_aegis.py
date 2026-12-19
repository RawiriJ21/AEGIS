"""Offline acceptance tests for AEGIS 0.1. Run python3 -B -m unittest -v."""
import unittest
from datetime import date, timedelta
from dataclasses import replace
from fractions import Fraction
import aegis as a


class Replay(unittest.TestCase):
    def setUp(self):
        self.sample = a.fixture()
        self.bars = self.sample.bars

    def reject(self, bars, message):
        result = a.evaluate(replace(self.sample, bars=bars))
        self.assertIn(message, result.reasons)

    def test_order_independent(self):
        keep, skip = a.scan(a.examples())
        self.assertEqual((keep, skip), a.scan(reversed(a.examples())))
        self.assertEqual([r.symbol for r in keep], ["SIM.A", "SIM.B"])
        self.assertEqual([r.symbol for r in skip], ["SIM.C", "SIM.D", "SIM.E", "SIM.F"])

    def test_prior_only(self):
        row = a.evaluate(self.sample)
        self.assertEqual((row.turnover, row.relative, row.prior_high),
                         (5_000_000_000, 2, 5200))
        self.assertTrue(row.breakout)

    def test_median_vs_mean(self):
        first = replace(self.bars[0], volume=21_000_000)
        result = a.evaluate(replace(self.sample, bars=(first,) + self.bars[1:]))
        self.assertEqual(result.turnover, 5_000_000_000)
        self.assertEqual(result.relative, 1)

    def test_exact_threshold(self):
        row = a.evaluate(a.fixture(price=500, latest=500, shares=4_000_000, volume=6_000_000))
        self.assertEqual(row.reasons, ())
        self.assertEqual(row.relative, Fraction(3, 2))
        self.assertEqual(row.turnover, 2_000_000_000)

    def test_unrounded(self):
        row = a.evaluate(a.fixture(volume=1_499_999))
        self.assertEqual(row.reasons, ("low relative volume",))

    def test_high_tie(self):
        row = a.evaluate(a.fixture(latest=5200))
        self.assertFalse(row.breakout)
        self.assertFalse(row.reasons)

    def test_secondary_sort(self):
        first = a.fixture("SIM.Z", shares=2_000_000, volume=4_000_000)
        same = a.fixture("SIM.B")
        rows, _ = a.scan([same, first, self.sample])
        self.assertEqual([x.symbol for x in rows], ["SIM.Z", "SIM.A", "SIM.B"])

    def test_bad_dates(self):
        self.reject((), "no history")
        self.reject(self.bars[:-1], "stale session")
        self.reject(self.bars[1:], "missing or unexpected session")
        self.reject(self.bars + self.bars[-1:], "duplicate session")
        self.reject(self.bars[::-1], "out-of-order history")
        future = replace(self.bars[-1], session=a.SESSIONS[-1]+timedelta(days=3))
        self.reject(self.bars[:-1]+(future,), "future session")

    def test_malformed(self):
        for v in [True, -1, 0, float("nan"), float("inf"), "12", 10**15]:
            self.reject((replace(self.bars[0], volume=v),) + self.bars[1:],
                        "invalid price or share volume")
        self.reject((replace(self.bars[0], low=5100),)+self.bars[1:], "inconsistent price range")

    def test_untrusted_symbol(self):
        for value in ["../test", "X\n", "=A1", ""]:
            with self.assertRaises(ValueError):
                a.scan([a.fixture(value)])
        with self.assertRaises(ValueError):
            a.scan([self.sample, self.sample])

    def test_empty_shortlist(self):
        accepted, blocked = a.scan([a.fixture(kind="option"), a.fixture("SIM.B", latest=499)])
        self.assertEqual(accepted, [])
        self.assertEqual(len(blocked), 2)

    def test_local_session(self):
        utc = a.closes_at(a.SESSIONS[-1])
        self.assertEqual(utc.astimezone(a.NZ).isoformat(), "2026-12-19T10:00:00+13:00")

    def test_holiday_and_early_close(self):
        with self.assertRaises(ValueError):
            a.closes_at(date(2026, 11, 26))
        self.assertEqual(a.closes_at(date(2026, 11, 27)).astimezone(a.NY).hour, 13)


if __name__ == "__main__":
    unittest.main()
