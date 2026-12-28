"""Rules from Thena's corrections that no test held in place yet. Each was found by undoing one line and seeing every test pass. Invented data only."""
from dataclasses import replace
from datetime import date, datetime, timedelta
from fractions import Fraction as F
import unittest

import account_join as aj
import fair_comparison as fc
import market_facts as mf
import one_account as oa
from test_fair_comparison import DAYS, run
from test_one_account import POLICY
import test_second_source

A, B, C = date(2025, 3, 3), date(2025, 3, 4), date(2025, 3, 5)


class Facts(unittest.TestCase):
    def setUp(self):
        north, _, register, self.now = mf.example()
        self.f = mf.closes(mf.NORTH, north, self.now, register)[0][0]

    def test_one_revision_has_one_time_and_one_list_of_gaps(self):
        for change in (dict(available=self.f.available-timedelta(minutes=1)), dict(missing=("a normal market",))):
            with self.subTest(change):
                other = replace(self.f, **change)
                for pair in ([self.f, other], [other, self.f]):
                    self.assertEqual(mf.settle(pair, self.now)[self.f.key]["state"], "unclear")

    def test_only_a_clear_yes_opens_a_retrospective_answer(self):
        late = mf.settle([self.f], self.f.received-timedelta(minutes=1))
        for word in (1, "yes", "False"):
            with self.subTest(word), self.assertRaisesRegex(ValueError, "opt-in"):
                mf.value(late, *self.f.key[:3], retrospective=word)


class Document(test_second_source.Case):
    def test_a_name_with_hidden_signs_is_no_name(self):
        n = dict(id="a", cusip="123456789", day="2027-01-20", kind="name_change", missing=[], new_symbol="NEW")
        paper = dict(source="Invented bulletin", document="Bulletin 14", available="2027-01-21T12:00:00+00:00", cusip="123456789", kind="name_change", day="2027-01-20", terms=dict(new_symbol="NEW"), right=None, wrong=["a"])
        for name in ("source", "document"):
            got = test_second_source.ss.review([n], dict(paper, **{name: "Bulletin\u200b"}), datetime.fromisoformat("2027-01-25T00:00:00+00:00"))
            self.assertEqual((got["state"], got["reasons"]), ("no support", ["It needs a named source and a document"]))


class Rebuilt(unittest.TestCase):
    def one(self, events=(), prices=None, **more):
        table = {A: (F(100), F(100)), **(prices or {})}
        return aj.rebuild([(A, more.pop("part", "swing"), "X", 1, 100)], events, lambda name, day: table.get(day), [A, B], POLICY, **more)

    def test_interest_is_exact_never_negative_and_read_once(self):
        for x in (F(-1), 0.5, True, "1", None):
            with self.subTest(x), self.assertRaisesRegex(ValueError, "funding"):
                self.one(interest=[(B, x)])
        plain, paid = self.one(prices={B: (F(100), F(100))}), self.one(prices={B: (F(100), F(100))}, interest=iter([(B, 3)]))
        self.assertEqual((paid[-1].funding, plain[-1].cash-paid[-1].cash), (3, 3))

    def test_a_price_of_nothing_is_a_missing_price(self):
        for quote in ((F(0), F(100)), (None, F(100)), None):
            for event in (oa.Event(B, "X", "split", ratio=F(3, 2)), oa.Event(B, "X", "merger", ratio=F(1), into="Y")):      # A part of a share, and a deal that ends a swing trade.
                with self.subTest(quote=quote, kind=event.kind), self.assertRaisesRegex(ValueError, "opening price"):
                    self.one([event], {B: quote})
        for quote in ((F(100), F(0)), (F(100), None)):
            last = self.one(prices={B: quote})[-1]
            self.assertEqual((last.questions, last.nav), (("X has no close",), last.cash))


class Evenings(unittest.TestCase):
    def test_either_side_can_be_the_stale_or_incomplete_one(self):
        good = aj.Evening(B, B, {}, (), *([F(0)]*8))
        for change, state in ((dict(through=A), "not compared"), (dict(complete=False), "open"), (dict(complete=None), "open")):
            bad = replace(good, **change)
            for pair in ((good, bad), (bad, good), (bad, bad)):
                self.assertEqual(aj.compare(pair[:1], pair[1:])[0]["state"], state)


class Fair(unittest.TestCase):
    def test_equal_but_unusable_terms_are_no_match(self):
        self.assertEqual(fc.unequal(run(100), run(100)), [])
        for what, values in (("costs", ((5,), 5, (5, F(1, 20), 0), (-1, F(1, 20)), (5, float("inf")), (float("nan"), 0), (True, 0), ("5", "0"))), ("inputs", ("same", (), [])), ("benchmark", (3, "")), ("inputs", ({DAYS[0]: " "}, {DAYS[0]: 7}))):
            for value in values:
                with self.subTest(what=what, value=value):
                    a = run(100, **{what: value})
                    self.assertEqual([k for k, _ in fc.unequal(a, a)], [what])


if __name__ == "__main__":
    unittest.main()
