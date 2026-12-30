"""Dates, the protected month, the universe and the switch. Invented data, offline."""
import ast
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import random
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo

import forward_invented as invented
import forward_prices as prices
import forward_rules as rules
import forward_universe as universe
import sessions

NZ, NY = ZoneInfo("Pacific/Auckland"), ZoneInfo("America/New_York")
MINE = sorted(p for p in Path(rules.HERE).glob("forward_*.py") if p.name != "forward_paper.py")   # That one is the monthly portfolio.
CLOSED = {date(2026, 5, 25), date(2026, 6, 19), date(2026, 7, 3), date(2026, 9, 7), date(2026, 11, 26), date(2026, 12, 25), date(2027, 1, 1), date(2027, 1, 18), date(2027, 2, 15)}

CUTOFF = rules.cutoff(date(2027, 1, 4))


class Dates(unittest.TestCase):
    def test_the_first_counted_session_follows_from_practice(self):
        """Counted by hand. Five evenings, five more sessions until the last trade is over, and the next session after that."""
        for first, want, last in (((2027, 1, 4), (2027, 1, 19), (2027, 2, 5)),                # The 18th is a holiday.
                                  ((2027, 1, 12), (2027, 1, 27), (2027, 2, 16)), ((2027, 3, 1), (2027, 3, 15), (2027, 4, 2)), ((2027, 11, 15), (2027, 11, 30), (2027, 12, 17)), ((2028, 2, 14), (2028, 2, 29), (2028, 3, 17))):
            with self.subTest(first=first):
                rows = rules.schedule(date(*first))
                counted = [r["session"] for r in rows if r["kind"] == "counted"]
                self.assertEqual((rows[0]["session"], counted[0], counted[-1], len(counted)), (*(str(date(*x)) for x in (first, want, last)), 14))
                self.assertEqual({r["kind"] for r in rows if r["session"] < counted[0]}, {"practice"})
        self.assertEqual(rules.schedule(date(2027, 1, 4))[0]["matures"], "2027-01-11")

    def test_no_start_date_is_written_in_the_program(self):
        """A date in the code would make the calendar decide. The protected month and the invented example are the only ones."""
        import ast
        found = {}
        for path in MINE:
            for node in ast.walk(ast.parse(path.read_text())):
                if isinstance(node, ast.Call) and getattr(node.func, "id", getattr(node.func, "attr", "")) in ("date", "datetime") and node.args and isinstance(node.args[0], ast.Constant):
                    found.setdefault(path.name, []).append(tuple(a.value for a in node.args))
        self.assertEqual(found, {"forward_rules.py": [(2026, 5, 1)], "forward_invented.py": [(2027, 1, 4), (2027, 2, 26)]})

    def test_the_companies_are_chosen_from_the_month_before_practice(self):
        for first, want in (((2027, 1, 4), (2026, 12, 31)), ((2027, 1, 29), (2026, 12, 31)), ((2027, 2, 1), (2027, 1, 29)), ((2027, 4, 1), (2027, 3, 31)), ((2027, 6, 30), (2027, 5, 28))):
            self.assertEqual(rules.cutoff(date(*first)), date(*want))

    def test_the_next_session_changes_at_its_close(self):
        close = sessions.close(date(2027, 1, 15))
        self.assertEqual([rules.upcoming(close+timedelta(seconds=n)) for n in (-1, 0)], [date(2027, 1, 15), date(2027, 1, 19)])

    def test_new_zealand_times(self):
        for day, start, end in ((date(2027, 1, 11), "2027-01-12 19:00", "2027-01-13 03:30"), (date(2027, 1, 15), "2027-01-16 19:00", "2027-01-20 03:30"), (date(2027, 1, 29), "2027-01-30 19:00", "2027-02-02 03:30"),
                                (date(2027, 3, 12), "2027-03-13 19:00", "2027-03-16 02:30"), (date(2027, 4, 2), "2027-04-03 18:00", "2027-04-06 01:30"), (date(2027, 9, 24), "2027-09-25 17:00", "2027-09-28 02:30"), (date(2027, 11, 26), "2027-11-27 19:00", "2027-11-30 03:30")):
            with self.subTest(day=day):
                self.assertEqual(tuple(f"{t.astimezone(NZ):%Y-%m-%d %H:%M}" for t in rules.window(day)), (start, end))
        self.assertEqual(f"{sessions.close(date(2027, 1, 11)).astimezone(NZ):%d %b %H:%M}", "12 Jan 10:00")

    def test_every_window_is_after_the_volume_and_before_the_opening(self):
        for day in rules.between(rules.FLOOR, date(2028, 12, 28)):
            begin, end = rules.window(day)
            self.assertTrue(begin.astimezone(NY).hour == 1 and end.astimezone(NY).strftime("%H:%M") == "09:30" and timedelta(hours=8) <= end-begin, day)

    def test_the_first_label_is_found_by_counting_weekdays(self):
        day, n = rules.FLOOR, 0
        while n < 220:
            if day.weekday() < 5 and day not in CLOSED:
                n, last = n+1, day
            day += timedelta(1)
        self.assertEqual((last, rules.first_label()), (date(2027, 3, 17), date(2027, 3, 17)))

    def test_the_label_is_unknown_and_never_mixed_until_then(self):
        days = [d for d in sessions.DAYS if d <= date(2027, 4, 30)]
        rng, at, closes = random.Random(4), 60000.0, {}
        for d in days[-300:]:                                                             # It is offered older closes as well, and does not take them.
            at *= 1+rng.gauss(.0004, .008)
            closes[d] = round(at)
        seen = {d: rules.label(d, closes) for d in days if d >= date(2027, 1, 4)}
        self.assertEqual({v for d, v in seen.items() if d < date(2027, 3, 17)}, {rules.UNKNOWN})
        self.assertNotIn(rules.UNKNOWN, {v for d, v in seen.items() if d >= date(2027, 3, 17)})
        for gap in (days[-1], days[-100], rules.after(days[-1], -219)):                   # One missing close, and it is unknown again.
            self.assertEqual(rules.label(days[-1], {d: c for d, c in closes.items() if d != gap}), rules.UNKNOWN)
        self.assertNotEqual(rules.label(days[-1], {d: c for d, c in closes.items() if d != rules.after(days[-1], -220)}), rules.UNKNOWN)
        future = dict(closes, **{})
        future[date(2027, 5, 3)] = 1
        self.assertEqual(rules.label(days[-1], future), rules.label(days[-1], closes))


