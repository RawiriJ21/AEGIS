"""T97. Claude's review of the opening conflicts (#158). Invented companies and notices only.

Two sides: a share whose way is clear must keep its price, and a holding must not cost a whole month for a gap that decides nothing.
"""
from datetime import date, datetime
import random
import unittest

import corporate_actions as ca
import forward_paper as v1
import paper_rules as rules
import test_pick_names as fixture
import test_paper_run
from test_corporate_actions import Case, place
from test_paper_run import DEC, JAN, Case as Months

DAY, LAST = fixture.DAY, fixture.LAST
A, B, C, D = (n*9 for n in "1234")


class Notices(Case):
    names, move, judge = fixture.Rules.names, fixture.Rules.move, fixture.Rules.judge

    def now(self, dates, until=LAST):
        """The symbol of CIK-1, which is known under every name in `dates`."""
        seen = ca.read(self.feed, list(dates), date(2027, 1, 1), date(2027, 5, 1), lambda: datetime(2027, 2, 1, 22, tzinfo=v1.NY))
        return ca.current("CIK-1", {n: "CIK-1" for n in dates}, seen["records"], until, dates)


class ClearWays(Notices):
    def test_a_new_security_id_between_two_renames(self):
        """A reverse split changes the ID and often keeps the symbol. That is one chain, and the pick stayed in cash for it."""
        split = lambda **k: self.add("reverse_split", "ZZZ", "2027-01-31", old_rate=10, new_rate=1, old_cusip=B, new_cusip=C, **k)
        for name, middle in (("no new symbol", split), ("the same symbol", lambda: split(new_symbol="ZZZ")), ("only a new ID", lambda: self.move("ZZZ", "ZZZ", "2027-01-31", n=7, old_cusip=B, new_cusip=C))):
            with self.subTest(name=name):
                self.feed.rows.clear()
                self.move("AAA", "ZZZ", "2027-01-30", old_cusip=A, new_cusip=B)
                last = self.move("ZZZ", "DDD", n=6, old_cusip=C, new_cusip=D)
                self.assertIsNone(self.names()[0])                           # The link is missing.
                middle()
                self.assertEqual(self.names(), ("DDD", None))
                last["old_cusip"] = B                                        # The ID it had before is not the one it has now.
                self.assertIsNone(self.names()[0])

    def test_a_split_on_the_day_of_the_rename(self):
        """Then the notice of the rename can name either ID."""
        for old in (B, C):
            self.feed.rows.clear()
            self.move("AAA", "ZZZ", "2027-01-30", old_cusip=A, new_cusip=B)
            self.add("reverse_split", "ZZZ", LAST, old_rate=10, new_rate=1, old_cusip=B, new_cusip=C)
            self.move("ZZZ", "DDD", n=6, old_cusip=old, new_cusip=D)
            self.assertEqual(self.names(), ("DDD", None))

    def test_two_new_ids_settle_nothing(self):
        self.move("AAA", "ZZZ", "2027-01-30", old_cusip=A, new_cusip=B)
        for i, new in enumerate((C, D)):
            self.add("reverse_split", "ZZZ", "2027-01-31", old_rate=10, new_rate=1, old_cusip=B, new_cusip=new, id=f"{i+1}0000000-0000-4000-8000-000000000002")
        for old in (C, D):
            row = self.move("ZZZ", "DDD", n=6, old_cusip=old, new_cusip=old)
            self.assertIsNone(self.names()[0])
            self.feed.drop(row)

    def test_a_symbol_that_was_left_is_free_even_if_the_new_id_is_missing(self):
        """The holding takes it. Where the other company went decides nothing here, and it cost the whole month."""
        self.move("AAA", "ZZZ", old_cusip=A, new_cusip=A)
        ids = {"AAA": "CIK-1", "ZZZ": "CIK-2"}
        self.assertIn("belongs to CIK-2", str(self.judge({"CIK-1": place()}, {}, ids)["withheld"]))
        self.move("ZZZ", "YYY", n=6, old_cusip=B).update(new_cusip=None)
        got = self.judge({"CIK-1": place()}, {}, ids)
        self.assertEqual((got["withheld"], got["renamed"]), ({}, {"CIK-1": "ZZZ"}))
        self.assertEqual(self.judge({}, {"CIK-2": "ZZZ"}, ids)["renamed"], {"CIK-2": None})      # But CIK-2 itself is not bought under YYY.

    def test_an_announced_end_without_a_day_waits(self):
        """Holdings wait for such a record. A merger partner, or a pick, now does the same if it is processed after the open."""
        ids = {"AAA": "CIK-1", "BUY": "CIK-4"}
        self.add("stock_merger", "AAA", "2027-01-20", acquirer_symbol="BUY", acquirer_rate=1, acquiree_rate=1)
        deal = self.add("cash_merger", "BUY", "2027-03-15", rate=5, currency="USD")
        deal["effective_date"] = None
        self.assertEqual(self.judge({"CIK-1": place()}, {}, ids)["withheld"], {})
        self.assertEqual(self.names("BUY"), ("BUY", None))
        self.assertEqual(self.now({"BUY": DAY, "BUYX": DAY}), None)
        for day in (LAST, None):                                             # Processed by the open, or nobody knows when.
            deal["process_date"] = day
            self.assertIsNone(self.names("BUY")[0])
            self.assertIn("CIK-4", str(self.judge({"CIK-1": place()}, {}, ids)["withheld"]))

    def test_an_early_name_that_was_somebody_elses_first(self):
        """ZZZ went to QQQ before our company took it. That move is not ours, and it cost the whole month."""
        self.move("ZZZ", "QQQ", "2027-01-10")
        self.move("AAA", "ZZZ", "2027-01-20", n=6)
        self.assertEqual(self.now({"AAA": "2027-01-05", "ZZZ": DAY}), "ZZZ")
        self.move("ZZZ", "DDD", n=7)                                          # From then on it is ours.
        self.assertEqual(self.now({"AAA": "2027-01-05", "ZZZ": DAY}), "DDD")

    def test_a_symbol_we_left_that_somebody_takes_later(self):
        self.move("AAA", "ZZZ", "2027-01-10")
        self.move("BBB", "AAA", "2027-01-20", n=6)
        self.assertEqual(self.now({"AAA": "2027-01-05", "ZZZ": DAY}), "ZZZ")

    def test_there_and_back(self):
        self.move("AAA", "ZZZ", "2027-01-10")
        self.move("ZZZ", "AAA", "2027-01-20", n=6)
        self.assertEqual(self.now({"AAA": DAY, "ZZZ": "2027-01-10"}), "AAA")


