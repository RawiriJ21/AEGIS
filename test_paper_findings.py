"""Thena's seven findings of 23 December 2026, kept as permanent tests, with the wider cases behind each one.

Each class starts with Thena's own check. Invented data only.
"""
from contextlib import closing
import copy
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import forward_paper as v1
import paper_inputs as pi
import paper_journal as pj
import paper_rules as rules
import stock_list
from paper_fakes import Market

MONTHS = rules._months()
FIRST, SECOND = MONTHS[:2]


def sample(day, count=501):
    w = v1.schedule(day)
    return [dict(id=str(i), symbol=Market.symbol(i), issuer=f"Issuer{i}", sector="Demo", kind="common", listed="2010-01-04",
                 raw={str(d): [10_000_000, 100] for d in w["liquid"]}, adjusted={str(w["start"]): 10_000_000, str(w["end"]): 10_000_000})
            for i in range(count)]


NOTICE = dict(kind="full-day halt", source="invented notice", published="2026-12-01T09:30:00-05:00")


class Absent:
    """A provider with nothing to say."""
    idle = ()

    def fetch(self, request, symbols):
        return {}


class Flat:
    def fetch(self, request, symbols):
        return {s: {request.first: (10_000_000, 10_000_000, 100)} for s in symbols}


class Case(unittest.TestCase):
    def setUp(self):
        for target in ("socket.socket", "feeds.download", "market.paper_credentials"):
            self.enterContext(patch(target, side_effect=AssertionError("offline only")))
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()/"AEGIS"
        self.now = v1.schedule(FIRST)["ready"]
        self.j = pj.Journal(self.root, lambda: self.now)
        self.market = Market(FIRST)

    def decided(self, day):
        """The history after an opening, with the next month decided."""
        h = []
        for d in (FIRST, day):
            t = v1.schedule(d)["ready"]
            h.append(rules.decide(h, d, sample(d, 500), source="invented", captured=t, now=t))
            if d != day:
                h.append(rules.execute(h, d, {str(i): 10_000_000 for i in range(500)}, {}, observed=rules.marks_window(v1.schedule(d))[0], source="invented"))
        return h

    def take(self, day, halts=None):
        self.now, self.market.today = v1.schedule(day)["ready"], day
        doc = dict(schema=1, source="invented", captured=self.now.isoformat(), rows=self.market.listings())
        return pj.take_decision(self.j, day, doc, self.market, halts)[0]

    def open(self, day, **more):
        w = v1.schedule(day)
        self.now, self.market.today = rules.marks_window(w)[0], w["opening"].date()
        return pj.take_opening(self.j, day, self.market, source="invented", **more)


class Payouts(Case):
    PRICES = {"0": dict(raw=[10_000_000, 13_500_000], split=[10_000_000, 13_500_000], all=[9_000_000, 13_500_000])}

    def actions(self, *events):
        return pi.actions_from(self.PRICES, {"0": list(events)}, {"0": date(2027, 1, 4)}, date(2027, 2, 1))

    def test_one_payout_cannot_be_credited_twice(self):
        event = dict(kind="dividend", ex="2027-01-12", ratio=[1, 1], into=None, cash=1_000_000, evidence="same invented record")
        self.assertEqual(self.actions(event)["0"]["cash"], 1_000_000)
        for copied in (event.copy(), dict(event, evidence="second source"), dict(event, cash=1_000_001), dict(event, ex="2027-01-13")):
            with self.subTest(copied=copied), self.assertRaisesRegex(ValueError, "twice"):
                self.actions(event, copied)


