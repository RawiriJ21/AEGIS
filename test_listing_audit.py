"""Offline checks for the listing audit. Strict replay rules stay in their own tests."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import aegis
import breadth
import listing_audit
from test_breadth import NOW, fixture

DAY = date(2024, 5, 1)


def row(symbol, differ, *, day=DAY, price=10000, gap=10, unknown=None):
    daily = aegis.Bar(day, price, price+100, price-100, price, 1)
    result = listing_audit.opening(symbol, day, daily, [[0, price+gap*differ, price+50, price-50, price, 1]])
    return dict(result, window="w", unknown=differ if unknown is None else unknown)


class Listing(unittest.TestCase):
    def test_moves_take_effect_on_the_first_nasdaq_session(self):
        self.assertEqual(listing_audit.exchange("PLTR", date(2024, 11, 25)), "NYSE")
        self.assertEqual(listing_audit.exchange("PLTR", date(2024, 11, 26)), "Nasdaq")
        self.assertEqual(listing_audit.exchange("WMT", date(2025, 8, 28)), "NYSE")
        with self.assertRaises(ValueError):
            listing_audit.exchange("ORCL", DAY)

    def test_every_discovery_stock_has_one_listing(self):
        groups = (listing_audit.NASDAQ, listing_audit.NYSE, listing_audit.MOVED_TO_NASDAQ.keys())
        self.assertEqual(sorted(s for g in groups for s in g), sorted(breadth.panels(False)["Pooled"]))

    def test_one_cent_differs_and_missing_first_minute_is_excluded(self):
        self.assertTrue(row("SOFI", True, gap=1)["differ"])
        self.assertFalse(row("SOFI", False)["differ"])
        daily = aegis.Bar(DAY, 100, 110, 90, 100, 1)
        for bars in ([], None, [[1, 105, 110, 100, 105, 1]]):
            self.assertIsNone(listing_audit.opening("SOFI", DAY, daily, bars)["differ"])
        missing = dict(listing_audit.opening("SOFI", DAY, daily, []), window="w")
        s = listing_audit.summarize([missing, row("BAC", False)], [])
        self.assertEqual((s["missing_first_minute"], s["sessions"]["exchange"][0]["n"]), (1, 1))

    def test_exchange_only_pattern_leaves_nothing_for_sector(self):
        later = date(2025, 8, 1)
        rows = ([row("AAPL", True), row("SOFI", True), row("PLTR", True, day=later)]*4
                + [row("BAC", False), row("PLTR", False)]*4)
        s = listing_audit.summarize(rows, rows)["candidates"]
        self.assertEqual(s["explained"]["exchange"], s["explained"]["both"])
        self.assertLess(s["explained"]["sector"], s["explained"]["exchange"])
        self.assertEqual((s["pltr"]["nyse"]["hits"], s["pltr"]["nasdaq"]["hits"]), (0, 4))

    def test_fisher_against_hand_worked_tables(self):
        self.assertAlmostEqual(listing_audit.fisher(3, 4, 1, 4), 34/70)
        self.assertAlmostEqual(listing_audit.fisher(0, 3, 3, 3), 2/20)
        self.assertEqual(listing_audit.fisher(0, 5, 0, 5), 1)

    def test_rounding_scales_percent_gaps_to_the_lower_price(self):
        # 10 bp on 100 dollars is a tenth of a cent on a dollar and a full cent on ten.
        rows = [row("AAPL", True), row("SOFI", False, price=100), row("SOFI", True, price=1000)]
        self.assertEqual(listing_audit.rounding(rows), dict(expected=1.1, hits=1, n=2, rate=0.5))
        self.assertIsNone(listing_audit.rounding(rows[:1]))

    def test_command_is_offline_reads_discovery_only_and_rejects_reserve(self):
        with tempfile.TemporaryDirectory() as folder, patch("breadth.DISCOVERY", breadth.DISCOVERY[:1]), \
                patch("market.paper_credentials", return_value=("test", "hidden")) as key, \
                patch("feeds.download", side_effect=fixture) as get, patch("minute_bars.time.sleep"):
            warmup, days = breadth.window(breadth.DISCOVERY[0])
            with patch("breadth.window", return_value=(warmup, days[:4])), \
                    redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
                root = Path(folder)
                self.assertEqual(listing_audit.main([], root=root, now=NOW), 1)
                self.assertEqual(breadth.main(["--refresh"], root=root, now=NOW), 0)
                strict = json.loads(self.run_json(breadth.main, root))
                key.reset_mock()
                get.reset_mock()
                doc = json.loads(self.run_json(listing_audit.main, root))
                self.assertEqual(listing_audit.main([], root=root, now=NOW), 0)
                with self.assertRaises(SystemExit):
                    listing_audit.main(["--reserve"], root=root, now=NOW)
            key.assert_not_called()
            get.assert_not_called()
            self.assertIn("Listing audit", out.getvalue())
            self.assertIn("stopped", err.getvalue())
            control = strict["totals"]["Pooled"]
            self.assertEqual(len(doc["candidates"]), control["candidates"])
            self.assertEqual(doc["summary"]["unknown"], control["control"]["unresolved"])

    def run_json(self, command, root):
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(command(["--format", "json"], root=root, now=NOW), 0)
        return out.getvalue()


if __name__ == "__main__":
    unittest.main()
