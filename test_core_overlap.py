"""When a swing purchase precedes the core, the same company limit applies."""
from dataclasses import replace
from fractions import Fraction as F
import unittest

import one_account as oa
from test_one_account import POLICY, books


def fixture():
    tape, core, market, dates = oa.prepare("rising", 9, 43)
    days = list(tape.days)
    end = next(i for i in range(60, len(days)) if oa.month_end(dates, dates.index(days[i].day)))
    for k, series in core.items():
        for row in series:
            row[1:5] = [10000, 10100, 9900, 10000]
    # First formation excludes AAPL. It qualifies for the next formation.
    core["AAPL"][oa.WARM-1-252][1:5] = [11000, 11100, 10900, 11000]
    for i, d in enumerate(days):
        bars = tuple(replace(b, opening=F(100), low=F(99), high=F(101), close=F(100), volume=3000000)
                     if b.security in core else b for b in d.bars)
        signal = oa.rr.Signal("held", "AAPL", oa.sessions.close(d.day), F(100), F(100), F(96), F(110), 5, 90, "rising")
        days[i] = replace(d, bars=bars, signals=(signal,) if i == end-1 else ())
    return replace(tape, days=tuple(days)), core, market, dates, end+1-60


class Overlap(unittest.TestCase):
    def test_existing_swing_position_limits_core_purchase(self):
        tape, core, market, dates, n = fixture()
        result = oa.run(tape, core, market, dates, POLICY, oa.Plan(70))
        self.assertNotIn("AAPL", result["units"][0])
        qty = result["trades"]["held"][0]
        self.assertEqual(qty, 9)
        new = F(result["units"][n].get("AAPL", 0), oa.UNIT)
        self.assertGreater(new, 0)
        self.assertLessEqual((new+qty)*100, result["navs"][n]/10)
        self.assertEqual(books(result, tape, core, dates)[0], result["navs"][1:])

    def test_a_shifted_core_price_is_not_the_same_session(self):
        tape, core, market, dates, n = fixture()
        core["AAPL"][oa.WARM+n][0] = str(dates[oa.WARM+n+1])
        with self.assertRaises(ValueError):
            oa.run(tape, core, market, dates, POLICY, oa.Plan(70))

    def test_a_late_market_close_cannot_vote(self):
        tape, core, market, dates, n = fixture()
        market[oa.WARM-1][0] = str(dates[oa.WARM])
        with self.assertRaises(ValueError):
            oa.run(tape, core, market, dates, POLICY, oa.Plan(70, brake=oa.votes))


class Terms(unittest.TestCase):
    def test_merger_cannot_deduct_cash_or_shares(self):
        from datetime import date
        day = date(2024, 1, 2)
        for cash, shares in ((1, -1), (-1, 1)):
            with self.subTest(cash=cash), self.assertRaises(ValueError):
                oa.Event(day, "C001", "merger", F(cash), day, F(shares), "C002")

    def test_duplicate_split_in_formation_blocked_before_ranking(self):
        tape, core, market, dates, _ = fixture()
        split = oa.Event(dates[oa.WARM-65], "C002", "split", ratio=F(2))
        with self.assertRaises(ValueError):
            oa.run(tape, core, market, dates, POLICY, oa.Plan(70), events=[split, split])

    def test_streamed_split_adjusts_first_rank(self):
        tape, core, market, dates, _ = fixture()
        split = oa.Event(dates[oa.WARM-65], "C091", "split", ratio=F(2))
        for r in core["C091"][oa.WARM-65:]:
            r[1:5] = [5500, 5600, 5400, 5500]
        got = oa.run(tape, core, market, dates, POLICY, oa.Plan(70), events=iter([split]))
        self.assertIn("C091", got["units"][0])

    def test_trading_cannot_resume_under_a_delisted_name(self):
        tape, core, market, dates, _ = fixture()
        core["C091"][oa.WARM+1] = None
        gone = oa.Event(dates[oa.WARM+1], "C091", "delisting")
        with self.assertRaises(ValueError):
            oa.run(tape, core, market, dates, POLICY, oa.Plan(70), events=[gone])

    def test_successive_mergers_conserve_receivables_and_stock(self):
        a, b = oa.sessions.DAYS[200:202]
        x = oa.Event(a, "C001", "merger", F(5), b, F(1, 2), "C002")
        y = oa.Event(b, "C002", "merger", F(3), b, F(4), "C003")
        lots, owe, fractions, _ = oa.happen({"C001": 6*oa.UNIT, "C002": oa.UNIT}, [x], {"C002": 600}.get)
        final, more, bits, _ = oa.happen(lots, [y], {"C003": 400}.get)
        self.assertEqual(final, {"C003": 16*oa.UNIT})
        self.assertEqual(owe + more, [(b, 30), (b, 12)])
        self.assertEqual(fractions+bits, 0)