class DistinctPayouts(unittest.TestCase):
    """A regular and a special dividend can share a day. Nothing may be paid twice."""
    OLD, NEW = date(2027, 1, 4), date(2027, 2, 1)

    def cash(self, *changes):
        base = dict(kind="dividend", ex="2027-01-12", ratio=[1, 1], into=None, cash=1_000_000, evidence="regular notice", ref="D-1")
        return pi.compose("X", [{k: v for k, v in dict(base, **c).items() if v is not None or k == "into"} for c in changes], self.OLD, self.NEW)["cash"]

    def test_two_real_payouts_are_both_paid(self):
        special = dict(ref="D-2", evidence="special notice")
        self.assertEqual(self.cash({}, dict(special, cash=3_000_000)), 4_000_000)
        self.assertEqual(self.cash({}, special), 2_000_000)                                   # Equal amounts, but two records.
        self.assertEqual(self.cash({}, dict(special, ex="2027-01-14")), 2_000_000)
        self.assertEqual(self.cash(dict(special, cash=3_000_000), {}), 4_000_000)             # Order does not matter.

    def test_anything_that_may_be_one_payout_stops(self):
        for text, *events in (("twice", {}, {}), ("two versions", {}, dict(cash=1_500_000)), ("two versions", {}, dict(ex="2027-01-20")),
                              ("recorded twice", {}, dict(ref="D-2")),                        # Two references, one piece of evidence.
                              ("recorded twice", {}, dict(ref=None, evidence="special notice")), ("recorded twice", {}, dict(ref="D-2", ex="2027-01-14")),
                              ("blank", dict(ref=" "), {})):
            with self.subTest(text=text, events=events), self.assertRaisesRegex(ValueError, text):
                self.cash(*events)
        split = dict(kind="split", ex="2027-01-12", ratio=[2, 1], cash=0, into=None, evidence="split notice")
        with self.assertRaisesRegex(ValueError, "Only a dividend"):
            pi.compose("X", [dict(split, ref="S-1")], self.OLD, self.NEW)
        dividend = dict(kind="dividend", ex="2027-01-12", ratio=[1, 1], cash=1, into=None, evidence="regular notice", ref="D-1")
        with self.assertRaisesRegex(ValueError, "two events"):                                # Before or after the split is unknown.
            pi.compose("X", [split, dividend], self.OLD, self.NEW)


