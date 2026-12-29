"""Corporate action records. Invented companies and amounts. Expected shares and cash were worked out by hand."""
from contextlib import redirect_stdout
from datetime import date, datetime, timezone
from fractions import Fraction
from io import StringIO
import json
import unittest
from unittest.mock import patch

import corporate_actions as ca
import feeds
import paper_inputs as pi
import paper_rules as rules
from paper_fakes import Notices
from sessions import DAYS
import test_paper_inputs

HELD, OPEN = "2027-01-04", date(2027, 2, 1)
NOW = datetime(2027, 2, 1, 22, tzinfo=timezone.utc)
IDS = {"AAA": "CIK-1", "BBB": "CIK-2", "NEW": "CIK-3", "BUY": "CIK-4"}


def place(symbol="AAA", latest=None, since=HELD, marked=HELD, mark=100):
    return dict(symbols=[symbol, latest or symbol], since=since, marked=marked, mark=mark*1_000_000)


class Case(unittest.TestCase):
    def setUp(self):
        for target in ("socket.socket", "feeds.download"):
            self.enterContext(patch(target, side_effect=AssertionError("offline only")))
        self.feed = Notices()
        self.add = self.feed.add

    def capture(self, held=None, now=NOW, booked=None):
        held = held or {"CIK-1": place()}
        first, last = ca.span([date.fromisoformat(p["marked"]) for p in held.values()], now.date())
        symbols = {s for p in held.values() for s in p["symbols"]} | {b["record"]["symbol"] for b in (booked or {}).values()}
        return ca.read(self.feed, symbols, first, last, lambda: now)

    def collect(self, held=None, until=OPEN, booked=None, **more):
        held = held or {"CIK-1": place()}
        return ca.collect(self.capture(held, booked=booked), held, until, IDS, booked=booked, **more)

    def action(self, **more):
        """What one share became, for the only holding. It must not be withheld."""
        got = self.collect(**more)
        self.assertEqual(got["withheld"], {})
        return pi.compose("CIK-1", got["events"]["CIK-1"], date.fromisoformat(HELD), OPEN)

    def withheld(self, words, **more):
        got = self.collect(**more)
        self.assertEqual(got["events"], {})
        self.assertRegex(" | ".join(got["withheld"].get("CIK-1", ["nothing withheld"])), words)
        with self.assertRaisesRegex(ValueError, "1 holdings withheld"):
            ca.require(got)
        return got

    def note(self, row, finding, **more):
        r = next(r for r in self.capture()["records"] if r["id"] == row["id"])
        return dict(dict(id=r["id"], of=ca.stamp(r), finding=finding, evidence="Invented company notice, read by hand"), **more)


class Kinds(Case):
    def test_each_kind_by_hand(self):
        cases = {
            "cash_dividend": (dict(rate=0.25), ("CIK-1", [1, 1], 250_000, {})),
            "forward_split": (dict(old_rate=2, new_rate=3), ("CIK-1", [3, 2], 0, {})),
            "reverse_split": (dict(old_rate=50, new_rate=1), ("CIK-1", [1, 50], 0, {})),
            "stock_dividend": (dict(rate=1.05, additional_rate=0.05), ("CIK-1", [21, 20], 0, {})),
            "spin_off": (dict(source_rate=19.35, new_rate=1, new_symbol="NEW"), ("CIK-1", [1, 1], 0, {"CIK-3": [20, 387]})),
            "cash_merger": (dict(rate=105.5, currency="USD"), (None, [0, 1], 105_500_000, {})),
            "stock_merger": (dict(acquirer_rate=0.895, acquiree_rate=1, acquirer_symbol="BUY"), ("CIK-4", [179, 200], 0, {})),
            "stock_and_cash_merger": (dict(acquirer_rate=0.7733, acquiree_rate=1, cash_rate=7.8, acquirer_symbol="BUY", currency="USD"), ("CIK-4", [7733, 10000], 7_800_000, {}))}
        for kind, (fields, expected) in cases.items():
            with self.subTest(kind):
                self.feed.rows.clear()
                self.add(kind, "AAA", "2027-01-15", **fields)
                a = self.action()
                self.assertEqual((a["into"], a["ratio"], a["cash"], a.get("spun", {})), expected)

    def test_a_dividend_paid_after_the_open_still_counts(self):
        """Alpaca files a dividend under its payment day. A search that stops today would miss this one."""
        self.add("cash_dividend", "AAA", "2027-01-29", rate=0.5, process_date="2027-03-12", payable_date="2027-03-12")
        self.assertEqual(self.action()["cash"], 500_000)
        self.assertEqual({(q["start"], q["end"]) for q, _ in self.feed.log}, {("2026-10-21", "2027-06-01")})

    def test_only_the_days_since_the_last_price_count(self):
        self.add("cash_dividend", "AAA", HELD, rate=1)                       # Bought at that open, so already without it.
        self.add("cash_dividend", "AAA", "2027-02-01", rate=2)              # The day of this open counts.
        self.add("cash_dividend", "AAA", "2027-02-17", rate=4)
        got = self.collect()
        self.assertEqual([e["cash"] for e in got["events"]["CIK-1"]], [2_000_000])
        self.assertEqual([status for *_, status in got["lines"]], ["before it was held", "used", "still to come"])

    def test_a_rename_alone_changes_only_the_symbol(self):
        self.add("name_change", "AAA", "2027-01-19", new_symbol="AAX")
        self.add("cash_dividend", "AAX", "2027-01-26", rate=1, cusip=Notices.cusip("AAX"))
        got = self.collect()
        self.assertEqual((got["renamed"], [e["cash"] for e in got["events"]["CIK-1"]], got["withheld"]), ({"CIK-1": "AAX"}, [1_000_000], {}))
        self.assertEqual(self.collect({"CIK-1": place("AAA", "AAX")})["renamed"], {})    # The stock list already has the new name.
        self.add("name_change", "AAX", "2027-01-28", new_symbol="AAY")
        self.assertEqual(self.collect()["renamed"], {"CIK-1": "AAY"})
        self.withheld("the stock list calls it ZZZ, but the dated renames lead to AAY", held={"CIK-1": place("AAA", "ZZZ")})

    def test_a_reused_symbol_never_gives_its_payout_to_the_old_holder(self):
        self.add("name_change", "AAA", "2027-01-12", new_symbol="AAX")
        self.add("cash_dividend", "AAA", "2027-01-26", rate=9, cusip="OTHER0001")        # Another company uses AAA by then.
        self.add("cash_dividend", "AAX", "2027-01-26", rate=1)
        self.assertEqual([e["cash"] for e in self.collect()["events"]["CIK-1"]], [1_000_000])

    def test_a_symbol_taken_while_still_held_is_withheld(self):
        self.add("name_change", "ZZZ", "2027-01-12", new_symbol="AAA")
        self.withheld("ZZZ takes the symbol AAA")

    def test_two_securities_under_one_symbol_are_withheld(self):
        self.add("cash_dividend", "AAA", "2027-01-08", rate=1)
        self.add("cash_dividend", "AAA", "2027-01-28", rate=2, cusip="OTHER0001")
        self.withheld("more than one security")

    def test_a_new_cusip_from_a_reverse_split_is_the_same_share(self):
        row = self.add("reverse_split", "AAA", "2027-01-12", old_rate=10, new_rate=1)
        self.add("cash_dividend", "AAA", "2027-01-28", rate=2, cusip=row["new_cusip"])
        a = self.action()
        self.assertEqual((a["ratio"], a["cash"]), ([1, 10], 200_000))           # 2.00 on a tenth of a share.


