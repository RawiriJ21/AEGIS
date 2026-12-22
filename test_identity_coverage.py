"""Identity coverage. Every company, number and ticker is invented."""
from collections import Counter
from contextlib import redirect_stdout
from datetime import date, datetime, timedelta, timezone
from io import StringIO
import json
import unittest
from unittest.mock import patch

import forward_paper as v1
import identity_coverage as ic
import paper_rules as rules

NOW = datetime(2026, 12, 31, 22, tzinfo=timezone.utc)   # 17:00 in New York.
A = dict(security="CIK-1-COMMON-A", issuer="CIK-1", symbol="DUO.A", exchange="XNYS", name="Duo Corp.", first="2015-01-02", last=None,
         available="2026-12-01T09:00:00-05:00", source="invented record")


def read(*changes):
    return ic.read(dict(schema=ic.SCHEMA, records=[dict(A, **c) for c in changes]))


def listing(symbol="DUO.A", issuer="Duo Inc", **change):
    return dict(dict(id="SYMBOL-"+symbol, symbol=symbol, issuer=issuer), **change)


def resolve(row, *changes, now=NOW):
    return ic.resolve(row, *ic.known(read(*changes), now), now)


class Offline(unittest.TestCase):
    def setUp(self):
        for target in ("socket.socket", "feeds.download"):
            self.enterContext(patch(target, side_effect=AssertionError("offline only")))


class Records(Offline):
    def test_one_bad_record_refuses_the_file(self):
        self.assertEqual(read({})[0].first, date(2015, 1, 2))
        for bad in (dict(security="duo"), dict(security=1), dict(issuer="Duo"), dict(issuer=""), dict(symbol=" "), dict(exchange=""), dict(name=" Duo"), dict(source=""),
                    dict(first="soon"), dict(first=None), dict(last="2014-01-01"), dict(last=""), dict(available="2026-12-01T09:00:00"), dict(available=None), dict(more=1)):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "Nothing was used"):
                read({}, bad)
        for doc in ({}, [], None, dict(schema="other", records=[A]), dict(schema=ic.SCHEMA, records=[]), dict(schema=ic.SCHEMA, records=[A], more=1)):
            with self.subTest(doc=doc), self.assertRaisesRegex(ValueError, "Nothing was used"):
                ic.read(doc)

    def test_only_what_was_public_is_used(self):
        t = datetime(2026, 12, 31, 22, tzinfo=timezone.utc)
        row = listing()
        self.assertEqual(resolve(row, dict(available=t.isoformat()))[0], "resolved")
        self.assertEqual(resolve(row, dict(available="2027-01-01T11:00:01+13:00"))[0], "missing")     # One second later, on Auckland's next day.
        self.assertEqual(resolve(row, dict(available="2027-01-01T11:00:00+13:00"))[0], "resolved")    # The same instant as t.

    def test_a_later_version_replaces_an_earlier_one(self):
        ended = dict(last="2026-12-15", available="2026-12-16T09:00:00-05:00")
        for order in (({}, ended), (ended, {})):
            self.assertEqual(resolve(listing(), *order)[:2], ("stale", "the last record for this ticker ended on 2026-12-15"))
        before = datetime(2026, 12, 10, 22, tzinfo=timezone.utc)
        self.assertEqual(resolve(listing(), {}, ended, now=before)[0], "resolved")                    # Not yet public.
        self.assertEqual(resolve(listing(), {}, dict(last="2027-06-30"))[0], "ambiguous")             # Two versions at one time.
        self.assertEqual(resolve(listing(), {}, dict(source="another copy"))[0], "resolved")


