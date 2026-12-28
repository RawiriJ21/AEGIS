"""T97. Received shares, including a change on the day of the deal."""
import random

import test_opening_chains as fixtures
from test_corporate_actions import place


class Delivery(fixtures.Notices):
    def result(self):
        return self.judge({"CIK-1": place()}, {}, {"AAA": "CIK-1", "BUY": "CIK-4"})

    def merger(self):
        self.add("stock_merger", "AAA", "2027-01-20", acquirer_symbol="BUY", acquirer_rate=1, acquiree_rate=1)

    def test_same_day_change_followed_by_a_split(self):
        self.merger()
        self.move("BUY", "NEW", "2027-01-20")
        self.add("forward_split", "NEW", fixtures.LAST, old_rate=1, new_rate=2)
        self.assertIn("CIK-1", self.result()["withheld"])

    def test_same_day_change_then_second_rename_and_split(self):
        self.merger()
        self.move("BUY", "NEW", "2027-01-20")
        self.move("NEW", "END", "2027-01-30", n=6)
        self.add("forward_split", "END", fixtures.LAST, old_rate=1, new_rate=2)
        self.assertIn("CIK-1", self.result()["withheld"])

    def test_missing_split_day_on_received_share(self):
        self.merger()
        self.move("BUY", "NEW", "2027-01-30")
        self.add("forward_split", "NEW", fixtures.LAST, old_rate=1, new_rate=2).update(ex_date=None)
        self.assertIn("CIK-1", self.result()["withheld"])

    def test_inconsistent_buyer_id(self):
        self.merger()
        self.move("BUY", "NEW", "2027-01-30", old_cusip="888888888")
        self.assertIn("CIK-1", self.result()["withheld"])

    def test_unknown_split_on_spun_share(self):
        self.add("spin_off", "AAA", "2027-01-20", new_symbol="BUY", source_rate=3, new_rate=1)
        self.add("forward_split", "BUY", "2027-03-02", old_rate=1, new_rate=2).update(ex_date=None)
        self.assertIn("CIK-1", self.result()["withheld"])

    def test_a_dated_future_split_and_unrelated_gaps_are_harmless(self):
        self.merger()
        self.add("forward_split", "BUY", "2027-02-02", old_rate=1, new_rate=2)
        self.add("forward_split", "AAAQ", fixtures.LAST, old_rate=1, new_rate=2).update(ex_date=None)
        self.assertEqual(self.result()["withheld"], {})

    def test_a_processing_date_does_not_establish_when_a_ticker_ended(self):
        self.add("cash_merger", "BUY", "2027-03-15", rate=5, currency="USD").update(effective_date=None)
        got = self.judge({}, {"CIK-4": "BUY"}, {"BUY": "CIK-4"})
        self.assertIn("CIK-4", got["unsure"])


T, A, B, C, D = fixtures.LAST, fixtures.A, fixtures.B, fixtures.C, fixtures.D


