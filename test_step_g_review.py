"""Step G journal regression checks using only temporary, invented records."""
from datetime import timedelta
import unittest

import price_sources
import shadow_audit
import test_move_release
import test_own_trades
import trade_view


class JournalReview(unittest.TestCase):
    def fixture(self, case):
        t = case()
        self.addCleanup(t.doCleanups)
        t.setUp()
        return t

    def test_a_saved_fill_cannot_become_no_entry(self):
        t = self.fixture(test_own_trades.Own)
        key = t.trade()
        before = t.j.records()
        with self.assertRaises(ValueError):
            t.j.result(key, dict(result="no_entry", reason="Invented outcome"))
        self.assertEqual(t.j.records(), before)
        self.assertEqual(len(t.view()["active"]), 1)

    def test_no_entry_still_works_without_a_fill(self):
        t = self.fixture(test_own_trades.Own)
        key = t.j.decide("AAA", "long", "enter", "Invented reason")
        t.j.result(key, dict(result="no_entry", reason="Order expired"))
        self.assertEqual(t.view()["other"][0]["state"], "Not filled")

    def quote(self, t, ago):
        quotes = price_sources.compare([price_sources.typed("AAA", "85", t.now-ago)], t.now)
        return trade_view.own(t.j.records(), t.now, quotes)["active"]

    def test_a_pre_entry_quote_cannot_set_profit_or_trigger_a_stop(self):
        t = self.fixture(test_own_trades.Own)
        t.trade()
        for ago in (timedelta(minutes=9), timedelta(minutes=2, seconds=1)):
            with self.subTest(ago=ago):
                row, = self.quote(t, ago)
                self.assertEqual([row[k] for k in ("now", "result", "percent", "to_stop")], [None]*4)
                self.assertNotIn("Past your stop", row["stop_note"])

    def test_quote_at_entry_is_usable(self):
        t = self.fixture(test_own_trades.Own)
        t.trade()
        row, = self.quote(t, timedelta(minutes=2))
        self.assertEqual(row["result"], (85-100)*10-2)
        self.assertIn("Past your stop", row["stop_note"])

    def test_price_eligibility_is_per_fill(self):
        t = self.fixture(test_own_trades.Own)
        t.trade()
        t.trade(entry="101")
        rows = self.quote(t, timedelta(minutes=7))
        self.assertEqual({r["entry"]: r["result"] for r in rows}, {100: -152, 101: None})

    def withheld(self, **change):
        t = self.fixture(test_move_release.Release)
        t.begin_with_a_move()
        before = t.j.records()
        with self.assertRaises(ValueError):
            t.j.release(t.facts(**change))
        self.assertEqual(t.j.records(), before)
        self.assertEqual(shadow_audit.audit(t.j)["exits"]["taken"]["status"], "incomplete")
        t.j.verify()

    def test_same_source_in_full_width_letters(self):
        self.withheld(second=dict(source="Ｉｎｖｅｎｔｅｄ Ｄａｉｌｙ Ｂａｒｓ"))

    def test_unknown_second_source(self):
        self.withheld(second=dict(source="unknown"))

    def test_punctuation_cannot_identify_an_actions_source(self):
        self.withheld(actions=dict(source="..."))


if __name__ == "__main__":
    unittest.main()
