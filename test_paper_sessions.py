"""Days without a regular session, and the time a day's volume is final. Invented prices only.

The dates below were worked out by hand from the exchange calendar, not taken from the code being tested.
"""
from contextlib import redirect_stdout
from datetime import date, datetime, timedelta, timezone
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import feeds
import forward_paper as v1
import paper_inputs as pi
import paper_journal as pj
import paper_rules as rules
from paper_fakes import Market
import sessions

DEC, JAN, FEB, MAR = rules._months()[:4]
W = v1.schedule(DEC)
UTC = timezone.utc


def bar(stamp, price=10, volume=1000, **more):
    return dict(dict(t=stamp, o=price, h=price+1, l=price-1, c=price, v=volume), **more)


def ask(bars, first="2026-12-04", last="2026-12-08", kind="raw", pages=None):
    """One request for the invented share AAA. Returns the prices kept and the reader."""
    answers = list(pages or [bars])
    request = pi.Request(kind, date.fromisoformat(first), date.fromisoformat(last))

    def send(request, symbols, token):
        page = answers.pop(0)
        return json.dumps(dict(bars=dict(AAA=page), next_page_token="more" if answers else None)).encode()
    late = datetime(2028, 1, 1, tzinfo=UTC)
    reader = pi.Reader((request,), send, late, lambda: late)
    return reader.fetch(request, ["AAA"]).get("AAA", {}), reader


FRI, SUN, MON, TUE = (f"2026-12-0{d}T00:00:00-05:00" for d in (4, 6, 7, 8))
GOOD = [bar(FRI, 10), bar(MON, 11), bar(TUE, 12)]


