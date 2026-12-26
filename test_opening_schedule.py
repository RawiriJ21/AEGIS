"""Which days the monthly test asks opening prices for. Thena's questions on #80. Invented market and temporary folders only."""
from copy import deepcopy
from datetime import date, timedelta
import unittest

import forward_paper as v1
import paper_inputs as pi
import paper_journal as pj
import paper_rules as rules
import paper_run as run
from paper_fakes import Market
from sessions import volume_final
from test_paper_run import Case, DEC, FEB, JAN

FIRST_OPEN, SECOND_OPEN, THIRD_OPEN = date(2027, 1, 4), date(2027, 2, 1), date(2027, 3, 1)


class Schedule(Case):
    def begin(self, day):
        self.now = v1.schedule(day)["ready"]
        self.j.start(day)

    def asked(self, act, *args):
        """{day: kinds of prices} that this step asked for."""
        self.market.log.clear()
        act(*args)
        days = {}
        for request, _, _ in self.market.log:
            self.assertEqual(request.first, request.last)
            days.setdefault(request.first, set()).add(request.adjustment)
        return days

    def test_the_first_portfolio_needs_no_opening_price_of_2026(self):
        for day, opening in ((DEC, FIRST_OPEN), (JAN, SECOND_OPEN)):
            with self.subTest(day=day):
                self.assertEqual(v1.schedule(day)["opening"].date(), opening)
                self.assertEqual(pi.mark_days([]), {})
                self.assertEqual({(r.first, r.last) for r in pi.opening_plan(day, [])}, {(opening, opening)})
                self.assertEqual([r.adjustment for r in pi.opening_plan(day, [])], list(pi.BATCH))

    def test_a_december_start_asks_january_and_then_the_mark_that_is_held(self):
        self.begin(DEC)
        self.decide(DEC)
        self.assertEqual(self.asked(self.record, DEC), {FIRST_OPEN: set(pi.BATCH)})
        self.decide(JAN)
        self.assertEqual(self.asked(self.record, JAN), {FIRST_OPEN: set(pi.BATCH), SECOND_OPEN: set(pi.BATCH)})

    def test_a_january_start_asks_for_nothing_older(self):
        self.begin(JAN)
        self.decide(JAN)
        self.assertEqual(self.asked(self.record, JAN), {SECOND_OPEN: set(pi.BATCH)})
        self.decide(FEB)
        self.assertEqual(self.asked(self.record, FEB), {SECOND_OPEN: set(pi.BATCH), THIRD_OPEN: set(pi.BATCH)})

    def test_a_first_month_without_a_portfolio_leaves_no_mark(self):
        self.begin(DEC)
        self.now = v1.schedule(DEC)["opening"]
        self.j.miss(DEC, rules.DISCRETIONARY)
        self.decide(JAN)
        self.assertEqual(self.asked(self.record, JAN), {SECOND_OPEN: set(pi.BATCH)})

    def test_a_halted_holding_carries_its_old_mark(self):
        self.begin(DEC)
        self.decide(DEC)
        self.record(DEC)
        self.decide(JAN)
        key = sorted(pi.mark_days(self.j.history()))[0]
        name = run.ca.positions(self.j.history())[key]["symbols"][-1]
        self.market.halted[name] = {SECOND_OPEN}
        self.record(JAN)
        self.assertEqual(pi.mark_days(self.j.history())[key], FIRST_OPEN)
        self.market.today, self.now = FEB, volume_final(FEB)
        notice = dict(kind="full-day halt", source="invented exchange notice", published="2027-02-01T09:00:00-05:00")
        run.decide(self.j, self.doc(FEB), self.market, {name: {str(SECOND_OPEN): notice}})
        self.market.log.clear()
        self.record(FEB)
        self.assertEqual({r.first for r, _, _ in self.market.log}, {FIRST_OPEN, SECOND_OPEN, THIRD_OPEN})
        self.assertEqual({s for r, names, _ in self.market.log if r.first == FIRST_OPEN for s in names}, {name})

    def test_a_mark_before_the_first_portfolio_is_refused_before_anything_is_sent(self):
        for start, early in ((DEC, date(2026, 12, 31)), (DEC, date(2026, 11, 2)), (JAN, FIRST_OPEN), (JAN, date(2026, 12, 31))):
            with self.subTest(start=start, early=early):
                self.setUp()
                self.begin(start)
                self.decide(start)
                self.record(start)
                following = JAN if start == DEC else FEB
                self.decide(following)
                history = deepcopy(self.j.history())
                last = next(e for e in reversed(history) if e["kind"] == "rebalance")
                last["marked"][next(iter(last["marked"]))] = str(early)
                self.now = rules.marks_window(v1.schedule(following))[0]
                self.market.log.clear()
                self.j.history = lambda: history
                with self.assertRaisesRegex(ValueError, "before the first portfolio"):
                    pj.take_opening(self.j, following, self.market, source="invented")
                self.assertEqual(self.market.log, [])

    def test_the_first_opening_follows_the_start(self):
        self.assertEqual(rules.first_opening([]), FIRST_OPEN)
        self.begin(JAN)
        self.assertEqual(rules.first_opening(self.j.history()), SECOND_OPEN)
        with self.assertRaisesRegex(ValueError, "before the first portfolio"):
            pi.opening_plan(JAN, [date(2026, 12, 30)])
        with self.assertRaisesRegex(ValueError, "after this rebalance"):
            pi.opening_plan(JAN, [SECOND_OPEN])


