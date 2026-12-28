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
        self.market, self.now, self.halts = Market(DEC), v1.schedule(DEC)["ready"], None

    def reader(self, day=DEC):
        return pi.Reader(pi.ranking_plan(day), self.market, v1.schedule(day)["ready"], lambda: self.now)

    def month(self, history, day, events=None, **more):
        w = v1.schedule(day)
        self.market.today, self.now = day, w["ready"]
        rows = pi.ranking_rows(day, self.market.listings(), self.reader(day), halts=self.halts)
        history.append(rules.decide(history, day, rows, source="invented", captured=self.now, now=self.now))
        self.market.today, self.now = w["opening"].date(), rules.marks_window(w)[0]
        reader = pi.Reader(pi.opening_plan(day, pi.mark_days(history).values()), self.market, self.now, lambda: self.now)
        opens, actions, audit = pi.opening_rows(day, history, reader, events, **more)
        history.append(rules.execute(history, day, opens, actions, observed=self.now, source="invented"))
        return actions, audit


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
                               "&end=2026-12-31T21%3A00%3A00Z&sort=asc&limit=3000&asof=2026-12-31&page_token=next")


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
        self.assertEqual({(b["symbol"], b["adjustment"]) for b in reader.rejected}, {("AAB", "raw"), ("AAB", "all")})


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
        # Old evidence or no stable identity makes the type unknown. The original list is not changed.
        for change, kind in ((dict(checked="2026-09-20"), "unknown"), (dict(checked="2026-09-30"), "common"), (dict(checked=None), "unknown"),
                             (dict(checked="2027-01-05"), "unknown"), (dict(id="SYMBOL-AAA"), "unknown"), (dict(id="AAA"), "unknown")):
            doc = self.doc()
            doc["rows"][0].update(change)
            with self.subTest(change=change):
                self.assertEqual((pi.roster(doc, DEC, self.now)[0]["kind"], doc["rows"][0]["kind"]), (kind, "common"))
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
        with self.assertRaisesRegex(ValueError, "2 holdings need dated evidence"):
            self.month(history[:], JAN)
        events = {k: self.market.events(names[k]) for k in (split, paid)}
        actions, audit = self.month(history, JAN, events)
        self.assertEqual((set(actions), audit["revised"]), ({split, paid}, {}))
        old, new = (date.fromisoformat(e["session"]) for e in (first, history[-1]))
        # `value` counts reinvested payouts, so the paid stock is worked out separately: its price move plus the cash.
        grown = sum(v*float(self.market.value(names[k], new)/self.market.value(names[k], old)) for k, v in holdings.items() if k != paid)
        was, now = (float(self.market.price(names[paid], d)) for d in (old, new))
        grown += holdings[paid]*(now+events[paid][0]["cash"]/1e6)/was
        self.assertAlmostEqual(history[-1]["books"]["benchmark.unborrowed"]["before"], grown, places=7)

    def test_a_takeover_needs_evidence_and_a_halt_is_carried(self):
        history = []
        self.month(history, DEC)
        held = list(history[-1]["books"]["momentum.unborrowed"]["holdings"])
        names = history[0]["symbols"]
        session = v1.schedule(JAN)["opening"].date()
        self.market.gone[names[held[0]]] = session
        self.market.halted[names[held[1]]] = {session}
        deal = dict(kind="takeover", ex=str(session), into=None, ratio=[0, 1], cash=50_000_000, evidence="invented takeover")
        self.month(history, JAN, {held[0]: [deal]})
        self.assertEqual(history[-1]["unpriced"], sorted(held[:2]))
        self.assertEqual(history[-1]["books"]["momentum.unborrowed"]["stuck"], [held[1]])
        self.assertEqual(pi.mark_days(history)[held[1]], date.fromisoformat(history[1]["session"]))
        # Two months later the halted stock trades again and grows from its last real price.
        halts = {names[held[1]]: {str(session): dict(kind="full-day halt", source="invented halt notice", published=f"{session}T09:30:00-05:00")}}
        with self.assertRaisesRegex(ValueError, "1 of 60 sessions missing"):
            self.month(history[:], FEB)
        self.halts = halts
        actions, _ = self.month(history, FEB)
        self.assertEqual(history[-1]["unpriced"], [])
        self.assertEqual(history[-1]["marks"][held[1]], int(round(self.market.price(names[held[1]], v1.schedule(FEB)["opening"].date())*1_000_000)))
        self.assertNotIn(held[1], actions)

    def test_thenas_dividend_is_held_in_cash(self):
        """USD 10 pays USD 1 and opens at 13.50. Cash convention: 14.50. Reinvesting at the old price would give 15."""
        prices = {"X": dict(raw=[10_000_000, 13_500_000], split=[10_000_000, 13_500_000], all=[9_000_000, 13_500_000])}
        day, days = v1.schedule(JAN)["opening"].date(), {"X": v1.schedule(DEC)["opening"].date()}
        paid = lambda cash: {"X": [dict(kind="dividend", ex="2027-01-20", ratio=[1, 1], cash=cash, into=None, evidence="invented")]}
        got = pi.actions_from(prices, paid(1_000_000), days, day)["X"]
        self.assertEqual((got["ratio"], got["cash"], 13.5+got["cash"]/1e6), ([1, 1], 1_000_000, 14.5))
        # These prices fit USD 1 paid at 10 and USD 1.30 paid at 13 equally well, so the size cannot be worked out from them.
        self.assertEqual(pi.actions_from(prices, paid(1_300_000), days, day)["X"]["cash"], 1_300_000)
        for events, message in (({}, "payout of about 10.00%"), (paid(10_000), "Check its size"), (paid(9_000_000), "Check its size")):
            with self.subTest(events=events), self.assertRaisesRegex(ValueError, message):
                pi.actions_from(prices, events, days, day)
        flat = {"X": dict(prices["X"], all=[10_000_000, 13_500_000])}
        with self.assertRaisesRegex(ValueError, "not in the provider's"):
            pi.actions_from(flat, paid(1_000_000), days, day)
        self.assertEqual(pi.actions_from(flat, {}, days, day), {})
        # A cent rounded to four decimals is not a payout.
        self.assertEqual(pi.actions_from({"X": dict(prices["X"], all=[9_999_900, 13_500_000])}, {}, days, day), {})

    def test_events_combine_in_date_order(self):
        e = lambda kind, ex, ratio=(1, 1), cash=0, into=None: dict(kind=kind, ex=ex, ratio=list(ratio), cash=cash, into=into, evidence="invented")
        old, new = date(2027, 1, 4), date(2027, 2, 1)
        def outcome(*events):
            a = pi.compose("X", events, old, new)
            return a["into"], pi.Fraction(*a["ratio"]), a["cash"]
        pay = e("dividend", "2027-01-20", cash=2_000_000)
        self.assertEqual(outcome(e("split", "2027-01-12", (4, 1)), pay), ("X", 4, 8_000_000))    # Four new shares each paid 2.
        self.assertEqual(outcome(pay, e("split", "2027-01-26", (4, 1))), ("X", 4, 2_000_000))    # One old share was paid 2.
        self.assertEqual(outcome(e("split", "2027-01-26", (4, 1)), pay), ("X", 4, 2_000_000))    # Dates decide, not list order.
        self.assertEqual(outcome(pay, e("split", "2027-01-26", (1, 10))), ("X", pi.Fraction(1, 10), 2_000_000))
        self.assertEqual(outcome(e("split", "2027-01-12", (2, 1)), pay, e("merger", "2027-01-27", (1, 4), 3_000_000, "NEW")),
                         ("NEW", pi.Fraction(1, 2), 4_000_000+6_000_000))
        self.assertEqual(outcome(e("dividend", "2027-01-12", cash=5_000_000), e("takeover", "2027-02-01", (0, 1), 30_000_000)), (None, 0, 35_000_000))
        special = e("dividend", "2027-01-21", cash=500_000)
        self.assertEqual(outcome(pay, special), ("X", 1, 2_500_000))                              # A different payout is allowed.
        later = dict(pay, ex="2027-01-29")
        for twice in ([pay, pay], [pay, dict(pay, evidence="another source")], [pay, dict(special, ex="2027-01-20")],
                      [pay, dict(pay, ex="2027-01-21")], [e("split", "2027-01-20", (2, 1))]*2, [pay, special, later]):
            with self.subTest(twice=twice), self.assertRaisesRegex(ValueError, "twice"):
                outcome(*twice)
        self.assertEqual(outcome(dict(pay, ex="2027-01-14"), later), ("X", 1, 4_000_000))         # Ten sessions apart.
        for bad in ([e("dividend", "2027-01-04", cash=5)], [e("dividend", "2027-02-02", cash=5)], [e("dividend", "2027-01-18", cash=5)],
                    [pay, e("split", "2027-01-20", (2, 1))], [e("takeover", "2027-01-12", (0, 1), 5), pay], [e("split", "2027-01-20", (2, 1), 5)],
                    [e("dividend", "2027-01-20")], [e("merger", "2027-01-20", (1, 1), 0, "X")], [e("other", "2027-01-20")],
                    [dict(pay, evidence=" ")], [dict(pay, cash=1.5)], [dict(pay, extra=1)]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                outcome(*bad)

    def test_a_split_must_match_the_provider(self):
        day, days = date(2027, 2, 1), {"X": date(2027, 1, 4)}
        prices = {"X": dict(raw=[40_000_000, 11_000_000], split=[10_000_000, 11_000_000], all=[10_000_000, 11_000_000])}
        split = lambda n: {"X": [dict(kind="split", ex="2027-01-20", ratio=[n, 1], cash=0, into=None, evidence="invented")]}
        self.assertEqual(pi.actions_from(prices, split(4), days, day)["X"]["ratio"], [4, 1])
        for events in ({}, split(3), split(5)):
            with self.assertRaisesRegex(ValueError, "split of about 4"):
                pi.actions_from(prices, events, days, day)
        with self.assertRaisesRegex(ValueError, "not held"):
            pi.actions_from(prices, {"Y": split(4)["X"]}, days, day)

    def test_halt_evidence_is_checked(self):
        first = str(pi.ranking_plan(DEC)[0].first)
        notice = dict(kind="full-day halt", source="invented halt notice", published="2026-12-01T09:30:00-05:00")
        for halts in ({"AAB": {first: notice}}, {"AAB": {"2026-01-05": notice}}, {"AAB": {"2026-12-25": notice}}):   # It traded, outside the window, or a holiday.
            with self.assertRaisesRegex(ValueError, "halt recorded for AAB"):
                pi.ranking_rows(DEC, self.market.listings(), self.reader(), halts=halts)
        self.market.halted["AAB"] = {date.fromisoformat(first)}
        with self.assertRaisesRegex(ValueError, "halt recorded for AAB"):
            pi.ranking_rows(DEC, self.market.listings(), self.reader(), halts={"AAB": {"2026-01-05": notice}})

    def test_a_reported_day_without_volume_is_a_known_zero(self):
        def edit(doc):
            for bar in doc["bars"].get("AAB", [])[:1]:
                bar.update(v=0)
        self.market.edit = edit
        reader = self.reader()
        rows = {r["symbol"]: r for r in pi.ranking_rows(DEC, self.market.listings(), reader)}
        first = str(pi.ranking_plan(DEC)[0].first)
        self.assertEqual((rows["AAB"]["raw"][first], len(rows["AAB"]["raw"]), reader.why["no volume"]), ([0, 0], 60, 1))

    def test_a_changed_past_price_is_reported(self):
        history = []
        self.month(history, DEC)
        key = next(iter(history[-1]["books"]["momentum.unborrowed"]["holdings"]))
        history[-1]["marks"][key] += 10_000
        revised = self.month(history, JAN)[1]["revised"]
        self.assertEqual((set(revised), revised[key]["frozen"]-revised[key]["now"], revised[key]["session"]), ({key}, 10_000, "2027-01-04"))

    def test_opening_plan_is_limited_to_marked_days(self):
        plan = pi.opening_plan(JAN, [date(2027, 1, 4)])
        self.assertEqual({(r.adjustment, str(r.first), str(r.last)) for r in plan},
                         {(a, d, d) for a in ("raw", "split", "all") for d in ("2027-01-04", "2027-02-01")})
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
