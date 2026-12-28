"""Sources in different forms, facts in one. Invented answers only. The expected values are written by hand and not taken from a reader."""
from contextlib import redirect_stdout
from copy import deepcopy
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from fractions import Fraction as F
from io import StringIO
import itertools
import unittest
from unittest import mock

import book_ledger
import market_facts as mf
import price_sources as ps

UTC = timezone.utc
DAY, READ = "2025-03-03", datetime(2025, 3, 3, 23, tzinfo=UTC)
KNOWN = datetime(2025, 1, 2, tzinfo=UTC)


def listing(source, symbol, security="S-A", issuer="Alder invented", first=date(2024, 1, 2), last=None, available=KNOWN):
    return mf.Listing(source, symbol, security, issuer, first, last, available)


REGISTER = mf.Register([listing(mf.NORTH, "AAA"), listing(mf.SOUTH, "AAA.US"), listing(mf.NORTH, "BBB", "S-B", "Birch invented"), listing(mf.STATEMENT, "X", "X", "Xylem invented")])


def north(**change):
    return dict(rows=[dict(dict(ticker="AAA", day=DAY, close="100.12", ccy="USD", adjusted="none", rev=0, published="2025-03-03T16:20:00-05:00"), **change)])


def south(**change):
    row = dict(dict(code="AAA.US", session=20250303, px=10012, per_unit=100, cur="usd", adj=0, version=1, ms=1741037400000), **change)      # 21:30 UTC.
    return dict(columns=list(row), values=[list(row.values())])


def read(*answers, received=READ, register=REGISTER):
    return [f for source, x in answers for f in mf.closes(source, x, received, register)[0]]


KEY = ("S-A", "close", DAY, "USD", "as traded")


class Offline(unittest.TestCase):
    def setUp(self):
        for target in ("socket.socket", "socket.create_connection", "urllib.request.urlopen", "http.client.HTTPConnection.request"):
            self.enterContext(mock.patch(target, side_effect=AssertionError("offline only")))


class Agree(Offline):
    def test_two_forms_state_one_fact_and_both_are_kept(self):
        a, b = read((mf.NORTH, north()), (mf.SOUTH, south()))
        self.assertEqual((a.key, a.value, a.revision), (b.key, b.value, b.revision))
        self.assertEqual((a.value, a.issuer, a.available), (F(10012, 100), "Alder invented", datetime(2025, 3, 3, 21, 20, tzinfo=UTC)))
        self.assertEqual((b.listing, b.available), ("AAA.US", datetime(2025, 3, 3, 21, 30, tzinfo=UTC)))
        for order in ((a, b), (b, a)):
            got = mf.settle(order, READ)[KEY]
            self.assertEqual((got["state"], got["value"]), ("agreed", F(2503, 25)))
            self.assertEqual({(w.source, w.listing) for w in got["witnesses"]}, {(mf.NORTH, "AAA"), (mf.SOUTH, "AAA.US")})

    def test_the_order_of_columns_and_the_size_of_the_unit_do_not_matter(self):
        plain = read((mf.SOUTH, south()))
        x = south()
        turned = dict(columns=x["columns"][::-1], values=[v[::-1] for v in x["values"]])
        self.assertEqual(read((mf.SOUTH, turned)), plain)
        self.assertEqual(read((mf.SOUTH, south(px=1001200, per_unit=10000))), plain)

    def test_a_difference_of_a_hundredth_of_a_cent_has_no_value(self):
        got = mf.settle(read((mf.NORTH, north(close="100.1201")), (mf.SOUTH, south())), READ)[KEY]
        self.assertEqual((got["state"], got["value"], len(got["witnesses"])), ("disagree", None, 2))

    def test_two_sources_with_one_feed_are_one_witness(self):
        a, b = read((mf.NORTH, north()), (mf.SOUTH, south()))
        got = mf.settle([a, replace(b, origin=a.origin)], READ)[KEY]
        self.assertEqual((got["state"], len(got["witnesses"])), ("one source", 2))
        with self.assertRaisesRegex(ValueError, "one source"):
            mf.value({KEY: got}, *KEY[:3], agreed=True)

    def test_currency_and_correction_are_never_mixed(self):
        for change, other in ((dict(adj=1), "USD, splits"), (dict(adj=2), "USD, splits and dividends"), (dict(cur="cad"), "CAD, as traded")):
            with self.subTest(change=change):
                got = mf.settle(read((mf.NORTH, north()), (mf.SOUTH, south(**change))), READ)
                self.assertEqual({x["state"] for x in got.values()}, {"one source"})
                only = mf.settle(read((mf.SOUTH, south(**change))), READ)
                with self.assertRaisesRegex(ValueError, f"There is one in {other}, which is something else"):
                    mf.value(only, *KEY[:3])


