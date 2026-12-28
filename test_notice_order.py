"""T105. Claude's review of #171. Two notices of one rename that contradict each other, for a share that we already hold."""
import random
import unittest

import test_received_shares as ex
from test_corporate_actions import place

fx, ca = ex.fixtures, ex.fixtures.ca
SAME = "do not say the same"


class Order(fx.Notices):
    def rename(self, before, after, day="2027-01-22", old="AAA", new="NEW", n=5):
        return self.add("name_change", old, day, id=f"{n:08}-0000-4000-8000-000000000001", new_symbol=new, old_cusip=before, new_cusip=after)

    def split(self, symbol, cusip, day):
        return self.add("forward_split", symbol, day, id="00000099-0000-4000-8000-000000000001", cusip=cusip, old_rate=1, new_rate=2)

    def ask(self, *left, held=None, ids=None, fresh=None, tamper=None, finding=ca.LEAVE):
        """(why it is withheld, its splits, the whole result). `left` are the notices that a person leaves out."""
        seen = ca.read(self.feed, ["AAA"], fx.date(2026, 11, 1), fx.date(2027, 5, 1), lambda: fx.datetime(2027, 2, 1, 22, tzinfo=fx.v1.NY))
        notes = [dict(id=r["id"], of=ca.stamp(r), finding=finding, evidence="Invented company notice, read by hand") for r in seen["records"] if r["id"] in {x["id"] for x in left}]
        ids = ids or {"NEW": "CIK-1"}
        if tamper:
            next(r for r in seen["records"] if r["id"] == tamper["id"])["new_cusip"] = ex.C
        got = ca.collect(seen, {"CIK-1": place("AAA", "NEW")} if held is None else held, ex.T, ids, settled=notes, fresh=fresh, dates=ca.dates(ids, {}, fx.DAY))
        return str(got["withheld"].get("CIK-1", "")), [e["ratio"] for e in got["events"].get("CIK-1", [])], got

    def test_the_record_ids_do_not_decide_whether_a_split_counts(self):
        """On #171 the same split was used with one numbering, and passed over in silence with the other."""
        self.split("AAA", ex.D, "2027-01-22")
        self.rename(ex.A, ex.A, n=5)
        for n in (1, 9):
            with self.subTest(n=n):
                other = self.rename(ex.D, ex.A, n=n)
                self.assertIn(SAME, self.ask()[0])
                self.feed.drop(other)

    def test_two_new_ids_for_one_rename(self):
        """Only the ID after the rename differs. A split under either is ours, and the notices must agree first."""
        self.split("NEW", ex.C, "2027-01-22")
        self.rename(ex.A, ex.B, n=5)
        for n in (1, 9):
            with self.subTest(n=n):
                other = self.rename(ex.A, ex.C, n=n)
                self.assertIn(SAME, self.ask()[0])
                self.feed.drop(other)

    def test_a_person_can_leave_out_the_wrong_notice(self):
        """Without this, one bad notice would stop every month from then on."""
        self.split("AAA", ex.D, "2027-01-22")
        for n in (1, 9):
            with self.subTest(n=n):
                wrong, right = self.rename(ex.A, ex.A, n=n), self.rename(ex.D, ex.A, n=5)
                why, splits, got = self.ask(wrong)
                self.assertEqual((why, splits), ("", [[2, 1]]))
                self.assertIn("left out by a person", [status for *_, status in got["lines"]])
                self.assertIn("more than one security", self.ask(right)[0])         # The wrong choice does not fit the split.
                self.assertIn("changed since a person settled it", self.ask(wrong, tamper=wrong)[0])
                self.feed.drop(wrong), self.feed.drop(right)

    def test_the_same_notice_twice_is_harmless(self):
        self.split("NEW", ex.B, "2027-01-26")
        for n in (1, 9):
            self.rename(ex.A, ex.B, n=n)
        self.assertEqual(self.ask()[:2], ("", [[2, 1]]))

    def test_a_contradiction_from_an_earlier_month(self):
        """The share was held through it, so records filed under its old name still count. Before it was held, the past says nothing."""
        self.rename(ex.A, ex.B, "2026-12-15", "OLD", "AAA", n=1)
        self.rename(ex.C, ex.B, "2026-12-15", "OLD", "AAA", n=2)
        for since, day in (("2026-12-14", True), ("2026-12-15", False), ("2026-12-16", False)):
            with self.subTest(since=since):
                self.assertEqual(SAME in self.ask(held={"CIK-1": place("AAA", since=since)}, ids={"AAA": "CIK-1"})[0], day)
        self.assertEqual(self.ask(held={"CIK-1": place("AAA", since="2026-12-15", marked="2026-12-15")}, ids={"AAA": "CIK-1"})[0], "")

    def test_two_old_names_that_both_lead_to_ours(self):
        self.rename(ex.A, ex.B, "2026-12-15", "OLD", "AAA", n=1)
        self.rename(ex.A, ex.B, "2026-12-15", "ELD", "AAA", n=2)
        self.assertIn(SAME, self.ask(held={"CIK-1": place("AAA", since="2026-12-01")}, ids={"AAA": "CIK-1"})[0])

    def test_a_person_can_also_leave_out_a_notice_about_the_buyer(self):
        self.add("stock_merger", "AAA", "2027-01-20", acquirer_symbol="BUY", acquirer_cusip=ex.A, acquirer_rate=1, acquiree_rate=1)
        self.rename(ex.A, ex.B, old="BUY", n=5)
        wrong = self.rename(ex.C, ex.D, old="BUY", n=1)
        ids = {"AAA": "CIK-1", "BUY": "CIK-4", "NEW": "CIK-4"}
        self.assertTrue(self.ask(held={"CIK-1": place()}, ids=ids)[0])
        why, _, got = self.ask(wrong, held={"CIK-1": place()}, ids=ids)
        self.assertEqual((why, got["renamed"]["CIK-4"]), ("", "NEW"))
        # A note about a notice that has changed since counts for nothing. Neither does a note that says something else.
        self.assertTrue(self.ask(wrong, held={"CIK-1": place()}, ids=ids, tamper=wrong)[0])
        self.assertTrue(self.ask(wrong, held={"CIK-1": place()}, ids=ids, finding=ca.SEPARATE)[0])
        astray = self.rename(ex.A, ex.B, old="BUY", new="END", n=2)                 # Another destination, for the company's symbol at the open.
        self.assertTrue(self.ask(wrong, held={"CIK-1": place()}, ids=ids)[0])
        self.assertEqual(self.ask(wrong, astray, held={"CIK-1": place()}, ids=ids)[0], "")

    def test_and_a_notice_about_a_pick(self):
        self.rename(ex.A, ex.B, ex.T, n=5)
        wrong = self.rename(ex.C, ex.B, ex.T, n=1)
        ask = lambda *left: self.ask(*left, held={}, ids={"AAA": "CIK-5"}, fresh={"CIK-5": "AAA"})[2]
        self.assertIn("conflicting security IDs", ask()["unsure"]["CIK-5"])
        self.assertEqual((ask(wrong)["unsure"], ask(wrong)["renamed"]["CIK-5"]), ({}, "NEW"))

    def test_a_notice_about_the_company_that_had_our_new_name(self):
        """It left the name on the day we took it. A second notice sends it elsewhere, so nobody can tell until a person has read them."""
        self.rename(ex.A, ex.A, ex.T, n=5)
        self.rename(ex.D, ex.D, ex.T, "NEW", "XYZ", n=6)
        wrong = self.rename(ex.D, ex.D, ex.T, "NEW", "QQQ", n=7)
        ids = {"AAA": "CIK-1", "NEW": "CIK-9"}
        self.assertIn("belongs to CIK-9", self.ask(held={"CIK-1": place()}, ids=ids)[0])
        self.assertEqual(self.ask(wrong, held={"CIK-1": place()}, ids=ids)[0], "")
        pick = lambda *left: self.ask(*left, held={}, ids=ids, fresh={"CIK-1": "AAA"})[2]
        self.assertIn("belongs to CIK-9", pick()["unsure"]["CIK-1"])
        self.assertEqual((pick(wrong)["unsure"], pick(wrong)["renamed"]["CIK-1"]), ({}, "NEW"))

    def test_two_companies_that_arrive_under_the_buyers_name(self):
        self.add("stock_merger", "AAA", "2027-01-20", acquirer_symbol="BUY", acquirer_cusip=ex.A, acquirer_rate=1, acquiree_rate=1)
        self.rename(ex.A, ex.A, "2027-01-20", "OLD", "BUY", n=1)
        self.assertEqual(self.ask(held={"CIK-1": place()}, ids={"AAA": "CIK-1", "BUY": "CIK-4"})[0], "")
        self.rename(ex.D, ex.D, "2027-01-20", "STR", "BUY", n=2)
        self.assertIn("no unique matching security", self.ask(held={"CIK-1": place()}, ids={"AAA": "CIK-1", "BUY": "CIK-4"})[0])

    def test_no_numbering_of_random_notices_changes_an_answer(self):
        """True or not. Swapping the record IDs may never turn one answer into another."""
        usable = 0
        for seed in range(300):
            rnd, rows, names = random.Random(seed), [], ["AAA", "NEW", "END"]
            for _ in range(rnd.choice([1, 2, 2, 3])):
                a, b = rnd.sample(names+["STR"], 2)
                rows.append(("name_change", a, rnd.choice(["2027-01-20", "2027-01-22", fx.DAY, ex.T]), dict(new_symbol=b, old_cusip=rnd.choice([ex.A, ex.B]), new_cusip=rnd.choice([ex.A, ex.B]))))
                if rnd.random() < 0.5:
                    rows.append((*rows[-1][:3], dict(rows[-1][3], old_cusip=rnd.choice([ex.A, ex.B, ex.C]))))
            rows.append(("forward_split", rnd.choice(names), rnd.choice(["2027-01-20", "2027-01-22", fx.DAY]), dict(cusip=rnd.choice([ex.A, ex.B]), old_rate=1, new_rate=2)))
            now, said = rnd.choice(names), set()
            for _ in range(4):
                self.feed.rows.clear()
                for n, (kind, symbol, day, more) in zip(rnd.sample(range(10, 10+len(rows)), len(rows)), rows):
                    self.add(kind, symbol, day, id=f"{n:08}-0000-4000-8000-000000000001", **more)
                try:
                    why, splits, got = self.ask(held={"CIK-1": place("AAA", now)}, ids={now: "CIK-1"})
                except ca.feeds.FeedError:
                    break
                said.add("withheld" if why else (str(splits), got["renamed"].get("CIK-1")))
            self.assertLess(len(said), 2, (seed, said))
            usable += bool(said-{"withheld"})
        self.assertGreater(usable, 50)


if __name__ == "__main__":
    unittest.main()
