"""The paper experiment worked out twice. Invented data only. The full match needs the paper branches."""
from contextlib import redirect_stdout
import copy
from datetime import date
from fractions import Fraction as F
from io import StringIO
import random
import unittest
from unittest import mock

import book_match as bm

try:
    import paper_journal
    import paper_rules
    from test_paper_findings import SECOND
    import test_paper_spinoffs
except ImportError:
    paper_journal = paper_rules = None


class Size(unittest.TestCase):
    def test_everything_is_spent_exactly(self):
        r = random.Random(5)
        for _ in range(500):
            held = [F(r.choice((0, r.randint(1, 400)))) for _ in range(r.randint(1, 8))]
            sold, cash, rate, idle = F(r.randint(0, 300)), F(r.randint(1, 500)), F(r.choice((0, 5, 10, 200)), 10_000), r.randint(0, 2)
            total, slots = sum(held)+sold+cash, len(held)+idle
            x = bm.size(total, sold, held, slots, rate)
            self.assertEqual(slots*x+rate*(sold+sum(abs(x-h) for h in held)), total)

    def test_nothing_left(self):
        with self.assertRaisesRegex(ValueError, "Not enough"):
            bm.size(F(1), F(100), [F(0)], 1, F(1, 10))


@unittest.skipIf(paper_rules is None, "The paper branches are not in this checkout")
class Matches(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.history = paper_journal.rehearse()[1]

    def test_18_the_rehearsal_matches_in_every_cost_case(self):
        got = bm.match(self.history)
        self.assertLess(got["worst"], bm.TOLERANCE)
        self.assertGreater(got["compared"], 7000)
        self.assertEqual({k: got["counts"][k] for k in ("value", "before", "traded", "cash", "fees", "funding")}, dict(value=24, before=24, traded=24, cash=24, fees=24, funding=18))
        self.assertEqual((sum(got["counts"].values()), got["excluded"], got["accepted"]), (got["compared"], [], []))
        self.assertEqual({k: tuple(map(float, v)) for k, v in bm.CASES.items()}, {k: tuple(map(float, v)) for k, v in paper_rules.CASES.items()})
        self.assertEqual(bm.BOOKS, paper_rules.BOOKS)

    def test_17_a_missed_month_gives_one_longer_result(self):
        calc = bm.Calculation(bm.match(self.history)["log"])
        done = [e["session"] for e in self.history if e["kind"] == "rebalance"]
        pairs = paper_rules.report(self.history)["pairs"]
        self.assertEqual([p["months"] for p in pairs], [1, 2, 2])            # February and April were missed.
        for row, a, b in zip(pairs, done, done[1:]):
            for case in bm.CASES:
                m, n = (calc.days[b][f"{k}.{case}"]["equity"]/calc.days[a][f"{k}.{case}"]["equity"] for k in bm.BOOKS)
                self.assertAlmostEqual(float(m-n), row[case]["difference"], 9)

    def test_every_kind_of_company_event_matches(self):
        act = lambda into, ratio, cash=0, **spun: dict(into=into, ratio=ratio, cash=cash, evidence="invented", **(dict(spun=spun) if spun else {}))
        make = test_paper_spinoffs.Books()                                                       # Only for its short invented history.
        h = make.decided(SECOND)
        first = ({"0": act("0", [1, 1], SPUN=[1, 4]), "1": act("BUYER", [1, 2], 3_000_000), "2": act("2", [3, 1], 500_000, TWO=[1, 1], THREE=[2, 5]),
                  "5": act(None, [0, 1], 12_500_000), "6": act("6", [1, 10]), "8": act("BUYER2", [1, 1], 250_000, FOUR=[1, 3])},
                 {"0": 8_000_000, "SPUN": 9_000_000, "BUYER": 15_000_000, "2": 2_000_000, "TWO": 1_500_000, "THREE": 4_000_000, "6": 97_000_000,
                  "BUYER2": 7_000_000, "FOUR": 6_000_000, "9": 11_300_000, "450": 7_770_000}, ("1", "5", "8", "10"), ["10"])
        second = ({"3": act("4", [2, 3]), "7": act("PARTNER", [1, 1], 1_000_000), "9": act("BUYER3", [1, 1], LATE=[1, 5])},
                  {"4": 14_000_000, "BUYER3": 8_000_000}, ("3", "7", "9"), ["7", "9"])
        for actions, prices, gone, carried in (first, second):
            opens = {k: v for k, v in make.opens(**prices).items() if k not in gone}
            history = [*h, make.execute(h, SECOND, opens, actions)]
            with self.subTest(carried=carried):
                self.assertEqual(history[-1]["carried"], carried)
                day = bm.DAYS[bm.DAYS.index(date.fromisoformat(history[-1]["session"]))-1]
                got = bm.match(history, dates=dict.fromkeys(actions, day))
                self.assertLess(got["worst"], bm.TOLERANCE)
                # A payment or spin-off is never called documented, even when the caller gives a date for that share.
                self.assertLessEqual({d["basis"] for d in got["dated"] if d["kind"] in ("payment", "spin")}, {bm.REBUILT})
                self.assertIn(bm.DOCUMENTED, {d["basis"] for d in got["dated"]})
                if carried == ["10"]:
                    self.assertLessEqual({"payment", "spin", "merger", "split", "takeover", "dividend"}, {d["kind"] for d in got["dated"]})

    def test_a_small_error_in_the_paper_result_stops_the_report(self):
        name, last, short = "momentum.original", 1, self.history[:2]
        self.assertLess(bm.match(short)["worst"], bm.TOLERANCE)
        for change in (lambda b: b.update(value=b["value"]*(1+3e-9)), lambda b: b.update(fees=b["fees"]+3e-9), lambda b: b.update(cash=b["cash"]+3e-9), lambda b: b.update(before=b["before"]+3e-9), lambda b: b.update(traded=b["traded"]+3e-9), lambda b: b.update(stuck=[min(b["holdings"])]),
                       lambda b: b["holdings"].update({min(b["holdings"]): b["holdings"][min(b["holdings"])]+3e-9})):
            bad = copy.deepcopy(short)
            change(bad[last]["books"][name])
            with self.assertRaisesRegex(ValueError, "The report is stopped"):
                bm.match(bad)
        bad = copy.deepcopy(short)
        bad[last]["books"][name]["holdings"].popitem()
        with self.assertRaisesRegex(ValueError, "different shares"):
            bm.match(bad)

    def test_the_wrong_funding_is_noticed_by_itself(self):
        """Value before trading and funding have separate checks, so one cannot hide in the other."""
        real = bm.implied_funding
        for off in (3e-9, -3e-9):
            with mock.patch.object(bm, "implied_funding", lambda *a: real(*a)+off), self.assertRaisesRegex(ValueError, "funding differs"):
                bm.match(self.history)
        first, second = [e for e in self.history if e["kind"] == "rebalance"][:2]
        for case, (_, yearly) in bm.CASES.items():
            self.assertAlmostEqual(real(first, second, "momentum."+case), first["books"]["momentum."+case]["value"]*float(yearly)*28/365, 12)

    def test_an_empty_comparison_is_never_a_match(self):
        for history in ([], self.history[:1], [e for e in self.history if e["kind"] == "missed"]):
            with self.subTest(events=len(history)), self.assertRaisesRegex(ValueError, "An empty comparison is not a match"):
                bm.match(history)
        for names in (["momentum.cheap"], ["other.original"]):
            with self.assertRaisesRegex(ValueError, "Unknown books"):
                bm.match(self.history, names)
        short = copy.deepcopy(self.history[:2])
        del short[1]["books"]["momentum.doubled"]
        with self.assertRaisesRegex(ValueError, "do not have the same books"):
            bm.match(short)
        got = bm.match(self.history[:2])
        self.assertEqual([(x["what"], x["book"]) for x in got["excluded"]], [("funding", "all")])

    def test_a_number_that_is_not_real_stops_the_match(self):
        """Thena's check of 23 December. A difference from "not a number" is never larger than the tolerance."""
        name = "momentum.original"
        for bad in (float("nan"), float("inf"), None, True, "1"):
            for key in ("value", "before", "traded", "cash", "fees", "holdings"):
                history = copy.deepcopy(self.history[:2])
                book = history[1]["books"][name]
                if key == "holdings":
                    book[key][min(book[key])] = bad
                else:
                    book[key] = bad
                with self.subTest(key=key, bad=bad), self.assertRaisesRegex(ValueError, "missing or impossible amount.*"+name):
                    bm.match(history)
        for key, bad in (("value", 0), ("value", -1.0), ("before", 0)):          # A negative book would turn every difference negative.
            history = copy.deepcopy(self.history[:2])
            history[1]["books"][name][key] = bad
            with self.subTest(key=key, bad=bad), self.assertRaisesRegex(ValueError, "impossible amount"):
                bm.match(history)
        for more in (dict(tolerance=float("nan")), dict(tolerance=float("inf")), dict(tolerance=0), dict(capital=float("nan"))):
            with self.subTest(more=more), self.assertRaisesRegex(ValueError, "positive numbers"):
                bm.match(self.history[:2], **more)

    def test_every_book_is_checked_or_named(self):
        history = copy.deepcopy(self.history[:2])
        got = bm.match(history)
        self.assertEqual((len(got["books"]), got["unmatched"], dict(bm.summary(got))["Books"]), (6, [], "6 checked"))
        history[1]["books"]["extra.original"] = dict(history[1]["books"]["momentum.original"])
        with self.assertRaisesRegex(ValueError, "unexpected extra.original"):
            bm.match(history)
        got = bm.match(history, ["momentum.original"])
        self.assertEqual(got["unmatched"], sorted(set(history[1]["books"])-{"momentum.original"}))
        self.assertIn("1 checked · NOT CHECKED: benchmark.doubled", dict(bm.summary(got))["Books"])
        self.assertIn("extra.original", dict(bm.summary(got))["Books"])

    def moving(self):
        """(closing prices, carried shares) for the rehearsal. Every close differs from the opens, and halted shares move most."""
        done, marks = [e for e in self.history if e["kind"] == "rebalance"], {}
        for e in done:
            marks[e["session"]] = {k: p for k, p in e["marks"].items() if e["marked"][k] == e["session"]}
        def close(security, day):
            if any(security in e["actions"] for e in done):
                return None
            found = [m[security] for s, m in sorted(marks.items()) if s <= str(day) and security in m]
            return found[-1]*(100+day.day % 7+(9 if any(security in e["carried"] for e in done) else 0))//100 if found else None
        return close, {k for e in done for k in e["carried"]}

    def test_daily_closes_never_change_the_funding(self):
        """Thena's check of 23 December. Funding is charged on the value at the rebalance, in all six books."""
        close, carried = self.moving()
        self.assertTrue(carried)
        plain, daily = bm.match(self.history), bm.match(self.history, closes=close)
        self.assertLess(daily["worst"], bm.TOLERANCE)
        self.assertEqual((daily["counts"]["funding"], len(daily["books"])), (18, 6))
        charged = lambda got: [(e["day"], e["strategy"], e["amount"]) for e in got["log"] if e["kind"] == "funding"]
        self.assertEqual(charged(daily), charged(plain))
        self.assertGreater(sum(e["kind"] == "price" for e in daily["log"]), 20*sum(e["kind"] == "price" for e in plain["log"]))
        text = dict(bm.summary(daily))["Partly compared"]
        self.assertRegex(text, "before on .*value on .*without the carried shares")
        self.assertNotIn("Partly compared", dict(bm.summary(plain)))

    def test_merger_terms_the_paper_record_used_are_accepted_and_listed(self):
        act = lambda ratio: {"1": dict(into="2", ratio=ratio, cash=0, evidence="invented")}
        make = test_paper_spinoffs.Books()
        h = make.decided(SECOND)
        opens = {k: v for k, v in make.opens().items() if k != "1"}
        for ratio, listed in (([1, 1], []), ([1, 10], [("1", F(-9, 10))])):
            history = [*h, make.execute(h, SECOND, opens, act(ratio))]
            with self.subTest(ratio=ratio):
                got = bm.match(history)
                self.assertLess(got["worst"], bm.TOLERANCE)
                self.assertEqual([(a["security"], a["move"]) for a in got["accepted"]], listed)

    def test_terms_into_a_share_that_never_traded_are_listed_too(self):
        make = test_paper_spinoffs.Books()
        h = make.decided(SECOND)
        for price, listed in ((10_000_000, []), (1_000_000, [("1", F(-9, 10))])):
            opens = {k: v for k, v in make.opens(BUYER=price).items() if k != "1"}
            history = [*h, make.execute(h, SECOND, opens, {"1": dict(into="BUYER", ratio=[1, 1], cash=0, evidence="invented")})]
            with self.subTest(price=price):
                got = bm.match(history)
                self.assertLess(got["worst"], bm.TOLERANCE)
                self.assertEqual([(a["security"], a["move"]) for a in got["accepted"]], listed)

    def test_a_spin_off_the_paper_record_used_is_listed_too(self):
        make = test_paper_spinoffs.Books()
        h = make.decided(SECOND)
        for into, cash, new, listed in (("0", 0, 32_000_000, []), ("0", 0, 2_000_000, [("0", F(-3, 4))]), (None, 8_000_000, 8_000_000, []), (None, 1_000_000, 2_000_000, [("0", F(-17, 20))])):
            opens = make.opens(**{"0": 2_000_000, "SPUN": new})
            if into is None:
                opens.pop("0")
            action = dict(into=into, ratio=[1 if into else 0, 1], cash=cash, spun={"SPUN": [1, 4]}, evidence="invented")
            history = [*h, make.execute(h, SECOND, opens, {"0": action})]
            with self.subTest(into=into, cash=cash):
                got = bm.match(history)
                self.assertLess(got["worst"], bm.TOLERANCE)
                self.assertEqual([(a["security"], a["move"]) for a in got["accepted"]], listed)

    def test_a_cash_takeover_the_paper_record_used_is_listed_too(self):
        make = test_paper_spinoffs.Books()
        h = make.decided(SECOND)
        opens = {k: v for k, v in make.opens().items() if k != "1"}
        for cash, listed in ((10_000_000, []), (1_000_000, [("1", F(-9, 10))])):
            history = [*h, make.execute(h, SECOND, opens, {"1": dict(into=None, ratio=[0, 1], cash=cash, evidence="invented")})]
            with self.subTest(cash=cash):
                got = bm.match(history)
                self.assertLess(got["worst"], bm.TOLERANCE)
                self.assertEqual([(a["security"], a["move"]) for a in got["accepted"]], listed)
                self.assertEqual([d for b in bm.Calculation(got["log"]).days[history[-1]["session"]].values() for d in b["doubts"]], [])

    def test_event_dates_say_where_they_came_from(self):
        got = bm.match(self.history)
        self.assertEqual({d["basis"] for d in got["dated"]}, {bm.REBUILT})
        evidence = {e["id"]: e["evidence"] for e in got["log"]}
        self.assertTrue(all(evidence[d["event"]].endswith("reconstructed date") for d in got["dated"]))
        done = [e for e in self.history if e["kind"] == "rebalance"]
        key, at = next((k, n) for n, e in enumerate(done) for k, a in e["actions"].items() if n)
        a, b = (date.fromisoformat(done[n]["session"]) for n in (at-1, at))
        for day, basis in ((bm.DAYS[bm.DAYS.index(a)+3], bm.DOCUMENTED), (b, bm.DOCUMENTED), (a, bm.REBUILT), (bm.DAYS[bm.DAYS.index(b)+1], bm.REBUILT)):   # Only within its own period.
            with self.subTest(day=day):
                rows = [d for d in bm.match(self.history, dates={key: day})["dated"] if d["security"] == key]
                self.assertEqual({d["basis"] for d in rows}, {basis})
                self.assertEqual({d["day"] for d in rows} == {str(day)}, basis == bm.DOCUMENTED)

    def test_every_comparison_left_out_is_listed(self):
        """The paper record carries a halted share at an old price. The ledger has a newer close for it."""
        marks = {}
        for e in self.history:
            if e["kind"] == "rebalance":
                marks[e["session"]] = {k: p for k, p in e["marks"].items() if e["marked"][k] == e["session"]}
        def close(security, day):
            if any(security in e["actions"] for e in done):                       # Replaced or bought out, so it stops trading.
                return None
            found = [m[security] for s, m in sorted(marks.items()) if s <= str(day) and security in m]
            stuck = any(security in e["carried"] and last["session"] < str(day) for last, e in zip(done, done[1:]) if str(day) <= e["session"])
            return None if not found else found[-1]*102//100 if stuck else found[-1]
        done = [e for e in self.history if e["kind"] == "rebalance"]
        carried = {(e["session"], k) for e in done for k in e["carried"]}
        self.assertTrue(carried)
        got = bm.match(self.history, ["benchmark.unborrowed"], 10**7, 1e-5, closes=close)
        self.assertEqual({(x["session"], x["what"]) for x in got["excluded"] if not x.get("partly") and x["what"] != "carried"}, carried)
        for session, _ in carried:
            self.assertEqual({x["what"] for x in got["excluded"] if x["session"] == session and x.get("partly")}, {"value", "before"})
        self.assertIn(f"{next(iter(carried))[1]} on", dict(bm.summary(got))["Left out"])

    def test_a_large_move_in_the_paper_record_is_matched_and_listed(self):
        make = test_paper_spinoffs.Books()
        h = make.decided(SECOND)
        history = [*h, make.execute(h, SECOND, make.opens(**{"0": 3_000_000}), {})]
        got = bm.match(history)
        self.assertLess(got["worst"], bm.TOLERANCE)
        a, = got["accepted"]
        self.assertEqual((a["security"], float(a["move"]), a["day"]), ("0", -.7, history[-1]["session"]))
        self.assertIn("0 -70%", dict(bm.summary(got))["Large moves"])
        last = bm.Calculation(got["log"]).days[history[-1]["session"]]
        self.assertTrue(all(b["complete"] for b in last.values()))              # The whole loss counts.

    def test_a_large_move_with_a_rebuilt_date_stops_when_there_are_daily_closes(self):
        """A split entered on the wrong day looks like a crash and a jump. It must not be confirmed away."""
        make = test_paper_spinoffs.Books()
        h = make.decided(SECOND)
        split = {"0": dict(into="0", ratio=[2, 1], cash=0, evidence="invented")}
        history = [*h, make.execute(h, SECOND, make.opens(**{"0": 5_000_000}), split)]
        real = bm.DAYS[bm.DAYS.index(date.fromisoformat(history[-1]["session"]))-8]
        close = lambda s, day: 5_000_000 if s == "0" and day >= real else 10_000_000
        with self.assertRaisesRegex(ValueError, "reconstructed date. Supply the documented date"):
            bm.match(history, ["momentum.unborrowed"], 10**7, 1e-5, closes=close)
        got = bm.match(history, ["momentum.unborrowed"], 10**7, 1e-5, {"0": real}, close)
        self.assertEqual((got["accepted"], bm.match(history)["accepted"]), ([], []))

    def test_a_crash_the_paper_record_never_priced_is_not_accepted_for_it(self):
        """The share stopped trading before the rebalance, so the paper record carried its old price. Nobody accepted the crash."""
        make = test_paper_spinoffs.Books()
        h = make.decided(SECOND)
        history = [*h, make.execute(h, SECOND, {k: v for k, v in make.opens().items() if k != "0"}, {})]
        self.assertLess(history[-1]["marked"]["0"], history[-1]["session"])
        end = bm.DAYS.index(date.fromisoformat(history[-1]["session"]))
        def close(s, day):
            return 10_000_000 if s != "0" or day < bm.DAYS[end-8] else 3_000_000 if day < bm.DAYS[end-3] else None
        got = bm.match(history, ["momentum.unborrowed"], 10**7, 1e-5, closes=close)
        self.assertEqual(got["accepted"], [])
        doubts, = (b["doubts"] for b in bm.Calculation(got["log"]).days[history[-1]["session"]].values())
        self.assertEqual([(d["security"], d["day"]) for d in doubts], [("0", str(bm.DAYS[end-8]))])

    def test_a_crash_between_rebalances_is_accepted_with_daily_closes(self):
        make = test_paper_spinoffs.Books()
        h = make.decided(SECOND)
        history = [*h, make.execute(h, SECOND, make.opens(**{"0": 3_000_000}), {})]
        real = bm.DAYS[bm.DAYS.index(date.fromisoformat(history[-1]["session"]))-8]
        got = bm.match(history, ["momentum.unborrowed"], 10**7, 1e-5, closes=lambda s, day: 3_000_000 if s == "0" and day >= real else 10_000_000)
        self.assertEqual([(a["security"], a["day"]) for a in got["accepted"]], [("0", str(real))])

    def test_command(self):
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(bm.main(["--rehearse"]), 0)
        self.assertIn("matched", out.getvalue())


if __name__ == "__main__":
    unittest.main()