class Resolving(Offline):
    def test_two_classes_of_one_company(self):
        b = dict(security="CIK-1-COMMON-B", symbol="DUO.B")
        got = [resolve(listing(s), {}, b)[2] for s in ("DUO.A", "DUO.B")]
        self.assertEqual([(r.security, r.issuer) for r in got], [("CIK-1-COMMON-A", "CIK-1"), ("CIK-1-COMMON-B", "CIK-1")])

    def test_punctuation_is_not_a_difference(self):
        for theirs in ("DUO-A", "DUO/A", "DUO A", "duo.a"):
            for ours in ("DUO.A", "DUO-A"):
                self.assertEqual(resolve(listing(ours), dict(symbol=theirs))[0], "resolved")
        self.assertEqual(resolve(listing("DUOA"), {})[0], "missing")                                  # A different ticker, not a spelling.

    def test_each_doubt_keeps_its_reason(self):
        other = dict(security="CIK-2-COMMON", issuer="CIK-2", name="Else Inc")
        for want, text, row, *records in (
                ("missing", "no record", listing("NONE"), {}),
                ("missing", "starts later", listing(), dict(first="2027-01-04")),
                ("missing", "names no company", listing(), dict(issuer=None)),
                ("stale", "ended on 2026-12-30", listing(), dict(last="2026-12-30")),
                ("stale", "more than 100 days", listing(), dict(available="2026-09-21T09:00:00-04:00")),
                ("ambiguous", "2 shares claim", listing(), {}, other),
                ("ambiguous", "names differ", listing(issuer="Duo Holdings Inc"), {}),                # Similar is not the same.
                ("ambiguous", "names differ", listing(issuer="Inc"), dict(name="Corp.")),
                ("ambiguous", "the listing says CIK-9", listing(id="CIK-9-COMMON"), {}),
                ("ambiguous", "trades on XNAS", listing(exchange="XNAS"), {}),
                ("ambiguous", "contradict", listing(), {}, dict(symbol="OLD", first="2014-01-02", last="2015-01-01", issuer="CIK-3")),
                ("ambiguous", "contradict", listing(), {}, dict(symbol="TWO"))):                      # One share, two tickers at once.
            with self.subTest(text=text):
                status, why, record = resolve(row, *records)
                self.assertEqual((status, record), (want, None))
                self.assertIn(text, why)
        for row, record in ((listing(), dict(last="2026-12-31")), (listing(), dict(first="2026-12-31")), (listing(exchange="XNYS"), {}),
                            (listing(id="CIK-1-COMMON-A"), {}), (listing(), dict(available="2026-09-22T09:00:00-04:00"))):
            self.assertEqual(resolve(row, record)[0], "resolved")


class History(Offline):
    DAYS = [date(2026, 3, 2)+timedelta(days=n) for n in range(5)]

    def test_a_rename_keeps_its_history_and_a_reused_ticker_inherits_nothing(self):
        records = read(dict(symbol="OLD", last="2026-03-03"), dict(symbol="NEW", first="2026-03-04"),
                       dict(security="CIK-2-COMMON", issuer="CIK-2", symbol="OLD", first="2026-03-05"))
        prices = {"OLD": dict(zip(self.DAYS, (10, 11, 11, 90, 95))), "NEW": dict(zip(self.DAYS, (1, 1, 12, 13, 14)))}
        path = ic.tickers(records, "CIK-1-COMMON-A", self.DAYS, NOW)
        self.assertEqual(list(path.values()), ["OLD", "OLD", "NEW", "NEW", "NEW"])
        self.assertEqual(list(ic.follow(prices, path).values()), [10, 11, 12, 13, 14])
        second = ic.follow(prices, ic.tickers(records, "CIK-2-COMMON", self.DAYS, NOW))
        self.assertEqual(second, {self.DAYS[3]: 90, self.DAYS[4]: 95})                                # Nothing from the first owner.

    def test_uncovered_and_unpriced_days_stay_missing(self):
        records = read(dict(symbol="OLD", last="2026-03-02"), dict(symbol="NEW", first="2026-03-04"))
        path = ic.tickers(records, "CIK-1-COMMON-A", self.DAYS, NOW)
        self.assertNotIn(self.DAYS[1], path)
        self.assertEqual(ic.follow({"OLD": {self.DAYS[0]: 5, self.DAYS[1]: 6}}, path), {self.DAYS[0]: 5})
        self.assertEqual(ic.tickers(records, "CIK-7-COMMON", self.DAYS, NOW), {})
        with self.assertRaisesRegex(ValueError, "contradict"):
            ic.tickers(read({}, dict(symbol="TWO")), "CIK-1-COMMON-A", self.DAYS, NOW)