class Protected(unittest.TestCase):
    def test_a_protected_day_is_refused_before_anything_is_asked(self):
        asked = []

        class Source:
            provider = "Invented bars"
            def prices(self, first, last):
                asked.append((first, last))
        for first, last in ((date(2026, 4, 1), date(2026, 4, 30)), (date(2026, 4, 30), date(2026, 5, 4)), (date(2026, 3, 2), date(2026, 5, 4)), (date(2026, 4, 15), date(2026, 4, 15)), (date(2025, 1, 2), date(2025, 1, 3))):
            for on in (False, True):
                with patch.object(rules, "ACTIVE", on), self.assertRaisesRegex(ValueError, "April 2026 is protected"):
                    prices.ask(Source(), "prices", first, last)
        self.assertEqual(asked, [])
        prices.ask(Source(), "prices", rules.FLOOR, date(2026, 5, 4))
        self.assertEqual(len(asked), 1)

    def test_a_real_source_is_locked(self):
        class Real:
            provider = "Alpaca SIP daily bars"
            def prices(self, first, last):
                raise AssertionError("It was asked")
        self.assertFalse(rules.ACTIVE)
        for provider in ("Alpaca SIP daily bars", "Tiger daily bars", "Somebody else"):
            Real.provider = provider
            with self.assertRaisesRegex(ValueError, "Locked"):
                prices.ask(Real(), "prices", rules.FLOOR, date(2026, 5, 4))

    def test_nothing_here_can_reach_a_network_a_key_or_an_account(self):
        allowed = {"datetime", "fractions", "decimal", "hashlib", "json", "pathlib", "re", "statistics", "math", "random", "collections", "html", "argparse", "os", "sys", "tempfile", "time"}
        local = {p.stem for p in Path(rules.HERE).glob("*.py")} | {"swing"}
        for path in MINE:
            names = set()
            for node in ast.walk(ast.parse(path.read_text())):
                names |= {a.name.split(".")[0] for a in node.names} if isinstance(node, ast.Import) else {node.module.split(".")[0]} if isinstance(node, ast.ImportFrom) else set()
            with self.subTest(path=path.name):
                self.assertEqual(names-allowed-local, set())
                self.assertEqual(names & {"feeds", "secrets_store", "paper", "paper_inputs", "socket", "ssl", "http", "urllib", "subprocess", "company_evidence"}, set())
                self.assertNotRegex(path.read_text(), r"https?://|os\.environ|getpass|keychain")