class Successive(Case):
    def test_the_order_decides_the_amounts(self):
        """1.00 on one share, then 2 for 1, then 0.30 on two, then a quarter of a new share for each of the two."""
        self.add("cash_dividend", "AAA", "2027-01-08", rate=1)
        self.add("forward_split", "AAA", "2027-01-12", old_rate=1, new_rate=2)
        self.add("cash_dividend", "AAA", "2027-01-20", rate=0.3)
        self.add("spin_off", "AAA", "2027-01-26", source_rate=4, new_rate=1, new_symbol="NEW")
        a = self.action()
        self.assertEqual((a["ratio"], a["cash"], a["spun"]), ([2, 1], 1_600_000, {"CIK-3": [1, 2]}))

    def test_paid_then_split_then_taken_over(self):
        self.add("cash_dividend", "AAA", "2027-01-08", rate=1)
        self.add("forward_split", "AAA", "2027-01-12", old_rate=1, new_rate=2)
        self.add("cash_merger", "AAA", "2027-01-26", rate=51, currency="USD")
        a = self.action()
        self.assertEqual((a["into"], a["cash"]), (None, 103_000_000))

    def test_renamed_then_merged(self):
        self.add("name_change", "AAA", "2027-01-08", new_symbol="AAX")
        self.add("stock_merger", "AAX", "2027-01-26", acquirer_rate=1, acquiree_rate=2, acquirer_symbol="BUY")
        a = self.action()
        self.assertEqual((a["into"], a["ratio"]), ("CIK-4", [1, 2]))

    def test_what_cannot_be_ordered_or_followed_is_withheld(self):
        self.add("forward_split", "AAA", "2027-01-12", old_rate=1, new_rate=2)
        same = self.add("cash_dividend", "AAA", "2027-01-12", rate=1)
        self.withheld("two events on 2027-01-12")
        self.feed.drop(same)
        self.add("stock_merger", "AAA", "2027-01-14", acquirer_rate=1, acquiree_rate=2, acquirer_symbol="BUY")
        self.assertEqual(self.collect()["withheld"], {})
        after = self.add("cash_dividend", "AAA", "2027-01-28", rate=1)
        self.withheld("after its shares were replaced")
        self.feed.drop(after)
        self.add("forward_split", "BUY", "2027-01-20", old_rate=1, new_rate=3)
        self.withheld("the new shares had an event of their own")


