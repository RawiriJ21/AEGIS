from contextlib import redirect_stderr, redirect_stdout
from datetime import date, timedelta
from io import StringIO
import unittest
from unittest.mock import patch

import feeds
import forward_paper as v1
import paper_inputs as pi
import paper_rules as rules
from paper_fakes import Market
from sessions import DAYS

DEC, JAN, FEB = rules._months()[:3]


class Case(unittest.TestCase):
    def setUp(self):
        self.market, self.now = Market(DEC), v1.schedule(DEC)["ready"]

    def reader(self, day=DEC):
        return pi.Reader(pi.ranking_plan(day), self.market, v1.schedule(day)["ready"], lambda: self.now)

    def month(self, history, day, manual=None, **more):
        w = v1.schedule(day)
        self.market.today, self.now = day, w["ready"]
        rows = pi.ranking_rows(day, self.market.listings(), self.reader(day))
        history.append(rules.decide(history, day, rows, source="invented", captured=self.now, now=self.now))
        self.market.today, self.now = w["opening"].date(), rules.marks_window(w)[0]
        reader = pi.Reader(pi.opening_plan(day, pi.mark_days(history).values()), self.market, self.now, lambda: self.now)
        opens, actions, revised = pi.opening_rows(day, history, reader, manual, **more)
        history.append(rules.execute(history, day, opens, actions, observed=self.now, source="invented"))
        return actions, revised


class Dates(Case):
    def test_no_plan_ever_touches_april_2026(self):
        blocked = []
        for day in rules._months()[:20]:
            try:
                requests = pi.ranking_plan(day)
            except ValueError:
                blocked.append(day)
                continue
            for r in requests:
                self.assertFalse(r.first <= date(2026, 4, 30) and r.last >= date(2026, 4, 1))
        self.assertEqual(blocked, [date(2027, 4, 30)])
        for bad in (pi.Request("raw", date(2026, 3, 31), date(2026, 5, 1)), pi.Request("all", date(2026, 4, 29), date(2026, 4, 29)),
                    pi.Request("raw", date(2026, 7, 4), date(2026, 7, 6)), pi.Request("other", DEC, DEC), pi.Request("raw", DEC, DAYS[5])):
            with self.assertRaises(ValueError):
                pi._safe(bad)

    def test_first_decision_uses_only_three_ranges(self):
        self.assertEqual([(r.adjustment, str(r.first), str(r.last)) for r in pi.ranking_plan(DEC)],
                         [("raw", "2026-10-07", "2026-12-31"), ("all", "2025-12-30", "2025-12-30"), ("all", "2026-12-01", "2026-12-01")])

    def test_unplanned_and_early_requests_never_reach_the_provider(self):
        reader = self.reader()
        for bad in (pi.Request("raw", DEC, DEC), pi.Request("all", date(2026, 4, 29), date(2026, 4, 29))):
            with self.assertRaisesRegex(ValueError, "Refused"):
                reader.fetch(bad, {"AAA"})
        self.now -= timedelta(seconds=1)
        with self.assertRaisesRegex(ValueError, "Too early"):
            reader.fetch(pi.ranking_plan(DEC)[0], {"AAA"})
        self.assertEqual(self.market.log, [])

    def test_the_real_provider_is_locked(self):
        self.assertFalse(pi.ACTIVE)
        with patch("feeds.download", side_effect=AssertionError("network")), self.assertRaisesRegex(ValueError, "Locked"):
            pi.Alpaca(("made-up", "made-up"))

    def test_real_request_address(self):
        with patch.object(pi, "ACTIVE", True), patch("feeds.download", return_value=b"{}") as sent:
            with self.assertRaisesRegex(ValueError, "credentials"):
                pi.Alpaca(None)
            pi.Alpaca(("made-up", "made-up"), pause=lambda s: None)(pi.ranking_plan(DEC)[0], ["AAA", "BRK.B"], "next")
        host, path = sent.call_args.args
        self.assertEqual(host, "data.alpaca.markets")
        self.assertEqual(path, "/v2/stocks/bars?symbols=AAA%2CBRK.B&timeframe=1Day&feed=sip&adjustment=raw&start=2026-10-07T00%3A00%3A00Z"
                               "&end=2026-12-31T21%3A00%3A00Z&sort=asc&limit=3000&page_token=next")


