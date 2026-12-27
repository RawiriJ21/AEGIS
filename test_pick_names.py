"""Which company a share about to be bought is at the open. Invented companies, records and prices. Thena's case of 27 December 2026 and its neighbours."""
from contextlib import redirect_stdout
from datetime import date, datetime, time
from io import StringIO
import json
import unittest
from unittest.mock import patch

import corporate_actions as ca
import forward_paper as v1
import paper_inputs as pi
import paper_journal as pj
import paper_rules as rules
import paper_run as run
import paper_year
from test_corporate_actions import OPEN, Case as Records, place
from test_paper_run import DEC, JAN, Case as Months

DAY, LAST = "2027-01-29", "2027-02-01"             # The decision and the open.
FIRST = v1.schedule(DEC)["opening"].date()         # The first open of the test, 4 January 2027.
MID = "2027-01-04"


class Rules(Records):
    """`at_open` alone. The expected answers were worked out by hand."""
    def names(self, symbol="AAA", since=DAY, until=LAST):
        seen = ca.read(self.feed, [symbol], date(2027, 1, 1), date(2027, 5, 1), lambda: datetime(2027, 2, 1, 22, tzinfo=v1.NY))
        return ca.at_open(symbol, since, seen["records"], until)

    def move(self, old, new, day=LAST, n=5, **more):
        return self.add("name_change", old, day, new_symbol=new, **more, **({"id": f"{n}0000000-0000-4000-8000-000000000001"} if n else {}))

    def test_the_same_owner(self):
        self.assertEqual(self.names(), ("AAA", None))
        self.add("cash_dividend", "AAA", LAST, rate=1)
        self.move("BBB", "CCC")                                              # Somebody else's.
        self.assertEqual(self.names(), ("AAA", None))

    def test_a_rename_with_and_without_reuse(self):
        self.move("AAA", "ZZZ")
        self.assertEqual(self.names(), ("ZZZ", None))
        for other in (1, 9):                                                 # Either record can come first.
            row = self.move("BBB", "AAA", n=other)
            self.assertEqual(self.names(), ("ZZZ", None))
            self.feed.drop(row)

    def test_only_renames_after_the_decision_and_up_to_the_open_count(self):
        for day, want in (("2027-01-28", "AAA"), ("2027-01-30", "ZZZ"), (LAST, "ZZZ"), ("2027-02-02", "AAA")):
            with self.subTest(day=day):
                self.feed.rows.clear()
                self.move("AAA", "ZZZ", day)
                self.assertEqual(self.names(), (want, None))

    def test_two_steps(self):
        self.move("AAA", "ZZZ", "2027-01-30")
        self.move("ZZZ", "YYY", LAST, n=6)
        self.assertEqual(self.names(), ("YYY", None))

    def test_a_symbol_that_was_taken_although_nobody_left_it(self):
        self.move("BBB", "AAA")
        name, why = self.names()
        self.assertIsNone(name)
        self.assertIn("BBB takes the symbol AAA", why)

    def test_a_share_that_ended_has_no_symbol(self):
        """Another company took its symbol. Any bar under it is that company's."""
        for kind, fields in (("cash_merger", dict(rate=30, currency="USD")), ("stock_merger", dict(acquirer_symbol="BUY", acquirer_rate=1, acquiree_rate=2)), ("worthless_removal", {}), ("redemption", dict(rate=5))):
            with self.subTest(kind=kind):
                self.feed.rows.clear()
                self.add(kind, "AAA", LAST, **fields)
                self.assertEqual(self.names()[0], "")
                self.move("BBB", "AAA")
                self.assertEqual(self.names()[0], "")
        self.feed.rows.clear()
        self.add("cash_merger", "AAA", "2027-02-02", rate=30, currency="USD")
        self.assertEqual(self.names(), ("AAA", None))                        # It ends the day after.

    def test_a_buyer_does_not_end(self):
        self.add("stock_merger", "TGT", LAST, acquirer_symbol="AAA", acquirer_rate=1, acquiree_rate=2)
        self.assertEqual(self.names(), ("AAA", None))

    def test_a_rename_with_a_gap(self):
        for gap in (dict(new_symbol=None), dict(process_date=None)):
            with self.subTest(gap=gap):
                self.feed.rows.clear()
                self.move("AAA", "ZZZ").update(gap)
                self.assertIsNone(self.names()[0])
                self.assertIn("no usable", self.names()[1])

    def test_a_stock_list_that_is_behind(self):
        row = self.move("AAA", "ZZZ", DAY)                                    # Given up on the day of the list, which still shows it.
        self.assertIsNone(self.names()[0])
        self.assertIn("still shows it", self.names()[1])
        self.move("BBB", "AAA", DAY, n=6)                                     # Unless another share took it that day. Then the list means that one.
        self.assertEqual(self.names(), ("AAA", None))
        self.feed.drop(row)
        self.assertEqual(self.names(), ("AAA", None))

    def test_two_shares_that_take_one_symbol(self):
        self.move("AAA", "ZZZ")
        self.move("BBB", "ZZZ", n=6)
        self.assertIn("two shares take the symbol ZZZ", self.names()[1])

    def judge(self, held, fresh, ids, given=(), until=OPEN):
        seen = ca.read(self.feed, [*(s for p in held.values() for s in p["symbols"]), *fresh.values()], date(2026, 11, 1), date(2027, 5, 1), lambda: datetime(2027, 2, 1, 22, tzinfo=v1.NY))
        return ca.collect(seen, held, until, ids, fresh=fresh, dates=ca.dates(ids, dict(given), DAY))

    def test_a_new_name_that_the_stock_list_gives_to_another_company(self):
        ids = {"AAA": "CIK-1", "ZZZ": "CIK-2"}
        self.move("AAA", "ZZZ", new_cusip="000000AAB")
        got = self.judge({}, {"CIK-1": "AAA"}, ids)
        self.assertEqual((got["renamed"], got["withheld"]), ({"CIK-1": None}, {}))
        self.assertIn("ZZZ belongs to CIK-2", got["unsure"]["CIK-1"])
        row = self.move("ZZZ", "YYY", n=6)                                    # It left on the same day.
        self.assertEqual(self.judge({}, {"CIK-1": "AAA"}, ids)["renamed"], {"CIK-1": "ZZZ"})
        self.feed.drop(row)
        self.add("cash_merger", "ZZZ", LAST, rate=30, currency="USD")        # Or it was bought up, and the buyer took its name.
        self.assertEqual(self.judge({}, {"CIK-1": "AAA"}, ids)["renamed"], {"CIK-1": "ZZZ"})
        self.feed.rows[-1][1]["acquiree_cusip"] = "000000AAB"                        # But if the records say that it ended itself, there is nothing to buy.
        self.assertEqual(self.judge({}, {"CIK-1": "AAA"}, ids)["renamed"], {"CIK-1": None})

    def test_a_holding_can_take_a_name_that_is_left_on_the_opening_day(self):
        """This lost the whole month before."""
        ids = {"AAA": "CIK-1", "ZZZ": "CIK-2"}
        self.move("AAA", "ZZZ")
        self.assertIn("belongs to CIK-2", str(self.judge({"CIK-1": place()}, {}, ids)["withheld"]))
        self.move("ZZZ", "YYY", n=6)
        got = self.judge({"CIK-1": place()}, {}, ids)
        self.assertEqual((got["withheld"], got["renamed"]), ({}, {"CIK-1": "ZZZ"}))

    def test_a_merger_partner_that_was_renamed(self):
        """Nobody holds or buys it, so only the merger leads to it."""
        self.add("stock_merger", "AAA", "2027-01-20", acquirer_symbol="BUY", acquirer_rate=1, acquiree_rate=1)
        ids = {"AAA": "CIK-1", "BUY": "CIK-4"}
        self.assertEqual(self.judge({"CIK-1": place()}, {}, ids)["renamed"], {"CIK-4": "BUY"})
        self.move("BUY", "NEW")
        self.move("BBB", "BUY", n=6)
        self.assertEqual(self.judge({"CIK-1": place()}, {}, ids)["renamed"], {"CIK-4": "NEW"})
        self.feed.drop(self.feed.rows[1][1])
        self.assertIn("more than one symbol", str(self.judge({"CIK-1": place()}, {}, ids)["withheld"]))

    def test_a_new_company_that_takes_the_name_of_its_parent(self):
        """The parent left the symbol on the very day from which it means the new company."""
        self.move("AAA", "PPP", "2027-01-30")                                 # After the decision. Its day decides, not that of the stock list.
        self.add("spin_off", "AAA", "2027-01-30", new_symbol="AAA", source_rate=4, new_rate=1)
        names = {"PPP": "CIK-1", "AAA": "CIK-3"}
        self.assertEqual(ca.current("CIK-3", names, ca.read(self.feed, ["AAA"], date(2027, 1, 1), date(2027, 5, 1), lambda: datetime(2027, 2, 1, 22, tzinfo=v1.NY))["records"], LAST,
                                    ca.dates(names, {"AAA": dict(effective="2027-01-30")}, DAY)), "AAA")
        self.feed.rows.clear()
        self.move("AAA", "PPP", "2027-01-20")
        self.add("spin_off", "AAA", "2027-01-20", new_symbol="AAA", source_rate=4, new_rate=1)
        got = self.judge({"CIK-1": place("AAA", "PPP")}, {}, {"PPP": "CIK-1", "AAA": "CIK-3"}, {"AAA": dict(effective="2027-01-20")})
        self.assertEqual((got["withheld"], got["renamed"].get("CIK-3")), ({}, "AAA"))     # Withheld for good before: the spin-off counted as the new company's own.
        self.add("cash_dividend", "AAA", "2027-01-25", rate=1, cusip="NEWNEWNEW")
        self.assertIn("event of their own", str(self.judge({"CIK-1": place("AAA", "PPP")}, {}, {"PPP": "CIK-1", "AAA": "CIK-3"}, {"AAA": dict(effective="2027-01-20")})["withheld"]))


