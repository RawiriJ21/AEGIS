"""The consolidation corrections of 23 December 2026 to the paper test. Invented data only."""
from contextlib import redirect_stdout
import copy
from datetime import date, datetime, timedelta, timezone
from fractions import Fraction
from io import StringIO
import unittest

import forward_paper as v1
import identity_coverage as ic
import paper_inputs as pi
import paper_journal as pj
import paper_rules as rules
import stock_list as sl
from paper_fakes import Market
from test_paper_findings import Case, FIRST, MONTHS, SECOND, sample

W = v1.schedule(FIRST)
AS_OF = W["ready"]
FACTS = dict(ticker="XYZ", issuer="XYZ Inc", company_id="CIK-1", security_id="CIK-1-COMMON", share_class="COMMON", exchange="XNYS")
EVENT = lambda ex, cash=500_000, ref=None: dict(dict(ex=str(ex), kind="dividend", cash=cash, into=None, ratio=[1, 1], evidence="Invented filing"), **({"ref": ref} if ref else {}))


def listed(age, **change):
    return dict(dict(symbol="XYZ", issuer="XYZ Inc", id="CIK-1-COMMON", exchange="XNYS", kind="common", checked=str(FIRST-timedelta(days=age))), **change)


def proof(age, **change):
    return dict(dict(was=dict(FACTS), now=dict(FACTS), start=str(FIRST-timedelta(days=age)), end=str(FIRST),
                     published=AS_OF.isoformat(), source="Invented exchange and SEC records"), **change)


class Evidence(unittest.TestCase):
    """#42. Up to 100 days alone, 101 to 125 only with dated continuity, never after that."""
    def kind(self, age, item=None, **change):
        return pi.proven(listed(age, **change), AS_OF, FIRST, item)

    def test_every_boundary(self):
        for age, alone, with_proof in ((0, True, True), (100, True, True), (101, False, True), (125, False, True), (126, False, False)):
            with self.subTest(age=age):
                self.assertEqual(self.kind(age), "common" if alone else "unknown")
                self.assertEqual(self.kind(age, proof(age)), "common" if with_proof else "unknown")

    def test_each_fact_must_stay_the_same_and_match_the_listing(self):
        for fact in sl.SAME:
            other = dict(FACTS, **{fact: "Else"})
            for item, text in ((proof(110, was=other), "changed since the type evidence: "+fact), (proof(110, now=other), "changed"),
                               (proof(110, was={k: v for k, v in FACTS.items() if k != fact}), "on both dates"), (proof(110, now=dict(FACTS, **{fact: ""})), "on both dates")):
                with self.subTest(fact=fact, text=text):
                    self.assertIn(text, sl.supported(listed(110), FIRST, AS_OF, item))
                    self.assertEqual(self.kind(110, item), "unknown")
            if fact != "share_class":  # The listing has no field for the class. Its ID carries it.
                self.assertIn("does not match the listing", sl.supported(listed(110), FIRST, AS_OF, proof(110, was=other, now=other)))

    def test_the_two_dates_must_cover_the_whole_gap(self):
        late = proof(109)                                              # Starts a day after the evidence.
        early = proof(110, end=str(FIRST-timedelta(days=1)))           # Stops a day before the decision.
        after = proof(110, end=str(FIRST+timedelta(days=1)))           # Describes a day that had not happened.
        future = proof(110, published=(AS_OF+timedelta(seconds=1)).isoformat())
        for item in (late, early, after, future, proof(110, published=str(FIRST)), proof(110, start="soon"), proof(110, source=" "), dict(proof(110), extra=1), "same", {}):
            with self.subTest(item=item):
                self.assertEqual(self.kind(110, item), "unknown")
        self.assertEqual(self.kind(110, proof(115)), "common")         # Starting earlier than the evidence is fine.

    def test_a_proof_never_rescues_a_share_known_only_by_its_symbol(self):
        now = dict(FACTS, security_id="SYMBOL-XYZ", company_id="SYMBOL")
        self.assertEqual(self.kind(110, proof(110, was=now, now=now), id="SYMBOL-XYZ"), "unknown")

    def test_a_roster_uses_the_proof_for_its_own_symbol_only(self):
        rows = Market(FIRST).listings()
        rows[0]["checked"] = rows[1]["checked"] = str(FIRST-timedelta(days=110))
        facts = dict(ticker=rows[0]["symbol"], issuer=rows[0]["issuer"], company_id="ID0000", security_id=rows[0]["id"], share_class="COMMON", exchange="XNYS")
        doc = dict(schema=1, source="invented", captured=AS_OF.isoformat(), rows=rows, continuity={rows[0]["symbol"]: proof(110, was=facts, now=facts)})
        self.assertEqual([r["kind"] for r in pi.roster(doc, FIRST, AS_OF)[:3]], ["common", "unknown", "common"])
        with self.assertRaisesRegex(ValueError, "not listed"):
            pi.roster(dict(doc, continuity={"NOPE": {}}), FIRST, AS_OF)