class NoWay(Notices):
    def test_one_security_that_leaves_a_symbol_twice(self):
        """Two days, two destinations. One notice corrects the other, and nothing says which."""
        self.move("AAA", "YYY", "2027-01-30", old_cusip=A, new_cusip=A)
        again = self.move("AAA", "ZZZ", n=6, old_cusip=A, new_cusip=A)
        self.assertIn("given up on 2027-01-30, and again on 2027-02-01", self.names()[1])
        self.assertIn("again on", str(self.judge({"CIK-1": place()}, {}, {"AAA": "CIK-1"})["withheld"]))
        again["old_cusip"] = again["new_cusip"] = B                          # Another security. It must have taken AAA in between, and that is not our concern.
        self.assertEqual(self.names(), ("YYY", None))
        self.feed.rows.clear()                                               # There, back, and away again is one way.
        for n, (old, new, day) in enumerate((("AAA", "YYY", "2027-01-30"), ("YYY", "AAA", "2027-01-31"), ("AAA", "ZZZ", LAST)), 1):
            self.move(old, new, day, n=n, old_cusip=A, new_cusip=A)
        self.assertEqual(self.names(), ("ZZZ", None))

    def test_a_stranger_takes_the_symbol_of_a_company_with_two_names(self):
        self.move("AAA", "ZZZ", "2027-01-20")
        self.assertEqual(self.now({"AAA": "2027-01-05", "ZZZ": DAY}), "ZZZ")
        self.move("BBB", "ZZZ", n=6)
        self.assertIsNone(self.now({"AAA": "2027-01-05", "ZZZ": DAY}))

    def test_two_shares_take_the_second_name(self):
        self.move("AAA", "ZZZ")
        self.assertEqual(self.now({"AAA": DAY, "ZZZ": LAST}), "ZZZ")
        self.move("BBB", "ZZZ", n=6)
        self.assertIsNone(self.now({"AAA": DAY, "ZZZ": LAST}))

    def test_a_company_with_two_names_that_ended(self):
        self.move("AAA", "ZZZ", "2027-01-20")
        end = self.add("cash_merger", "ZZZ", LAST, rate=5, currency="USD")
        self.assertIsNone(self.now({"AAA": "2027-01-05", "ZZZ": DAY}))
        for day, want in (("2027-02-02", "ZZZ"), ("2027-01-20", "ZZZ")):      # After the open, or the end of the company that had ZZZ before.
            end["effective_date"] = day
            self.assertEqual(self.now({"AAA": "2027-01-05", "ZZZ": DAY}), want)

    def test_new_shares_that_were_renamed_and_then_split(self):
        """The price was asked for under the new symbol, but its split was only looked for under the old one. Half the money was gone."""
        self.add("stock_merger", "AAA", "2027-01-20", acquirer_symbol="BUY", acquirer_rate=1, acquiree_rate=1)
        self.move("BUY", "NEW", "2027-01-30")
        ids, held = {"AAA": "CIK-1", "BUY": "CIK-4"}, {"CIK-1": place()}
        self.assertEqual(self.judge(held, {}, ids)["renamed"], {"CIK-4": "NEW"})
        for kind, fields in (("forward_split", dict(old_rate=1, new_rate=2)), ("cash_dividend", dict(rate=1)), ("cash_merger", dict(rate=9, currency="USD"))):
            with self.subTest(kind=kind):
                row = self.add(kind, "NEW", LAST, **fields)
                self.assertIn("CIK-1", self.judge(held, {}, ids)["withheld"])
                self.feed.drop(row)
        self.add("forward_split", "NEW", "2027-01-25", old_rate=1, new_rate=2, cusip=D)   # Before it had that symbol it was somebody else's.
        self.assertEqual(self.judge(held, {}, ids)["withheld"], {})

    def test_the_order_of_the_records_never_decides(self):
        """600 random sets of notices, each with three orders of the record IDs."""
        rnd = random.Random(158)
        fields = dict(name_change=lambda s: dict(new_symbol=s), reverse_split=lambda s: dict(old_rate=10, new_rate=1, new_symbol=s), cash_merger=lambda s: dict(rate=100, currency="USD"), cash_dividend=lambda s: dict(rate=1))
        kinds, symbols, days = ["name_change"]*3+list(fields), ["AAA", "BBB", "ZZZ", "YYY"], ["2027-01-12", "2027-01-20", "2027-01-30", LAST]
        settled = 0
        for _ in range(600):
            rows, found = [(rnd.choice(kinds), rnd.choice(symbols), rnd.choice(days), rnd.choice(symbols)) for _ in range(rnd.randint(1, 4))], set()
            for _ in range(3):
                self.feed.rows.clear()
                for (kind, symbol, day, new), n in zip(rows, rnd.sample(range(10, 99), len(rows))):
                    self.add(kind, symbol, day, id=f"{n}000000-0000-4000-8000-000000000001", **fields[kind](new))
                got = self.judge({"CIK-1": place()}, {"CIK-2": "BBB"}, {"AAA": "CIK-1", "BBB": "CIK-2"})
                events = {k: [{f: v for f, v in e.items() if f not in ("ref", "evidence")} for e in each] for k, each in got["events"].items()}
                found.add(repr((sorted(got["withheld"]), got["renamed"], events, self.now({"AAA": DAY, "ZZZ": DAY}))))
            self.assertEqual(len(found), 1, rows)
            settled += "([], {" in found.pop()
        self.assertGreater(settled, 200)                                      # Most sets must have an answer, or this shows nothing.