class Copies(Records):
    def test_a_copy_left_out_is_never_the_counted_payout(self):
        """Year 313. The counted payout got a new ID, and the copy a person had left out was taken for it."""
        first, copy = self.add("cash_dividend", "AAA", "2027-01-20", rate=0.5), self.add("cash_dividend", "AAA", "2027-01-20", rate=0.5)
        note = self.note(copy, ca.LEAVE)
        used = self.collect(settled=[note])
        self.assertEqual(list(used["booked"]), [first["id"]])
        old, first["id"] = first["id"], "11111111-0000-4000-8000-000000000001"      # It sorts after the copy.
        later = dict(held={"CIK-1": place(marked=LAST)}, until=date(2027, 3, 1), booked=used["booked"])
        self.assertEqual((self.collect(**later, settled=[note])["withheld"]), {})
        self.feed.drop(first)                                                # Withdrawn. The copy must not hide that.
        self.assertIn("withdrawn after it was counted", str(self.collect(**later, settled=[note])["withheld"]))
        self.assertIn(old, used["booked"])


class Before(Records):
    def test_a_payout_counted_for_the_old_holder_stays_with_it(self):
        """Year 516. CIK-1 was paid as AAA and then renamed. CIK-2 took AAA, and we bought it later. Both claimed that payout, and every later month was lost."""
        paid = self.add("cash_dividend", "AAA", "2027-01-06", rate=0.5, cusip="111111100")
        used = self.collect()["booked"]
        self.assertEqual(used[paid["id"]]["holding"], "CIK-1")
        self.add("name_change", "AAA", "2027-01-11", new_symbol="ZZZ", old_cusip="111111100", new_cusip="111111118")
        self.add("name_change", "BBB", "2027-01-15", new_symbol="AAA", old_cusip="222222200", new_cusip="222222218")
        held = {"CIK-1": place("ZZZ", marked=LAST), "CIK-2": place("AAA", since=LAST, marked=LAST)}
        look = lambda: ca.collect(self.capture(held, booked=used), held, date(2027, 3, 1), {"ZZZ": "CIK-1", "AAA": "CIK-2"}, booked=used)
        self.assertEqual((look()["withheld"], look()["events"]), ({}, {}))
        paid["rate"] = 0.6                                                   # A correction still concerns the one that was paid, and only that one.
        self.assertEqual(list(look()["withheld"]), ["CIK-1"])