class Unsure(Case):
    def test_one_event_under_two_ids(self):
        """Seen in Alpaca's own forum: one stock dividend, listed twice with another ID and processing day."""
        for kind, fields in (("stock_dividend", dict(rate=1.05)), ("forward_split", dict(old_rate=1, new_rate=2)), ("cash_dividend", dict(rate=1)),
                             ("cash_merger", dict(rate=100, currency="USD")), ("spin_off", dict(source_rate=4, new_rate=1, new_symbol="NEW"))):
            for day in ("2027-01-15", "2027-01-20"):                             # The second copy can carry another day too.
                with self.subTest(kind=kind, day=day):
                    self.feed.rows.clear()
                    self.add(kind, "AAA", "2027-01-15", **fields)
                    copy = self.add(kind, "AAA", day, **dict(fields, process_date="2027-01-22"))
                    self.withheld("one event recorded twice")
                    self.assertEqual(self.collect(settled=[self.note(copy, ca.LEAVE)])["withheld"], {})

    def test_one_payout_in_two_share_units(self):
        self.add("cash_dividend", "AAA", "2027-01-15", rate=1)
        self.add("forward_split", "AAA", "2027-01-19", old_rate=1, new_rate=2)
        self.add("cash_dividend", "AAA", "2027-01-20", rate=0.5)
        self.withheld("one event recorded twice")

    def test_two_real_payouts_need_a_persons_evidence(self):
        self.add("cash_dividend", "AAA", "2027-01-15", rate=1)
        extra = self.add("cash_dividend", "AAA", "2027-01-15", rate=1, special=True)
        self.withheld("one event recorded twice")
        self.assertEqual(self.action(settled=[self.note(extra, ca.SEPARATE)])["cash"], 2_000_000)
        other = self.add("cash_dividend", "AAA", "2027-01-26", rate=1.5)             # Another amount, so no reason to doubt it.
        got = self.collect(settled=[self.note(extra, ca.SEPARATE)])
        self.assertEqual((len(got["events"]["CIK-1"]), got["booked"][other["id"]]["holding"]), (3, "CIK-1"))

    def test_a_note_counts_only_for_the_terms_it_was_written_for(self):
        self.add("cash_dividend", "AAA", "2027-01-15", rate=1)
        copy = self.add("cash_dividend", "AAA", "2027-01-15", rate=1)
        note = self.note(copy, ca.LEAVE)
        copy["rate"] = 3
        self.withheld("changed since a person settled it", settled=[note])
        self.feed.drop(copy)
        with self.assertRaisesRegex(ValueError, "do not exist"):
            self.collect(settled=[note])
        for bad in (dict(note, evidence=""), dict(note, of="x"), dict(note, finding="ok"), dict(note, finding=ca.REPLACE), {}, dict(note, event={})):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                ca.check_note(bad)

    def test_kinds_and_gaps_that_need_a_person(self):
        for kind, fields in (("rights_distribution", dict(rate=1, new_symbol="NEW")), ("redemption", dict(rate=0.14)), ("worthless_removal", {}), ("partial_call", {}),
                             ("reorganization", {}), ("capital_gains_distribution", dict(long_term_rate=1)), ("unit_split", dict(new_symbol="NEW"))):
            with self.subTest(kind):
                self.feed.rows.clear()
                row = self.add(kind, "AAA", "2027-01-15", **fields)
                self.withheld("a person must settle this kind")
                self.assertEqual(self.collect(settled=[self.note(row, ca.LEAVE)])["withheld"], {})
        change = dict(kind="takeover", ex="2027-01-15", ratio=[0, 1], cash=0, into=None, evidence="replaced below")
        self.feed.rows.clear()
        row = self.add("worthless_removal", "AAA", "2027-01-15")
        self.withheld("pays 0.00 for a share last priced 100.00", settled=[self.note(row, ca.REPLACE, event=change)])
        got = self.collect(settled=[self.note(row, ca.REPLACE, event=dict(change, cash=60_000_000))])
        self.assertEqual((got["events"]["CIK-1"][0]["evidence"], got["by_hand"]), ("Invented company notice, read by hand", ["CIK-1"]))

    def test_a_persons_event_does_not_switch_off_the_second_calculation(self):
        """Thena's T49. One settled dividend used to let a wrong split of the same share through."""
        row = self.add("cash_dividend", "AAA", "2027-01-08", rate=1)
        note = self.note(row, ca.REPLACE, event=dict(kind="dividend", ex="2027-01-08", cash=1_000_000, into=None, ratio=[1, 1], ref="NOTICE-1"))
        self.add("forward_split", "AAA", "2027-01-22", old_rate=1, new_rate=2)
        self.assertEqual((self.action(settled=[note])["ratio"], self.action(settled=[note])["cash"]), ([2, 1], 1_000_000))
        real = ca.event
        for name, wrong, words in (("shares", dict(ratio=[3, 1]), "two calculations of its shares"), ("day", dict(ex="2027-01-07"), "two calculations of its cash")):
            with self.subTest(name), patch.object(ca, "event", lambda r, *a, **k: dict(real(r, *a, **k), **wrong)):
                self.withheld(words, settled=[note])

    def test_every_kind_of_event_from_a_person_is_calculated_twice(self):
        """Expected by hand: 2 for 1 first, so every amount after it counts twice."""
        self.add("forward_split", "AAA", "2027-01-08", old_rate=1, new_rate=2)
        cases = (("dividend", dict(ratio=[1, 1], cash=3_000_000, into=None), (2, 6_000_000, {})), ("split", dict(ratio=[1, 4], cash=0, into=None), (Fraction(1, 2), 0, {})),
                 ("spin", dict(ratio=[1, 4], cash=500_000, into="CIK-3"), (2, 1_000_000, {"CIK-3": Fraction(1, 2)})), ("merger", dict(ratio=[3, 2], cash=7_000_000, into="CIK-4"), (3, 14_000_000, {})),
                 ("takeover", dict(ratio=[0, 1], cash=50_000_000, into=None), (0, 100_000_000, {})))
        for kind, fields, (shares, cash, spun) in cases:
            with self.subTest(kind):
                row = self.add("reorganization", "AAA", "2027-01-20")
                note = self.note(row, ca.REPLACE, event=dict(fields, kind=kind, ex="2027-01-20"))
                got = self.action(settled=[note])
                self.assertEqual((Fraction(*got["ratio"]), got["cash"], {k: Fraction(*v) for k, v in got.get("spun", {}).items()}), (shares, cash, spun))
                real = ca.as_record
                with patch.object(ca, "as_record", lambda e, n: {**real(e, n), **{k: v*2 for k, v in real(e, n).items() if k in ("rate", "new_rate", "acquirer_rate")}}):
                    self.withheld("two calculations", settled=[note])
                self.feed.drop(row)

    def test_a_persons_event_needs_a_known_company_and_every_field(self):
        row = self.add("reorganization", "AAA", "2027-01-20")
        event = dict(kind="merger", ex="2027-01-20", ratio=[1, 1], cash=0, into="CIK-9")
        self.withheld("CIK-9 is not a company in the stock list", settled=[self.note(row, ca.REPLACE, event=event)])
        self.add("cash_dividend", "BUY", "2027-01-22", rate=1)
        self.add("stock_merger", "AAA", "2027-04-20", acquirer_rate=1, acquiree_rate=1, acquirer_symbol="BUY")      # So its records are read too.
        self.withheld("the new shares had an event of their own", settled=[self.note(row, ca.REPLACE, event=dict(event, into="CIK-4"))])
        for bad in ("merger", {}, {k: v for k, v in event.items() if k != "cash"}, dict(event, extra=1), dict(event, ex=None)):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "event of a settled record needs"):
                self.collect(settled=[self.note(row, ca.REPLACE, event=bad)])

    def test_a_record_without_a_date_can_be_settled_with_a_dated_event(self):
        row = self.add("cash_dividend", "AAA", "2027-01-15", rate=1, ex_date=None)
        self.withheld("no usable ex_date")
        event = dict(kind="dividend", ex="2027-01-15", ratio=[1, 1], cash=1_000_000, into=None, ref="NOTICE-1")
        self.assertEqual(self.action(settled=[self.note(row, ca.REPLACE, event=event)])["cash"], 1_000_000)
        for day in ("2027-01-04", "2027-02-02"):                              # On the last price day, and after this open.
            self.withheld("not dated between", settled=[self.note(row, ca.REPLACE, event=dict(event, ex=day))])

    def test_terms_that_do_not_say_enough(self):
        cases = {"not US dollars": ("cash_dividend", dict(rate=1, currency="CAD")), "foreign payout without": ("cash_dividend", dict(rate=1, foreign=True)),
                 "contradict each other": ("forward_split", dict(old_rate=2, new_rate=1)), "contradict": ("stock_dividend", dict(rate=1.05, additional_rate=0.5)),
                 "contradict each": ("stock_dividend", dict(rate=0.05)), "cash without a currency": ("cash_merger", dict(rate=100)),
                 "ZZZ is not in the stock list": ("spin_off", dict(source_rate=4, new_rate=1, new_symbol="ZZZ")),
                 "how many shares the cash is for": ("stock_and_cash_merger", dict(acquirer_rate=1, acquiree_rate=2, cash_rate=5, acquirer_symbol="BUY", currency="USD")),
                 "pays 20.00 for a share last priced 100.00": ("cash_merger", dict(rate=20, currency="USD")), "no usable rate": ("cash_dividend", dict(rate=-1)),
                 "no usable ex_date": ("cash_dividend", dict(rate=1, ex_date=None)), "no usable cusip": ("cash_dividend", dict(rate=1, cusip="")),
                 "no usable foreign": ("cash_dividend", dict(rate=1, foreign="no"))}
        for words, (kind, fields) in cases.items():
            with self.subTest(words):
                self.feed.rows.clear()
                self.add(kind, "AAA", "2027-01-15", **fields)
                self.withheld(words)
        self.feed.rows.clear()
        self.add("cash_dividend", "AAA", "2027-01-16", rate=1)                      # A Saturday.
        self.withheld("not a US session")

    def test_an_announced_record_without_a_date_waits(self):
        self.add("cash_dividend", "AAA", None, rate=1, process_date="2027-03-12")
        got = self.collect()
        self.assertEqual((got["withheld"], got["events"], got["lines"][0][3]), ({}, {}, "waiting for its date"))

    def test_one_doubtful_holding_does_not_hide_the_others(self):
        self.add("worthless_removal", "AAA", "2027-01-15")
        self.add("cash_dividend", "BBB", "2027-01-15", rate=1)
        got = self.collect({"CIK-1": place(), "CIK-2": place("BBB")})
        self.assertEqual((list(got["withheld"]), list(got["events"])), (["CIK-1"], ["CIK-2"]))