class Halts(Case):
    def test_only_written_evidence_can_settle_a_halt(self):
        rows = sample(FIRST)
        last = rows.pop()
        with self.assertRaisesRegex(ValueError, "could change the 500"):
            rules.rank(v1.schedule(FIRST), rows+pi.ranking_rows(FIRST, [last], Absent()))
        for bad in (None, False, True, 0, [], {}, ["notice"], b"notice", "", " \n", "A person wrote this", dict(NOTICE, source=" "),
                    dict(NOTICE, kind="volatility pause"), dict(NOTICE, more=1)):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "A halt needs"):
                pi.ranking_rows(FIRST, [last], Absent(), halts={last["symbol"]: {str(FIRST): bad}})
        with self.assertRaisesRegex(ValueError, "not listed"):
            pi.ranking_rows(FIRST, [last], Absent(), halts={"ZZZZ": {str(FIRST): NOTICE}})
        for empty in (None, {}, []):
            with self.subTest(empty=empty), self.assertRaisesRegex(ValueError, "no sessions"):
                pi.ranking_rows(FIRST, [last], Absent(), halts={last["symbol"]: empty})

    def test_a_notice_must_be_public_before_the_inputs_were_captured(self):
        ready = v1.schedule(FIRST)["ready"]
        for published, good in ((ready, True), (ready+timedelta(seconds=1), False), (ready.replace(tzinfo=None), False), (ready.date(), False)):
            with self.subTest(published=published):
                item = dict(NOTICE, published=published.isoformat())
                if good:
                    pi.notice(item, lambda: ready)
                else:
                    with self.assertRaises(ValueError):
                        pi.notice(item, lambda: ready)
        for bad in (None, 5, "soon"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                pi.notice(dict(NOTICE, published=bad), lambda: ready)

    def test_a_real_notice_settles_one_day_and_a_bad_one_stops_before_any_request(self):
        name, day = Market.symbol(9), v1.schedule(FIRST)["liquid"][3]
        self.market.halted[name] = {day}
        with self.assertRaisesRegex(ValueError, "A halt needs"):
            self.take(FIRST, {name: {str(day): "typed by hand"}})
        self.assertEqual(self.market.log, [])
        self.assertTrue(self.take(FIRST, {name: {str(day): NOTICE}}))
        trail = self.j.audit(self.j.records()[0]["digest"])
        self.assertEqual(trail["halts"], {name: {str(day): NOTICE}})

    def test_a_zero_day_without_a_reason_is_never_saved(self):
        """Someone who bypasses the first check still cannot save it with an audit trail."""
        self.take(FIRST)
        record, = self.j.records()
        trail = self.j.audit(record["digest"])
        with pj.snapshots.database(self.j.folder, False) as db:
            rows = pj.json.loads(pj.Journal._stored(db)[record["inputs"]])
        pj.check_audit([], record["event"], rows, trail)
        day = str(v1.schedule(FIRST)["liquid"][3])
        rows[9]["raw"][day] = [0, 0]
        name = rows[9]["symbol"]
        with self.assertRaisesRegex(ValueError, "does not lead"):
            pj.check_audit([], record["event"], rows, trail)
        pj.check_audit([], record["event"], rows, dict(trail, halts={name: {day: NOTICE}}))
        bar = dict(symbol=name, session=day, adjustment="raw", reason="no volume", bar={})
        pj.check_audit([], record["event"], rows, dict(trail, rejected=[bar]))
        for bad in (dict(trail, halts={name: {day: None}}), dict(trail, rejected=[dict(bar, reason="fractional volume")]),
                    dict(trail, rejected=[bar], refused=[name])):      # A refused symbol cannot have prices.
            with self.assertRaisesRegex(ValueError, "does not lead|A halt needs"):
                pj.check_audit([], record["event"], rows, bad)


class Dates(Case):
    def kind(self, checked, moment=None):
        t = moment or v1.schedule(FIRST)["ready"]
        row = dict(self.market.listings()[0], checked=checked)
        return pi.roster(dict(schema=1, source="invented", captured=t.isoformat(), rows=[row]), FIRST, t)[0]["kind"]

    def test_evidence_from_the_future_proves_nothing(self):
        # At the deadline it is 31 December in New York and 1 January in Auckland. A plain date means New York.
        self.assertEqual([self.kind(d) for d in ("2027-01-02", "2027-01-01", "2026-12-31")], ["unknown", "unknown", "common"])
        ready = v1.schedule(FIRST)["ready"]
        nz = ready.astimezone(rules.v1.NZ)
        self.assertEqual(str(nz.date()), "2027-01-01")
        self.assertEqual([self.kind((nz+timedelta(seconds=n)).isoformat()) for n in (-1, 0, 1)], ["common", "common", "unknown"])   # An exact time settles it.
        with self.assertRaisesRegex(ValueError, "offset"):
            self.kind("2027-01-01T10:00:00")

    def test_the_earlier_of_two_dates_is_kept(self):
        for a, b, want in (("2026-12-30", "2026-12-31", 0), ("2026-12-31T00:30:00+13:00", "2026-12-31", 0), ("2026-12-31T23:00:00-05:00", "2026-12-31", 1)):
            self.assertEqual((stock_list.older(a, b), stock_list.older(b, a)), ((a, b)[want],)*2)

    def test_age_and_future_limits_for_plain_dates(self):
        day = date(2026, 12, 31)
        for days, good in ((0, True), (100, True), (101, False), (-1, False)):
            self.assertEqual(stock_list.fresh(day-timedelta(days=days), day), good)
        self.assertFalse(stock_list.fresh(day, None))
        moment = datetime(2026, 12, 31, 22, tzinfo=timezone.utc)
        self.assertEqual([stock_list.fresh(day+timedelta(days=n), moment) for n in (0, 1, 2)], [True, False, False])
        self.assertFalse(stock_list.fresh(moment, day))                # An exact check time needs an exact list time.
        self.assertFalse(stock_list.fresh(moment-timedelta(days=101), moment))


class Tickers(Case):
    def test_two_securities_cannot_share_one_price(self):
        h = self.decided(SECOND)
        self.assertEqual(len(pi.opening_rows(SECOND, h, Flat())[0]), 500)
        self.assertEqual(len(pi.opening_rows(SECOND, h, Flat(), renamed={"0": "NEWA"})[0]), 500)
        for bad in ({"0": Market.symbol(1)}, {"0": "NEWA", "1": "NEWA"}):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "both point to"):
                pi.opening_rows(SECOND, h, Flat(), renamed=bad)
        swap = {"0": Market.symbol(1), "1": Market.symbol(0)}         # A real swap is still possible.
        self.assertEqual(len(pi.opening_rows(SECOND, h, Flat(), renamed=swap)[0]), 500)

    def test_a_saved_conflict_fails_the_check(self):
        self.take(FIRST)
        self.open(FIRST)
        self.take(SECOND)
        digest, _ = self.open(SECOND)
        records, trail = self.j.records(), self.j.audit(digest)
        with pj.snapshots.database(self.j.folder, False) as db:
            data = pj.json.loads(pj.Journal._stored(db)[records[-1]["inputs"]])
        past = [r["event"] for r in records[:-1]]
        pj.check_audit(past, records[-1]["event"], data, trail)
        a, b = sorted(data["opens"])[:2]
        with self.assertRaisesRegex(ValueError, "both point to"):
            pj.check_audit(past, records[-1]["event"], data, dict(trail, renamed={a: past[0]["symbols"][b]}))