class Apart(Case):
    """The ranking uses closes and volumes. The rebalance uses openings. Neither may lean on the other's numbers."""
    def spoil(self, *fields):
        """Other values for these fields, inside the range of the day, and columns that nobody asked for."""
        def edit(doc):
            for bars in doc["bars"].values():
                for b in bars:
                    top, low = b["h"], b["l"]
                    if "o" in fields:
                        b["o"] = round(low+(top-low)*0.7, 6)
                    if "c" in fields:
                        b["c"] = round(low+(top-low)*0.2, 6)
                    if "v" in fields:
                        b["v"] *= 3
                    b.update(vw=1.0, n=7, opening=999.0, open=999.0, close=999.0, official={"o": 1})
        self.market.edit = edit

    def frozen(self, day, *fields):
        self.setUp()
        self.j.start(day)
        if fields:
            self.spoil(*fields)
        self.market.log.clear()
        self.decide(day)
        self.assertLessEqual({r for r, _, _ in self.market.log}, set(pi.ranking_plan(day)))
        self.assertTrue(all(r.last <= day for r, _, _ in self.market.log))
        return next({k: v for k, v in e.items() if k not in ("logged", "frozen")} for e in self.j.history() if e["kind"] == "decision")

    def test_openings_and_extra_columns_change_no_ranking(self):
        plain = self.frozen(DEC)
        self.assertEqual(self.frozen(DEC, "o"), plain)
        self.assertNotEqual(self.frozen(DEC, "v")["inputs"], plain["inputs"])          # The comparison would notice a change.

    def test_closes_volumes_and_extra_columns_change_no_opening(self):
        def books(*fields):
            self.setUp()
            self.j.start(DEC)
            self.decide(DEC)
            if fields:
                self.spoil(*fields)
            self.record(DEC)
            last = self.j.history()[-1]
            return last["books"], last["marks"]
        plain = books()
        self.assertEqual(books("c", "v"), plain)
        self.assertNotEqual(books("o"), plain)

    def test_neither_reader_accepts_the_other_plan(self):
        ranking, opening = pi.ranking_plan(DEC), pi.opening_plan(DEC, [])
        self.assertFalse(set(ranking) & set(opening))
        for allowed, other in ((ranking, opening), (opening, ranking)):
            market = Market(DEC)
            reader = pi.Reader(allowed, market, self.now, lambda: self.now+timedelta(days=9))
            for request in other:
                with self.assertRaisesRegex(ValueError, "not in the approved plan"):
                    reader.fetch(request, ["AAA"])
            self.assertEqual(market.log, [])


if __name__ == "__main__":
    unittest.main()