class Tries(Case):
    """#42. "Withheld" needs a failed try on the record. Everything else after a decision is a choice, and says so."""
    def broken(self):
        self.take(FIRST)
        self.now, self.market.today = rules.marks_window(W)[0], W["opening"].date()
        def down(*_):
            raise ValueError("Invented outage")

        self.market.edit = down
        with self.assertRaisesRegex(ValueError, "Invented outage"):
            pj.take_opening(self.j, FIRST, self.market, source="invented")
        self.market.edit = None

    def test_no_try_means_the_miss_is_a_choice(self):
        self.take(FIRST)
        self.now = rules.marks_window(W)[1]+timedelta(seconds=1)
        for reason in (rules.WITHHELD, "deadline passed", "inputs incomplete"):
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, "Expected one of|No failed attempt"):
                self.j.miss(FIRST, reason)
        self.j.miss(FIRST, rules.DISCRETIONARY)
        doc = rules.report(self.j.history())
        self.assertEqual((doc["discretionary"], doc["missed"][0]["decided"], doc["missed"][0]["attempts"]), (1, True, 0))
        self.assertTrue(any("1 discretionary" in w for w in doc["warnings"]))
        with redirect_stdout(StringIO()) as out:
            rules.terminal(self.j.history())
        self.assertIn("DISCRETIONARY MISS", out.getvalue())
        self.assertIn("opening prices never requested", out.getvalue())
        self.assertEqual(self.j.verify()["records"], 2)

    def test_a_failed_try_is_kept_and_allows_withheld(self):
        self.broken()
        tried = self.j.history()[-1]
        self.assertEqual((tried["kind"], tried["error"], tried["requests"]), ("attempt", "ValueError: Invented outage", 1))
        with self.assertRaisesRegex(ValueError, "still be completed"):
            self.j.miss(FIRST, rules.WITHHELD)
        self.now = rules.marks_window(W)[1]+timedelta(seconds=1)
        self.j.miss(FIRST, rules.WITHHELD)
        doc = rules.report(self.j.history())
        self.assertEqual((doc["discretionary"], doc["missed"][0]["attempts"], len(doc["attempts"])), (0, 1, 1))
        self.assertEqual(self.j.verify()["records"], 3)

    def test_a_failed_try_does_not_end_the_month_or_change_it(self):
        self.broken()
        self.open(FIRST)
        self.assertEqual([e["kind"] for e in self.j.history()], ["decision", "attempt", "rebalance"])
        clean = [e for e in self.j.history() if e["kind"] != "attempt"]
        self.assertEqual(rules.report(clean)["books"], rules.report(self.j.history())["books"])
        with self.assertRaisesRegex(ValueError, "No frozen decision|next month"):
            self.j.attempt(FIRST, "late", 1, self.now)

    def test_a_choice_can_still_be_logged_after_a_failed_try(self):
        self.broken()
        self.now = rules.marks_window(W)[1]+timedelta(seconds=1)
        self.j.miss(FIRST, rules.DISCRETIONARY)
        m, = rules.report(self.j.history())["missed"]
        self.assertEqual((m["discretionary"], m["attempts"]), (True, 1))

    def test_a_try_from_another_month_does_not_count(self):
        self.broken()
        self.open(FIRST)
        self.take(SECOND)
        self.now = rules.marks_window(v1.schedule(SECOND))[1]+timedelta(seconds=1)
        with self.assertRaisesRegex(ValueError, "No failed attempt"):
            self.j.miss(SECOND, rules.WITHHELD)

    def test_a_refusal_before_any_request_is_not_a_try(self):
        self.take(FIRST)
        self.now = rules.marks_window(W)[0]-timedelta(seconds=1)
        with self.assertRaisesRegex(ValueError, "No request was made"):
            pj.take_opening(self.j, FIRST, self.market, source="invented")
        self.assertEqual(len(self.j.records()), 1)
        first = rules.marks_window(W)[0]
        for error, requests, started in ((" ", 1, first), ("x", 0, first), ("x", True, first), ("x", 1, first-timedelta(seconds=1)), ("x", 1, first+timedelta(days=1))):
            self.now = first
            with self.subTest(requests=requests), self.assertRaises(ValueError):
                self.j.attempt(FIRST, error, requests, started)

    def test_a_month_without_a_decision_can_be_skipped_by_choice_and_is_counted(self):
        e = rules.miss([], FIRST, rules.DISCRETIONARY, W["opening"])
        self.assertEqual((e["discretionary"], e["decided"]), (True, False))
        self.assertFalse(rules.miss([], FIRST, "deadline passed", W["opening"])["discretionary"])