class Universe(unittest.TestCase):
    def setUp(self):
        self.now = rules.window(CUTOFF)[0]+timedelta(minutes=5)
        self.days = sessions.DAYS[sessions.DAYS.index(CUTOFF)-99:sessions.DAYS.index(CUTOFF)+1]

    def bars(self, price=5000, shares=2_000_000, missing=()):
        return {d: (price, shares) for d in self.days if d not in missing}

    def lists(self, count=100, **more):
        return [invented.listing(n, self.now, **more) for n in range(1, count+1)]

    def choose(self, extra=(), bars=None, count=100, **more):
        lists = [*self.lists(count), *extra]
        found = {invented.name(n): self.bars(shares=2_000_000+n) for n in range(1, count+1)} | (bars or {})
        return universe.select(lists, found, self.now, **dict(dict(cutoff=CUTOFF, size=100, constraint="A test"), **more)), lists, found

    def test_everybody_gets_one_answer_and_the_rank_follows_the_turnover(self):
        odd = lambda n, **k: invented.listing(n, self.now, **k)
        extra = [odd(201, type="ETF"), odd(202, type="warrant"), odd(203, type="preferred stock"), odd(204, exchange="NYSE Arca"), odd(205), odd(206), odd(207), odd(208), odd(209, issuer_id="I0100"), odd(210), odd(211, type="leveraged ETF")]
        big = 9_000_000
        doc, lists, bars = self.choose(extra, {invented.name(n): v for n, v in ((201, self.bars(shares=big)), (202, self.bars(shares=big)), (203, self.bars(shares=big)), (204, self.bars(shares=big)), (205, self.bars(999, big*9)), (206, self.bars(shares=999_999)), (207, self.bars(shares=big, missing=self.days[:1])), (209, self.bars(shares=big)), (210, self.bars(shares=big, missing=self.days[-1:])), (211, self.bars(shares=big)))})
        self.assertEqual(len(doc["members"])+len(doc["excluded"]), 111)
        self.assertEqual(doc["members"][0]["security_id"], "X0209")                       # The second share class is the more liquid one.
        for key, words in dict(X0201="type is ETF", X0202="type is warrant", X0203="preferred", X0204="NYSE Arca", X0205="9.99 is below 10", X0206="is below 50M", X0207="only 99 of 100", X0208="no price on", X0100="another share class", X0210="no price on", X0211="leveraged", ).items():
            self.assertIn(words, "; ".join(doc["excluded"][key]), key)
        self.assertEqual([m["security_id"] for m in doc["members"][1:4]], ["X0099", "X0098", "X0097"])
        universe.check(doc, sessions.close(date(2027, 1, 11)))
        self.assertEqual(universe.verify(doc, lists, bars), doc)

    def test_exactly_at_the_limits(self):
        extra, bars = [invented.listing(n, self.now) for n in (301, 302)], {"X0301": self.bars(1000, 5_000_000), "X0302": self.bars(1000, 4_999_999)}
        doc, *_ = self.choose(extra, bars)
        self.assertEqual(doc["excluded"], {"X0301": ["rank 101, below the last place of 100"], "X0302": ["median turnover 50.0M is below 50M"]})

    def test_the_same_list_in_another_order_gives_the_same_bytes(self):
        doc, lists, bars = self.choose()
        for n in range(5):
            rng = random.Random(n)
            rng.shuffle(lists)
            again = universe.select(lists, dict(rng.sample(sorted(bars.items()), len(bars))), self.now, cutoff=CUTOFF, size=100, constraint="A test")
            self.assertEqual(rules.encode(again), rules.encode(doc))
        tied = {k: self.bars() for k in bars}
        self.assertEqual([m["security_id"] for m in universe.select(lists, tied, self.now, cutoff=CUTOFF, size=100, constraint="A test")["members"]], sorted(bars))

    def test_a_few_wild_days_do_not_make_a_company_liquid(self):
        """29 of 60 sessions with a hundred times the volume: a mean would let it in, the median does not."""
        few = {d: (5000, 90_000_000 if n >= 71 else 900_000) for n, d in enumerate(self.days)}
        doc, *_ = self.choose([invented.listing(303, self.now)], dict(X0303=few))
        self.assertEqual(doc["excluded"], dict(X0303=["median turnover 45.0M is below 50M"]))

    def test_nobody_fills_a_short_list_and_no_limit_moves(self):
        with self.assertRaisesRegex(ValueError, "Only 99 companies"):
            self.choose(count=99)
        for more in (dict(size=250, constraint="x"), dict(size=100, constraint=None), dict(size=99, constraint="x"), dict(size=251, constraint=None), dict(size=100, constraint=" ")):
            with self.subTest(more=more), self.assertRaises(ValueError):
                self.choose(count=120, **more)

    def test_unclear_identities_are_left_out_by_name(self):
        twice = invented.listing(5, self.now, exchange="NYSE Arca", source="Another list")
        same = invented.listing(400, self.now, ticker=invented.letters(7), tickers=[[invented.letters(7), "2020-01-02"]])
        doc, *_ = self.choose([twice, same, *[invented.listing(n, self.now) for n in (401, 402, 403)]], {f"X{n:04}": self.bars() for n in (400, 401, 402, 403)})
        self.assertIn("contradict", doc["excluded"]["X0005"][0])
        self.assertIn("two securities", " ".join(doc["excluded"]["X0007"]))
        self.assertIn("two securities", " ".join(doc["excluded"]["X0400"]))

    def test_the_benchmark_the_future_and_the_protected_month_stay_out(self):
        with self.assertRaisesRegex(ValueError, "cannot be a security ID"):
            self.choose([invented.listing(9, self.now, security_id="SPY")])
        with self.assertRaisesRegex(ValueError, "not known yet"):
            self.choose([invented.listing(300, self.now+timedelta(seconds=1))])
        for day in (date(2026, 4, 30), rules.after(CUTOFF)):
            with self.assertRaisesRegex(ValueError, "a price from outside"):
                self.choose(bars={"X0001": dict(self.bars(), **{}) | {day: (5000, 1)}})
        with self.assertRaisesRegex(ValueError, "volume of .* is not final"):
            universe.select(self.lists(), {}, rules.window(CUTOFF)[0]-timedelta(seconds=1), cutoff=CUTOFF, size=100, constraint="x")
        with self.assertRaisesRegex(ValueError, "April 2026"):
            universe.select(self.lists(), {}, self.now, cutoff=date(2026, 9, 1), size=100, constraint="x")

    def test_a_changed_list_is_noticed(self):
        doc, lists, bars = self.choose([invented.listing(500, self.now)], {"X0500": self.bars(shares=1_900_000)})
        def swap(d):
            d["members"][3], d["members"][4] = d["members"][4], d["members"][3]
        for change in (lambda d: d["members"].pop(), swap, lambda d: d["members"][3].update(security_id="X0500"), lambda d: d["excluded"].pop("X0500"), lambda d: d["members"][2].update(turnover_cents="1"), lambda d: d["members"][1].update(issuer_id=d["members"][0]["issuer_id"]), lambda d: d.update(size=99), lambda d: d["excluded"].update(X0500=[])):
            bad = rules.json.loads(rules.encode(doc))
            change(bad)
            with self.assertRaises(ValueError):
                universe.check(bad)
        with self.assertRaisesRegex(ValueError, "after the first session"):
            universe.check(doc, self.now)
        bars["X0050"][self.days[0]] = (5000, 1)
        with self.assertRaisesRegex(ValueError, "does not follow"):
            universe.verify(doc, lists, bars)

    def test_a_new_ticker_keeps_the_security(self):
        doc, *_ = self.choose()
        m, day = doc["members"][0], date(2027, 1, 20)
        renames = [(m["security_id"], day, "ZZNEW"), ("X0001", day, "ZZOLD")]
        self.assertEqual([universe.ticker(m, d, renames) for d in (rules.after(day, -1), day, rules.after(day))], [m["ticker"], "ZZNEW", "ZZNEW"])
        self.assertEqual(universe.ticker(m, date(2019, 1, 2)), m["ticker"])


if __name__ == "__main__":
    unittest.main()
