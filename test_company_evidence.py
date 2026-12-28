"""Editions that never change, a card that says what it does not know, and proof that no trading rule reads any of it. Invented data only."""
from contextlib import redirect_stdout
from copy import deepcopy
from dataclasses import replace
from datetime import date, datetime, timedelta
from fractions import Fraction as F
import io
import json
from pathlib import Path
import re
from random import Random
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import brief
import brief_output
import company_evidence as ce
import research
from test_research import gap_run
from test_swing import NOW as SAVED

DAY, NEXT = date(2026, 2, 18), date(2026, 2, 19)
AT = lambda text: datetime.fromisoformat(text+"-05:00")
NOW = AT("2026-02-20T09:00:00")
MORNING, EVENING = AT("2026-02-18T09:00:00"), AT("2026-02-18T16:00:00")
ITEMS = ce.example()
by = {x.key: x for x in ITEMS[:-1]}
LATE = ITEMS[-1]
YEAR = dict(start=date(2025, 1, 1), end=date(2025, 12, 31))


def told(x, when, *, received=None, **more):
    return replace(x, available=AT(when), received=AT(received or when), **more)


def without(*keys):
    return [x for x in ITEMS[:-1] if x.key not in keys]


class Record(unittest.TestCase):
    def test_unusable_evidence_is_refused(self):
        x, tone, stop = by["zztl-ocf-2025"], by["zztl-tone"], by["zztl-breaks"]
        for bad in (dict(url="http://example.com/a"), dict(url="https://user@example.com/a"), dict(url="https://example.com/a b"), dict(url="javascript:alert(1)"), dict(text=" "), dict(text="x"*241), dict(text="a\nb"), dict(symbol="zz"), dict(origin="Wire A"), dict(origin="---"), dict(origin="_"),
                    dict(available=datetime(2026, 2, 17)), dict(received=x.available-timedelta(seconds=1)), dict(value=4.2), dict(value=None), dict(metric="profit"), dict(start=None), dict(nature="rumour"), dict(kind="blog"), dict(stance="unsure"),
                    dict(end=date(2026, 12, 31)), dict(contrary=1), dict(rule="below"), dict(nature="tone"), dict(nature="event")):
            with self.subTest(bad), self.assertRaises(ValueError):
                replace(x, **bad)
        for y, bad in ((tone, dict(metric="cash", value=F(1))), (stop, dict(rule=None)), (stop, dict(metric="price")), (by["zztl-shares-25"], dict(value=F(0))), (by["zztl-debt"], dict(start=date(2025, 1, 1))), (by["zztl-price"], dict(value=F(-1)))):
            with self.subTest(bad), self.assertRaises(ValueError):
                replace(y, **bad)

    def test_what_makes_a_fact(self):
        story = replace(by["zztl-order"], contrary=False)
        state = lambda *xs: ce.claims(xs, NOW)[0]["state"]
        self.assertEqual(state(story), "one report")
        self.assertEqual(state(story, told(story, "2026-02-18T07:30")), "one report")                # The same wire twice is one origin.
        self.assertEqual(state(story, replace(story, origin="wire-b", url="https://b.example/order")), "verified")
        self.assertEqual(state(replace(story, kind="primary")), "verified")
        self.assertEqual(state(replace(story, kind="primary"), replace(story, origin="wire-b", stance="disputes")), "disputed")
        self.assertEqual(state(by["zztl-tone"], *(replace(by["zztl-tone"], origin=f"wire-{n}", kind="primary") for n in range(9))), "tone")      # However many repeat it.
        x = by["zztl-debt"]
        self.assertEqual(state(x, replace(x, origin="wire-b", kind="report", value=x.value+1)), "disputed")
        self.assertEqual(state(x, replace(x, origin="wire-b", kind="report", end=date(2025, 12, 30))), "disputed")
        self.assertEqual(state(x, told(x, "2026-02-18T07:00", withdrawn=True)), "withdrawn")

    def test_both_times_must_be_before_the_cutoff(self):
        x = told(by["zztl-debt"], "2026-02-18T08:59", received="2026-02-18T09:01")
        self.assertEqual((len(ce.claims([x], MORNING)), len(ce.claims([x], EVENING))), (0, 1))
        self.assertEqual(len(ce.claims([told(x, "2026-02-18T09:00")], MORNING)), 1)

    def test_an_old_version_that_arrives_late_does_not_win(self):
        x = by["zztl-debt"]
        new, old = told(x, "2026-02-18T08:00", value=F(5)), replace(x, received=AT("2026-02-18T12:00"))
        for items in ([new, old], [old, new]):
            self.assertEqual(ce.claims(items, EVENING)[0]["first"].value, 5)

    def test_other_ways_to_write_one_link_are_one_witness(self):
        x = replace(by["zztl-order"], url="https://example.com/news/order")
        state = lambda url: ce.claims([x, replace(x, origin="wire-b", url=url)], NOW)[0]["state"]
        for url in ("https://example.com/news/order/", "https://www.example.com/news/order", "https://example.com//news/./order", "https://example.com/a/../news/order", "https://example.com/news/%6Frder", "https://EXAMPLE.com./news/order?from=b#top"):
            self.assertEqual(state(url), "one report", url)
        for url in ("https://example.com/news/order-2", "https://news.example.com/news/order", "https://example.com/News/order"):
            self.assertEqual(state(url), "verified", url)

    def test_a_withdrawn_document_takes_its_copies_along(self):
        x = replace(by["zztl-order"], kind="primary", contrary=False)
        copy, other = replace(x, origin="wire-b", url=x.url+"#copy"), replace(x, origin="wire-c", url="https://c.example/order")
        gone = told(x, "2026-02-18T12:00", withdrawn=True, url="https://example.com/notice-of-withdrawal")     # The notice has its own link.
        state = lambda *xs: [(c["state"], sorted(s.origin for s in c["sources"])) for c in ce.claims(xs, NOW)]
        self.assertEqual(state(x, copy), [("verified", ["wire-a"])])
        self.assertEqual(state(x, copy, gone), [("withdrawn", ["wire-a", "wire-b"])])
        self.assertTrue(ce.claims([x, copy, gone], NOW)[0]["first"].withdrawn)                                    # The reader sees the withdrawal, not the copy.
        self.assertEqual(state(x, copy, gone, other), [("verified", ["wire-c"])])                                 # An independent document still stands.
        for kind in ("report", "primary"):                                                                        # A copy that comes later cannot bring it back. Until T118 it could.
            late = replace(copy, kind=kind, available=AT("2026-02-18T13:00"), received=AT("2026-02-18T13:00"))
            self.assertEqual(state(x, gone, late), [("withdrawn", ["wire-a", "wire-b"])])
            self.assertEqual(state(x, gone, late, replace(other, kind="report")), [("one report", ["wire-c"])])
        self.assertEqual(state(x, gone, told(x, "2026-02-18T14:00"), replace(copy, available=AT("2026-02-18T15:00"), received=AT("2026-02-18T15:00"))), [("verified", ["wire-a"])])      # Its publisher can.
        both = [gone, replace(gone, origin="wire-b")]
        self.assertEqual(ce.claims(both, NOW), ce.claims(both[::-1], NOW))

    def test_what_was_withdrawn_does_not_come_back_with_a_new_version(self):
        x = replace(by["zztl-order"], contrary=False)
        copy, gone = replace(x, origin="wire-b", url=x.url+"#copy"), told(x, "2026-02-18T12:00", withdrawn=True, url="https://a.example/withdrawal")
        new, again = told(x, "2026-02-18T13:00", text="Revised", url="https://a.example/revised"), told(x, "2026-02-18T13:00", text="Revised")
        state = lambda *xs: [(c["state"], [s.origin for s in c["sources"]], c["first"].text) for c in ce.claims(xs, NOW)]
        for later in (new, again):                                                                                # A new address, or the old one.
            for order in ((x, copy, gone, later), (later, gone, copy, x)):
                self.assertEqual(state(*order), [("one report", ["wire-a"], "Revised")])
        for shared, want in (("2026-02-18T09:00", "verified"), ("2026-02-18T07:10", "one report")):              # Who had the link at the same minute may be the same publisher.
            self.assertEqual(state(x, told(copy, shared), gone, new, told(copy, "2026-02-18T14:00", text="Revised", url="https://b.example/own"))[0][0], want)
            self.assertEqual(state(x, told(copy, shared), gone, new, told(copy, "2026-02-18T14:00", url="https://b.example/own")), [("one report", ["wire-a"], "Revised")])      # The words that A gave up. Until T118 they verified the new ones.
        same = replace(again, available=gone.available, received=AT("2026-02-18T12:30"))                          # Withdrawn and stated again in one minute. The later receipt speaks.
        self.assertEqual(state(x, copy, gone, same), [("one report", ["wire-a"], "Revised")])

    def test_no_publisher_confirms_itself_with_an_old_copy(self):
        x = replace(by["zztl-order"], contrary=False)
        new = told(x, "2026-02-18T13:00", text="Revised", url="https://a.example/revised")
        for copy in (replace(x, origin="wire-b", url=x.url+"#copy"), told(x, "2026-02-18T09:00", origin="aa", url=x.url+"#copy"), told(x, "2026-02-18T09:00", origin="aa", kind="primary")):
            for order in ((x, copy, new), (new, copy, x)):
                (c,) = ce.claims(order, NOW)
                self.assertEqual((c["state"], [s.origin for s in c["sources"]], c["first"].text), ("one report", ["wire-a"], "Revised"))
        own = told(x, "2026-02-18T14:00", origin="aa", url="https://b.example/own")                               # Who repeated it first can still write its own report.
        (c,) = ce.claims([x, told(x, "2026-02-18T09:00", origin="aa"), own], NOW)
        self.assertEqual((c["state"], c["first"].origin), ("verified", "wire-a"))
        late = told(x, "2026-02-18T15:00", origin="aa", url=x.url+"#copy")                                        # A copy of the old page that comes after the new one.
        self.assertEqual([(c["state"], c["first"].text) for c in ce.claims([x, new, late], NOW)], [("one report", "Revised")])
        filed = told(x, "2026-02-18T09:00", origin="company-filing", kind="primary")                              # The wire linked the company's own document. That document speaks.
        self.assertEqual([(c["state"], c["first"].kind) for c in ce.claims([x, filed], NOW)], [("verified", "primary")])
        self.assertEqual([c["state"] for c in ce.claims([x, told(x, "2026-02-18T09:00", origin="aa"), told(new, "2026-02-18T13:00", value=None, stance="disputes")], NOW)], ["disputed"])
        other = [replace(y, key="other") for y in (x, replace(new, origin="wire-b"))]                             # Another key has its own publishers.
        self.assertEqual([c["state"] for c in ce.claims([x, new, *other], NOW)], ["verified", "one report"])

    def test_old_words_never_verify_and_are_never_verified(self):
        """A contract was cancelled, says A at 07:10. At 10:00 A corrects itself: it remains in force."""
        a = replace(by["zztl-order"], text="Cancelled", contrary=False)
        new = told(a, "2026-02-18T10:00", text="In force")
        at = lambda when, origin, **more: told(a, when, **{**dict(origin=origin, url=f"https://{origin}.example/s"), **more})
        copy = lambda when, **more: at(when, "wire-b", url=a.url+"#c", **more)
        def got(*xs):
            answers = {(c["state"], c["first"].text, tuple(s.origin for s in c["sources"]), tuple(s.origin for s in c["outdated"])) for order in (xs, xs[::-1]) for c in ce.claims(order, NOW)}
            self.assertEqual(len(answers), 1)
            return answers.pop()
        alone = ("one report", "In force", ("wire-a",))
        for revised in (new, replace(new, url="https://a.example/corrected")):
            for x in (copy("2026-02-18T08:00"), copy("2026-02-18T08:00", kind="primary"), copy("2026-02-18T15:00"), copy("2026-02-18T15:00", kind="primary"), at("2026-02-18T08:30", "wire-c")):
                self.assertEqual(got(a, x, revised), (*alone, (x.origin,)))
            self.assertEqual(got(a, copy("2026-02-18T08:00"), at("2026-02-18T08:30", "wire-c"), revised), (*alone, ("wire-b", "wire-c")))
            self.assertEqual(got(a, revised, at("2026-02-18T11:00", "wire-c", text="Still valid")), ("verified", "In force", ("wire-a", "wire-c"), ()))      # Confirmed after the change.
            for when in ("2026-02-18T08:30", "2026-02-18T10:00"):                                                                            # Its own words, from before the change or the same minute.
                self.assertEqual(got(a, revised, at(when, "wire-c", text="Called off")), (*alone, ("wire-c",)))
            self.assertEqual(got(a, told(a, "2026-02-18T09:00", text="Unclear"), revised, at("2026-02-18T09:30", "wire-c", text="Called off")), (*alone, ("wire-c",)))      # Between two changes.
            self.assertEqual(got(a, at("2026-02-18T07:10", "wire-b", url=a.url), revised, at("2026-02-18T08:00", "wire-b")), (*alone, ("wire-b",)))      # One publisher under two names, and the second kept the old words elsewhere.
            self.assertEqual(got(a, revised, copy("2026-02-18T11:00", text="In force"))[3], ())                                                  # A copy of the new words is not old.
            self.assertEqual(got(a, revised, at("2026-02-18T11:00", "wire-c")), (*alone, ("wire-c",)))                                           # The old words again, only later.
            self.assertEqual(got(a, revised, at("2026-02-18T08:30", "wire-c", text="In force")), ("verified", "In force", ("wire-c", "wire-a"), ()))      # It said so before A did.
            filing = at("2026-02-18T08:30", "filing", kind="primary")
            self.assertEqual((got(a, revised, filing)[:2], ce.to_research([a, revised, filing], NOW)), (("disputed", "Cancelled"), []))              # A said the same as the filing, and later gave it up.
            self.assertEqual(got(a, revised, replace(filing, text="Ended"))[:2], ("verified", "Ended"))                                          # A filing in its own words needs nobody.
            self.assertEqual(got(a, revised, at("2026-02-18T11:00", "filing", kind="primary"))[:2], ("verified", "Cancelled"))                       # Nor does one from after the change.
            self.assertEqual(got(replace(a, kind="primary"), replace(revised, kind="primary"), at("2026-02-18T08:30", "filing", kind="primary")), ("verified", "In force", ("wire-a",), ("filing",)))
            self.assertEqual(got(a, revised, at("2026-02-18T08:30", "wire-c", stance="disputes"))[0], "disputed")                                # A contradiction is never dropped.
        again = told(new, "2026-02-18T12:00")
        self.assertEqual(got(a, new, at("2026-02-18T11:00", "wire-c", text="Still valid"), again)[0], "verified")                               # The words changed at 10:00 and not at 12:00.
        self.assertEqual(got(a, at("2026-02-18T08:30", "wire-c"), told(a, "2026-02-18T12:00"))[0], "verified")                                  # Said again, and nothing changed.
        for kind in ("report", "primary"):                                                                        # Each took over what the other gave up. Nobody knows which words stand.
            turn = [replace(x, kind=kind) for x in (a, at("2026-02-18T08:30", "wire-c", text="In force"), new, at("2026-02-18T11:00", "wire-c"))]
            self.assertEqual((got(*turn)[0], ce.to_research(turn, NOW)), ("disputed", []))
        filed = copy("2026-02-18T09:00", kind="primary")
        for later in (told(a, "2026-02-18T12:00"), told(a, "2026-02-18T12:00", url="https://a.example/moved")):
            self.assertEqual(got(a, filed, later)[::3], ("verified", ()))

    def test_new_words_for_the_same_number_or_tone_change_nothing(self):
        for x, state in ((replace(by["zztl-debt"], kind="report", origin="wire-a"), "verified"), (replace(by["zztl-order"], nature="tone", contrary=False), "tone")):
            other = told(x, "2026-02-18T08:30", origin="wire-c", url="https://c.example/s")
            (c,) = ce.claims([x, other, told(x, "2026-02-18T10:00", text="Said in another way")], NOW)
            self.assertEqual((c["state"], len(c["sources"]), c["outdated"]), (state, 2, []))

    def test_a_number_from_an_old_copy_is_no_contradiction(self):
        a = replace(by["zztl-debt"], kind="report", origin="wire-a")
        new, copy = told(a, "2026-02-18T10:00", value=F(5)), told(a, "2026-02-18T08:00", origin="wire-b", kind="report")
        state = lambda *xs: [(c["state"], c["first"].value) for c in ce.claims(xs, NOW)]
        self.assertEqual(state(a, copy, new), [("one report", F(5))])
        self.assertEqual(state(a, replace(copy, value=F(7)), new), [("disputed", F(5))])                            # Its publisher never said seven.
        self.assertEqual(state(a, replace(copy, value=F(7)), told(a, "2026-02-18T09:00", withdrawn=True), new), [("one report", F(5))])      # A withdrawal takes every copy along.
        for shared in (told(copy, "2026-02-18T07:30"), replace(copy, available=a.available, received=a.received)):  # Its own page later, even if both had one link in one minute.
            self.assertEqual(state(a, shared, told(copy, "2026-02-18T09:00", url="https://b.example/debt"), new)[0][0], "disputed")
        self.assertEqual(state(a, replace(copy, url="https://b.example/debt"), new)[0][0], "disputed")              # An independent number still contradicts.

    def test_an_old_copy_with_another_symbol_still_raises_the_question(self):
        a = replace(by["zztl-order"], contrary=False)
        copy, new = told(a, "2026-02-18T08:00", origin="wire-b", url=a.url+"#c", symbol="NEW"), told(a, "2026-02-18T10:00", text="In force")
        (c,) = ce.claims([a, copy, new], NOW)
        self.assertEqual((c["state"], c["symbols"], c["first"].text), ("disputed", ["NEW", a.symbol], "In force"))
        self.assertEqual(ce.to_research([a, copy, new], NOW), [])
        against = told(a, "2026-02-18T11:00", origin="wire-c", url="https://c.example/s", stance="disputes")      # A contradiction does not let it into the brief.
        self.assertEqual(([r["id"] for r in ce.to_research([a, new, against], NOW)], ce.to_research([a, copy, new, against], NOW)), ([a.key], []))

    def test_only_its_publisher_withdraws_a_document(self):
        a = replace(by["zztl-order"], kind="primary", contrary=False)
        copy = told(a, "2026-02-18T08:00", origin="wire-b", url=a.url+"#c")
        gone = told(copy, "2026-02-18T12:00", withdrawn=True, url="https://b.example/withdrawal")
        self.assertEqual([(c["state"], c["sources"]) for c in ce.claims([a, copy, gone], NOW)], [("verified", [a])])
        self.assertEqual(ce.claims([a, replace(copy, available=a.available, received=a.received), gone], NOW)[0]["state"], "withdrawn")      # One minute, two names: the careful answer.

    def test_a_changed_symbol_withholds_one_claim_and_nothing_else(self):
        x = by["zztl-order"]
        new = told(x, "2026-02-18T12:00", symbol="NEW", text="Under the new symbol")
        other = replace(x, key="unrelated", company="Elsewhere", symbol="XYZ")
        self.assertEqual({c["key"]: (c["state"], c["symbols"]) for c in ce.claims([x, new, other], NOW)}, {"unrelated": ("one report", ["XYZ"]), "zztl-order": ("disputed", ["NEW", "ZZTL"])})
        for xs in ([x, new, other], [x, replace(x, origin="wire-b", symbol="NEW"), other], [x, replace(x, origin="wire-b", url="https://b.example/order", symbol="NEW"), other], [x, new, told(x, "2026-02-18T13:00"), other]):
            self.assertEqual({c["key"]: c["state"] for c in ce.claims(xs, NOW)}["zztl-order"], "disputed")        # Also when it is changed back.
            self.assertEqual([r["id"] for r in ce.to_research(xs, NOW)], ["unrelated"])
            doc = ce.edition(DAY, "evening", [*ITEMS[:-1], *(y for y in xs if y is not x)], NOW)
            self.assertIn("Elsewhere", doc["companies"])
        gone = told(new, "2026-02-18T14:00", withdrawn=True)
        self.assertEqual([(c["key"], c["state"]) for c in ce.claims([x, new, gone, replace(new, key="new-order")], NOW)], [("new-order", "one report"), ("zztl-order", "withdrawn")])
        stale = replace(x, origin="wire-b", url="https://b.example/order", symbol="NEW")                           # A source that took its claim back has no say about the symbol.
        self.assertEqual(ce.claims([x, stale, told(stale, "2026-02-18T14:00", withdrawn=True)], NOW)[0]["state"], "one report")
        with self.assertRaisesRegex(ValueError, "two different questions"):
            ce.claims([x, replace(new, company="Another issuer")], NOW)

    def test_one_key_is_one_question(self):
        x = by["zztl-debt"]
        with self.assertRaisesRegex(ValueError, "two different questions"):
            ce.claims([x, replace(x, origin="wire-b", metric="cash")], NOW)
        with self.assertRaisesRegex(ValueError, "Two answers"):
            ce.claims([x, replace(x, value=F(1))], NOW)