class Gaps(Offline):
    def test_a_gap_is_named_and_never_filled(self):
        got = mf.settle(read((mf.NORTH, north(close=None)), (mf.SOUTH, south())), READ)[KEY]
        self.assertEqual((got["state"], got["value"]), ("one source", F(10012, 100)))
        self.assertIn(mf.NORTH+": no close", got["says"])
        got = mf.settle(read((mf.NORTH, north(close=None)), (mf.SOUTH, south(px=None))), READ)[KEY]
        self.assertEqual((got["state"], got["value"]), ("missing", None))

    def test_silence_is_seen_if_somebody_asked(self):
        other = ("S-B", *KEY[1:])
        got = mf.settle(read((mf.NORTH, north())), READ, [KEY, other])
        self.assertEqual((got[KEY]["state"], got[other]["state"], got[other]["says"]), ("one source", "missing", "Nobody gave it"))

    def test_a_revision_counts_from_when_it_was_available(self):
        first, later = north(), north(close="101.00", rev=1, published="2025-03-04T09:00:00-05:00")
        facts = read((mf.NORTH, first), (mf.NORTH, later), (mf.SOUTH, south()), received=datetime(2025, 3, 5, tzinfo=UTC))
        before, after = datetime(2025, 3, 4, 13, 59, 59, tzinfo=UTC), datetime(2025, 3, 4, 14, tzinfo=UTC)
        self.assertEqual((mf.settle(facts, before)[KEY]["state"], mf.settle(facts, after)[KEY]["state"]), ("agreed", "disagree"))
        self.assertEqual(mf.settle(facts, before)[KEY]["timing"], "retrospective")
        self.assertEqual(mf.settle(facts, datetime(2025, 3, 5, tzinfo=UTC))[KEY]["timing"], "live")

    def test_a_withdrawn_price_does_not_fall_back_to_the_old_one(self):
        gone = north(close=None, rev=1, published="2025-03-03T17:00:00-05:00", withdrawn=True)
        got = mf.settle(read((mf.NORTH, north()), (mf.NORTH, gone)), READ)[KEY]
        self.assertEqual((got["state"], got["value"]), ("missing", None))
        self.assertIn("withdrawn", got["says"])

    def test_one_source_that_contradicts_itself_gives_nothing(self):
        for second in (north(close="100.13"), north(close="100.13", rev=1, published="2025-03-03T16:10:00-05:00")):
            for facts in itertools.permutations(read((mf.NORTH, north()), (mf.NORTH, second), (mf.SOUTH, south()))):
                self.assertEqual([(x["state"], x["value"]) for x in mf.settle(facts, READ).values()], [("unclear", None)])


    def test_a_later_revision_cannot_move_a_price_to_another_company(self):
        f = read((mf.NORTH, north()))[0]
        for name, state in (("Alder  INVENTED", "one source"), ("Birch invented", "unclear")):          # Other capitals and spaces are the same company.
            self.assertEqual(mf.settle([f, replace(f, revision=1, issuer=name)], READ)[KEY]["state"], state)


    def test_two_symbols_of_one_security_are_one_statement(self):
        register = mf.Register([listing(mf.NORTH, "AAA"), listing(mf.NORTH, "OLD"), listing(mf.SOUTH, "AAA.US")])
        both = lambda **change: mf.closes(mf.NORTH, dict(rows=[north()["rows"][0], north(ticker="OLD", **change)["rows"][0]]), READ, register)[0]
        for facts in (both(), both()[::-1]):
            got = mf.settle(facts, READ)[KEY]
            self.assertEqual((got["state"], got["value"], [f.listing for f in got["witnesses"]]), ("one source", F("100.12"), ["AAA"]))
        self.assertEqual(mf.settle([*both(), *read((mf.SOUTH, south()), register=register)], READ)[KEY]["state"], "agreed")      # Still one witness on each side.
        for change in (dict(close="100.13"), dict(close=None), dict(withdrawn=True), dict(published="2025-03-03T16:21:00-05:00")):
            self.assertEqual(mf.settle(both(**change), READ)[KEY]["state"], "unclear")