class Age(unittest.TestCase):
    """#45. 60 days, counted to the decision date."""
    def test_sixty_days_to_the_decision(self):
        h = []
        for d in MONTHS[:2]:
            t = v1.schedule(d)["ready"]
            h.append(rules.decide(h, d, sample(d, 500), source="invented", captured=t, now=t))
            h.append(rules.execute(h, d, {str(k): 10_000_000 for k in range(int(d != FIRST), 500)}, {}, observed=rules.marks_window(v1.schedule(d))[0], source="invented"))
        for age, blocked in ((60, False), (61, True)):
            h[-1]["marked"]["0"] = str(MONTHS[2]-timedelta(days=age))
            self.assertEqual(bool(rules.overdue(h, MONTHS[2])), blocked)
        # The old rule counted to the rebalance before it, four weeks earlier, and would have let 61 days through.
        self.assertLess((v1.schedule(MONTHS[1])["opening"].date()-date.fromisoformat(h[-1]["marked"]["0"])).days, 60)


class References(Case):
    """#54. A payout reference is counted once in the life of the test."""
    def test_the_same_reference_in_a_later_month_is_refused(self):
        h = [dict(kind="rebalance", session="2027-02-01", carried=[], actions={"A": dict(refs={"D-1": "2027-01-20"})})]
        used = rules.counted(h)
        self.assertEqual(used, {"D-1": ("A", "2027-01-20", "2027-02-01")})
        days, opening = {"A": date(2027, 2, 1), "B": date(2027, 2, 1)}, date(2027, 3, 1)
        for key, item in (("A", EVENT("2027-02-10", ref="D-1")), ("A", EVENT("2027-02-19", 700_000, "D-1")), ("B", EVENT("2027-02-10", ref="D-1"))):
            with self.subTest(item=item, key=key), self.assertRaisesRegex(ValueError, "already counted for A on 2027-02-01"):
                pi.actions_from({}, {key: [item]}, days, opening, {}, used)
        fine = pi.actions_from({}, {"A": [EVENT("2027-02-10", ref="D-2")]}, days, opening, {}, used)
        self.assertEqual((fine["A"]["cash"], fine["A"]["refs"]), (500_000, {"D-2": "2027-02-10"}))

    def test_a_holding_still_waiting_enters_its_payout_again(self):
        h = [dict(kind="rebalance", session="2027-02-01", carried=["A"], actions={"A": dict(refs={"D-1": "2027-01-20"})})]
        self.assertEqual(rules.counted(h), {})                            # Nothing was added yet, so nothing is counted twice.

    def test_the_journal_refuses_it_in_a_later_month(self):
        self.take(FIRST)
        self.open(FIRST)
        one, two = [k for k, _ in self.j.history()[0]["ranking"][:2]]
        names = self.j.history()[0]["symbols"]
        for month, key, ex in ((SECOND, one, date(2027, 1, 20)), (MONTHS[2], two, date(2027, 2, 10))):
            self.market.dividends[names[key]] = (ex, Fraction(1, 100))
            self.take(month)
            events = {key: [dict(e, ref="D-1") for e in self.market.events(names[key])]}
            self.now, self.market.today = rules.marks_window(v1.schedule(month))[0], v1.schedule(month)["opening"].date()
            events = {key: [dict(e, ref="D-1") for e in self.market.events(names[key])]}
            if key == one:
                self.open(month, events=events)
                self.assertEqual(self.j.history()[-1]["actions"][one]["refs"], {"D-1": "2027-01-20"})
                continue
            with self.assertRaisesRegex(ValueError, "already counted"):
                self.open(month, events=events)
            self.open(month, events={key: [dict(events[key][0], ref="D-2")]})
        self.assertEqual(sorted(rules.counted(self.j.history())), ["D-1", "D-2"])
        # The rules refuse it too, if someone skips the price checks.
        h = self.j.history()
        late = dict(h[-1]["actions"], **{two: dict(h[-1]["actions"][two], refs={"D-1": "2027-02-10"})})
        with self.assertRaisesRegex(ValueError, "already counted in an earlier month"):
            rules.execute(h[:-1], MONTHS[2], {k: 10_000_000 for k in h[-1]["marks"]}, late, observed=self.now, source="invented")
        self.j.verify()