class Apart(unittest.TestCase):
    def test_a_sunday_bar_is_set_aside_and_changes_nothing_else(self):
        plain, _ = ask(GOOD)
        got, reader = ask([GOOD[0], bar(SUN, 99, 777), *GOOD[1:]])
        self.assertEqual(got, plain)
        self.assertEqual([(d.isoformat(), v) for d, v in got.items()], [("2026-12-04", (10_000_000, 10_000_000, 1000)), ("2026-12-07", (11_000_000, 11_000_000, 1000)), ("2026-12-08", (12_000_000, 12_000_000, 1000))])
        self.assertEqual(reader.outside, [dict(symbol="AAA", date="2026-12-06", day="Sunday", expected=True, adjustment="raw", bar=dict(o="99", h="100", l="98", c="99", v="777"))])
        self.assertEqual((reader.rejected, reader.facts()["outside"]), ([], reader.outside))
        self.assertEqual(pi.set_aside(reader.outside), [("2026-12-06", "Sunday", True, 1, 1)])

    def test_each_kind_of_day_without_a_session(self):
        cases = {   # date: (first session asked for, last one, name, whether an evening session starts on it)
            "2026-11-26": ("2026-11-25", "2026-11-27", "holiday", False),    # Thanksgiving, but before evening trading began.
            "2026-11-29": ("2026-11-27", "2026-11-30", "Sunday", False),
            "2026-12-12": ("2026-12-11", "2026-12-14", "Saturday", False),   # Nothing trades on a Friday evening.
            "2026-12-13": ("2026-12-11", "2026-12-14", "Sunday", True),
            "2026-12-25": ("2026-12-24", "2026-12-28", "holiday", False),    # Christmas on a Friday. The next evening is Sunday's.
            "2026-12-27": ("2026-12-24", "2026-12-28", "Sunday", True),
            "2027-01-01": ("2026-12-31", "2027-01-04", "holiday", False),
            "2027-01-17": ("2027-01-15", "2027-01-19", "Sunday", False),     # Monday is a holiday.
            "2027-01-18": ("2027-01-15", "2027-01-19", "holiday", True),     # The evening of the holiday belongs to Tuesday.
            "2027-11-25": ("2027-11-24", "2027-11-26", "holiday", True)}
        for day, (first, last, name, expected) in cases.items():
            with self.subTest(day):
                got, reader = ask([bar(f"{first}T00:00:00-05:00"), bar(f"{day}T00:00:00-05:00", 50), bar(f"{last}T00:00:00-05:00")], first, last)
                self.assertEqual([str(d) for d in got], [first, last])
                self.assertEqual([(b["date"], b["day"], b["expected"]) for b in reader.outside], [(day, name, expected)])

    def test_midnight_is_new_yorks_also_when_the_clocks_change(self):
        for day, first, last, good, bad in (("2026-11-01", "2026-10-30", "2026-11-02", "T04:00:00Z", "T05:00:00Z"),    # Clocks go back that Sunday, at 2 am.
                                            ("2027-03-14", "2027-03-12", "2027-03-15", "T05:00:00Z", "T04:00:00Z")):   # And forward.
            with self.subTest(day):
                self.assertEqual([b["date"] for b in ask([bar(day+good)], first, last)[1].outside], [day])
                with self.assertRaisesRegex(feeds.FeedError, "Invalid price response"):
                    ask([bar(day+bad)], first, last)
        # The Monday after each change has another offset than the Friday before it. Both are read.
        self.assertEqual(len(ask([bar("2026-10-30T04:00:00Z"), bar("2026-11-02T05:00:00Z")], "2026-10-30", "2026-11-02")[0]), 2)
        self.assertEqual(len(ask([bar("2027-03-12T05:00:00Z"), bar("2027-03-15T04:00:00Z")], "2027-03-12", "2027-03-15")[0]), 2)

    def test_early_closes_are_ordinary_sessions(self):
        for day in ("2026-11-27", "2026-12-24"):
            got, reader = ask([bar(f"{day}T00:00:00-05:00", 20)], day, day)
            self.assertEqual((got[date.fromisoformat(day)][0], reader.outside), (20_000_000, []))

    def test_a_missing_session_stays_missing(self):
        """A Sunday bar beside a gap is not that session, however tempting."""
        got, reader = ask([GOOD[0], bar(SUN), GOOD[2]])
        self.assertEqual(([str(d) for d in got], len(reader.outside)), (["2026-12-04", "2026-12-08"], 1))
        self.assertEqual(reader.idle, set())                                  # Nor is it a day of no trading.

    def test_damaged_repeated_and_unasked_bars_still_spoil_the_whole_answer(self):
        damaged = dict(no_price=dict(o=None), text=dict(c="ten"), low_above=dict(l=50), high_below=dict(h=1), zero=dict(o=0, h=0, l=0, c=0), below_zero=dict(l=-1), no_volume=dict(v=0),
                       half_volume=dict(v=10.5), true=dict(v=True), morning=dict(t="2026-12-06T09:30:00-05:00"), no_offset=dict(t="2026-12-06T00:00:00"), utc=dict(t="2026-12-06T00:00:00Z"),
                       before=dict(t="2026-11-29T00:00:00-05:00"), after=dict(t="2026-12-13T00:00:00-05:00"), reserve=dict(t="2026-04-05T00:00:00-04:00"))
        for name, change in damaged.items():
            with self.subTest(name), self.assertRaisesRegex(feeds.FeedError, "Invalid price response"):
                ask([*GOOD, dict(bar(SUN), **change)])
        missing = bar(SUN)
        del missing["l"]
        for name, bars in dict(missing=[*GOOD, missing], twice=[bar(SUN), bar(SUN)], twice_other_prices=[bar(SUN), bar(SUN, 20)], session_twice=[*GOOD, GOOD[0]]).items():
            with self.subTest(name), self.assertRaisesRegex(feeds.FeedError, "Invalid price response"):
                ask(bars)
        with self.assertRaisesRegex(feeds.FeedError, "Invalid price response"):
            ask(None, pages=[[bar(SUN)], [bar(SUN)]])                         # Repeated on a second page.

    def test_a_bar_must_start_at_midnight_exactly(self):
        """Thena's T48. A fraction of a second was ignored, on a session and on a Sunday."""
        for good in (MON, SUN):
            for text in (".999", ".000001", ".000000001", ",5"):            # Python drops the third without a word.
                with self.subTest(good=good, text=text), self.assertRaisesRegex(feeds.FeedError, "Invalid price response"):
                    ask([bar(good.replace("00:00:00", "00:00:00"+text))])
            got, reader = ask([bar(good.replace("00:00:00", "00:00:00.000"))])     # A fraction of zero is still midnight.
            self.assertEqual(len(got)+len(reader.outside), 1)

    def test_prices_must_come_as_a_list(self):
        for damaged in (False, 0, "", {}, None):
            with self.subTest(damaged=damaged), self.assertRaisesRegex(feeds.FeedError, "Invalid price response"):
                ask(damaged, pages=[damaged])
        self.assertEqual(ask([])[0], {})                                    # An empty list does mean no prices.

    def test_a_request_for_one_session_accepts_no_other_day(self):
        for day in ("2026-12-06", "2026-12-05", "2026-12-08"):
            with self.subTest(day), self.assertRaisesRegex(feeds.FeedError, "Invalid price response"):
                ask([bar(f"{day}T00:00:00-05:00")], "2026-12-07", "2026-12-07")

    def test_a_symbol_nobody_asked_for_is_still_refused(self):
        request, late = pi.Request("raw", date(2026, 12, 4), date(2026, 12, 8)), datetime(2028, 1, 1, tzinfo=UTC)
        reader = pi.Reader((request,), lambda *_: json.dumps(dict(bars=dict(ZZZ=[bar(SUN)]), next_page_token=None)).encode(), late, lambda: late)
        with self.assertRaisesRegex(feeds.FeedError, "Invalid price response"):
            reader.fetch(request, ["AAA"])
        self.assertEqual(reader.outside, [])