class Names(Offline):
    def test_a_symbol_that_was_used_again_belongs_to_its_day(self):
        register = mf.Register([listing(mf.NORTH, "AAA", last=date(2025, 2, 28)), listing(mf.NORTH, "AAA", "S-Z", "Zelkova invented", first=date(2025, 3, 3))])
        self.assertEqual([f.security for f in read((mf.NORTH, north()), register=register)], ["S-Z"])
        self.assertEqual([f.security for f in read((mf.NORTH, north(day="2025-02-28")), register=register)], ["S-A"])

    def test_two_answers_or_none_refuse_only_that_row(self):
        double = mf.Register([listing(mf.NORTH, "AAA"), listing(mf.NORTH, "AAA", "S-Z", "Zelkova invented"), listing(mf.NORTH, "BBB", "S-B", "Birch invented")])
        rows = dict(rows=north()["rows"]+north(ticker="BBB")["rows"])
        for register, words in ((double, "more than one security: S-A, S-Z"), (mf.Register(double.listings[2:]), "not in the register")):
            facts, refused = mf.closes(mf.NORTH, rows, READ, register)
            self.assertEqual([f.security for f in facts], ["S-B"])
            self.assertIn(words, refused[0])

    def test_what_was_learned_later_does_not_name_a_share_before(self):
        late = mf.Register([listing(mf.NORTH, "AAA", available=READ+timedelta(seconds=1))])
        self.assertEqual(mf.closes(mf.NORTH, north(), READ, late)[0], [])

    def test_the_symbol_of_one_source_says_nothing_about_another(self):
        self.assertIn("not in the register", mf.closes(mf.SOUTH, south(code="AAA"), READ, REGISTER)[1][0])

    def test_one_security_has_one_company_on_a_day(self):
        with self.assertRaisesRegex(ValueError, "two companies"):
            mf.Register([listing(mf.NORTH, "AAA"), listing(mf.SOUTH, "AAA.US", issuer="Birch invented")])
        mf.Register([listing(mf.NORTH, "AAA"), listing(mf.SOUTH, "AAA.US", issuer="ALDER Invented")])
        mf.Register([listing(mf.NORTH, "AAA", last=date(2025, 1, 31)), listing(mf.NORTH, "AAA", issuer="Birch invented", first=date(2025, 2, 3))])
        for bad in ("unknown", "N/A", "", " Alder"):
            with self.assertRaises(ValueError):
                listing(mf.NORTH, "AAA", issuer=bad)


class Contract(Offline):
    """What each documented form promises. A change of the form must stop here, without a request to anyone."""
    def test_every_missing_new_or_changed_field_stops_the_answer(self):
        for source, make in ((mf.NORTH, north), (mf.SOUTH, south)):
            rows = lambda x: x["rows"] if source == mf.NORTH else [dict(zip(x["columns"], v)) for v in x["values"]]
            back = lambda r: dict(rows=r) if source == mf.NORTH else dict(columns=list(r[0]), values=[list(v.values()) for v in r])
            for field, (_, always) in mf.FORMS[source].items():
                if always:
                    with self.subTest(source=source, missing=field), self.assertRaisesRegex(ValueError, f"missing: {field}"):
                        mf.closes(source, back([{k: v for k, v in r.items() if k != field} for r in rows(make())]), READ, REGISTER)
                for wrong in ([], {}, True, 1.5, "", "surprise"):
                    if field in ("withdrawn", "void") and wrong is True or field in ("ticker", "ccy", "code", "cur") and wrong == "surprise":
                        continue
                    with self.subTest(source=source, field=field, wrong=wrong), self.assertRaisesRegex(ValueError, f"wrong: {field}"):
                        mf.closes(source, make(**{field: wrong}), READ, REGISTER)
            with self.assertRaisesRegex(ValueError, "extra: unit"):
                mf.closes(source, make(unit="lot"), READ, REGISTER)
            for whole in (None, [], {}, "text", dict(rows=[]), dict(columns=[], values=[]), dict(rows=[1])):
                with self.subTest(source=source, whole=whole), self.assertRaises(ValueError):
                    mf.closes(source, whole, READ, REGISTER)

    def test_the_report_about_a_form_shows_no_value(self):
        got = mf.form(mf.NORTH, north(close="private 123.45", more="secret")["rows"])
        self.assertEqual(got, dict(missing=[], extra=["more"], wrong=["close"]))

    def test_a_price_from_before_its_close_or_after_its_answer_is_refused(self):
        for x, words in ((north(published="2025-03-03T15:59:59-05:00"), "before the session ended"), (north(day="2025-03-02"), "not a US session"), (north(published="2025-03-03T18:01:00-05:00"), "older than what it says")):
            with self.assertRaisesRegex(ValueError, words):
                mf.closes(mf.NORTH, x, READ, REGISTER)
        with self.assertRaisesRegex(ValueError, "gave AAA on 2025-03-03 twice"):
            mf.closes(mf.NORTH, dict(rows=north()["rows"]*2), READ, REGISTER)

    def test_a_row_of_the_wrong_length_stops(self):
        x = south()
        x["values"][0].pop()
        with self.assertRaisesRegex(ValueError, "longer or shorter"):
            mf.closes(mf.SOUTH, x, READ, REGISTER)

    def test_refused_and_unknown_sources_stay_out(self):
        for source, words in (("TradingView", "Its terms"), ("CMC", "contracts for difference"), ("Alpaca", "No reader"), ("Somebody", "No reader")):
            with self.assertRaisesRegex(ValueError, words):
                mf.closes(source, north(), READ, REGISTER)