class Later(Case):
    """A record that comes, changes or goes after its month was saved. The past is never rewritten."""
    def setUp(self):
        super().setUp()
        self.row = self.add("cash_dividend", "AAA", "2027-01-15", rate=1, process_date="2027-01-29")
        self.first = self.collect()
        self.before = self.capture()
        self.next = {"CIK-1": place(marked="2027-02-01")}

    def then(self, held=None, **more):
        return self.collect(held or self.next, date(2027, 3, 1), booked=self.first["booked"], **more)

    def test_unchanged_is_counted_once(self):
        got = self.then()
        self.assertEqual((got["events"], got["withheld"], got["lines"][0][3]), ({}, {}, "already counted"))

    def test_a_payment_date_filled_in_later_changes_nothing(self):
        self.row.update(payable_date="2027-01-29", currency="USD")
        self.assertEqual(self.then()["withheld"], {})
        self.assertEqual([c[0] for c in ca.changes(self.before, self.capture())], ["details"])

    def test_corrected(self):
        self.row["rate"] = 2
        self.withheld("changed after it was counted", **self.later())
        self.assertEqual([(c[0], c[3]) for c in ca.changes(self.before, self.capture())], [("corrected", "rate 1 is now 2")])
        self.assertEqual(self.then(settled=[self.note(self.row, ca.LEAVE)])["withheld"], {})

    def test_moved_into_the_next_month(self):
        """The same payout must not be counted a second time under its new day."""
        self.row["ex_date"] = "2027-02-10"
        self.withheld("changed after it was counted", **self.later())

    def test_withdrawn(self):
        self.feed.drop(self.row)
        self.withheld("withdrawn after it was counted", **self.later())
        self.assertEqual([c[0] for c in ca.changes(self.before, self.capture())], ["withdrawn"])
        note = dict(id=self.row["id"], of=ca.stamp(self.first["booked"][self.row["id"]]["record"]), finding=ca.LEAVE, evidence="The company still lists this payout on its site")
        self.assertEqual(self.then(settled=[note])["withheld"], {})

    def test_withdrawn_for_a_share_no_longer_held(self):
        self.feed.drop(self.row)
        got = self.then({"CIK-2": place("BBB", marked="2027-02-01")})
        self.assertRegex(got["withheld"]["CIK-1"][0], "withdrawn after it was counted")

    def test_issued_again_under_another_id(self):
        self.feed.drop(self.row)
        again = self.add("cash_dividend", "AAA", "2027-01-15", rate=1, process_date="2027-01-29")
        got = self.then()
        self.assertEqual((got["withheld"], got["events"], got["lines"][0][3]), ({}, {}, "already counted under another ID"))
        self.assertEqual([c[0] for c in ca.changes(self.before, self.capture())], ["reissued"])
        again["ex_date"] = "2027-02-10"                                           # And moved past the last rebalance.
        self.withheld("withdrawn after it was counted", **self.later())

    def test_another_number_format_is_the_same_record(self):
        """1, 1.0 and 1.000 are one amount. A new way of writing it is no correction, and under a new ID no second payout."""
        source = self.feed
        for again in (False, True):
            if again:
                source.drop(self.row)
                self.add("cash_dividend", "AAA", "2027-01-15", rate=1, process_date="2027-01-29")
            for text in (b"1.0", b"1.000"):
                with self.subTest(text=text, again=again):
                    def answer(query, token):
                        raw = source(query, token)
                        self.assertEqual(raw.count(b'"rate": 1}'), 1)
                        return raw.replace(b'"rate": 1}', b'"rate": '+text+b"}")
                    self.feed = answer
                    got = self.then()
                    self.assertEqual((got["withheld"], got["events"], got["lines"][0][3]), ({}, {}, "already counted"+" under another ID"*again))
                    self.assertEqual([c[0] for c in ca.changes(self.before, self.capture())], ["reissued"]*again)

    def test_a_second_copy_just_after_the_rebalance(self):
        self.feed.rows.clear()
        self.add("cash_dividend", "AAA", "2027-01-26", rate=1)
        self.first = self.collect()
        copy = self.add("cash_dividend", "AAA", "2027-02-03", rate=1)
        self.withheld("already counted under another ID", **self.later())
        self.assertEqual([e["cash"] for e in self.then(settled=[self.note(copy, ca.SEPARATE)])["events"]["CIK-1"]], [1_000_000])
        copy["rate"] = 0.5                                                       # The same money in the units after a split.
        self.add("forward_split", "AAA", "2027-02-02", old_rate=1, new_rate=2)
        self.withheld("already counted under another ID", **self.later())

    def test_late(self):
        self.add("cash_dividend", "AAA", "2027-01-25", rate=3)
        self.withheld("arrived after its month was saved", **self.later())
        self.assertEqual([c[0] for c in ca.changes(self.before, self.capture())], ["late"])
        self.assertEqual([c[0] for c in ca.changes(self.before, dict(self.before, records=[*self.before["records"], dict(self.before["records"][0], id="x", day="2027-02-20")]))], ["new"])

    def test_late_on_the_very_day_of_the_last_price(self):
        self.add("cash_dividend", "AAA", "2027-02-01", rate=3)
        self.withheld("arrived after its month was saved", **self.later())

    def test_late_on_a_day_that_already_has_a_payout(self):
        """Thena's T49. The same day alone used to settle it, whatever the amount. Now a person says which one it is."""
        for ref, day in (("NOTICE-7", "2027-01-25"), ("ALPACA:"+self.row["id"], "2027-01-15")):
            for rate in (1, 3):
                with self.subTest(ref=ref, rate=rate):
                    row = self.add("cash_dividend", "AAA", day, rate=rate)
                    used = {ref: ("CIK-1", day, "2027-02-01")}
                    self.withheld("already in the books, and it may be this one, a correction or a second one", **self.later(), used=used)
                    got = self.then(settled=[self.note(row, ca.LEAVE)], used=used)
                    self.assertEqual((got["withheld"], got["events"]), ({}, {}))
                    self.feed.drop(row)

    def test_a_counted_record_that_moves_to_another_share(self):
        """Thena's T49. Its ID was still there, so it did not look withdrawn, and it was no longer ours, so it did not look changed."""
        for symbol, held in (("BBB", {}), ("BBB", {"CIK-2": place("BBB", marked="2027-02-01")})):
            with self.subTest(held=bool(held)):
                self.row.update(symbol=symbol, cusip=self.feed.cusip(symbol))
                self.first["booked"]["11111111-1111-4111-8111-111111111111"] = dict(holding="CIK-9", record=dict(next(iter(self.first["booked"].values()))["record"], id="11111111-1111-4111-8111-111111111111", symbol="BBB", cusip=self.feed.cusip("BBB"), day="2027-01-12", process="2026-01-12"))
                got = self.collect(held={**self.next, **held}, until=date(2027, 3, 1), booked=self.first["booked"])
                self.assertRegex(got["withheld"]["CIK-1"][0], "changed after it was counted. It is now: cash dividend of BBB")
                self.assertEqual("CIK-2" in got["withheld"], bool(held))     # The share it moved to is not settled either.
                now = next(r for r in self.capture(self.next, booked=self.first["booked"])["records"] if r["id"] == self.row["id"])
                note = dict(id=now["id"], of=ca.stamp(now), finding=ca.LEAVE, evidence="The company says the first record was right")
                judge = lambda note: self.collect(held={**self.next, **held}, until=date(2027, 3, 1), booked=self.first["booked"], settled=[note])["withheld"]
                self.assertEqual(judge(note), {})
                self.assertIn("CIK-1", judge(dict(note, of=ca.stamp(self.first["booked"][now["id"]]["record"]))))    # A note about the old terms does not settle the new ones.

    def test_two_equal_payouts_and_one_is_withdrawn(self):
        """The one that stays must not hide the one that is gone."""
        self.feed.rows.clear()
        one, two = (self.add("cash_dividend", "AAA", day, rate=1) for day in ("2027-01-15", "2027-01-15"))
        self.first = self.collect(settled=[self.note(one, ca.SEPARATE), dict(self.note(two, ca.SEPARATE), evidence="A second invented notice for the same day")])
        self.assertEqual(len(self.first["booked"]), 2)
        self.assertEqual(self.then()["withheld"], {})
        self.feed.drop(two)
        self.withheld("withdrawn after it was counted", **self.later())
        self.add("cash_dividend", "AAA", "2027-01-15", rate=1)
        self.assertEqual(self.then()["withheld"], {})                       # One gone, one back: the same payout under a new ID.
        self.feed.drop(one)
        self.withheld("withdrawn after it was counted", **self.later())       # Two gone and one back is still one short.
        self.add("cash_dividend", "AAA", "2027-01-15", rate=1)               # Two gone and two back is complete again.
        self.assertEqual((self.then()["withheld"], len(self.capture()["records"])), ({}, 2))

    def test_a_record_replaced_by_a_person_is_remembered(self):
        """Without that, the record would look late in the next month, and a later change would go unseen."""
        event = dict(kind="dividend", ex="2027-01-15", ratio=[1, 1], cash=2_000_000, into=None, ref="NOTICE-1")
        self.first = self.collect(settled=[self.note(self.row, ca.REPLACE, event=event)])
        self.assertEqual((self.first["withheld"], set(self.first["booked"]), self.first["by_hand"]), ({}, {self.row["id"]}, ["CIK-1"]))
        self.assertEqual((self.then()["withheld"], self.then()["events"]), ({}, {}))
        self.row["rate"] = 2
        self.withheld("changed after it was counted", **self.later())

    def test_corrected_before_it_was_counted_uses_the_latest(self):
        self.row["rate"] = 2
        self.assertEqual(self.action()["cash"], 2_000_000)

    def later(self):
        return dict(held=self.next, until=date(2027, 3, 1), booked=self.first["booked"])


