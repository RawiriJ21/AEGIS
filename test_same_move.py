"""T107. Claude's review of #177. One rename reported for two days, or once without a day: the wrong copy can be left out when both lead to the same."""
import random
import unittest
from unittest.mock import patch

import test_notice_order as cases
from test_corporate_actions import place

ex, ca, DAY = cases.ex, cases.ca, cases.fx.DAY
A, B, C, D, T = ex.A, ex.B, ex.C, ex.D, ex.T
HELD = "2026-12-15"


class SameMove(unittest.TestCase):
    def setUp(self):
        self.x = cases.Order()
        self.x.setUp()
        self.addCleanup(self.x.doCleanups)

    def held(self, *left, now="NEW", since=None):
        spot = place("AAA", now, **(dict(since=since) if since else {}))
        return self.x.ask(*left, held={"CIK-1": spot}, ids={now: "CIK-1"})

    def both(self, a="2027-01-20", b="2027-01-22", ids=(A, B), other=None):
        return self.x.rename(*ids, a, n=1), self.x.rename(*(other or ids), b, n=2)

    def undated(self, **more):
        r = self.x.rename(A, B, n=3)
        r.update(process_date=None, **more)
        return r

    def test_a_corrected_day_can_be_settled_either_way(self):
        """#177 kept a held share waiting for as long as it is held, although both notices say NEW at the open."""
        one, two = self.both()
        self.assertTrue(self.held()[0])                          # Nobody has read them yet.
        for left in (one, two):
            why, _, got = self.held(left)
            self.assertEqual((why, got["renamed"]), ("", {}))
        self.assertTrue(self.held(one, two)[0])                  # Without either nothing shows the move.

    def test_a_copy_without_a_day(self):
        self.x.rename(A, B, n=1)
        self.assertEqual(self.held(self.undated())[0], "")
        self.x.feed.rows.clear()
        self.assertIn("undated move", self.held(self.undated())[0])

    def test_an_incomplete_copy_may_lack_a_field_but_not_contradict(self):
        for more, fine in ((dict(new_cusip=None), True), (dict(old_cusip=None), True), (dict(new_cusip=C), False), (dict(old_cusip=C), False), (dict(new_symbol="END"), False)):
            with self.subTest(more=more):
                self.x.feed.rows.clear()
                self.x.rename(A, B, n=1)
                self.assertEqual(self.held(self.undated(**more))[0] == "", fine)

    def test_an_incomplete_survivor_proves_nothing(self):
        one, two = self.both()
        two.update(new_cusip=None)
        self.assertTrue(self.held(one)[0])
        one.update(new_cusip=None)                               # Two copies that lack the same field agree about nothing.
        self.assertIn("no remaining rename evidence", self.held(one)[0])

    def test_two_survivors_must_both_agree(self):
        one, _ = self.both()
        self.x.rename(A, C, "2027-01-22", n=3)
        self.assertIn("no remaining rename evidence", self.held(one)[0])

    def test_an_event_between_the_two_days_keeps_it_waiting(self):
        """Then the day decides whose split it is, or how many shares there are. ODD is a record that only its ID connects to us, read for another holding."""
        read = ca.read
        self.enterContext(patch.object(ca, "read", lambda feed, symbols, *more: read(feed, [*symbols, "ODD"], *more)))
        for symbol, cusip in (("AAA", A), ("NEW", B), ("AAA", D), ("ODD", B)):
            for day, fine in (("2027-01-19", True), ("2027-01-20", False), ("2027-01-21", False), ("2027-01-22", False), ("2027-01-25", True)):
                with self.subTest(symbol=symbol, cusip=cusip, day=day):
                    self.x.feed.rows.clear()
                    pair = self.both()
                    self.x.split(symbol, cusip, day)
                    for left in pair:
                        (self.assertNotIn if fine else self.assertIn)("no remaining rename evidence", self.held(left)[0])

    def test_an_undated_event_or_a_deal_keeps_it_waiting(self):
        one, _ = self.both()
        self.x.split("NEW", B, "2027-01-26").update(ex_date=None)
        self.assertIn("no remaining rename evidence", self.held(one)[0])
        self.x.feed.rows.clear()
        one, _ = self.both()
        deal = self.x.add("stock_merger", "ZZZ", "2027-01-21", acquirer_symbol="NEW", acquirer_cusip=B, acquirer_rate=1, acquiree_rate=1)
        self.assertIn("no remaining rename evidence", self.held(one)[0])
        deal.update(acquirer_cusip=None)
        self.assertIn("no remaining rename evidence", self.held(one)[0])
        # A copy without a day could belong to any day. So anything while we held it counts.
        self.x.feed.rows.clear()
        self.x.rename(A, B, n=1)
        self.x.split("NEW", B, "2027-01-26")
        self.assertIn("no remaining rename evidence", self.held(self.undated())[0])

    def test_a_further_rename_between_the_two_days(self):
        """The first version of this correction priced NEW, when the share was END already."""
        one, _ = self.both("2027-01-22", T)
        self.x.rename(B, C, T, "NEW", "END", n=4)
        self.assertIn("no remaining rename evidence", self.held(one)[0])

    def test_a_day_after_the_open_does_not_count(self):
        """A rename that was put off. Which day is right decides the ticker at the open, so it waits."""
        one, _ = self.both("2027-01-22", "2027-02-10")
        self.assertIn("no remaining rename evidence", self.held(one, now="AAA")[0])

    def test_another_share_that_makes_the_same_kind_of_move_is_no_evidence(self):
        one = self.x.rename(A, B, "2027-01-20", n=1)
        self.x.rename(D, D, "2027-01-22", "STR", "NEW", n=2)
        self.assertTrue(self.held(one)[0])
        self.x.feed.rows.clear()                                 # The IDs are ours, the old name is not.
        self.x.rename(A, B, n=1)
        odd = self.x.rename(A, B, "2027-01-26", "OLD", "NEW", n=2)
        self.assertIn("no remaining rename evidence", self.held(odd)[0])

    def test_somebody_elses_rename_of_that_day_is_no_evidence(self):
        """For #177. A whole notice about two other tickers does not show where ours went."""
        lone = self.x.rename(A, B, "2027-01-22", n=1)
        self.x.rename(D, D, "2027-01-22", "STR", "XYZ", n=2)
        read = ca.read
        with patch.object(ca, "read", lambda feed, symbols, *more: read(feed, [*symbols, "STR"], *more)):
            self.assertIn("no remaining rename evidence", self.held(lone, now="AAA")[0])

    def test_a_pick_and_a_buyer(self):
        one, two = self.both(DAY, T)
        got = self.x.ask(one, held={}, ids={"AAA": "CIK-1"}, fresh={"CIK-1": "AAA"})[2]
        self.assertEqual((got["unsure"], got["renamed"]["CIK-1"]), ({}, "NEW"))
        self.x.feed.rows.clear()
        self.x.add("stock_merger", "AAA", "2027-01-13", acquirer_symbol="BUY", acquirer_cusip=A, acquirer_rate=1, acquiree_rate=1)
        one = self.x.rename(A, B, "2027-01-20", "BUY", n=1)
        self.x.rename(A, B, "2027-01-22", "BUY", n=2)
        self.assertEqual(self.x.ask(one, held={"CIK-1": place()}, ids={"AAA": "CIK-1", "BUY": "CIK-4", "NEW": "CIK-4"})[0], "")

    def test_an_earlier_month(self):
        """Before the last price the path is read backwards. The same holds there."""
        ask = lambda *left: self.x.ask(*left, held={"CIK-1": place("AAA", since="2026-12-01")}, ids={"AAA": "CIK-1"})[0]
        one = self.x.rename(A, B, "2026-12-14", "OLD", "AAA", n=1)
        self.x.rename(A, B, "2026-12-16", "OLD", "AAA", n=2)
        self.assertEqual(ask(one), "")
        self.x.split("OLD", A, "2026-12-15")
        self.assertIn("no remaining rename evidence", ask(one))

    def test_it_never_matters_which_copy_is_left_out(self):
        """Random histories, one rename of them reported for a second day. When both choices give an answer, it is the same one."""
        usable = 0
        for seed in range(400):
            rnd = random.Random(seed)
            days = sorted(rnd.sample(["2027-01-13", "2027-01-20", "2027-01-22", "2027-01-26", T], rnd.choice([1, 2])))
            moves = [(d, *n) for d, n in zip(days, (("AAA", "NEW", A, B), ("NEW", "END", B, C)))]
            twice = rnd.choice(moves)
            other = (rnd.choice([d for d in ("2027-01-20", "2027-01-22", "2027-01-26", T) if d != twice[0]]), *twice[1:])
            now = next((m[2] for m in reversed(moves) if m[0] <= DAY), "AAA")
            said, place_ = [], rnd.sample(range(1, 9), len(moves)+1)
            for left in (twice, other):
                self.x.feed.rows.clear()
                rows = {m: self.x.rename(m[3], m[4], m[0], m[1], m[2], n=n) for m, n in zip((*moves, other), place_)}
                if seed % 3 == 0:
                    self.x.split(now, dict(AAA=A, NEW=B, END=C)[now], "2027-01-27")
                why, splits, got = self.held(rows[left], now=now)
                said.append(None if why else (got["renamed"].get("CIK-1", now), splits))
            if None not in said:
                usable += 1
                self.assertEqual(*said, (seed, moves, other))
        self.assertGreater(usable, 80)


if __name__ == "__main__":
    unittest.main()
