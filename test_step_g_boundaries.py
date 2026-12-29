"""Step G follow-up. Only synthetic prices and disposable journals."""
from datetime import timedelta
import unittest
from unittest.mock import patch

import price_sources
import shadow_audit
import shadow_journal
import test_move_release
import test_own_trades
import trade_view


class Boundaries(unittest.TestCase):
    def fixture(self, case):
        t = case()
        self.addCleanup(t.doCleanups)
        t.setUp()
        return t

    def test_refresh_time_cannot_prove_a_trade_time(self):
        t = self.fixture(test_own_trades.Own)
        t.trade()
        entered = t.now-timedelta(minutes=2)
        for minutes in (29, 30, 31, 90):
            with self.subTest(minutes=minutes):
                now = entered+timedelta(minutes=minutes)
                # The same old last price may be refreshed without another trade.
                q = price_sources.ibkr([{"55": "AAA", "31": "85", "6509": "DPB",
                                         "_updated": int(now.timestamp()*1000)}], now)
                found = price_sources.compare(q, now)
                self.assertTrue(found["AAA"]["display"])
                row, = trade_view.own(t.j.records(), now, found)["active"]
                self.assertEqual((row["now"], row["result"], row["stop_note"]), (None, None, ""))
                self.assertIn("Quote may predate entry", row["price_note"])
                valid = price_sources.compare(q+[price_sources.typed("AAA", "85", now)], now)
                row, = trade_view.own(t.j.records(), now, valid)["active"]
                self.assertEqual(row["result"], -152)

    def test_result_cannot_drop_entry_fees(self):
        self.reject_cost("0", "0")

    def test_result_cannot_disagree_about_cost_per_share(self):
        self.reject_cost("2", "0")

    def reject_cost(self, fees, carry):
        t = self.fixture(test_own_trades.Own)
        key = t.trade()
        before = t.j.records()
        entered = t.now-timedelta(minutes=2)
        facts = dict(result="traded", entry="100", exit="103", entered=entered.isoformat(),
                     exited=t.now.isoformat(), carry=carry)
        with self.assertRaises(ValueError):
            t.j.result(key, facts, dict(shares="10", fees_usd=fees))
        self.assertEqual(t.j.records(), before)
        t.j.close(key, "100", "103", entered, t.now, fees_usd="2")
        self.assertEqual(t.view()["completed"][0]["result"], 28)

    def test_a_source_with_one_cyrillic_letter_cannot_confirm_itself(self):
        self.reject_source(second=dict(source="Inv\u0435nted daily bars"))

    def test_accented_placeholder_is_still_unknown(self):
        self.reject_source(second=dict(source="Unknówn"))

    def test_unknown_original_proves_no_independence(self):
        t = self.fixture(test_move_release.Release)
        settle = t.j.settle

        def unnamed(*args, evidence, **kwargs):
            return settle(*args, evidence=dict(evidence, source="unknown"), **kwargs)

        with patch.object(t.j, "settle", unnamed):
            t.begin_with_a_move()
        before = t.j.records()
        with self.assertRaises(ValueError):
            t.j.release(t.facts())
        self.assertEqual(t.j.records(), before)

    def reject_source(self, **changes):
        t = self.fixture(test_move_release.Release)
        t.begin_with_a_move()
        before = t.j.records()
        with self.assertRaises(ValueError):
            t.j.release(t.facts(**changes))
        self.assertEqual(t.j.records(), before)
        t.j.release(t.facts(second=dict(source="Börse Zweitquelle")))
        t.j.verify()

    def test_old_mixed_script_release_can_be_superseded_without_rewriting(self):
        t = self.fixture(test_move_release.Release)
        t.begin_with_a_move()
        with patch.object(shadow_journal, "unproven", return_value=None):
            t.j.release(t.facts(second=dict(source="Inv\u0435nted daily bars")))
        before = t.j.records()
        self.assertEqual(shadow_audit.audit(t.j)["exits"]["taken"]["status"], "incomplete")
        self.assertEqual(t.j.verify()["set_aside"], 1)
        t.j.release(t.facts())
        self.assertEqual(t.j.records()[:len(before)], before)
        self.assertEqual(shadow_audit.audit(t.j)["exits"]["taken"]["status"], "paired")
        self.assertEqual(t.j.verify()["set_aside"], 1)


if __name__ == "__main__":
    unittest.main()