class Reading(Case):
    def test_pages_and_new_names_are_followed(self):
        self.feed.page = 1
        self.add("stock_merger", "AAA", "2027-01-15", acquirer_rate=1, acquiree_rate=2, acquirer_symbol="BUY")
        self.add("name_change", "BUY", "2027-03-15", new_symbol="BYE")
        got = self.capture()
        self.assertEqual((len(got["records"]), got["symbols"]), (2, ["AAA", "BUY", "BYE"]))
        self.assertEqual([q["symbols"] for q, _ in self.feed.log], ["AAA", "BUY", "BUY", "BYE"])

    def test_a_damaged_answer_keeps_nothing(self):
        self.add("cash_dividend", "AAA", "2027-01-15", rate=1)
        group = lambda d: d["corporate_actions"]["cash_dividends"]
        for name, edit in dict(symbol=lambda d: group(d)[0].update(symbol="ZZZ"), id=lambda d: group(d)[0].update(id="7"), no_id=lambda d: group(d)[0].pop("id"), group=lambda d: d["corporate_actions"].update(gifts=[]),
                               no_group=lambda d: d.pop("corporate_actions"), token=lambda d: d.update(next_page_token=5), loop=lambda d: d.update(next_page_token="same"),
                               versions=lambda d: group(d).append(dict(group(d)[0], rate=2)), **{f"container {x!r}": lambda d, x=x: d["corporate_actions"].update(cash_dividends=x) for x in (False, 0, "", {})}, items=lambda d: group(d).append(None)).items():
            self.feed.edit = edit
            with self.subTest(name), self.assertRaisesRegex(feeds.FeedError, "Nothing was kept"):
                ca.read(lambda q, t: self.feed(q, None), ["AAA"], date(2026, 12, 1), date(2027, 3, 1), lambda: NOW)

    def test_a_ticker_or_number_in_another_form_is_never_guessed(self):
        """Lower case can be another security, and a number in quotes is not the agreed form."""
        read = lambda: ca.read(self.feed, ["AAA"], date(2026, 12, 1), date(2027, 3, 1), lambda: NOW)["records"]
        row = self.add("spin_off", "AAA", "2027-01-15", source_rate=2, new_rate=1, new_symbol="NEW")
        self.assertEqual(read()[0]["missing"], [])
        for field, value in (("new_symbol", "new"), ("new_symbol", "New"), ("new_symbol", " NEW"), ("new_rate", "1"), ("source_rate", "2.0")):
            with self.subTest(field=field, value=value), patch.dict(row, {field: value}):
                self.assertEqual((read()[0]["missing"], read()[0][field]), ([field], None))
                self.withheld(f"no usable {field}")
        for name in ("aaa", "Aaa", "AAA "):                                       # Whose record it is must be certain, so nothing is kept.
            self.feed.edit = lambda d, name=name: d["corporate_actions"]["spin_offs"][0].update(source_symbol=name)
            with self.subTest(name=name), self.assertRaisesRegex(feeds.FeedError, "Nothing was kept"):
                read()

    def test_the_reserve_and_the_lock(self):
        for first, last in ((date(2026, 3, 1), date(2026, 4, 1)), (date(2026, 4, 30), date(2026, 6, 1)), (date(2026, 1, 1), date(2026, 12, 1)), (date(2027, 2, 1), date(2027, 1, 1))):
            with self.assertRaisesRegex(ValueError, "Refused"):
                ca.read(self.feed, ["AAA"], first, last, lambda: NOW)
        with self.assertRaisesRegex(ValueError, "Refused"):
            ca.span([date(2026, 7, 10)], date(2026, 8, 3))
        self.assertEqual(self.feed.log, [])
        self.assertFalse(ca.ACTIVE or pi.ACTIVE)
        for one, two in ((False, False), (True, False), (False, True)):        # Either lock alone is enough.
            with patch.object(ca, "ACTIVE", one), patch.object(pi, "ACTIVE", two), self.assertRaisesRegex(ValueError, "Locked"):
                ca.Alpaca(("made-up", "made-up"))

    def test_real_request_address(self):
        with patch.object(ca, "ACTIVE", True), patch.object(pi, "ACTIVE", True), patch("feeds.download", return_value=b'{"corporate_actions":{},"next_page_token":null}') as sent:
            ca.read(ca.Alpaca(("made-up", "made-up")), ["AAA", "BRK.B"], date(2026, 12, 1), date(2027, 3, 1), lambda: NOW)
        self.assertEqual(sent.call_args.args, ("data.alpaca.markets", "/v1/corporate-actions?symbols=AAA%2CBRK.B&start=2026-12-01&end=2027-03-01&data_quality=all&sort=asc&limit=1000"))

    def test_the_demo(self):
        out = StringIO()
        with redirect_stdout(out):
            self.assertEqual(ca.main(["--demo"]), 0)
        for words in ("WITHHELD · CIK-2", "still to come", "becomes CCX", "LOCKED"):
            self.assertIn(words, out.getvalue())