class Notes(Case):
    def test_a_company_name_cannot_settle_the_security(self):
        note = dict(kind="common", listed=None, name="invented inc", checked=str(FIRST), id="CIK-123-COMMON", evidence="invented prior common shares")
        def settle(name, kind="unknown"):
            row = dict(symbol="XYZ", name=name, kind=kind, id="SYMBOL-XYZ")
            got, problems = stock_list.apply_notes([row], {"XYZ": note}, FIRST)
            return got[0]["kind"], len(problems)
        for name, kind in (("Class A Preferred Stock", "preferred"), ("Class A Preferred Stock", "unknown"), ("Warrants", "other"), ("Units", "unknown"),
                           ("American Depositary Shares", "depositary"), ("Ordinary Shares", "unknown"), ("Trust", "fund")):
            with self.subTest(name=name, kind=kind):
                self.assertEqual(settle("Invented Inc "+name, kind), ("unknown", 1))
        # Useful notes still work: an unclear name, or a plain name that hides a property trust.
        self.assertEqual(settle("Invented Inc Class A Shares"), ("common", 0))
        self.assertEqual(settle("Invented Inc Common Stock", kind="unknown"), ("common", 0))
        rows = lambda kind: [dict(symbol="XYZ", name="Invented Inc Common Stock", kind=kind, id="S")]
        self.assertEqual(stock_list.apply_notes(rows("unknown"), {"XYZ": dict(note, kind="reit")}, FIRST)[0][0]["kind"], "reit")
        # A note cannot quietly overturn a type the SEC list proved.
        self.assertEqual(stock_list.apply_notes(rows("common"), {"XYZ": dict(note, kind="reit")}, FIRST)[0][0]["kind"], "unknown")


class Comparisons(Case):
    def test_every_holding_without_a_comparison_has_a_reason(self):
        days = dict.fromkeys("ABCD", FIRST)
        actions = {"B": dict(into="B2"), "C": dict(into=None), "A": dict(into="A")}
        self.assertEqual(pi.unchecked(days, {"A": 1, "B": 1, "C": 1}, actions), {"B": "became B2", "C": "ended for cash", "D": "no opening price"})

    def test_a_missing_price_comparison_is_never_saved(self):
        self.take(FIRST)
        self.open(FIRST)
        self.take(SECOND)
        original = pi.opening_rows

        def incomplete(*args, **kwargs):
            opens, actions, audit = original(*args, **kwargs)
            del audit["prices"][next(iter(audit["prices"]))]
            return opens, actions, audit

        before = self.j.history()
        with patch.object(pi, "opening_rows", incomplete), self.assertRaisesRegex(ValueError, "does not lead"):
            self.open(SECOND)
        *same, tried = self.j.history()                                # Only the failed try is kept, never a rebalance.
        self.assertEqual((same, tried["kind"]), (before, "attempt"))
        digest, _ = self.open(SECOND)                                  # The complete trail is accepted.
        self.assertEqual(self.j.verify()["unaudited"], 0)
        # An old journal that already holds an incomplete trail fails too.
        records, trail = self.j.records(), self.j.audit(digest)
        with pj.snapshots.database(self.j.folder, False) as db:
            data = pj.json.loads(pj.Journal._stored(db)[records[-1]["inputs"]])
        past = [r["event"] for r in records[:-1]]
        short = copy.deepcopy(trail)
        short["prices"].popitem()
        with self.assertRaisesRegex(ValueError, "does not lead"):
            pj.check_audit(past, records[-1]["event"], data, short)


