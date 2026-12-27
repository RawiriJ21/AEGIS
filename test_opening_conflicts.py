"""T95. Invented notices only. The provider's record IDs must never select a price."""
import unittest

import test_pick_names as fixture
from test_corporate_actions import Case, place


class Conflicts(Case):
    names = fixture.Rules.names
    move = fixture.Rules.move
    judge = fixture.Rules.judge

    def test_fork_at_open_and_after_intermediate_move(self):
        for first, second in ((1, 2), (2, 1)):
            with self.subTest(first=first):
                self.feed.rows.clear()
                self.move("AAA", "YYY", n=first)
                self.move("AAA", "ZZZ", n=second)
                self.assertIsNone(self.names()[0])
                held = self.judge({"CIK-1": place()}, {}, {"AAA": "CIK-1"})
                self.assertIn("CIK-1", held["withheld"])
                self.move("BBB", "AAA", "2027-01-30", n=3)
                self.assertIsNone(self.names("BBB")[0])

    def test_clash_including_a_reverse_split(self):
        self.move("AAA", "YYY")
        self.add("reverse_split", "AAA", fixture.LAST, old_rate=10, new_rate=1, new_symbol="ZZZ")
        self.assertIsNone(self.names()[0])

    def test_conflicting_arrivals_before_a_further_change(self):
        self.move("AAA", "ZZZ", "2027-01-30")
        self.move("BBB", "ZZZ", "2027-01-30", n=6)
        self.move("ZZZ", "DDD", n=7)
        self.assertIsNone(self.names()[0])

    def test_undated_end_or_reverse_rename(self):
        self.add("cash_merger", "AAA", fixture.LAST, rate=10).update(effective_date=None)
        self.assertIsNone(self.names()[0])
        self.feed.rows.clear()
        self.add("reverse_split", "AAA", fixture.LAST, old_rate=10, new_rate=1, new_symbol="BBB").update(ex_date=None)
        self.assertIsNone(self.names()[0])

    def test_each_step_needs_consistent_security_ids(self):
        a = self.move("AAA", "ZZZ", "2027-01-30", new_cusip="123456789")
        b = self.move("ZZZ", "DDD", n=6, old_cusip="987654321")
        self.assertIsNone(self.names()[0])
        b["old_cusip"] = a["new_cusip"]
        self.assertEqual(self.names(), ("DDD", None))
        b["new_cusip"] = None
        self.assertIsNone(self.names()[0])

    def test_same_symbols_with_disagreeing_security_ids(self):
        self.move("AAA", "ZZZ", new_cusip="123456789")
        self.move("AAA", "ZZZ", n=6, new_cusip="987654321")
        self.assertIsNone(self.names()[0])

    def test_two_aliases_cannot_make_two_moves_in_one_day(self):
        for a, b in ((1, 2), (2, 1)):
            self.feed.rows.clear()
            self.move("AAA", "ZZZ", n=a)
            self.move("ZZZ", "DDD", n=b)
            seen = fixture.ca.read(self.feed, ["AAA", "ZZZ"], fixture.date(2027, 1, 1), fixture.date(2027, 2, 1),
                                   lambda: fixture.datetime(2027, 2, 1, 22, tzinfo=fixture.v1.NY))
            result = fixture.ca.current("CIK-1", {"AAA": "CIK-1", "ZZZ": "CIK-1"}, seen["records"],
                                        fixture.LAST, {"AAA": fixture.DAY, "ZZZ": fixture.LAST})
            self.assertIsNone(result)  # The records alone do not establish who left ZZZ.

    def test_unrelated_fork_and_matching_copies(self):
        self.move("QQQ", "PPP")
        self.move("QQQ", "XXX", n=6)
        self.move("AAA", "YYY", n=7)
        self.move("AAA", "YYY", n=8)
        self.assertEqual(self.names(), ("YYY", None))


class ThroughJournal(fixture.Months):

    def test_no_quote_no_purchase_no_mark_even_after_replay(self):
        self.j.start(fixture.DEC)
        self.decide(fixture.DEC)
        self.key = self.j.history()[-1]["ranking"][0][0]
        self.old = self.j.history()[-1]["symbols"][self.key]
        self.now = fixture.rules.marks_window(fixture.v1.schedule(fixture.DEC))[0]
        self.market.today = fixture.FIRST
        self.names = {"YYY": 50, "ZZZ": 10}
        for symbol in self.names:
            self.feed.add("name_change", self.old, fixture.MID, new_symbol=symbol)
        event, audit, result, held = fixture.Reused.go(self)
        self.assertNotIn(self.key, held)
        self.assertNotIn(self.key, event["marks"])
        self.assertEqual(audit["renamed"], {self.key: None})
        self.assertIn(self.key, result["unsure"])
        self.assertTrue({self.old, *self.names}.isdisjoint(self.asked))

    send = fixture.Reused.send