class Statement(Case):
    """Shares and cash are judged separately."""
    def rows(self, after, today="2027-02-01", cash="1000", shares="10"):
        got = self.collect()
        return {item: (want, state) for item, want, _, state in ca.reconcile(dict(shares={"AAA": shares}, cash=cash), after, [b["record"] for b in got["booked"].values()], date.fromisoformat(today), {"AAA": got["renamed"].get("CIK-1", "AAA")})}

    def test_by_hand(self):
        """10 shares: 0.25 each pays 2.50. Then 2 for 1 makes 20. Then 0.10 each is 2.00, paid only in March."""
        self.add("cash_dividend", "AAA", "2027-01-08", rate=0.25, payable_date="2027-01-22")
        self.add("forward_split", "AAA", "2027-01-12", old_rate=1, new_rate=2)
        self.add("cash_dividend", "AAA", "2027-01-26", rate=0.1, payable_date="2027-03-05")
        self.assertEqual(self.rows(dict(shares={"AAA": "20"}, cash="1002.50")), {"AAA": (20, "OK"), "cash": (Fraction("1002.5"), "OK"), "cash not paid yet": (2, "DUE LATER")})
        self.assertEqual(self.rows(dict(shares={"AAA": "20"}, cash="1004.50"), "2027-03-05"), {"AAA": (20, "OK"), "cash": (Fraction("1004.5"), "OK")})
        wrong = self.rows(dict(shares={"AAA": "10"}, cash="1002.50"))
        self.assertEqual((wrong["AAA"][1], wrong["cash"][1]), ("DIFFERENT", "OK"))
        wrong = self.rows(dict(shares={"AAA": "20"}, cash="1000"))
        self.assertEqual((wrong["AAA"][1], wrong["cash"][1]), ("OK", "DIFFERENT"))

    def test_mergers_fractions_and_unknown_payment_days(self):
        self.add("stock_and_cash_merger", "AAA", "2027-01-15", acquirer_rate=0.75, acquiree_rate=1, cash_rate=7.8, acquirer_symbol="BUY", currency="USD", payable_date="2027-01-15")
        got = self.rows(dict(shares={"BUY": "7"}, cash="1078"))
        self.assertEqual(got, {"BUY": (Fraction(15, 2), "FRACTION"), "cash": (1078, "OK")})
        self.assertEqual(self.rows(dict(shares={"BUY": "7", "AAA": "10"}, cash="1078"))["AAA"], (0, "DIFFERENT"))
        self.feed.rows[0][1].pop("payable_date")
        self.assertEqual(self.rows(dict(shares={"BUY": "7.5"}, cash="1078"))["cash without a payment date"], (78, "DIFFERENT"))

    def test_a_renamed_share(self):
        self.add("name_change", "AAA", "2027-01-12", new_symbol="AAX")
        self.add("cash_dividend", "AAX", "2027-01-20", rate=1, payable_date="2027-01-29")
        self.assertEqual(self.rows(dict(shares={"AAX": "10"}, cash="1010")), {"AAX": (10, "OK"), "cash": (1010, "OK")})

    def test_a_second_calculation_catches_a_wrong_event(self):
        self.add("cash_dividend", "AAA", "2027-01-08", rate=1)
        self.add("forward_split", "AAA", "2027-01-12", old_rate=1, new_rate=2)
        real = ca.event
        for change, words in ((dict(ratio=[3, 1]), "calculations of its shares differ"), (dict(cash=1_500_000), "calculations of its cash differ")):
            kind = "split" if "ratio" in change else "dividend"
            with self.subTest(words), patch.object(ca, "event", lambda *a: dict(e, **change) if (e := real(*a))["kind"] == kind else e):
                self.withheld(words)