class Prices(Case):
    def test_rows_match_the_invented_market(self):
        self.market.splits["BAA"] = (DAYS[DAYS.index(DEC)-100], 2)
        rows = {r["symbol"]: r for r in pi.ranking_rows(DEC, [dict(r, symbol="BAA") if r["id"] == "ID0009" else r for r in self.market.listings()], self.reader())}
        w = v1.schedule(DEC)
        for s in ("AAB", "ASZ", "BAA"):
            self.assertEqual(len(rows[s]["raw"]), 60)
            for end in ("start", "end"):
                self.assertAlmostEqual(rows[s]["adjusted"][str(w[end])]/1e6, 1.01*float(self.market.price(s, w[end], True)), places=5)
        self.assertEqual((rows["AAD"]["raw"], rows["AAD"]["adjusted"]), ({}, {}))
        self.assertNotIn("AAD", {s for _, names, _ in self.market.log for s in names})  # Funds are never requested.

    def test_bad_responses_stop_the_run(self):
        def later(doc):
            first = next(iter(doc["bars"].values()))
            first[0]["t"] = "2026-04-29T00:00:00-04:00"
        def twice(doc):
            first = next(iter(doc["bars"].values()))
            first.append(first[0])
        for edit in (later, twice, lambda d: d["bars"].update(ZZZ=[]), lambda d: d.pop("bars"), lambda d: d.update(bars=[]),
                     lambda d: [b.update(t=b["t"].replace("T00:00", "T09:30")) for b in next(iter(d["bars"].values()))[:1]],
                     lambda d: d.update(next_page_token=5)):
            self.market.edit = edit
            with self.subTest(edit=edit), self.assertRaises(feeds.FeedError):
                pi.ranking_rows(DEC, self.market.listings(), self.reader())

    def test_unknown_symbols_are_isolated_and_reported(self):
        odd, market = {"AAB", "ABC", "ASZ"}, self.market
        def send(request, symbols, token):
            if odd & set(symbols):
                raise feeds.FeedError("HTTP 400 · group")
            return market(request, symbols, token)
        reader = pi.Reader(pi.ranking_plan(DEC), send, v1.schedule(DEC)["ready"], lambda: self.now)
        rows = {r["symbol"]: r for r in pi.ranking_rows(DEC, market.listings(), reader)}
        self.assertEqual(sorted(reader.refused), sorted(odd))   # Asked once each, not again for older prices.
        self.assertEqual({s for s, r in rows.items() if r["kind"] == "common" and len(r["raw"]) != 60}, odd)
        self.assertEqual(len(rows["ABD"]["adjusted"]), 2)

    def test_many_refusals_or_other_errors_still_stop(self):
        for text, message in (("HTTP 400", "too many"), ("HTTP 500", "HTTP 500")):
            def send(*_):
                raise feeds.FeedError(text)
            reader = pi.Reader(pi.ranking_plan(DEC), send, v1.schedule(DEC)["ready"], lambda: self.now)
            with self.assertRaisesRegex(feeds.FeedError, message):
                pi.ranking_rows(DEC, self.market.listings(), reader)

    def test_a_repeated_page_token_stops_at_once(self):
        self.market.edit = lambda d: d.update(next_page_token="same", bars={})
        with self.assertRaisesRegex(feeds.FeedError, "page token"):
            self.reader().fetch(pi.ranking_plan(DEC)[0], {"AAB"})
        self.assertEqual(len(self.market.log), 2)

    def test_inconsistent_bars_become_missing_and_stay_visible(self):
        def damage(doc):
            for bar in doc["bars"].get("AAB", [])[:1]:
                bar.update(h=0.01)
        self.market.edit = damage
        reader = self.reader()
        rows = {r["symbol"]: r for r in pi.ranking_rows(DEC, self.market.listings(), reader)}
        self.assertEqual(len(rows["AAB"]["raw"]), 59)
        self.assertEqual(rows["AAB"]["adjusted"], {})
        self.assertEqual({(s, a) for s, _, a in reader.rejected}, {("AAB", "raw"), ("AAB", "all")})