class Coverage(Offline):
    def setUp(self):
        super().setUp()
        self.w, self.rows, self.records, self.now = ic.example()

    def test_every_listing_is_counted_once_and_kept(self):
        doc, ready = ic.coverage(self.w, self.rows, self.records, self.now)
        self.assertEqual([e["row"] for e in doc["entries"]], self.rows)
        self.assertEqual((sum(doc["counts"].values()), len(ready)), (520, 520))
        self.assertEqual(doc["counts"], dict(resolved=513, ambiguous=1, stale=2, missing=3, excluded=1))
        self.assertEqual([e["symbol"] for e in doc["entries"] if e["changes_rank"]], ["AAC", "AAD", "AAE", "AAF", "AAH", "AAI"])
        self.assertEqual([e["symbol"] for e in doc["entries"] if e["without_limit"]], ["AAI"])        # No prices, so never small.
        self.assertFalse(doc["entries"][519]["changes_rank"])                                         # Unidentified, but far too small.
        self.assertIn("6 unresolved listings", doc["blocked"])

    def clean(self, *drop):
        """Only the first 510 listings and complete records, less any unwanted ones."""
        day = date(2010, 1, 4)
        rows = [dict(r, kind="common", raw=self.rows[9]["raw"], adjusted=self.rows[9]["adjusted"]) for r in self.rows[:510]]
        records = [ic.Record(f"CIK-{9000000+i}-COMMON", f"CIK-{9000000+i}", r["symbol"], "XNAS", r["issuer"], day, None, self.now, "invented") for i, r in enumerate(rows)]
        return rows, [r for i, r in enumerate(records) if i not in drop]

    def test_an_unresolved_name_at_the_cutoff_blocks_the_ranking(self):
        rows, records = self.clean()
        doc, ready = ic.coverage(self.w, rows, records, self.now)
        self.assertEqual((doc["ranked"], doc["blocked"], doc["counts"]["resolved"]), (500, None, 510))
        self.assertEqual(len(rules.rank(self.w, ready)[0]), 500)
        rows, records = self.clean(509)                                                               # Every size is equal, so this is a tie.
        doc, ready = ic.coverage(self.w, rows, records, self.now)
        self.assertEqual((doc["ranked"], [e["symbol"] for e in doc["entries"] if e["changes_rank"]]), (0, [rows[509]["symbol"]]))
        with self.assertRaisesRegex(ValueError, "could change the 500"):
            rules.rank(self.w, ready)
        smaller = {d: [p, q-1] for d, (p, q) in rows[509]["raw"].items()}
        self.assertEqual(ic.coverage(self.w, rows[:509]+[dict(rows[509], raw=smaller)], records, self.now)[0]["ranked"], 500)

    def test_two_classes_rank_apart_under_one_company(self):
        rows, records = self.clean()
        records[1] = records[1]._replace(security="CIK-9000000-COMMON-B", issuer="CIK-9000000", name="Invented 0 Company")
        rows[1]["issuer"] = "Invented 0 Inc"
        doc, ready = ic.coverage(self.w, rows, records, self.now)
        self.assertEqual((doc["ranked"], ready[0]["issuer"] == ready[1]["issuer"], ready[0]["id"] == ready[1]["id"]), (500, True, False))
        self.assertEqual(max(Counter(r["issuer"] for r in ready).values()), 2)

    def test_two_spellings_of_one_ticker_are_both_refused(self):
        rows, records = self.clean()
        rows[0]["symbol"], rows[1]["symbol"], records[0] = "DUO.A", "DUO-A", records[0]._replace(symbol="DUO.A")
        for row in rows[:2]:                                          # Alone, either one would resolve.
            row.update(id="SYMBOL-"+row["symbol"], issuer=rows[0]["issuer"])
        self.assertEqual(ic.resolve(rows[1], *ic.known(records, self.now), self.now)[0], "resolved")
        entries = ic.coverage(self.w, rows, records, self.now)[0]["entries"]
        self.assertEqual([e["status"] for e in entries[:3]], ["ambiguous", "ambiguous", "resolved"])

    def test_the_time_must_come_before_the_opening(self):
        for bad in (None, self.w["opening"]+timedelta(seconds=1), date(2026, 12, 31)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                ic.coverage(self.w, self.rows, self.records, bad)
        with self.assertRaises(ValueError):
            ic.known(self.records, datetime(2026, 12, 31))

    def test_command(self):
        out = StringIO()
        with redirect_stdout(out):
            self.assertEqual(ic.main(["--demo"]), 1)
        text = out.getvalue()
        for part in ("INVENTED", "BLOCKED", "each counted once", "cannot be called small"):
            self.assertIn(part, text)
        out = StringIO()
        with redirect_stdout(out):
            ic.main(["--demo", "--format", "json"])
        self.assertEqual(json.loads(out.getvalue())["listings"], 520)


if __name__ == "__main__":
    unittest.main()