class Months(test_paper_inputs.Case):
    """Through the real rebalance: records in, dated events out, checked against the provider's adjusted prices."""
    def test_a_month_from_records(self):
        history, feed = [], Notices()
        dec, jan = rules._months()[:2]
        self.month(history, dec)
        held = ca.positions(history)
        self.assertEqual({(p["since"], p["marked"]) for p in held.values()}, {("2027-01-04", "2027-01-04")})
        a, b, c = sorted(held)[:3]
        sym = {k: held[k]["symbols"][0] for k in held}
        event, session = DAYS[DAYS.index(OPEN)-5], OPEN
        self.market.splits[sym[a]], self.market.dividends[sym[b]], self.market.gone[sym[c]] = (event, 4), (event, Fraction(1, 100)), session
        ids = {r["symbol"]: r["id"] for r in self.market.listings()}
        self.market.today = session
        payout = float(self.market.events(sym[b])[0]["cash"])/1e6
        feed.add("forward_split", sym[a], str(event), old_rate=1, new_rate=4)
        dividend = feed.add("cash_dividend", sym[b], str(event), rate=payout, process_date="2027-02-12")
        feed.add("cash_merger", sym[c], str(session), rate=round(held[c]["mark"]/1e6*1.1, 2), currency="USD")
        now = rules.marks_window(pi.v1.schedule(jan))[0]
        capture = ca.read(feed, list(sym.values()), *ca.span([date(2027, 1, 4)], session), lambda: now)
        events, renamed = ca.require(ca.collect(capture, held, session, ids))
        self.assertEqual(sorted(events), [a, b, c])
        actions, audit = self.month(history, jan, events, renamed=renamed)
        self.assertEqual((actions[a]["ratio"], list(actions[b]["refs"]), actions[c]["into"]), ([4, 1], [f"ALPACA:{dividend['id']}".upper()], None))
        self.assertEqual(audit["unchecked"], {c: "ended for cash"})
        self.assertNotIn(c, ca.positions(history))
        del history[-2:]                                              # A missing record is not guessed. The adjusted prices show it.
        events.pop(b)
        with self.assertRaisesRegex(ValueError, "shows a payout of about 1.00%"):
            self.month(history, jan, events)


if __name__ == "__main__":
    unittest.main()