class Final(unittest.TestCase):
    def test_the_hour_by_hand(self):
        for day, said in {"2026-12-31": "2027-01-01T06:00", "2026-12-24": "2026-12-25T06:00",          # 1 am in New York is 6 am UTC in winter. An early close changes nothing.
                          "2026-11-27": "2026-11-28T06:00", "2027-03-12": "2027-03-13T06:00", "2027-03-15": "2027-03-16T05:00",   # Summer time from 14 March 2027.
                          "2027-06-30": "2027-07-01T05:00", "2026-10-30": "2026-10-31T05:00", "2026-11-02": "2026-11-03T06:00"}.items():
            with self.subTest(day):
                self.assertEqual(sessions.volume_final(date.fromisoformat(day)), datetime.fromisoformat(said+"+00:00"))
        for day in (date(2026, 12, 25), date(2026, 12, 27)):
            with self.assertRaises(ValueError):
                sessions.volume_final(day)

    def test_it_covers_all_trading_dated_on_that_day_and_leaves_time_to_decide(self):
        for day in rules._months():
            w, final = v1.schedule(day), sessions.volume_final(day)
            late_trading = datetime.combine(day, datetime.min.time().replace(hour=20), sessions.NY)
            self.assertGreaterEqual(final-late_trading, timedelta(hours=5), day)
            self.assertGreaterEqual(final-w["ready"], timedelta(hours=8), day)
            self.assertGreaterEqual(w["opening"]-final, timedelta(hours=8), day)    # From 1 am to 9.30 am, at the least.

    def test_days_with_a_session_have_no_reason(self):
        for day in (DEC, date(2029, 1, 1), date(2015, 12, 31)):
            with self.assertRaises(ValueError):
                sessions.no_session(day)