class Card(unittest.TestCase):
    def card(self, items, cutoff=NOW):
        return ce.card("Invented Tools", items, cutoff)

    def test_by_hand(self):
        c = self.card(ITEMS[:-1])
        got = {k: r["value"] for k, r in c["results"].items()}
        self.assertEqual(got, dict(free_cash_flow=270_000_000, net_debt=700_000_000, dilution=F(6, 100), fcf_yield=F(270, 40*106), value_a_share_if=F(18*270-700, 106)))
        self.assertEqual((c["state"], c["missing"], c["breaks"][0]["state"]), ("enough to read", {}, "not met"))
        self.assertEqual(self.card(ITEMS)["breaks"][0]["state"], "met")                             # 380 - 150 = 230, below 250.
        self.assertEqual({x["key"] for x in c["contrary"]}, {"zztl-shares-25", "zztl-order"})
        self.assertFalse({"score", "action", "signal", "size", "confidence"} & set(c))

    def test_each_missing_part_is_named_and_never_zero(self):
        for gone, name, result in ((["zztl-ocf-2025"], "free_cash_flow", "free_cash_flow"), (["zztl-capex-2025"], "free_cash_flow", "fcf_yield"), (["zztl-debt"], "net_debt", "value_a_share_if"), (["zztl-cash"], "net_debt", "net_debt"), (["zztl-shares-24"], "dilution", "dilution"),
                                   (["zztl-price"], "price", "fcf_yield"), (["zztl-shares-25", "zztl-order"], "contrary evidence", "dilution"), (["zztl-breaks"], "what would prove it wrong", None)):
            c = self.card(without(*gone))
            self.assertEqual(c["state"], "not enough evidence")
            self.assertIn(name, c["missing"])
            self.assertNotIn(result, c["results"])
        self.assertEqual(self.card(without("zztl-capex-2025"))["breaks"][0]["state"], "unknown")
        self.assertEqual(set(self.card([])["missing"]), set(ce.NEEDED))

    def test_numbers_of_different_times_are_not_joined(self):
        other = replace(by["zztl-capex-2025"], start=date(2024, 1, 1), end=date(2024, 12, 31))
        self.assertIn("free_cash_flow", self.card([*without("zztl-capex-2025"), other])["missing"])
        half = [replace(by[k], start=date(2025, 7, 1)) for k in ("zztl-ocf-2025", "zztl-capex-2025")]
        self.assertIn("free_cash_flow", self.card([*without("zztl-ocf-2025", "zztl-capex-2025"), *half])["missing"])       # Half a year is not a year.
        self.assertIn("net_debt", self.card([*without("zztl-cash"), replace(by["zztl-cash"], end=date(2025, 9, 30))])["missing"])
        self.assertIn("dilution", self.card([*without("zztl-shares-24"), replace(by["zztl-shares-24"], end=date(2024, 6, 30))])["missing"])

    def test_one_report_or_a_dispute_is_not_used_for_a_number(self):
        x = by["zztl-ocf-2025"]
        self.assertIn("free_cash_flow", self.card([*without(x.key), replace(x, kind="report")])["missing"])
        c = self.card([*ITEMS[:-1], replace(x, origin="wire-b", kind="report", value=F(1))])
        self.assertIn("free_cash_flow", c["missing"])
        self.assertEqual([d["key"] for d in c["disputed"]], [x.key])

    def test_a_split_is_not_called_dilution(self):
        for n, known in ((212, False), (150, True), (151, False), (60, False)):
            c = self.card([*without("zztl-shares-25"), replace(by["zztl-shares-25"], value=F(n*1_000_000))])
            self.assertEqual("dilution" in c["results"], known, n)
        self.assertIn("split", c["missing"]["dilution"])

    def test_two_share_classes_are_not_one_number(self):
        """100M shares of class A a year ago and 106M of class B now are no 6% of dilution, and 40 USD times one class is not the company."""
        a, b = by["zztl-shares-24"], by["zztl-shares-25"]
        rest = without(a.key, b.key)
        two = lambda *more: ce.card("Invented Tools", [*rest, *more], NOW)
        got = two(a, replace(b, symbol="ZZTLB"))
        self.assertEqual((sorted(got["results"]), got["state"]), (["free_cash_flow", "net_debt"], "not enough evidence"))
        self.assertIn("ZZTL and ZZTLB", got["missing"]["dilution"])
        self.assertIn("not the whole company", got["missing"]["fcf_yield"])
        got = two(a, b, replace(b, key="class-b", symbol="ZZTLB", value=F(5_000_000)))                          # Both on one date is no contradiction.
        self.assertNotIn("dilution", got["results"])
        got = two(a, b, replace(b, key="class-b", symbol="ZZTLB", kind="report", value=F(5_000_000)))           # Seen by one report is enough to doubt it.
        self.assertNotIn("dilution", got["results"])
        got = two(a, b, replace(by["zztl-order"], key="news-b", symbol="ZZTLB"))                               # The count of one class over time is still its own.
        self.assertEqual((got["results"]["dilution"]["value"], "fcf_yield" in got["results"], "value_a_share_if" in got["results"]), (F(6, 100), False, False))
        gone = replace(b, key="class-b", symbol="ZZTLB", withdrawn=True)
        self.assertIn("fcf_yield", two(a, b, gone)["results"])
        with self.assertRaisesRegex(ValueError, "Two verified answers"):
            two(a, b, replace(b, key="again"))

    def test_old_numbers_are_unknown_again(self):
        c = self.card(ITEMS[:-1], AT("2027-09-01T09:00"))
        self.assertEqual((c["state"], c["results"]), ("not enough evidence", {}))
        self.assertIn("2025-12-31", c["missing"]["net_debt"])

    def test_two_answers_for_one_number(self):
        with self.assertRaisesRegex(ValueError, "Two verified answers"):
            self.card([*ITEMS, replace(by["zztl-debt"], key="zztl-debt-again")])
        with self.assertRaisesRegex(ValueError, "Two assumptions"):
            self.card([*ITEMS, replace(by["zztl-price"], key="zztl-price-again", value=F(50))])