class Reused(Months):
    """Whole months through the real steps. At the open the old symbol means another company, which costs $50."""
    def setUp(self):
        super().setUp()
        self.j.start(DEC)
        self.decide(DEC)
        self.key, self.old = next((k, s) for k, s in ca.picks(self.j.history())[0].items() if k == self.j.history()[-1]["ranking"][0][0])
        self.taken = "ZYX"
        self.now, self.names = rules.marks_window(v1.schedule(DEC))[0], {}
        self.market.today = FIRST

    def send(self, request, symbols, token):
        """`self.names` = {symbol at the open: the symbol whose price it has, or a price}."""
        self.asked = getattr(self, "asked", set()) | set(symbols)
        bars = {}
        for s in symbols:
            means = self.names.get(s, s) if request.names == FIRST else s
            if means is None:
                continue
            p = means if isinstance(means, int) else float(self.market.price(means, request.first))
            bars[s] = [dict(t=datetime.combine(request.first, time(), v1.NY).isoformat(), o=p, h=p, l=p, c=p, v=10_000)]
        return json.dumps(dict(bars=bars, next_page_token=None)).encode()

    def go(self):
        digest, _, result = run.record(self.j, self.send, self.feed)
        self.assertEqual(self.j.verify()["unaudited"], 0)
        event = self.j.history()[-1]
        return event, self.j.audit(digest), result, event["books"]["momentum.original"]["holdings"]

    def true(self):
        return round(float(self.market.price(self.old, FIRST))*1e6)

    def leaves(self, day=MID):
        self.names[self.taken] = self.old
        return self.feed.add("name_change", self.old, day, new_symbol=self.taken)

    def takes(self):
        self.names[self.old] = 50
        return self.feed.add("name_change", "QQQ", MID, new_symbol=self.old)

    def test_an_unchanged_owner_is_bought_at_its_price(self):
        event, audit, result, held = self.go()
        self.assertEqual((event["marks"][self.key], audit["renamed"], result["unsure"]), (self.true(), {}, {}))
        self.assertIn(self.key, held)
        self.assertEqual((len(ca.picks(self.j.history()[:-1])[0]), ca.picks(self.j.history())), (500, ({}, None)))
        self.decide(JAN)
        self.assertEqual(ca.picks(self.j.history()), ({k: self.j.history()[-1]["symbols"][k] for k, _ in self.j.history()[-1]["ranking"] if k not in ca.positions(self.j.history())}, str(JAN)))
        self.assertLessEqual(set(ca.picks(self.j.history()[:-2])[0].values()), set(audit["trail"]["capture"]["symbols"]))

    def test_a_rename_without_reuse_is_bought_under_its_new_name(self):
        """It waited in cash for a month before."""
        self.leaves()
        self.names[self.old] = None
        event, audit, _, held = self.go()
        self.assertEqual((event["marks"][self.key], audit["renamed"]), (self.true(), {self.key: self.taken}))
        self.assertIn(self.key, held)
        self.assertNotIn(self.old, self.asked)

    def test_thenas_case_the_old_symbol_is_reused(self):
        self.leaves()
        self.takes()
        event, audit, _, held = self.go()
        self.assertEqual((event["marks"][self.key], audit["renamed"]), (self.true(), {self.key: self.taken}))
        self.assertIn(self.key, held)
        self.assertEqual([(r["symbol"], r["new_symbol"], r["day"]) for r in audit["trail"]["capture"]["records"]], [(self.old, self.taken, MID), ("QQQ", self.old, MID)])    # The dates are kept.

    def test_half_the_records_leave_it_in_cash(self):
        self.takes()
        event, audit, result, held = self.go()
        self.assertEqual((audit["renamed"], event["unpriced"]), ({self.key: None}, [self.key]))
        self.assertNotIn(self.key, held)
        self.assertNotIn(self.key, event["marks"])
        self.assertNotIn(self.old, self.asked)                               # Nothing is asked for it, so no wrong price can be saved.
        self.assertIn("QQQ takes the symbol", result["unsure"][self.key])
        with redirect_stdout(StringIO()) as said:
            run.say_unsure(result, self.j.history())
        self.assertRegex(said.getvalue(), f"^NOT BOUGHT, its place stays in cash · {self.old} · {self.key} · QQQ takes the symbol")
        self.assertAlmostEqual(event["books"]["momentum.original"]["cash"], .01, 4)

    def test_a_missing_bar_is_still_a_missing_price(self):
        self.names[self.old] = None
        event, audit, _, held = self.go()
        self.assertEqual((audit["renamed"], event["unpriced"]), ({}, [self.key]))
        self.assertNotIn(self.key, held)

    def test_the_old_holder_keeps_its_own_price_next_month(self):
        self.go()
        self.market.today = JAN
        self.decide(JAN)
        opening = v1.schedule(JAN)["opening"].date()
        for old, new, n in ((self.old, self.taken, 1), ("QQQ", self.old, 2)):
            self.feed.add("name_change", old, str(opening), new_symbol=new, id=f"{n}0000000-0000-4000-8000-000000000001")
        self.market.today, self.now = opening, rules.marks_window(v1.schedule(JAN))[0]
        mean = {self.taken: self.old, self.old: 50}
        with patch.object(self, "send", lambda r, symbols, token: json.dumps(dict(next_page_token=None, bars={s: [dict(t=datetime.combine(r.first, time(), v1.NY).isoformat(), v=10_000, **dict.fromkeys(
                "ohlc", m if isinstance(m := mean.get(s, s), int) else float(self.market.price(m, r.first))))] for s in symbols})).encode()):
            event = self.go()[0]
        self.assertEqual(event["marks"][self.key], round(float(self.market.price(self.old, opening))*1e6))

    def test_more_than_five_unsettled_names_withhold_the_month(self):
        """And they are not the provider's failure, so the month is not excused."""
        names = [s for _, s in sorted(ca.picks(self.j.history())[0].items())][-6:]
        for i, s in enumerate(names):
            self.feed.add("name_change", f"QQ{'ABCDEF'[i]}", MID, new_symbol=s)
        with self.assertRaisesRegex(rules.Withheld, "Too many opening prices"):
            run.record(self.j, self.send, self.feed)
        self.assertEqual((self.j.history()[-1]["kind"], self.j.history()[-1]["cause"]), ("attempt", rules.OURS))
        self.feed.rows.pop()
        self.assertEqual(len(self.go()[0]["unpriced"]), 5)

    def test_the_saved_evidence_is_worked_out_again(self):
        self.takes()
        _, audit, _, _ = self.go()
        record, past = self.j.records()[-1], self.j.history()[:-1]
        data = dict(opens={k: p for k, p in record["event"]["marks"].items()}, actions={})
        pj.check_audit(past, record["event"], data, audit)
        t = audit["trail"]
        less = dict(t["capture"], symbols=[s for s in t["capture"]["symbols"] if s != self.old])
        for bad, words in ((dict(audit, renamed={}), "do not follow"), (dict(audit, renamed={self.key: self.taken}), "do not follow"),
                           (dict(audit, trail={k: v for k, v in t.items() if k != "plan"}), "another plan"), (dict(audit, trail=dict(t, plan=1)), "another plan"),
                           (dict(audit, trail=dict(t, capture=less)), "every share to be bought"), (dict(audit, trail=dict(t, capture=dict(t["capture"], records=[]))), "do not follow")):
            with self.subTest(words=words), self.assertRaisesRegex(ValueError, words):
                pj.check_audit(past, record["event"], data, bad)
        with self.assertRaisesRegex(ValueError, "not known, so it cannot have a price"):
            pj.check_audit(past, record["event"], dict(data, opens=dict(data["opens"], **{self.key: 1})), audit)

    def test_only_a_share_to_be_bought_can_be_without_a_symbol(self):
        with self.assertRaisesRegex(ValueError, "Only a share that is about to be bought"):
            pi.wanted(DEC, self.j.history(), None, {"CIK-5": None})
        self.go()
        self.decide(JAN)
        with self.assertRaisesRegex(ValueError, "Only a share that is about to be bought"):
            pi.wanted(JAN, self.j.history(), None, {self.key: None})

    def test_the_real_journal_needs_the_records(self):
        with patch.object(pj.Journal, "live", True), patch.object(pj, "_allowed"), self.assertRaisesRegex(ValueError, "needs the corporate action records"):
            pj.take_opening(self.j, DEC, self.send, source="invented")

    def test_open_a_rename_that_was_never_recorded(self):
        """OPEN, for Thena. This is the first example exactly. Without any record nothing shows it, and the price of the new owner is used."""
        self.names[self.old] = 50
        self.assertEqual(self.go()[0]["marks"][self.key], 50_000_000)