class Reviews(Case):
    FACTS = ("Still halted. The exchange has given no date.", "Invented exchange notice, read on the day")

    def setUp(self):
        super().setUp()
        for i, day in enumerate(MONTHS[:4]):
            self.now = v1.schedule(day)["ready"]
            if rules.overdue(self.j.history(), day):  # March. 86 days since 4 January.
                self.j.review("0", *self.FACTS)
            self.j.decide(day, sample(day, 500), source="invented", captured=self.now)
            self.now = rules.marks_window(v1.schedule(day))[0]
            self.j.execute(day, {str(k): 10_000_000 for k in range(int(i > 0), 500)}, {}, source="invented")

    def may(self):
        day = MONTHS[5]
        self.now = v1.schedule(day)["ready"]
        return self.j.decide(day, sample(day, 500), source="invented", captured=self.now)

    def skip_april(self):
        self.now = v1.schedule(MONTHS[4])["ready"]
        self.j.miss(MONTHS[4], "protected April input")
        self.now = v1.schedule(MONTHS[5])["ready"]

    def test_an_old_price_blocks_the_decision_until_it_is_reviewed(self):
        self.assertIn("decision is blocked until a review", " ".join(rules.report(self.j.history())["warnings"]))
        self.skip_april()
        with self.assertRaisesRegex(ValueError, "Write a review first"):
            self.may()
        for bad in (("0", "", self.FACTS[1]), ("0", self.FACTS[0], " "), ("0", None, self.FACTS[1]), ("0", self.FACTS[0], "seen"), ("1", *self.FACTS), ("zz", *self.FACTS)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.j.review(*bad)
        books = self.j.history()[-2]["books"]
        self.j.review("0", *self.FACTS)
        self.assertFalse(any("blocked until" in w for w in rules.report(self.j.history())["warnings"]))
        self.may()
        self.assertEqual([e for e in self.j.history() if e["kind"] == "rebalance"][-1]["books"], books)      # No value changed.
        self.assertEqual(self.j.verify()["records"], 12)
        with self.assertRaisesRegex(ValueError, "already decided"):
            self.j.review("0", *self.FACTS)

    def test_a_review_counts_for_one_decision_only(self):
        self.now += timedelta(hours=1)
        self.j.review("0", *self.FACTS)                                # Written for April, which is then skipped.
        self.skip_april()
        with self.assertRaisesRegex(ValueError, "Write a review first"):
            self.may()

    def test_missed_months_do_not_hide_the_age(self):
        h = self.j.history()[:4]                                       # Last rebalance 1 February. The price is from 4 January.
        self.assertEqual(rules.overdue(h, MONTHS[2]), {})               # 53 days at the February decision.
        for i in (2, 3):
            h.append(rules.miss(h, MONTHS[i], "deadline passed", v1.schedule(MONTHS[i])["opening"]))
            self.assertEqual(rules.overdue(h, MONTHS[i+1]), {"0": "2027-01-04"})   # 86 and 116 days.

    def test_a_removed_review_fails_the_check(self):
        self.skip_april()
        self.j.review("0", *self.FACTS)
        self.may()
        records = self.j.records()
        past = [r["event"] for r in records if r["event"]["kind"] != "review"]
        with self.assertRaisesRegex(ValueError, "Write a review first"):
            rules.decide(past[:-1], MONTHS[5], sample(MONTHS[5], 500), source="invented", captured=self.now, now=self.now)

    def test_a_review_is_not_counted_as_a_month(self):
        h = self.j.history()[:4]
        h.append(rules.review(h, "0", *self.FACTS, v1.schedule(MONTHS[2])["ready"]))
        self.assertEqual(rules.report(h)["gates"]["first_3"], "pending")
        t = v1.schedule(MONTHS[2])["ready"]
        h.append(rules.decide(h, MONTHS[2], sample(MONTHS[2], 500), source="invented", captured=t, now=t))
        h.append(rules.execute(h, MONTHS[2], {str(k): 10_000_000 for k in range(1, 500)}, {}, observed=rules.marks_window(v1.schedule(MONTHS[2]))[0], source="invented"))
        self.assertEqual(rules.report(h)["gates"]["first_3"], "met")

    def test_an_edited_review_fails_the_check(self):
        """The checksum is repaired, so only repeating the review can notice."""
        self.skip_april()
        self.j.review("0", *self.FACTS)
        record = self.j.records()[-1]
        record.pop("digest")
        record["event"]["last_price"] = "2027-04-01"
        payload = v1.encode(record)
        with closing(sqlite3.connect(self.j.path)) as db, db:
            db.execute("DROP TRIGGER events_update")
            db.execute("UPDATE events SET payload=?, digest=? WHERE seq=(SELECT max(seq) FROM events)", (payload, pj.sha256(payload.encode()).hexdigest()))
        with self.assertRaisesRegex(ValueError, "cannot be reproduced"):
            self.j.verify()


if __name__ == "__main__":
    unittest.main()