class Review(fixtures.Notices):
    """T101. Claude's review of #163. The security IDs decide, in both directions."""
    IDS = {"AAA": "CIK-1", "BUY": "CIK-4"}

    def deal(self, day="2027-01-20", buyer="BUY", **more):
        return self.add("stock_merger", "AAA", day, acquirer_symbol=buyer, acquirer_cusip=A, acquirer_rate=1, acquiree_rate=1, **more)

    def rename(self, old, new, day, before=A, after=B, n=5):
        return self.move(old, new, day, n=n, old_cusip=before, new_cusip=after)

    def split(self, symbol, cusip, day=T):
        return self.add("forward_split", symbol, day, cusip=cusip, old_rate=1, new_rate=2)

    def got(self, ids=IDS, fresh=()):
        found = self.judge({"CIK-1": place()}, dict(fresh), ids)
        return found["withheld"].get("CIK-1"), found["renamed"].get("CIK-4")

    def test_a_chain_of_the_buyer_that_breaks_later(self):
        """The first rename fits the terms, the second is about another security. The stock list knows both names, so nothing else noticed."""
        self.deal()
        self.rename("BUY", "NEW", "2027-01-22")
        second = self.rename("NEW", "END", "2027-01-26", C, D, n=6)
        ids = dict(self.IDS, END="CIK-4")
        self.assertRegex(str(self.got(ids)[0]), "one security ID to the next")
        second["old_cusip"] = B
        self.assertEqual(self.got(ids), (None, "END"))

    def test_a_split_of_the_buyer_filed_under_a_name_no_rename_shows(self):
        """Another share led to that name, so the record was read. It carries the ID of the buyer."""
        self.deal()
        row = self.split("NEW", A)
        fresh, ids = {"CIK-7": "NEW"}, dict(self.IDS, NEW="CIK-7")
        self.assertRegex(str(self.got(ids, fresh)[0]), "forward split of NEW.*event of their own")
        row["cusip"] = D
        self.assertEqual(self.got(ids, fresh), (None, "BUY"))
        row.update(cusip=A, ex_date=None)
        self.assertRegex(str(self.got(ids, fresh)[0]), "no effective date")

    def test_a_rename_on_the_delivery_day_that_the_ids_prove(self):
        """Common in practice: a buyer takes its new name on the day of the deal. It cost the whole month."""
        self.deal(T)
        row = self.rename("BUY", "NEW", T)
        self.assertEqual(self.got(), (None, "NEW"))
        change = self.split("NEW", B)
        self.assertRegex(str(self.got()[0]), "forward split of NEW.*event of their own")
        self.feed.drop(change)
        for field, value in (("old_cusip", C), ("old_cusip", None), ("new_cusip", None)):
            kept, row[field] = row[field], value
            self.assertIsNotNone(self.got()[0], field)
            row[field] = kept
        self.rename("BUY", "END", T, n=6)                                    # Two ways out.
        self.assertIsNotNone(self.got()[0])

    def test_a_stranger_under_the_symbol_that_the_buyer_left(self):
        self.deal()
        self.rename("BUY", "NEW", "2027-01-30", A, A)
        row = self.split("BUY", D)
        self.assertEqual(self.got(), (None, "NEW"))
        row["cusip"] = A                                                     # Still ours, filed under the old name.
        self.assertRegex(str(self.got()[0]), "event of their own")
        row["cusip"] = None                                                  # Nobody knows whose it is.
        self.assertRegex(str(self.got()[0]), "event of their own")
        row.update(cusip=D, ex_date=None)                                    # Without a day it could be from before.
        self.assertRegex(str(self.got()[0]), "no effective date")
        row.update(ex_date="2027-01-30")                                     # The day itself does not say who had the symbol.
        self.assertRegex(str(self.got()[0]), "event of their own")

    def test_the_buyer_takes_the_symbol_of_the_company_it_bought(self):
        """Also common. The holding ended that day, so the symbol was free. It was withheld for good."""
        self.add("cash_merger", "AAA", T, rate=100, currency="USD")
        row = self.rename("BUY", "AAA", T, B, B)
        self.assertEqual(self.got()[0], None)
        for before, after in ((None, B), (B, None)):
            row.update(old_cusip=before, new_cusip=after)
            self.assertRegex(str(self.got()[0]), "takes the symbol AAA")
        row.update(old_cusip=B, new_cusip=B)
        end = self.feed.rows[0][1]
        end["effective_date"] = "2027-01-29"                                 # The symbol can also be taken some days later.
        self.assertEqual(self.got()[0], None)
        for field, value in (("effective_date", "2027-02-02"), ("effective_date", None), ("acquiree_cusip", None), ("rate", None)):
            kept, end[field] = end[field], value
            self.assertIn("takes the symbol AAA", str(self.got()[0]))
            end[field] = kept
        self.add("cash_merger", "AAA", T, rate=90, currency="USD", acquiree_cusip=C)     # Two ends of two securities.
        self.assertIsNotNone(self.got()[0])

    def test_the_new_shares_then_trade_under_our_old_symbol(self):
        self.deal(T)
        self.rename("BUY", "AAA", T, A, A)
        self.assertEqual(self.got(), (None, "AAA"))
        change = self.split("AAA", A)
        self.assertRegex(str(self.got()[0]), "event of their own")
        self.feed.drop(change)
        self.feed.rows.clear()                                               # The same before the decision, when the stock list has caught up.
        self.deal(buyer="AAA")
        self.rename("BUY", "AAA", "2027-01-20", A, A)
        self.assertEqual(self.got({"AAA": "CIK-4"}), (None, "AAA"))

    def test_a_person_enters_the_deal_after_the_buyer_was_renamed(self):
        """The person names the company, and the stock list knows it by two symbols. The older one is the symbol on the day of the deal."""
        row = self.deal()
        row["acquiree_rate"] = None
        self.rename("BUY", "NEW", "2027-01-26", A, B)
        seen = fixtures.ca.read(self.feed, ["AAA"], fixtures.date(2026, 11, 1), fixtures.date(2027, 5, 1), lambda: fixtures.datetime(2027, 2, 1, 22, tzinfo=fixtures.v1.NY))
        r = next(r for r in seen["records"] if r["kind"] == "stock_merger")
        event = dict(kind="merger", ex="2027-01-20", cash=0, into="CIK-4", ratio=[1, 1])
        note = dict(id=r["id"], of=fixtures.ca.stamp(r), finding=fixtures.ca.REPLACE, evidence="Invented company notice, read by hand", event=event)
        for ids in ({"AAA": "CIK-1", "BUY": "CIK-4", "NEW": "CIK-4"}, {"AAA": "CIK-1", "NEW": "CIK-4", "BUY": "CIK-4"}, {"AAA": "CIK-1", "NEW": "CIK-4"}):
            got = fixtures.ca.collect(seen, {"CIK-1": place()}, T, ids, settled=[note], dates=fixtures.ca.dates(ids, {}, fixtures.DAY))
            with self.subTest(ids=list(ids)):
                self.assertEqual((got["withheld"], got["renamed"].get("CIK-4")), ({}, "NEW"))
                split = self.split("BUY", A, "2027-01-22")                   # Filed under the name of that day.
                seen["records"], kept = fixtures.ca.read(self.feed, ["AAA"], fixtures.date(2026, 11, 1), fixtures.date(2027, 5, 1), lambda: fixtures.datetime(2027, 2, 1, 22, tzinfo=fixtures.v1.NY))["records"], seen["records"]
                got = fixtures.ca.collect(seen, {"CIK-1": place()}, T, ids, settled=[note], dates=fixtures.ca.dates(ids, {}, fixtures.DAY))
                self.assertRegex(str(got["withheld"]), "forward split of BUY.*event of their own")
                self.feed.drop(split)
                seen["records"] = kept

    def test_a_spun_company_with_its_parents_symbol_entered_by_a_person(self):
        """The parent's rename of that day is the parent's, also when a person enters the terms."""
        row = self.add("spin_off", "AAA", "2027-01-20", new_symbol="AAA", source_rate=None, new_rate=1)
        self.rename("AAA", "PPP", "2027-01-20", "000000AAA", "000000AAA")
        seen = fixtures.ca.read(self.feed, ["AAA"], fixtures.date(2026, 11, 1), fixtures.date(2027, 5, 1), lambda: fixtures.datetime(2027, 2, 1, 22, tzinfo=fixtures.v1.NY))
        r = next(r for r in seen["records"] if r["id"] == row["id"])
        event = dict(kind="spin", ex="2027-01-20", cash=0, into="CIK-3", ratio=[1, 4])
        note = dict(id=r["id"], of=fixtures.ca.stamp(r), finding=fixtures.ca.REPLACE, evidence="Invented company notice, read by hand", event=event)
        ids = {"PPP": "CIK-1", "AAA": "CIK-3"}
        got = fixtures.ca.collect(seen, {"CIK-1": place("AAA", "PPP")}, T, ids, settled=[note], dates=fixtures.ca.dates(ids, {"AAA": dict(effective="2027-01-20")}, fixtures.DAY))
        self.assertEqual((got["withheld"], got["renamed"].get("CIK-3")), ({}, "AAA"))

    def test_a_copy_without_its_numbers_is_a_reason_and_no_crash(self):
        """Two splits, one of them without a number. Comparing them stopped the whole command with a TypeError."""
        for kind, field in (("forward_split", "old_rate"), ("forward_split", "new_rate"), ("stock_dividend", "rate")):
            with self.subTest(kind=kind, field=field):
                self.feed.rows.clear()
                fields = dict(rate=1.05) if kind == "stock_dividend" else dict(old_rate=1, new_rate=2)
                self.add(kind, "AAA", "2027-01-20", **fields)
                self.add(kind, "AAA", "2027-01-21", **fields)[field] = None
                self.assertRegex(str(self.got()[0]), f"no usable {field}")

    def test_the_buyer_takes_a_symbol_that_another_company_leaves(self):
        """All on the day of the deal, and the terms name the buyer as it was afterwards."""
        self.deal()
        self.rename("OLD", "BUY", "2027-01-20", A, A)
        self.rename("BUY", "QQQ", "2027-01-20", D, D, n=6)
        self.assertEqual(self.got(), (None, "BUY"))

    def test_a_rename_without_its_new_id(self):
        self.deal()
        for day in ("2027-01-20", "2027-01-22"):
            row = self.rename("BUY", "END", day, A, None)
            self.assertRegex(str(self.got(dict(self.IDS, END="CIK-4"))[0]), "incomplete rename")
            self.feed.drop(row)

    def test_the_buyer_leaves_its_symbol_twice(self):
        self.deal()
        self.rename("BUY", "END", "2027-01-22", A, A)
        ids = dict(self.IDS, END="CIK-4")
        self.assertEqual(self.got(ids), (None, "END"))
        self.rename("BUY", "XYZ", "2027-01-26", A, A, n=6)
        self.assertRegex(str(self.got(ids)[0]), "END: the delivery|BUY: the delivery")

    def test_whose_end_it_was(self):
        """`Path` alone. A stranger may take the symbol only after one clear end of this very security."""
        def path(*rows):
            self.feed.rows.clear()
            for kind, symbol, day, more in rows:
                self.add(kind, symbol, day, **more)
            seen = fixtures.ca.read(self.feed, ["AAA"], fixtures.date(2026, 11, 1), fixtures.date(2027, 5, 1), lambda: fixtures.datetime(2027, 2, 1, 22, tzinfo=fixtures.v1.NY))
            return fixtures.ca.Path(seen["records"], place(), T)
        end = lambda symbol, day, cusip: ("cash_merger", symbol, day, dict(rate=5, currency="USD", acquiree_cusip=cusip))
        move = lambda old, new, day, before, after: ("name_change", old, day, dict(new_symbol=new, old_cusip=before, new_cusip=after))
        took = move("STR", "AAA", "2027-01-26", D, D)
        clear = path(end("AAA", "2027-01-22", A), took, move("AAA", "QQQ", T, D, D))
        self.assertEqual((clear.reasons, clear.symbol, clear.ended), ([], "AAA", "2027-01-22"))     # Nor does it follow the stranger to QQQ.
        self.assertTrue(path(end("AAA", "2027-01-22", A), end("AAA", "2027-01-25", B), took).reasons)
        renamed = move("AAA", "PPP", "2027-01-20", A, B), move("STR", "PPP", "2027-01-26", D, D)
        self.assertEqual(path(*renamed, end("PPP", "2027-01-22", B)).reasons, [])
        self.assertTrue(path(*renamed, end("PPP", "2027-01-22", C)).reasons)

    def test_an_old_dividend_of_a_stranger_under_our_new_symbol(self):
        """Our share took the symbol months ago, and that rename is no longer among the notices asked for. AEGIS cannot know whose it was, and a person can say it."""
        row = self.add("cash_dividend", "PPP", "2026-12-29", rate=0.25, cusip=D, process_date="2027-01-28", payable_date="2027-01-28")
        held = place("PPP", since="2026-11-02")
        seen = fixtures.ca.read(self.feed, ["PPP"], fixtures.date(2026, 11, 1), fixtures.date(2027, 5, 1), lambda: fixtures.datetime(2027, 2, 1, 22, tzinfo=fixtures.v1.NY))
        ask = lambda *notes: fixtures.ca.collect(seen, {"CIK-1": held}, T, {"PPP": "CIK-1"}, settled=list(notes), dates=fixtures.ca.dates({"PPP": "CIK-1"}, {}, fixtures.DAY))
        self.assertIn("arrived after its month was saved", str(ask()["withheld"]))
        note = dict(id=row["id"], of=fixtures.ca.stamp(seen["records"][0]), finding=fixtures.ca.LEAVE, evidence="The security ID belongs to another company")
        got = ask(note)
        self.assertEqual((got["withheld"], got["events"]), ({}, {}))

    def test_the_buyers_old_symbol_is_another_companys_by_now(self):
        """Year 2344. The terms say BUY, and the stock list gives BUY to a stranger. Never the stranger's price, and a person can name the buyer."""
        row = self.deal()
        self.rename("BUY", "NEW", "2027-01-26", A, A)
        self.rename("STR", "BUY", "2027-01-26", D, D, n=6)
        ids = {"AAA": "CIK-1", "NEW": "CIK-4", "BUY": "CIK-7"}
        seen = fixtures.ca.read(self.feed, ["AAA"], fixtures.date(2026, 11, 1), fixtures.date(2027, 5, 1), lambda: fixtures.datetime(2027, 2, 1, 22, tzinfo=fixtures.v1.NY))
        ask = lambda *notes: fixtures.ca.collect(seen, {"CIK-1": place()}, T, ids, settled=list(notes), dates=fixtures.ca.dates(ids, {}, fixtures.DAY))
        self.assertIn("BUY: the delivery and stock list disagree", str(ask()["withheld"]))
        event = dict(kind="merger", ex="2027-01-20", cash=0, into="CIK-4", ratio=[1, 1])
        got = ask(dict(id=row["id"], of=fixtures.ca.stamp(next(r for r in seen["records"] if r["id"] == row["id"])), finding=fixtures.ca.REPLACE, evidence="Invented company notice, read by hand", event=event))
        self.assertEqual((got["withheld"], got["renamed"].get("CIK-4"), [e["into"] for e in got["events"]["CIK-1"]]), ({}, "NEW", ["CIK-4"]))

    def test_never_a_wrong_price_in_a_true_history(self):
        """Three invented companies rename, split and take each other's symbols. The notices follow from what truly happened.

        The answer may be missing. If there is one, it must be the true symbol, and no split of the new shares may be left out.
        """
        days, right = ["2027-01-20", "2027-01-22", "2027-01-25", "2027-01-27", fixtures.DAY, T], 0
        for seed in range(500):
            rnd = random.Random(seed)
            self.feed.rows.clear()
            order, count = rnd.sample(range(10, 99), 80), iter(range(1000, 9999))
            new_id = lambda: f"{next(count):09}"
            put = lambda kind, symbol, day, **f: self.add(kind, symbol, day, id=f"{order.pop()}000000-0000-4000-8000-000000000001", **f)
            name, own, free, deal, splits = dict(ours="AAA", buyer="BUY", other="STR"), {k: new_id() for k in ("ours", "buyer", "other")}, ["NEW", "END", "XYZ"], rnd.choice(days), 0
            for day in days:
                freed, before = [], (name["buyer"], own["buyer"])
                if day == deal:
                    freed.append(name.pop("ours"))
                for who in rnd.sample(("buyer", "other"), 2):
                    if rnd.random() < 0.3:
                        new, old, now = rnd.choice(free+freed), name[who], own[who] if rnd.random() < 0.5 else new_id()
                        (freed if new in freed else free).remove(new)
                        put("name_change", old, day, new_symbol=new, old_cusip=own[who], new_cusip=now)
                        name[who], own[who] = new, now
                        freed.append(old)
                for who in ("buyer", "other"):
                    if rnd.random() < 0.1:
                        put("forward_split", name[who], day, cusip=own[who], old_rate=1, new_rate=2)
                        splits += who == "buyer" and day >= deal
                free += freed
                if day == deal:
                    symbol, cusip = before if rnd.random() < 0.6 else (name["buyer"], own["buyer"])
                    put("stock_merger", "AAA", day, acquiree_cusip=own["ours"], acquirer_symbol=symbol, acquirer_cusip=cusip, acquirer_rate=1, acquiree_rate=1)
                if day == fixtures.DAY:
                    ids = {s: dict(ours="CIK-1", buyer="CIK-4", other="CIK-9")[k] for k, s in name.items()}
            try:
                why, symbol = self.got(ids, {"CIK-9": next(s for s, k in ids.items() if k == "CIK-9")})
            except fixtures.ca.feeds.FeedError:
                continue
            if why is None:
                self.assertEqual((symbol, splits), (name["buyer"], 0), seed)
                right += 1
        self.assertGreater(right, 150)                                       # Refusing everything would pass otherwise.