class Proposal(unittest.TestCase):
    """NOT IN USE. One more request for each share about to be bought: its close on the decision day, under the name of the opening day.

    The ranking froze that close. If the symbol means another company by then, the close is that company's and does not fit. It sees nothing
    if the provider ignores the date and answers for the text of the symbol alone. Nobody has tried that at the real provider.
    """
    def closes(self, literal):
        """(share, frozen close, the close the extra request would show) after one unrecorded rename with reuse."""
        import random
        world = paper_year.World(random.Random(5))
        a, b, day, opening = world.companies[10], world.companies[11], DEC, FIRST
        old, world.today = a.symbol(day), opening
        close = lambda names: json.loads(world(pi.Request("raw", day, day, names), [old], None))["bars"][old][0]["c"]
        frozen = close(day)
        a.names.append((opening, "ZZZQ"))
        b.names.append((opening, old))
        return frozen, close(day if literal else opening)

    def test_it_shows_an_unrecorded_reuse(self):
        frozen, shown = self.closes(literal=False)
        self.assertGreater(abs(shown/frozen-1), .01)

    def test_it_shows_nothing_if_the_provider_ignores_the_date(self):
        frozen, shown = self.closes(literal=True)
        self.assertEqual(frozen, shown)


if __name__ == "__main__":
    unittest.main()
