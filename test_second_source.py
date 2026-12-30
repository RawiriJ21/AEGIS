"""Can a second document help to settle notices that contradict each other? Invented notices only."""
from copy import deepcopy
from datetime import datetime, timezone
import unittest

import corporate_actions as ca
import second_source as ss
from test_corporate_actions import Case, OPEN, place

READ = datetime(2027, 1, 25, tzinfo=timezone.utc)
DAY = "2027-01-20"


class Conflict(Case):
    """AAA became NEW, and a second notice says that it became QQQ on the same day."""
    def setUp(self):
        super().setUp()
        self.good = self.add("name_change", "AAA", DAY, new_symbol="NEW")
        self.bad = self.add("name_change", "AAA", DAY, new_symbol="QQQ")
        self.held, self.ids = {"CIK-1": place("AAA", "NEW")}, {"NEW": "CIK-1", "BBB": "CIK-2"}
        self.taken = self.capture(self.held)
        self.notices = sorted((r for r in self.taken["records"] if r["kind"] == "name_change"), key=lambda r: r["id"])

    def document(self, **change):
        g = next(n for n in self.notices if n["id"] == self.good["id"])
        return dict(dict(source="Invented exchange bulletin", document="Bulletin 14", available="2027-01-21T12:00:00+00:00", cusip=g["cusip"], kind="name_change", day=DAY,
                         terms=dict(new_symbol="NEW", new_cusip=g["new_cusip"]), right=self.good["id"], wrong=[self.bad["id"]]), **change)

    def review(self, notices=None, **change):
        return ss.review(notices or self.notices, self.document(**change), READ)

    def test_a_document_that_names_everything_supports_a_review_and_settles_nothing(self):
        before = deepcopy(self.notices)
        got = self.review()
        self.assertEqual((got["state"], got["settled"], got["reasons"]), ("supports a review", False, []))
        self.assertEqual((got["notices"], self.notices), (before, before))
        self.assertIn("Bulletin 14", got["evidence"])

    def test_each_gap_takes_the_support_away(self):
        for words, change in (*(("no second witness", dict(source=x)) for x in (ca.SOURCE, ca.SOURCE+".", "\uff21lpaca corporate actions", "ALPACA  corporate-actions", "A1paca c0rporate actions")), *(("named source and a document", {k: x}) for k in ("source", "document") for x in ("...", "—", "unknown", "N/A", "TBD")), ("no security ID", dict(cusip=None)), ("security is not", dict(cusip="999999999")),
                              ("no effective date", dict(day=None)), ("effective date is not", dict(day="2027-01-21")), ("no effective date", dict(day="2027-01-23")),
                              ("event is not", dict(kind="reverse_split")), ("terms are not", dict(terms=dict(new_symbol="QQQ"))), ("terms are not", dict(terms={})),
                              ("Silence", dict(wrong=[])), ("Silence", dict(right=None)), ("Silence", dict(right="somebody")), ("Silence", dict(wrong="all others"))):
            with self.subTest(words=words, change=change):
                got = self.review(**change)
                self.assertEqual((got["state"], got["evidence"]), ("no support", None))
                self.assertIn(words, " | ".join(got["reasons"]))

    def test_two_notices_against_one_are_no_vote(self):
        self.add("name_change", "AAA", DAY, new_symbol="NEW")
        three = sorted((r for r in self.capture(self.held)["records"] if r["kind"] == "name_change"), key=lambda r: r["id"])
        self.assertIn("every notice", " ".join(self.review(three)["reasons"]))

    def test_a_malformed_document_or_one_from_later_is_an_error(self):
        for change in (dict(available="2027-01-21T12:00:00"), dict(available="2027-01-26T12:00:00+00:00")):
            with self.assertRaises(ValueError):
                self.review(**change)
        with self.assertRaises(ValueError):
            ss.review([], self.document(), READ)
        with self.assertRaises(ValueError):
            ss.review(self.notices, {k: v for k, v in self.document().items() if k != "day"}, READ)

    def test_the_replay_uses_the_rules_of_today_and_keeps_both_notices(self):
        self.assertTrue(ca.collect(self.taken, self.held, OPEN, self.ids)["withheld"])
        before = deepcopy(self.taken)
        got = ss.replay(self.review(), "Rawiri (invented)", self.taken, self.held, OPEN, self.ids)
        by_hand = ca.collect(self.taken, self.held, OPEN, self.ids, settled=[self.note(self.bad, ca.LEAVE)])
        self.assertEqual((got["state"], got["withheld"], by_hand["withheld"]), ("goes on", {}, {}))
        self.assertEqual([n["id"] for n in got["notes"]], [self.bad["id"]])
        self.assertEqual(self.taken, before)

    def test_without_a_person_or_with_other_notices_nothing_is_replayed(self):
        for person in ("", None, "  "):
            with self.assertRaisesRegex(ValueError, "named person"):
                ss.replay(self.review(), person, self.taken, self.held, OPEN, self.ids)
        with self.assertRaisesRegex(ValueError, "named person"):
            ss.replay(self.review(wrong=[]), "Rawiri (invented)", self.taken, self.held, OPEN, self.ids)
        changed = deepcopy(self.taken)
        next(r for r in changed["records"] if r["id"] == self.bad["id"])["new_symbol"] = "XXX"
        with self.assertRaisesRegex(ValueError, "not the ones"):
            ss.replay(self.review(), "Rawiri (invented)", changed, self.held, OPEN, self.ids)


class OnlyFalse(Case):
    """The open question of T107: one false notice about a held share, and the company says that it never happened."""
    def test_the_document_helps_a_person_and_the_rule_still_waits(self):
        r = self.add("name_change", "AAA", DAY, new_symbol="QQQ")
        held = {"CIK-1": place()}
        taken = self.capture(held)
        n = next(x for x in taken["records"] if x["kind"] == "name_change")
        doc = dict(source="Invented company notice", document="Letter 3", available="2027-01-21T12:00:00+00:00", cusip=n["cusip"], kind="name_change", day=DAY, terms=dict(new_symbol="QQQ", new_cusip=n["new_cusip"]), right=None, wrong=[r["id"]])
        found = ss.review([n], doc, READ)
        self.assertEqual(found["state"], "supports a review")
        got = ss.replay(found, "Rawiri (invented)", taken, held, OPEN, {"AAA": "CIK-1"})
        self.assertEqual(got["state"], "still withheld")         # Changing that is a separate decision. This module cannot.


if __name__ == "__main__":
    unittest.main()