class ThroughJournal(Months):
    record, decide = Months.record, Months.decide
    january, other = test_paper_run.Month.january, test_paper_run.Month.other

    def test_half_the_money_of_a_merged_holding(self):
        """The buyer changes its symbol after the merger and then splits two for one. Both records are complete."""
        key, buyer, merger = self.january()
        old = buyer["symbol"]
        merger.update(acquirer_symbol=old, acquirer_cusip=self.feed.cusip(old))
        self.feed.add("name_change", old, "2027-01-30", new_symbol="NEWCO")
        self.feed.add("forward_split", "NEWCO", LAST, old_rate=1, new_rate=2)
        self.market.splits[old] = date(2027, 2, 1), 2
        self.market.today = v1.schedule(JAN)["opening"].date()
        before = len(self.j.records())
        with self.assertRaisesRegex(ValueError, "forward split of NEWCO.*an event of their own"):
            test_paper_run.run.record(self.j, self.other(buyer), self.feed)
        self.assertFalse([r for r in self.j.records()[before:] if r["event"]["kind"] == "rebalance"])


class EqualCloses(unittest.TestCase):
    def test_equal_closes_prove_nothing(self):
        """OPEN. Thena's question of 28 December about the extra price request, which is not in use.

        No record shows the change, and by chance both companies closed at the same price. The comparison is satisfied, and the open is that of the wrong one.
        """
        from paper_year import World
        import json
        import paper_inputs as pi
        world, opening = World(random.Random(5)), fixture.FIRST
        ours, other = world.companies[10], world.companies[11]
        old, world.today = ours.symbol(DEC), opening
        ask = lambda day, field: json.loads(world(pi.Request("raw", day, day, opening), [old], None))["bars"][old][0][field]
        other.base[DEC] = ours.base[DEC]
        frozen, true = ask(DEC, "c"), ask(opening, "o")
        ours.names.append((opening, "ZZZQ"))
        other.names.append((opening, old))
        self.assertEqual(ask(DEC, "c"), frozen)
        self.assertNotEqual(ask(opening, "o"), true)


if __name__ == "__main__":
    unittest.main()