class Trades(Offline):
    """Alpaca and Tiger have their reader already. Their prices become facts without a second reader."""
    def setUp(self):
        super().setUp()
        self.at, self.got = datetime(2025, 3, 3, 18, 0, tzinfo=UTC), datetime(2025, 3, 3, 18, 15, tzinfo=UTC)
        ms = int(self.at.timestamp()*1000)
        self.alpaca = ps.read("Alpaca", {"AAA": dict(latestTrade=dict(t="2025-03-03T18:00:00.123456789Z", p=100.12))}, self.got, feed="delayed_sip")
        self.tiger = ps.read("Tiger", [dict(symbol="AAA", close=100.12, time=ms, halted=0)], self.got)
        self.register = mf.Register([listing("Alpaca", "AAA"), listing("Tiger", "AAA"), listing("IBKR", "AAA")])

    def test_two_real_forms_give_one_kind_of_fact(self):
        facts, refused = mf.trades(self.alpaca+self.tiger, self.register)
        self.assertEqual(refused, [])
        self.assertEqual([(f.source, f.security, f.value, f.missing) for f in facts], [("Alpaca", "S-A", F(10012, 100), ()), ("Tiger", "S-A", F(10012, 100), ())])
        self.assertEqual([f.available for f in facts], [q["at"] for q in self.alpaca+self.tiger])
        self.assertEqual(ps.compare(self.alpaca+self.tiger, self.got)["AAA"]["state"], "agreed")     # Which last trade is shown stays that reader's answer.

    def test_an_unknown_time_or_a_halt_is_a_gap(self):
        ibkr = ps.read("IBKR", [{"55": "AAA", "31": "H100.12", "6509": "DP", "_updated": int(self.at.timestamp()*1000)}], self.got)
        fact = mf.trades(ibkr, self.register)[0][0]
        self.assertEqual(fact.missing, ("time of the trade", "a normal market"))
        self.assertIsNone(mf.settle([fact], self.got)[fact.key]["value"])
        other = replace(mf.trades(self.alpaca, self.register)[0][0], as_of=fact.as_of, value=F(99))
        self.assertEqual(mf.settle([fact, other], self.got)[fact.key]["state"], "disagree")       # It cannot confirm, and it can contradict.