class Decision(unittest.TestCase):
    """The whole way to a saved ranking."""
    def setUp(self):
        for target in ("socket.socket", "feeds.download"):
            self.enterContext(patch(target, side_effect=AssertionError("offline only")))
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.market, self.now = Market(DEC), sessions.volume_final(DEC)

    def journal(self, name):
        return pj.Journal(self.root/name, lambda: self.now)

    def roster(self):
        return dict(schema=1, source="invented", captured=self.now.isoformat(), rows=self.market.listings())

    def weekend(self, doc):
        """Every share also gets a bar for each Sunday evening in the 60 sessions, with prices that would ruin its score."""
        for s, bars in doc["bars"].items():
            if len(bars) > 1:
                bars.extend(bar(f"2026-12-{d}T00:00:00-05:00", 5000, 10**9) for d in ("06", "13", "20", "27"))

    def test_the_ranking_is_the_same_and_the_bars_are_reported(self):
        plain, odd = self.journal("plain"), self.journal("odd")
        pj.take_decision(plain, DEC, self.roster(), self.market, settled=True)
        self.market.edit = self.weekend
        digest, rejected = pj.take_decision(odd, DEC, self.roster(), self.market, settled=True)
        same = lambda j: {k: v for k, v in j.history()[0].items()}
        self.assertEqual((same(plain), rejected), (same(odd), []))
        audit = odd.audit(digest)
        self.assertEqual([line[:3] for line in pi.set_aside(audit["outside"])], [(f"2026-12-{d}", "Sunday", True) for d in ("06", "13", "20", "27")])
        self.assertEqual({n for *_, n in pi.set_aside(audit["outside"])}, {517})    # 520 shares less the fund, the property trust and the depositary receipt.
        self.assertEqual(odd.verify()["unaudited"], 0)
        self.assertEqual(plain.audit(plain.records()[0]["digest"])["outside"], [])

    def test_the_report_names_the_days(self):
        self.market.edit = self.weekend
        journal = self.journal("said")
        pj.take_decision(journal, DEC, self.roster(), self.market, settled=True)
        self.market.edit, self.market.today, self.now = None, W["opening"].date(), rules.marks_window(W)[0]
        pj.take_opening(journal, DEC, self.market, source="invented")
        out = StringIO()
        with patch.object(pj, "Journal", lambda *_: journal), redirect_stdout(out):
            self.assertEqual(pj.main(["--report"]), 0)
        self.assertEqual(out.getvalue().count("Set aside, not used"), 4)
        self.assertIn("2026-12-27 is a Sunday without a regular session · 517 bars for 517 stocks · evening trading explains it", out.getvalue())
        self.assertIn("NOT EXPLAINED", pi.outside_lines(ask([bar("2026-12-05T00:00:00-05:00")])[1].outside)[0])

    def test_a_gap_beside_a_sunday_bar_still_stops_the_ranking(self):
        def edit(doc):
            self.weekend(doc)
            for bars in doc["bars"].values():
                bars[:] = [b for b in bars if not b["t"].startswith("2026-12-07")]
        self.market.edit = edit
        with self.assertRaisesRegex(ValueError, "unresolved listings|Fewer than 500"):
            pj.take_decision(self.journal("gap"), DEC, self.roster(), self.market, settled=True)

    def test_nothing_is_asked_before_the_volume_is_final(self):
        final = self.now
        for early in (W["ready"], final-timedelta(seconds=1)):
            self.now = early
            with self.assertRaisesRegex(ValueError, "Too early. The day's volume can still grow until 01 Jan 2027 19:00 NZ"):
                pj.take_decision(self.journal("early"), DEC, self.roster(), self.market, settled=True)
        self.assertEqual(self.market.log, [])
        self.assertFalse((self.root/"early").exists() and self.journal("early").records())
        self.now = final
        digest, _ = pj.take_decision(self.journal("early"), DEC, self.roster(), self.market, settled=True)
        self.assertEqual(self.journal("early").audit(digest)["volume_final"], "2027-01-01T06:00:00+00:00")

    def test_the_real_provider_always_waits(self):
        with patch.object(pi, "ACTIVE", True):
            real = pi.Alpaca(("made-up", "made-up"), pause=lambda s: None)
        self.now = W["ready"]
        with self.assertRaisesRegex(ValueError, "volume can still grow"):
            pj.take_decision(self.journal("real"), DEC, self.roster(), real)
        self.assertFalse(pi.ACTIVE)

    def test_an_edited_trail_is_refused(self):
        journal = self.journal("edit")
        self.market.edit = self.weekend
        digest, _ = pj.take_decision(journal, DEC, self.roster(), self.market, settled=True)
        event, audit = journal.records()[0]["event"], journal.audit(digest)
        with journal._read() as db:
            data = json.loads(journal._stored(db)[journal.records()[0]["inputs"]])
        pj.check_audit([], event, data, audit)
        first = audit["outside"][0]
        for change in (dict(outside=[dict(first, date="2026-12-07")]), dict(outside=[dict(first, expected=False)]), dict(outside=[dict(first, day="holiday")]), dict(started=W["ready"].isoformat()), dict(volume_final=W["ready"].isoformat())):
            with self.subTest(change=list(change)), self.assertRaises(ValueError):
                pj.check_audit([], event, data, dict(audit, **change))


if __name__ == "__main__":
    unittest.main()