class Listings(Case):
    def doc(self, **more):
        return {**dict(schema=1, source="invented", captured=self.now.isoformat(), rows=self.market.listings()), **more}

    def test_stock_list_checks(self):
        self.assertEqual(len(pi.roster(self.doc(), DEC, self.now)), 520)
        early = (self.now-timedelta(seconds=1)).isoformat()
        for bad in (dict(schema=2), dict(source=" "), dict(captured=early), dict(extra=1), dict(rows=self.market.listings()*2)):
            with self.subTest(bad=list(bad)), self.assertRaises(ValueError):
                pi.roster(self.doc(**bad), DEC, self.now)
        for change in (dict(evidence=""), dict(kind="stock"), dict(extra=1)):
            rows = self.market.listings()
            rows[0].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                pi.roster(self.doc(rows=rows), DEC, self.now)
        rows = self.market.listings()
        rows[0].update(kind="unknown", evidence="")
        pi.roster(self.doc(rows=rows), DEC, self.now)
        with self.assertRaisesRegex(ValueError, "window"):
            pi.roster(self.doc(), DEC, v1.schedule(DEC)["opening"])


class Openings(Case):
    def test_splits_and_dividends_give_the_true_growth(self):
        history = []
        self.month(history, DEC)
        first = history[-1]
        holdings = first["books"]["benchmark.unborrowed"]["holdings"]
        names = {k: history[0]["symbols"][k] for k in holdings}
        split, paid = list(holdings)[:2]
        event = DAYS[DAYS.index(date.fromisoformat(first["session"]))+4]
        self.market.splits[names[split]], self.market.dividends[names[paid]] = (event, 3), (event, v1.Fraction(1, 50))
        actions, revised = self.month(history, JAN)
        self.assertEqual((set(actions), revised), ({split, paid}, []))
        old, new = (date.fromisoformat(e["session"]) for e in (first, history[-1]))
        # `value` includes reinvested payouts, so it is the independent answer.
        grown = sum(v*float(self.market.value(names[k], new)/self.market.value(names[k], old)) for k, v in holdings.items())
        self.assertAlmostEqual(history[-1]["books"]["benchmark.unborrowed"]["before"], grown, places=7)

    def test_a_takeover_needs_evidence_and_a_halt_is_carried(self):
        history = []
        self.month(history, DEC)
        held = list(history[-1]["books"]["momentum.unborrowed"]["holdings"])
        names = history[0]["symbols"]
        session = v1.schedule(JAN)["opening"].date()
        self.market.gone[names[held[0]]] = session
        self.market.halted[names[held[1]]] = {session}
        deal = dict(into=None, ratio=[0, 1], cash=50_000_000, evidence="invented takeover")
        self.month(history, JAN, {held[0]: deal})
        self.assertEqual(history[-1]["unpriced"], sorted(held[:2]))
        self.assertEqual(history[-1]["books"]["momentum.unborrowed"]["stuck"], [held[1]])
        self.assertEqual(pi.mark_days(history)[held[1]], date.fromisoformat(history[1]["session"]))
        # Two months later the halted stock trades again and grows from its last real price.
        actions, _ = self.month(history, FEB)
        self.assertEqual(history[-1]["unpriced"], [])
        self.assertEqual(history[-1]["marks"][held[1]], int(round(self.market.price(names[held[1]], v1.schedule(FEB)["opening"].date())*1_000_000)))
        self.assertNotIn(held[1], actions)

    def test_a_changed_past_price_is_reported(self):
        history = []
        self.month(history, DEC)
        key = next(iter(history[-1]["books"]["momentum.unborrowed"]["holdings"]))
        history[-1]["marks"][key] += 10_000
        self.assertEqual(self.month(history, JAN)[1], [key])

    def test_opening_plan_is_limited_to_marked_days(self):
        plan = pi.opening_plan(JAN, [date(2027, 1, 4)])
        self.assertEqual({(r.adjustment, str(r.first), str(r.last)) for r in plan},
                         {(a, d, d) for a in ("raw", "all") for d in ("2027-01-04", "2027-02-01")})
        for bad in (date(2027, 2, 1), date(2026, 4, 30)):
            with self.assertRaises(ValueError):
                pi.opening_plan(JAN, [bad])
        with self.assertRaisesRegex(ValueError, "No frozen"):
            pi.opening_rows(DEC, [], None)


class Commands(unittest.TestCase):
    def test_plan_command_asks_for_nothing(self):
        for day, code in (("2026-12-31", 0), ("2027-04-30", 1), ("soon", 1)):
            with patch("socket.socket", side_effect=AssertionError("network")), redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()):
                self.assertEqual(pi.main(["--plan", day]), code)
            self.assertEqual("LOCKED" in out.getvalue(), code == 0)


if __name__ == "__main__":
    unittest.main()