class Editions(unittest.TestCase):
    def setUp(self):
        room = TemporaryDirectory()
        self.addCleanup(room.cleanup)
        self.shelf = ce.Shelf(Path(room.name)/"editions")
        for target in ("socket.socket", "feeds.download"):
            self.enterContext(patch(target, side_effect=AssertionError("offline only")))

    def test_the_same_edition_at_any_later_time_and_in_any_order(self):
        for day, which in ((DAY, "morning"), (DAY, "evening"), (NEXT, "morning")):
            want = ce.edition(day, which, ITEMS, NOW)
            for seed in range(5):
                mixed = [*ITEMS]
                Random(seed).shuffle(mixed)
                self.assertEqual(ce.edition(day, which, mixed, NOW+timedelta(days=300*seed)), want)

    def test_a_late_correction_goes_into_the_next_edition_only(self):
        for which in ("morning", "evening"):
            self.shelf.publish(ce.edition(DAY, which, ITEMS[:-1], NOW))
        raw = {f.name: f.read_bytes() for f in self.shelf.folder.iterdir()}
        for which in ("morning", "evening"):
            again = ce.edition(DAY, which, ITEMS, NOW)
            self.assertFalse(self.shelf.publish(again))                       # Made again with the correction in the file, it is the same.
        after = ce.edition(NEXT, "morning", ITEMS, NOW)
        (line,) = after["companies"]["Invented Tools"]["corrections"]
        self.assertEqual((line["before"]["value"], line["value"], after["companies"]["Invented Tools"]["facts"]), ("420000000", "380000000", []))
        self.assertTrue(self.shelf.publish(after))
        self.assertEqual({k: (self.shelf.folder/k).read_bytes() for k in raw}, raw)
        ((old, new),) = self.shelf.since(DAY, "evening", ITEMS, NOW)
        self.assertEqual((old["value"], new["value"]), ("420000000", "380000000"))
        self.assertEqual({k: (self.shelf.folder/k).read_bytes() for k in raw}, raw)

    def test_a_published_edition_cannot_be_replaced_even_by_backdated_evidence(self):
        self.shelf.publish(ce.edition(DAY, "morning", ITEMS, NOW))
        x = by["zztl-debt"]
        backdated = [*ITEMS, replace(x, key="zztl-new", metric="cash", end=date(2025, 6, 30))]
        with self.assertRaisesRegex(ValueError, "stays as it is"):
            self.shelf.publish(ce.edition(DAY, "morning", backdated, NOW))
        honest = [*ITEMS, replace(x, key="zztl-new", metric="cash", end=date(2025, 6, 30), received=AT("2026-02-19T20:00"))]
        self.assertFalse(self.shelf.publish(ce.edition(DAY, "morning", honest, NOW)))
        self.assertEqual([f.name for f in self.shelf.folder.iterdir()], [f"{DAY}-morning.json"])     # And no draft is left behind.

    def test_a_key_with_two_meanings_is_held_back_and_the_rest_goes_on(self):
        x = by["zztl-order"]
        other = replace(x, key="unrelated", company="Elsewhere", symbol="XYZ", url="https://a.example/elsewhere")
        page = ce.edition(DAY, "evening", [other], NOW)["companies"]["Elsewhere"]
        moved, twice = told(x, "2026-02-18T12:00", company="Another issuer", symbol="OTH"), replace(x, text="Something else")
        for bad, why in ((moved, "One key for two different questions"), (told(x, "2026-02-18T12:00", nature="tone"), "One key for two different questions"), (twice, "Two answers from one source at one moment")):
            records = [*ITEMS[:-1], bad, other]
            with self.assertRaisesRegex(ValueError, why):                                                         # The records themselves stay strict.
                ce.claims(records, EVENING)
            for given in (records, records[::-1], iter(records)):
                doc = ce.edition(DAY, "evening", given, NOW)
                self.assertEqual(doc["warnings"], [dict(key=x.key, state="withheld", why=why)])
                self.assertEqual((doc["companies"]["Elsewhere"], sorted(doc["companies"])), (page, ["Elsewhere", "Invented Tools"]))
                self.assertNotIn(x.key, json.dumps(doc["companies"]))
                for text in (ce.render(doc), ce.render(doc, html=True)):
                    self.assertIn(f"Withheld · {x.key} · {why}", text)
                    self.assertNotIn("Another issuer", text)
            self.assertNotIn(x.key, [r["id"] for r in ce.to_research(records, EVENING)])
        self.assertEqual(ce.usable([x, moved, told(moved, "2026-02-18T13:00", withdrawn=True)], EVENING), ([], {}))      # Taken back, so nobody needs to be warned.
        self.assertEqual(list(ce.usable([x, moved, told(x, "2026-02-18T13:00", origin="wire-b")], EVENING)[1]), [x.key])
        half = [x, replace(moved, origin="wire-b"), told(x, "2026-02-18T13:00", withdrawn=True)]                  # One of the two still says it.
        self.assertEqual(list(ce.usable(half, EVENING)[1]), [x.key])
        after = told(moved, "2026-02-18T18:00", withdrawn=True)                                                  # The evening cannot know this yet.
        self.assertEqual((list(ce.usable([x, moved, after], EVENING)[1]), ce.usable([x, moved, after], NOW)), ([x.key], ([], {})))
        before = told(x, "2026-02-13T08:00")                                                                     # Known before the edition begins.
        early = [before, replace(before, origin="wire-b", company="Another issuer"), other]
        self.assertEqual([w["key"] for w in ce.edition(DAY, "evening", early, NOW)["warnings"]], [x.key])
        doc = ce.edition(DAY, "evening", [other], NOW)                                                            # One from before T118 has no warnings, and can still be read.
        self.assertEqual(ce.render({k: v for k, v in doc.items() if k != "warnings"}), ce.render(doc))

    def test_a_company_that_contradicts_itself_has_no_card_and_stops_nobody(self):
        other = replace(by["zztl-order"], key="unrelated", company="Elsewhere", symbol="XYZ", url="https://a.example/elsewhere")
        records = [*ITEMS[:-1], replace(by["zztl-debt"], key="debt-again"), other]
        with self.assertRaisesRegex(ValueError, "Two verified answers"):
            ce.card("Invented Tools", records, EVENING)
        doc = ce.edition(DAY, "evening", records, NOW)
        self.assertEqual(doc["companies"]["Elsewhere"], ce.edition(DAY, "evening", [other], NOW)["companies"]["Elsewhere"])
        self.assertEqual((doc["companies"]["Invented Tools"]["card"]["results"], [(w["company"], w["state"]) for w in doc["warnings"]]), ({}, [("Invented Tools", "no card")]))
        self.assertIn("Unknown · card: Two verified answers for debt", ce.render(doc))

    def test_the_reader_sees_what_was_not_counted(self):
        a = replace(by["zztl-order"], contrary=False)
        records = [a, told(a, "2026-02-18T08:30", origin="wire-c", url="https://c.example/s"), told(a, "2026-02-18T10:00", text="The customer stays")]
        doc = ce.edition(DAY, "evening", records, NOW)
        (line,) = doc["companies"]["Invented Tools"]["unsettled"]
        self.assertEqual((line["text"], line["state"], [s["origin"] for s in line["sources"]], [s["origin"] for s in line["outdated"]]), ("The customer stays", "one report", ["wire-a"], ["wire-c"]))
        self.assertIn("Not counted, may repeat an earlier version · wire-c", ce.render(doc))
        self.assertEqual([s["origin"] for r in ce.to_research(records, EVENING) for s in r["sources"]], ["wire-a"])
        with TemporaryDirectory() as folder:
            shelf = ce.Shelf(folder)
            shelf.publish(doc)
            moved = told(a, "2026-02-18T18:00", company="Another issuer")
            self.assertEqual([(old["key"], new["state"]) for old, new in shelf.since(DAY, "evening", [*records, moved], NOW)], [(a.key, "withheld")])

    def test_a_withdrawal_is_a_correction(self):
        gone = told(by["zztl-order"], "2026-02-18T20:00", withdrawn=True)
        page = ce.edition(NEXT, "morning", [*ITEMS, gone], NOW)["companies"]["Invented Tools"]
        self.assertIn(("zztl-order", "withdrawn", "one report"), [(x["key"], x["state"], x["before"]["state"]) for x in page["corrections"]])
        self.assertEqual({x["key"] for x in page["card"]["contrary"]}, {"zztl-shares-25"})
        self.assertNotIn("zztl-order", [x["key"] for p in ("facts", "contrary", "unsettled") for x in page[p]])

    def test_facts_tone_and_the_other_side_are_apart(self):
        page = ce.edition(DAY, "morning", ITEMS, NOW)["companies"]["Invented Tools"]
        keys = {p: {x["key"] for x in page[p]} for p in ("facts", "tone", "contrary", "unsettled", "corrections")}
        self.assertEqual(keys, dict(facts={"zztl-ocf-2025", "zztl-capex-2025", "zztl-debt", "zztl-cash"}, tone={"zztl-tone"}, contrary={"zztl-shares-25", "zztl-order"}, unsettled=set(), corrections=set()))
        page = ce.edition(DAY, "morning", [replace(x, contrary=False) for x in ITEMS], NOW)["companies"]["Invented Tools"]
        self.assertEqual([x["key"] for x in page["unsettled"]], ["zztl-order"])
        self.assertTrue(all(s["url"].startswith("https://") and s["known"] for p in keys for x in page[p] for s in x["sources"]))

    def test_damage_and_a_future_edition(self):
        doc = ce.edition(DAY, "morning", ITEMS, NOW)
        with self.assertRaisesRegex(ValueError, "changed after"):
            self.shelf.publish(dict(doc, edition="evening"))
        self.shelf.publish(doc)
        file = self.shelf.folder/f"{DAY}-morning.json"
        file.write_text(file.read_text().replace("420M", "920M"))
        with self.assertRaisesRegex(ValueError, "was changed"):
            self.shelf.read(DAY, "morning")
        for day, which, now in ((DAY, "morning", MORNING-timedelta(seconds=1)), (DAY, "evening", EVENING-timedelta(seconds=1)), (date(2026, 2, 16), "morning", NOW)):
            with self.assertRaises(ValueError):
                ce.edition(day, which, ITEMS, now)

    def test_words_from_outside_cannot_become_code(self):
        bad = replace(by["zztl-order"], text='<script>alert("x")</script> & more', url="https://example.com/?a=1&b='2'")
        html = ce.render(ce.edition(DAY, "morning", [*without("zztl-order"), bad], NOW), html=True)
        self.assertNotIn("<script", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn('href="https://example.com/?a=1&amp;b=&#x27;2&#x27;"', html)
        for words in ("Tone, not a fact", "Against it", "Would prove it wrong", "Everything known by 2026-02-18T09:00:00-05:00", "no orders"):
            self.assertIn(words, html)

    def test_the_demo(self):
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(ce.main(["--demo"]), 0)
        self.assertIn("Since the first edition", out.getvalue())


class Brief(unittest.TestCase):
    """The offline brief that exists already, with this evidence in it."""
    DAY = date(2026, 11, 23)

    def feed(self):
        cutoff = datetime.fromisoformat("2026-11-23T09:00:00-05:00")
        items = [replace(x, symbol="NVDA", company="Invented Chips", available=AT("2026-11-22T10:00"), received=AT("2026-11-22T10:00")) for x in ITEMS[:-1]]
        return items, cutoff, ce.to_research(items, cutoff)

    def test_the_strict_reader_accepts_it_and_only_facts_and_events_go_in(self):
        items, cutoff, events = self.feed()
        with TemporaryDirectory() as folder:
            file = Path(folder)/"research.json"
            file.write_text(json.dumps(events))
            self.assertEqual(research.load_research(file), events)
        self.assertEqual({e["id"] for e in events}, {x.key for x in items if x.nature in ("fact", "event")})
        x = items[0]
        event = ce.to_research([x, replace(x, origin="wire-b", kind="report", value=F(1))], cutoff)
        self.assertEqual(research.evidence_at(event, "NVDA", cutoff)[0]["status"], "disputed")       # Two numbers never look like two witnesses.
        self.assertEqual(ce.to_research([x, replace(x, available=AT("2026-11-22T11:00"), received=AT("2026-11-22T11:00"), withdrawn=True)], cutoff), [])

    def test_the_brief_shows_it_and_nothing_else_changes(self):
        items, cutoff, events = self.feed()
        raw = gap_run()
        plain, full = (brief.build(1, deepcopy(raw), SAVED, self.DAY, "morning", speculate=True, events=e) for e in ([], events))
        doc = ce.edition(self.DAY, "morning", items, SAVED, brief_doc=full)
        self.assertEqual(doc["brief"], full)
        out = io.StringIO()
        with redirect_stdout(out):
            brief_output.render(full, details=True)
        self.assertIn("Operating cash of 420M USD in 2025", out.getvalue())
        self.assertIn("https://example.com/company-filing/zztl-ocf-2025", out.getvalue())
        self.assertNotIn("very confident", out.getvalue())
        for a, b in zip(plain["rows"], full["rows"], strict=True):             # Prices, state, reasons and scenario prices: all as without any evidence.
            self.assertEqual({k: v for k, v in a.items() if k not in ("research", "scenario")}, {k: v for k, v in b.items() if k not in ("research", "scenario")})
            for k in ("case", "counter"):
                self.assertEqual((a["scenario"] or {}).get(k), (b["scenario"] or {}).get(k))
        self.assertEqual({k: v for k, v in plain["summary"].items() if k != "focus"}, {k: v for k, v in full["summary"].items() if k != "focus"})
        for other in (dict(full, edition="evening"), dict(full, session="2026-11-24")):
            with self.assertRaisesRegex(ValueError, "same session"):
                ce.edition(self.DAY, "morning", items, SAVED, brief_doc=other)

    def test_no_trading_code_reads_it(self):
        users = {f.name for f in Path(ce.__file__).parent.rglob("*.py") if ".venv" not in f.parts and re.search(r"\b(?:import|from) company_evidence\b", f.read_text())}
        self.assertEqual(users, {"test_company_evidence.py", "test_integration_editions.py"})


if __name__ == "__main__":
    unittest.main()
