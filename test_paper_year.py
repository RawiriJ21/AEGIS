"""Whole invented years against a separate bookkeeper, and one small test for each fault they found. No real company, price or event."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from io import StringIO
import unittest
from unittest.mock import patch

import corporate_actions as ca
import paper_inputs as pi
import paper_rules as rules
import paper_run as run
import paper_year
from sessions import volume_final
from test_corporate_actions import HELD, OPEN, Case as Records, place
from test_paper_run import DEC, JAN, Case as Months

SWAP = "2027-01-20"


class Offline(unittest.TestCase):
    def setUp(self):
        for target in ("socket.socket", "feeds.download", "market.paper_credentials"):
            self.enterContext(patch(target, side_effect=AssertionError("offline only")))

    def agrees(self, seed, months):
        seen = paper_year.play(seed, months)
        self.assertLess(seen["difference"], 1e-9)
        self.assertGreaterEqual(seen["recorded"], 3)
        self.assertGreater(seen["settled by a person"], 0)


class WholeYear(Offline):
    def test_a_whole_year_agrees_with_the_bookkeeper(self):
        self.agrees(1, 11)


class HalfYear(Offline):
    def test_half_a_year_agrees_with_the_bookkeeper(self):
        self.agrees(3, 6)


class Tool(Offline):
    def test_the_bookkeeper_notices_a_small_mistake(self):
        """One ten-thousandth more on every payout. The bookkeeper would be useless if it could not see that."""
        real = pi.compose
        with patch.object(pi, "compose", lambda *a: (lambda x: dict(x, cash=x["cash"]+x["cash"]//10_000))(real(*a))), self.assertRaises((AssertionError, ValueError)):
            paper_year.play(1, 4)

    def test_the_command(self):
        with redirect_stdout(StringIO()) as out, patch.object(paper_year, "play", side_effect=[{"recorded": 9}, AssertionError("books differ")]):
            self.assertEqual((paper_year.main(["1"]), paper_year.main(["2", "3"]), paper_year.main([]), paper_year.main(["x"])), (0, 2, 1, 1))
        self.assertIn("1 · AGREES · recorded 9", out.getvalue())
        self.assertIn("2 · DIFFERENT · books differ", out.getvalue())
        self.assertNotIn("3 ·", out.getvalue())


class Names(Months):
    def test_every_request_says_on_which_day_a_symbol_means_its_company(self):
        """Without it Alpaca takes the day of the request. A symbol that another company took since then would bring that company's price."""
        self.j.start(DEC)
        for day in (DEC, JAN):
            self.decide(day)
            self.record(day)
        opening = {day: pi.v1.schedule(day)["opening"].date() for day in (DEC, JAN)}
        self.assertEqual({r.names for r, _, _ in self.market.log}, {DEC, JAN, *opening.values()})
        for r, _, _ in self.market.log:
            self.assertGreaterEqual(r.names, r.last)
        past = [r for r, _, _ in self.market.log if r.first == opening[DEC] and r.names == opening[JAN]]
        self.assertEqual({r.adjustment for r in past}, set(pi.BATCH))    # The price of last month, under this month's name.


class Swaps(Records):
    """AAA leaves its symbol and BBB takes it on the same day. Either record can come first."""
    HELD = {"CIK-1": place("AAA"), "CIK-2": place("BBB")}

    def swap(self, first, second, day=SWAP):
        self.feed.rows.clear()
        self.add("name_change", "AAA", day, id=f"{first}0000000-0000-4000-8000-000000000001", old_cusip="111111100", new_symbol="ZZZ", new_cusip="111111118")
        self.add("name_change", "BBB", day, id=f"{second}0000000-0000-4000-8000-000000000002", old_cusip="222222200", new_symbol="AAA", new_cusip="222222218")

    def test_two_holdings_can_swap_a_symbol_on_one_day(self):
        for order in ((1, 2), (2, 1)):
            for marked in (HELD, SWAP, "2027-01-21"):          # Before, on and after the day it was last priced.
                with self.subTest(order=order, marked=marked):
                    self.swap(*order)
                    now = dict(zip(self.HELD, ("AAA", "BBB") if marked == HELD else ("ZZZ", "AAA")))
                    held = {k: place(now[k], marked=marked) for k in now}
                    ids = {s: k for k, s in now.items()} if marked == HELD else {"ZZZ": "CIK-1", "AAA": "CIK-2"}
                    got = ca.collect(self.capture(held), held, date(2027, 2, 1), {**ids, "ZZZ": "CIK-1", "AAA": "CIK-2"})
                    self.assertEqual((got["withheld"], got["events"]), ({}, {}))
                    self.assertEqual(got["renamed"], {"CIK-1": "ZZZ", "CIK-2": "AAA"} if marked == HELD else {})

    def test_a_payout_on_that_day_goes_to_the_company_with_its_cusip(self):
        for cusip, owner in (("111111100", "CIK-1"), ("222222218", "CIK-2")):
            for order in ((1, 2), (2, 1)):
                with self.subTest(cusip=cusip, order=order):
                    self.swap(*order)
                    self.add("cash_dividend", "AAA", SWAP, rate=0.5, cusip=cusip)
                    got = ca.collect(self.capture(self.HELD), self.HELD, OPEN, {"ZZZ": "CIK-1", "AAA": "CIK-2"})
                    self.assertEqual((got["withheld"], list(got["events"])), ({}, [owner]))

    def test_a_payout_that_fits_neither_is_still_withheld(self):
        self.swap(1, 2)
        self.add("cash_dividend", "AAA", SWAP, rate=0.5, cusip="999999999")
        got = ca.collect(self.capture(self.HELD), self.HELD, OPEN, {"ZZZ": "CIK-1", "AAA": "CIK-2"})
        self.assertTrue(got["withheld"])
        self.assertEqual(got["events"], {})

    def test_a_symbol_taken_while_the_holder_stays_is_still_withheld(self):
        self.swap(1, 2)
        self.feed.drop(self.feed.rows[0][1])
        self.assertRegex(str(ca.collect(self.capture(self.HELD), self.HELD, OPEN, {"AAA": "CIK-1", "BBB": "CIK-2"})["withheld"]["CIK-1"]), "takes the symbol AAA")


