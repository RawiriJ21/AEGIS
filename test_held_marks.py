"""T83. Each holding is searched for corporate actions from its own last price day, not from that of another. No network."""
from datetime import date
from unittest.mock import patch

import paper_inputs as pi
import paper_run as run
import paper_rules as rules
from sessions import volume_final
from test_paper_run import Case, DEC, JAN, FEB

FIRST, SECOND, THIRD = date(2027, 1, 4), date(2027, 2, 1), date(2027, 3, 1)


class HeldMarks(Case):
    def halted(self):
        """Two months. One holding had no trading on 1 February and keeps its price of 4 January."""
        self.j.start(DEC)
        self.decide(DEC)
        self.record(DEC)
        self.decide(JAN)
        key = sorted(pi.mark_days(self.j.history()))[0]
        name = run.ca.positions(self.j.history())[key]["symbols"][-1]
        self.market.halted[name] = {SECOND}
        self.record(JAN)
        self.market.today, self.now = FEB, volume_final(FEB)
        notice = dict(kind="full-day halt", source="invented exchange notice", published="2027-02-01T09:00:00-05:00")
        run.decide(self.j, self.doc(FEB), self.market, {name: {str(SECOND): notice}})
        self.market.log.clear()
        return key

    def refuse(self, held):
        before = self.j.history()
        with patch.object(run.ca, "positions", return_value=held), patch.object(run.ca, "read", side_effect=AssertionError("contacted actions feed")):
            with self.assertRaisesRegex(ValueError, "do not agree with the journal"):
                self.record(FEB)
        self.assertEqual(self.market.log, [])
        self.assertEqual(self.j.history(), before)

    def test_the_day_of_another_recorded_rebalance_is_refused(self):
        key = self.halted()
        for name, day in ((key, SECOND), (sorted(pi.mark_days(self.j.history()))[1], FIRST)):
            held = run.ca.positions(self.j.history())
            self.assertNotEqual(held[name]["marked"], str(day))
            held[name]["marked"] = str(day)
            self.refuse(held)

    def test_forgetting_every_holding_is_also_refused(self):
        self.halted()
        self.refuse({})

    def test_a_forgotten_holding_is_refused(self):
        key = self.halted()
        held = run.ca.positions(self.j.history())
        del held[key]
        self.refuse(held)

    def test_the_right_days_pass_and_both_are_asked_for(self):
        key = self.halted()
        self.assertEqual(pi.mark_days(self.j.history())[key], FIRST)
        self.record(FEB)
        self.assertEqual({r.first for r, _, _ in self.market.log}, {FIRST, SECOND, THIRD})

    def test_a_missed_month_keeps_the_marks_of_the_month_before(self):
        self.j.start(DEC)
        self.decide(DEC)
        self.record(DEC)
        self.now = volume_final(FEB)
        self.j.miss(JAN, rules.DISCRETIONARY)
        self.decide(FEB)
        self.market.log.clear()
        self.record(FEB)
        self.assertEqual({r.first for r, _, _ in self.market.log}, {FIRST, THIRD})

    def test_a_late_start_asks_for_nothing_before_it(self):
        self.j.start(JAN)
        for day, wanted in ((JAN, {SECOND}), (FEB, {SECOND, THIRD})):
            self.decide(day)
            self.market.log.clear()
            self.record(day)
            self.assertEqual({r.first for r, _, _ in self.market.log}, wanted)


if __name__ == "__main__":
    import unittest
    unittest.main()