class Statement(Offline):
    def setUp(self):
        super().setUp()
        calc = book_ledger.Calculation(book_ledger.example())
        self.books = calc.days["2025-03-10"]
        self.doc = dict(account="Invented 1", as_of="2025-03-10", made="2025-03-10T18:00:00-04:00", currency="USD", complete=True, cash="7,137.00", unsettled_sales="0.00", receivable="0.00", owing="0", total="10,227.00", positions=[dict(symbol="X", quantity="60")])
        self.read = datetime(2025, 3, 11, tzinfo=UTC)

    def compare(self, **change):
        return mf.compare(self.books, "demo", dict(self.doc, **change), self.read, REGISTER)

    def test_the_existing_check_accepts_the_same_books(self):
        """By hand: 10,000 - 5,000 - 1 + 2,080 - 1 + 30 paid = 7,108 in cash and 60 shares at 51.50 = 3,090, together 10,198."""
        self.assertEqual(self.compare(cash="7,108.00", total="10,198.00"), ("reconciled", []))

    def test_unsettled_sales_and_dividends_owed_keep_their_own_line(self):
        """By hand. 5 March: 4,999 in cash, 2,079 from the sale that has not settled, 30 shares at 104. 6 March: 7,078, a dividend of 30 owed, 30 shares at 103."""
        calc = book_ledger.Calculation(book_ledger.example())
        for day, figures in (("2025-03-05", dict(cash="4,999.00", unsettled_sales="2,079.00", total="10,198.00")), ("2025-03-06", dict(cash="7,078.00", receivable="30.00", total="10,198.00"))):
            doc = dict(self.doc, as_of=day, made=day+"T18:00:00-05:00", positions=[dict(symbol="X", quantity="30")], **figures)
            self.assertEqual(mf.compare(calc.days[day], "demo", doc, self.read, REGISTER), ("reconciled", []))

    def test_differences_reach_the_existing_check(self):
        good = dict(cash="7,108.00", total="10,198.00")
        for change, words in ((dict(cash="7,108.01"), "cash"), (dict(positions=[dict(symbol="X", quantity="59")]), "60 shares, statement 59"), (dict(positions=[]), "60 shares, statement 0"), (dict(owing="0.01"), "liabilities")):
            state, why = self.compare(**dict(good, **change))
            self.assertEqual(state, "blocked")
            self.assertIn(words, " ".join(why))

    def test_a_list_that_may_be_incomplete_proves_no_sale(self):
        state, why = self.compare(positions=[], complete=False)
        self.assertEqual(state, "not compared")
        self.assertIn("This is no sale", why[0])

    def test_an_incomplete_list_still_shows_what_it_contradicts(self):
        """60 shares and 7,108.00 are right. What is stated and wrong stays visible, and what is not stated is no difference."""
        good = dict(cash="7,108.00", total="10,198.00", complete=False)
        self.assertEqual(self.compare(**good, positions=[dict(symbol="X", quantity="59")]), ("blocked", ["demo · X · ledger 60 shares, statement 59"]))
        self.assertEqual(self.compare(**dict(good, cash="6,108.00")), ("blocked", ["demo · cash · ledger 7,108.00, statement 6,108.00, difference +1,000.00"]))
        state, why = self.compare(**dict(good, cash="6,108.00"), positions=[])
        self.assertEqual((state, len(why), why[1]), ("not compared", 2, "demo · cash · ledger 7,108.00, statement 6,108.00, difference +1,000.00"))
        self.assertEqual([len(self.compare(**good, **more)[1]) for more in (dict(), dict(positions=[]))], [1, 1])
        self.books["demo"]["holdings"]["X"].update(provisional=True)                                              # An old price is a doubt and no difference.
        self.assertEqual(self.compare(**dict(good, complete=True))[0], "provisional")
        self.assertEqual([(state, len(why)) for state, why in (self.compare(**good), self.compare(**good, positions=[]))], [("not compared", 1)]*2)

    def test_a_gap_is_never_a_zero(self):
        for change, words in ((dict(cash=None), "wrong: cash"), (dict(cash=""), "wrong: cash"), (dict(cash="1,23.00"), "wrong: cash"), (dict(cash="1.001"), "part of a cent"), (dict(currency="CAD"), "in USD"),
                              (dict(positions=[dict(symbol="Y", quantity="1")]), "not in the register"), (dict(positions=[dict(symbol="X", quantity="30")]*2), "listed twice"), (dict(positions=[dict(symbol="X")]), "wrong: positions"),
                              (dict(made="2025-03-10T15:00:00-04:00"), "before its session ended"), (dict(positions=[dict(symbol="X", quantity="-60")]), "wrong: positions")):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, words):
                self.compare(**change)

    def test_its_figures_are_facts_too(self):
        figures, facts = mf.statement(self.doc, self.read, REGISTER)
        self.assertEqual((figures["cash"], figures["equity"], figures["shares"]), (713700, 1022700, {"X": [60, 1]}))
        self.assertEqual({f.question: f.value for f in facts}, dict(cash=F(7137), incoming=F(0), owed=F(0), liabilities=F(0), equity=F(10227), shares=F(60)))
        self.assertEqual({(f.source, f.currency, f.as_of) for f in facts}, {(mf.STATEMENT, "USD", "2025-03-10")})


class Commands(Offline):
    def test_the_demo_and_the_forms(self):
        for args, words in ((["--demo"], "disagree"), (["--forms"], "per_unit")):
            with redirect_stdout(StringIO()) as out:
                self.assertEqual(mf.main(args), 0)
            self.assertIn(words, out.getvalue())

    def test_nothing_that_was_given_is_changed(self):
        answers = [(mf.NORTH, north()), (mf.SOUTH, south())]
        before = deepcopy(answers)
        mf.settle(read(*answers), READ)
        self.assertEqual(answers, before)


if __name__ == "__main__":
    unittest.main()