class Copies(Records):
    """A payout from just before we bought, recorded again under another ID a few days later."""
    def test_a_copy_of_an_earlier_payout_is_not_paid_to_us(self):
        for day in (HELD, "2026-12-31"):
            with self.subTest(day=day):
                self.feed.rows.clear()
                self.add("cash_dividend", "AAA", day, rate=0.5)
                copy = self.add("cash_dividend", "AAA", "2027-01-06", rate=0.5)
                self.withheld("may be one event recorded twice")
                for finding, paid in ((ca.LEAVE, None), (ca.SEPARATE, 500_000)):      # A person can settle it either way.
                    got = self.collect(settled=[self.note(copy, finding)])
                    self.assertEqual(got["withheld"], {})
                    self.assertEqual(got["events"].get("CIK-1", [{}])[0].get("cash"), paid)

    def test_an_ordinary_payout_after_an_earlier_one_is_paid(self):
        self.add("cash_dividend", "AAA", "2026-12-15", rate=0.5)              # More than ten sessions before.
        self.add("cash_dividend", "AAA", "2027-01-06", rate=0.5)
        self.assertEqual(self.action()["cash"], 500_000)
        self.add("cash_dividend", "AAA", HELD, rate=0.3)                     # Close, but another amount.
        self.assertEqual(self.action()["cash"], 500_000)


class Blocked(Months):
    def test_every_blocked_listing_is_shown_at_once(self):
        """A decision has one short window. Eight names at a time would need a new try, with all its requests, for every eight."""
        day = DEC
        self.j.start(day)
        missing = [self.market.symbol(i) for i in range(40, 55)]
        for s in missing:
            self.market.halted[s] = {pi.v1.schedule(day)["liquid"][5]}
        with self.assertRaises(rules.Unsettled) as stopped:
            self.decide(day)
        self.assertEqual(sorted(s for s, _ in stopped.exception.listings), sorted(missing))
        self.assertRegex(str(stopped.exception), "^15 unresolved listings could change the 500.* and more$")
        with patch.object(run, "status", side_effect=stopped.exception), redirect_stderr(StringIO()) as said, redirect_stdout(StringIO()):
            self.assertEqual(run.main(["--status"], root=self.root), 1)
        self.assertTrue(all(f"  {s} · " in said.getvalue() for s in missing))
        result = dict(day=str(day), complete=False, settled=1, blocking=[(f"N{i}", "invented") for i in range(30)], rejected=0, refused=[], requests=[], outside=[])
        with redirect_stdout(StringIO()) as said:
            run.say_check(result)
        self.assertTrue(all(f"  N{i} · invented" in said.getvalue() for i in range(30)))

    def test_a_halt_on_a_scoring_day_has_no_way_out_yet(self):
        """OPEN, see PAPER_RULES.md. A notice settles the volume of that day, but the score still needs its price, so the month is lost."""
        self.j.start(DEC)
        w, s = pi.v1.schedule(DEC), self.market.symbol(40)
        self.market.halted[s] = {w["end"]}
        self.market.today, self.now = DEC, volume_final(DEC)
        notice = {s: {str(w["end"]): dict(kind="full-day halt", source="invented notice", published=f"{w['end']}T17:00:00-05:00")}}
        with self.assertRaises(rules.Unsettled) as stopped:
            run.decide(self.j, self.doc(DEC), self.market, notice)
        self.assertEqual(stopped.exception.listings, [(s, "adjusted price missing")])


if __name__ == "__main__":
    unittest.main()