class Identity(unittest.TestCase):
    """#55. Strictly before the bell, and one history for one ticker."""
    def test_the_bell_itself_is_too_late(self):
        w, rows, records, _ = ic.example()
        ic.coverage(w, rows, records, w["opening"]-timedelta(microseconds=1))
        for bad in (w["opening"], w["opening"].astimezone(timezone.utc), datetime(2026, 12, 31, 17)):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "before the opening"):
                ic.coverage(w, rows, records, bad)

    def test_two_spellings_need_one_history(self):
        a, b = date(2026, 3, 2), date(2026, 3, 3)
        path = {a: ic.plain("X.A"), b: ic.plain("X.A")}
        same = {a: 5, b: 6}
        self.assertEqual(ic.follow({"X.A": same, "X-A": dict(same)}, path), same)
        for other in ({a: 5, b: 7}, {a: 5}, {}):
            for pair in ({"X.A": same, "X-A": other}, {"X-A": other, "X.A": same}):
                with self.subTest(other=other), self.assertRaisesRegex(ValueError, "same ticker with different price histories"):
                    ic.follow(pair, path)


class Newer(unittest.TestCase):
    """T8. The paper value keeps the last genuine rebalance price. A later close sits beside it."""
    def setUp(self):
        self.h = []
        for d in MONTHS[:2]:
            t = v1.schedule(d)["ready"]
            self.h.append(rules.decide(self.h, d, sample(d, 500), source="invented", captured=t, now=t))
            self.h.append(rules.execute(self.h, d, {str(k): 10_000_000 for k in range(int(d != FIRST), 500)}, {}, observed=rules.marks_window(v1.schedule(d))[0], source="invented"))
        self.through = date(2027, 2, 12)

    def test_it_is_shown_and_changes_nothing(self):
        before = copy.deepcopy(self.h)
        doc = rules.report(self.h)
        row, = rules.newer_closes(self.h, {"0": (date(2027, 2, 12), 4_000_000)}, self.through)
        self.assertEqual((row["paper_price"], row["paper_date"], row["newer_price"], row["newer_date"]), (10_000_000, "2027-01-04", 4_000_000, "2027-02-12"))
        self.assertAlmostEqual(row["move"], -.6)
        weight = doc["carried"][0]["weight"]
        for book in ("momentum", "benchmark"):
            self.assertAlmostEqual(row["effect"][f"{book}.{rules.MAIN}"], -.6*weight[book])
        self.assertEqual((self.h, rules.report(self.h)), (before, doc))
        self.assertIsNotNone(doc["difference_if_worthless"])           # The zero-value case is still there.
        with redirect_stdout(StringIO()) as out:
            rules.terminal(self.h, newer=[row])
        self.assertIn("Newer close, not used", out.getvalue())
        self.assertIn("-60.0%", out.getvalue())

    def test_what_is_refused_or_left_open(self):
        for key, item in (("0", (date(2027, 2, 16), 1)), ("0", (date(2027, 1, 4), 1)), ("0", (date(2027, 2, 6), 1)), ("0", (date(2027, 2, 12), 0)), ("1", (date(2027, 2, 12), 1))):
            with self.subTest(item=item), self.assertRaises(ValueError):
                rules.newer_closes(self.h, {key: item}, self.through)
        row, = rules.newer_closes(self.h, {}, self.through)
        self.assertEqual((row["newer_price"], row["note"]), (None, "no newer close given"))
        self.assertEqual(rules.newer_closes([], {}, self.through), [])

    def test_a_waiting_company_event_has_no_comparison(self):
        self.h[-1]["actions"]["0"] = dict(into="NEW", ratio=[1, 2], cash=0, evidence="invented")
        row, = rules.newer_closes(self.h, {"0": (date(2027, 2, 12), 4_000_000)}, self.through)
        self.assertIsNone(row["move"])
        self.assertIn("not comparable", row["note"])


if __name__ == "__main__":
    unittest.main()
