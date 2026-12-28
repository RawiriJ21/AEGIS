"""Two calculations of one account, evening by evening. The nine cases of docs/THENA_AUDIT_2026-12-28d.md, on invented data only."""
from contextlib import redirect_stdout
from copy import deepcopy
from dataclasses import replace
from datetime import date, timedelta
from fractions import Fraction as F
from functools import lru_cache
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import account_join as aj
import capital_recovery as cr
import event_ledger as el
import one_account as oa
import paper_account as pa
import sessions
import test_company_events as ev
from test_one_account import POLICY, crowded
from test_one_account_events import gone, later
import test_swing_events as swings

E = oa.Event


class Room(unittest.TestCase):
    def setUp(self):
        room = TemporaryDirectory()
        self.addCleanup(room.cleanup)
        self.room = Path(room.name)
        for target in ("socket.socket", "feeds.download"):
            self.enterContext(patch(target, side_effect=AssertionError("offline only")))

    def agree(self, ours, theirs, count=None):
        rows = aj.compare(ours, theirs)
        self.assertEqual(aj.verdict(rows), ("agrees", None))
        if count:
            self.assertEqual(len(rows), count)

    def book(self, name, facts, count, offers, before=lambda n, book: None):
        """A practice account on disk that learns each fact when it is available."""
        book, known = pa.PaperAccount(self.room/name), sorted(facts, key=lambda f: f.available)
        for n in range(count):
            new = [f for f in known if f.available <= cr.decided_at(ev.DAYS[n]) and (n == 0 or f.available > cr.decided_at(ev.DAYS[n-1]))]
            if new:
                book.learn(new)
            before(n, book)
            book.evening(ev.DAYS[n], offers(n))
        return book


@lru_cache(None)
def swing_pair(seed, market, days=25):
    with TemporaryDirectory() as folder:
        return aj.pair(Path(folder)/"a", days, seed, market)


@lru_cache(None)
def together(world="rising", seed=2, core=70, costs=1):
    """Core and swing on crowded evenings: (result, tape, prices, dates)."""
    tape, prices, market, dates = crowded(world, seed)
    return oa.run(tape, prices, market, dates, POLICY, oa.Plan(core, costs=costs)), tape, prices, market, dates


def again(x, tape, prices, dates, events=(), times=1):
    return aj.rebuild(x["fills"], events, aj.price_of(prices, tape, dates), x["days"], POLICY, times=times)


class Clean(Room):
    def test_the_saved_account_and_the_separate_one_agree_on_every_field(self):
        held = 0
        for seed, market in ((3, "neutral"), (4, "down"), (1, "up")):
            ours, theirs, (x, tape, policy) = swing_pair(seed, market)
            self.agree(ours, theirs, 25)
            bars = aj.price_of({}, tape, [d.day for d in tape.days])
            self.agree(aj.rebuild([(d, "swing", *rest) for d, _, *rest in x["fills"]], (), bars, x["days"][:25], policy), ours, 25)
            held += sum(bool(e.shares) for e in ours)
        self.assertGreater(held, 5)

    def test_core_and_swing_agree_with_the_movements_alone(self):
        for world, seed, costs in (("rising", 2, 1), ("crash", 1, 2), ("long fall", 3, 1)):
            x, tape, prices, _, dates = together(world, seed, 70, costs)
            mine = aj.independent(x, POLICY, costs)
            self.agree(mine, again(x, tape, prices, dates, times=costs), len(x["days"]))
            self.assertTrue(any(k.startswith("core") for e in mine for k in e.shares) and any(k.startswith("swing") for e in mine for k in e.shares))


class Interrupted(Room):
    """Case 1. Cut the program off before the record, inside it, and between the record and its receipt."""
    def test_the_practice_account_goes_on_as_if_nothing_had_happened(self):
        facts = sorted([*ev.ROSTER, *ev.market({2: (9_000, 9_100, 8_950, 9_050, 3_000_000)}), ev.event("dividend", ev.DAYS[3], 500_000, str(ev.DAYS[5]))], key=lambda f: f.available)
        whole = self.book("whole", facts, 8, ev.offer)
        self.assertTrue(any(e.shares for e in aj.saved(self.room/"whole")))
        lines = (self.room/"whole"/"account.jsonl").read_bytes()
        for n in range(1, 8):
            for cut in ("before", "torn", "no receipt"):
                with self.subTest(evening=n, cut=cut):
                    name = f"{n}-{cut}"
                    def crash(i, book):
                        if i != n:
                            return
                        if cut == "before":
                            broken = patch.object(book.store, "append", side_effect=KeyboardInterrupt)
                        else:
                            broken = patch.object(book.store, "_keep", side_effect=lambda inside, *a: (_ for _ in ()).throw(KeyboardInterrupt()))
                        with broken, self.assertRaises(KeyboardInterrupt):
                            book.evening(ev.DAYS[i], ev.offer(i))
                        file = self.room/name/"account.jsonl"
                        if cut == "torn":
                            file.write_bytes(file.read_bytes()[:-9])
                            pa.Store(self.room/name).recover()
                        raise StopIteration
                    try:
                        self.book(name, facts, 8, ev.offer, crash)
                    except StopIteration:
                        pass
                    book = pa.PaperAccount(self.room/name)       # A new program, which knows only the file.
                    for i in range(n, 8):
                        if book.account.last is None or book.account.last < ev.DAYS[i]:
                            new = [f for f in facts if cr.decided_at(ev.DAYS[i-1]) < f.available <= cr.decided_at(ev.DAYS[i])]
                            if new and not book.account.evidence.knows(new[0]):
                                book.learn(new)
                            book.evening(ev.DAYS[i], ev.offer(i))
                    self.agree(aj.saved(self.room/name), aj.saved(self.room/"whole"), 8)
                    self.assertEqual((self.room/name/"account.jsonl").read_bytes(), lines)
                    self.assertEqual(bool(book.store.read() and (book.store.late or book.store.pending)), cut == "no receipt")
        self.assertEqual(whole.count, len(lines.splitlines()))

    def test_core_and_swing_on_disk(self):
        x, tape, prices, _, dates = together()
        evenings = aj.independent(x, POLICY)[:12]
        aj.Joint(self.room/"whole", "market 2").keep(evenings)
        want = (self.room/"whole"/"account.jsonl").read_bytes()
        for n in range(1, 12):
            for cut in ("before", "torn", "no receipt"):
                with self.subTest(evening=n, cut=cut):
                    place = self.room/f"{n}-{cut}"
                    book = aj.Joint(place, "market 2")
                    book.keep(evenings[:n])
                    with patch.object(book.store, "append" if cut == "before" else "_keep", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
                        book.keep(evenings)
                    if cut == "torn":
                        (place/"account.jsonl").write_bytes((place/"account.jsonl").read_bytes()[:-9])
                        with self.assertRaises(pa.Interrupted):
                            aj.Joint(place, "market 2")
                        pa.Store(place).recover()
                    book = aj.Joint(place, "market 2")
                    self.assertEqual(len(book.evenings), n+(cut == "no receipt"))
                    book.keep(evenings)
                    self.assertEqual((place/"account.jsonl").read_bytes(), want)
                    self.agree(aj.Joint(place, "market 2").evenings, again(x, tape, prices, dates)[:12], 12)

    def test_another_market_or_a_changed_past_cannot_go_on_in_the_file(self):
        x, *_ = together()
        evenings = aj.independent(x, POLICY)[:6]
        aj.Joint(self.room/"a", "market 2").keep(evenings[:4])
        with self.assertRaisesRegex(ValueError, "other inputs"):
            aj.Joint(self.room/"a", "market 3")
        before = (self.room/"a"/"account.jsonl").read_bytes()
        for changed, words in (([*evenings[:2], replace(evenings[2], spread=evenings[2].spread+1), *evenings[3:]], "spread"), (evenings[:3], "ends before"), ([*evenings[:4], evenings[5]], "in order")):
            with self.assertRaisesRegex(ValueError, words):
                aj.Joint(self.room/"a", "market 2").keep(changed)
            self.assertEqual((self.room/"a"/"account.jsonl").read_bytes(), before)


def by_events(book, facts, first=0):
    """The money of event_ledger.py, as evenings with only the four sums it knows. It takes the purchases and the final facts."""
    a = book.account
    final = {}
    for f in sorted(facts, key=lambda f: f.available):
        if f.kind == "bar" or f.kind in cr.EVENTS:
            final[f.kind == "bar", f.security, f.session] = f
    prices = {(k, d): list(f.value) for (bar, k, d), f in final.items() if bar}
    events = {(k, d): (f.kind, f.value) for (bar, k, d), f in final.items() if not bar and f.value != cr.WITHDRAWN}
    buys = [dict(key=s.key, name=s.security, day=d, shares=q, stop=s.stop, target=s.target, hold=s.hold) for d, found in a.fills.items() for s, q in found]
    return el.ledger(buys, prices, events, a.first, a.last)[0]


class Late(Room):
    """Cases 2 and 4. What is not known yet stays open, and what arrives later changes no evening that was saved."""
    def money(self, e):
        return e.cash, e.settling, e.owed, e.nav

    def test_a_missing_close_is_open_and_agrees_once_it_arrives(self):
        facts = [*ev.ROSTER, *ev.market({3: (10_200, 10_300, 10_100, 10_250, 3_000_000)})]
        hole = next(f for f in facts if (f.kind, f.security, f.session) == ("bar", "AMD", ev.DAYS[3]))
        came = replace(hole, available=cr.decided_at(ev.DAYS[4])+timedelta(hours=1))
        full, late, never = (self.book(name, f, 8, ev.offer) for name, f in (("full", facts), ("late", [*(f for f in facts if f is not hole), came]), ("never", [f for f in facts if f is not hole])))
        rows = aj.compare(aj.saved(self.room/"late"), aj.saved(self.room/"full"))
        self.assertEqual([r["state"] for r in rows], ["agrees"]*3+["open"]*2+["agrees"]*3)
        self.assertIn("missing price", rows[3]["questions"][0])
        self.assertEqual(aj.verdict(rows)[0], "open")
        self.assertEqual({r["state"] for r in aj.compare(aj.saved(self.room/"never"), aj.saved(self.room/"full"))[3:]}, {"open"})
        for e in aj.saved(self.room/"never")[3:]:
            self.assertEqual(set(e.shares), {"swing AMD"})       # Without a price it is still held. Nobody sold it.
        self.assertEqual(self.money(aj.saved(self.room/"late")[-1]), by_events(late, late.account.evidence.facts)[ev.DAYS[7]])
        self.assertTrue(full and never)

    def test_a_missing_close_in_the_second_calculation_is_a_question_and_no_sale(self):
        x, tape, prices, _, dates = together()
        price, names = aj.price_of(prices, tape, dates), {k for k in aj.independent(x, POLICY)[4].shares}
        one = sorted(names)[0]
        got = aj.rebuild(x["fills"], (), lambda name, day: None if (name, day) == (one.split()[1], x["days"][4]) else price(name, day), x["days"], POLICY)
        self.assertIn("has no close", got[4].questions[0])
        self.assertIn(one, got[4].shares)
        self.assertEqual(aj.compare(got, aj.independent(x, POLICY))[4]["state"], "open")

    def test_a_correction_and_a_withdrawal_before_and_after_their_evening(self):
        day, paid = ev.DAYS[3], str(ev.DAYS[4])
        first = ev.event("dividend", day, 1_000_000, paid)
        for name, value in (("corrected", (2_000_000, paid)), ("withdrawn", cr.WITHDRAWN)):
            answers = {}
            for when, moment in (("before", cr.opened_at(day)-timedelta(minutes=5)), ("after", cr.decided_at(ev.DAYS[5])+timedelta(hours=1))):
                facts = [*ev.ROSTER, *ev.market(), first, cr.Fact("dividend", "AMD", day, value, "notice", moment)]
                book = self.book(f"{name}-{when}", facts, 8, lambda n: ev.offer(n, hold=5))
                mine = aj.saved(self.room/f"{name}-{when}")
                self.assertEqual(self.money(mine[-1]), by_events(book, facts)[ev.DAYS[7]])       # Against the final facts, by the separate calculation.
                answers[when] = mine
            with self.subTest(name):
                self.assertEqual(self.money(answers["before"][-1]), self.money(answers["after"][-1]))
                plain = self.book(f"{name}-first", [*ev.ROSTER, *ev.market(), first], 8, lambda n: ev.offer(n, hold=5))
                self.agree(answers["after"][:6], aj.saved(self.room/f"{name}-first")[:6], 6)      # The evenings before the news stay as they were saved.
                self.assertEqual(aj.compare(answers["after"], answers["before"])[3]["first"][0], "events" if name == "withdrawn" else "owed")
                self.assertTrue(plain)


@lru_cache(None)
def both(kind):
    """An event for a share that core and swing hold on the same evening. Prices move with it. (result, tape, prices, dates, events, day)"""
    x, tape, prices, market, dates = together()
    at = {d: j for j, d in enumerate(dates)}
    for i, e in enumerate(x["evenings"][:-1]):
        name = next((k for k, _ in e["swing"] if k in e["core"]), None)
        day = x["days"][i+1]
        if not name or any(f[0] == day and f[1] == "core" for f in x["fills"]):
            continue
        new, j = deepcopy(prices), at[day]
        price = F(new[name][j-1][4], 100)
        into = next(k for k in new if k not in oa.SWING and k not in e["core"])
        if kind == "dividend":
            event = E(day, name, kind, F(round(price*2), 100), day+timedelta(6))
            later(new, name, j, 1-float(event.money/price))
        elif kind == "split":
            event = E(day, name, kind, ratio=F(3, 7))
            later(new, name, j, 7/3)
        else:
            event = E(day, name, kind, F(round(price*40), 100), day+timedelta(6), F(1, 3), into)
            gone(new, name, j)
        turned = swings.tape_of(tape, new, offers=False)
        turned = replace(turned, days=tuple(replace(a, signals=tuple(s for s in b.signals if kind != "merger" or a.day < day or s.security != name) if a.day < day else ()) for a, b in zip(turned.days, tape.days)))
        return oa.run(turned, new, market, dates, POLICY, oa.Plan(70), events=(event,)), turned, new, dates, (event,), i+1
    raise AssertionError("No share is held by both")


class Shared(Room):
    """Cases 3 and 9. One share in both strategies."""
    def test_an_event_reaches_both_strategies(self):
        for kind in ("dividend", "split", "merger"):
            with self.subTest(kind):
                x, tape, prices, dates, events, i = both(kind)
                e = events[0]
                self.assertEqual({n[2] for n in x["notes"] if n[1] == e.name}, {kind, "swing "+kind})
                mine = aj.independent(x, POLICY)
                self.agree(mine, again(x, tape, prices, dates, events), len(x["days"]))
                self.assertEqual(mine[i].events, ((e.name, kind),))
                for missing in ("core", "swing"):                # If one strategy never heard of it, the comparison names that evening.
                    x2 = dict(x, fills=[f for f in x["fills"] if (f[1], f[2]) != (missing, e.name)])
                    state, first = aj.verdict(aj.compare(again(x2, tape, prices, dates, events), mine))
                    self.assertEqual((state, first["first"][0].startswith("shares of "+missing)), ("differs", True))
                bare = aj.verdict(aj.compare(again(x, tape, {k: [r or [None, 1, 1, 1, 1] for r in v] for k, v in prices.items()}, dates), mine))[1]
                self.assertEqual((bare["session"], bare["first"][0]), (x["days"][i], "events"))

    def test_both_orders_of_arrival_keep_the_books_and_the_company_limit(self):
        import test_issuer_overlap as overlap
        orders = {}
        for earlier in (False, True):
            real, seen = oa.run, []
            with patch.object(oa, "run", side_effect=lambda *a, **k: seen.append((a, real(*a, **k))) or seen[-1][1]):
                x, *_ = overlap.Issuer("test_swing_first").run_book(earlier=earlier)
            tape, core, _, dates = seen[0][0][:4]
            mine = aj.independent(x, POLICY)
            self.agree(mine, again(x, tape, core, dates), len(x["days"]))
            price = aj.price_of(core, tape, dates)
            company = [(e, sum((q*price(k.split()[1], e.session)[0] for k, q in e.shares.items() if k.split()[1] in ("AAPL", "AMD")), F(0))) for e in mine]
            both_in = [(before, v) for (before, _), (e, v) in zip(company, company[1:]) if any(k.startswith("swing") for k in e.shares) and any(k in ("core AAPL", "core AMD") for k in e.shares)]
            self.assertTrue(both_in)
            self.assertLessEqual(both_in[0][1], both_in[0][0].nav/10)
            fills = [(f[0], f[1]) for f in x["fills"] if f[2] in ("AAPL", "AMD") and f[3] > 0]
            orders[earlier] = min(d for d, who in fills if who == "swing") <= min(d for d, who in fills if who == "core")
        self.assertEqual(set(orders.values()), {True, False})    # Once swing was first, and once core.


class Found(Room):
    """Cases 5, 6 and 7. What a total hides."""
    def setUp(self):
        super().setUp()
        self.x, self.tape, self.prices, _, self.dates = together()
        self.mine = aj.independent(self.x, POLICY)
        self.n = next(i for i, e in enumerate(self.mine) if sum(k.startswith("swing") for k in e.shares) > 1 and any(k.startswith("core") for k in e.shares))

    def change(self, **fields):
        return [replace(e, **fields) if i == self.n else e for i, e in enumerate(self.mine)]

    def first(self, other):
        return aj.verdict(aj.compare(self.mine, other))

    def test_two_mistakes_that_cancel(self):
        e = self.mine[self.n]
        a, b = sorted(k for k in e.shares if k.startswith("core"))[:2]
        for field, fields in (("shares of "+a, dict(shares={**e.shares, a: e.shares[a]+1}, cash=e.cash-50)), ("shares of "+a, dict(shares={**e.shares, a: e.shares[a]+1, b: e.shares[b]-1})),
                              ("spread", dict(spread=e.spread+1, slippage=e.slippage-1)), ("commission", dict(commission=e.commission+3, cash=e.cash)), ("funding", dict(funding=F(2), owed=e.owed+2)), ("cash", dict(cash=e.cash-1, settling=e.settling+1))):
            with self.subTest(field=field, fields=list(fields)):
                state, row = self.first(self.change(**fields))
                self.assertEqual((state, row["session"], row["first"][0], row["totals_agree"]), ("differs", e.session, field, True))

    def test_two_share_classes_and_two_strategies_are_not_one_line(self):
        e = self.mine[self.n]
        name = next(k for k in e.shares if k.startswith("swing"))
        moved = {k: v for k, v in e.shares.items() if k != name}
        moved["core "+name.split()[1]] = moved.get("core "+name.split()[1], F(0))+e.shares[name]
        self.assertEqual(self.first(self.change(shares=moved))[1]["state"], "differs")

    def test_a_fee_that_was_booked_into_the_price(self):
        """A purchase with its 5 bp already in the price, and charged again beside it."""
        i, f = next((i, f) for i, f in enumerate(self.x["fills"]) if f[1] == "swing" and f[3] > 0)
        fills = [*self.x["fills"]]
        fills[i] = (*f[:4], f[4]*F(10005, 10000), f[5])
        state, row = aj.verdict(aj.compare(aj.rebuild(fills, (), aj.price_of(self.prices, self.tape, self.dates), self.x["days"], POLICY), self.mine))
        self.assertEqual((state, row["session"], row["first"][0]), ("differs", f[0], "spread"))
        self.assertIn("cash", [d[0] for d in row["all"]])

    def test_an_absent_holding_is_no_sale(self):
        e = self.mine[self.n]
        name = next(k for k in e.shares if k.startswith("swing"))
        less = {k: v for k, v in e.shares.items() if k != name}
        before = deepcopy(self.mine)
        state, row = self.first(self.change(shares=less, complete=False))
        self.assertEqual((state, row["first"]), ("open", ("shares of "+name, e.shares[name], "not stated")))
        state, row = self.first(self.change(shares=less))
        self.assertEqual((state, row["first"]), ("differs", ("shares of "+name, e.shares[name], F(0))))
        self.assertEqual(self.mine, before)                      # It says so, and repairs nothing.

    def test_evenings_that_only_one_side_has_or_that_end_on_another_day(self):
        e = self.mine[self.n]
        for other in (self.change(through=self.mine[self.n-1].session), [x for x in self.mine if x is not e]):
            state, row = self.first(other)
            self.assertEqual((state, row["session"], row["first"][0], row["totals_agree"]), ("not compared", e.session, "through", False))
        self.assertEqual(aj.verdict([])[0], "not compared")
        with self.assertRaises(ValueError):
            aj.compare(self.mine, [*self.mine, e])

    def test_interest_is_its_own_line(self):
        day = self.x["days"][self.n]
        got = aj.rebuild(self.x["fills"], (), aj.price_of(self.prices, self.tape, self.dates), self.x["days"], POLICY, interest=[(day, F(2))])
        state, row = aj.verdict(aj.compare(got, self.mine))
        self.assertEqual((row["session"], [d[0] for d in row["all"]]), (day, ["funding", "cash", "nav"]))


class Check(Room):
    """Case 8. A check that cannot be made refuses the purchase, names everything, and the account is still valued."""
    def test_no_company_and_no_price_refuse_and_the_value_goes_on(self):
        other = cr.Fact("identity", "QQQ", ev.DAYS[3], ("fixture-AMD", "Another sector"), "invented notice", sessions.close(ev.DAYS[3]))
        facts = [*ev.ROSTER, *ev.market({3: None}), other]       # Two reasons at once: no price, and one company in two sectors.
        offers = lambda n: (ev.offer(n)[0], [r for r in ev.offer(n)[1] if n != 3 or r["security"] != "IWM"]+(ev.second(facts, 3) if n == 3 else []))
        self.book("a", facts, 6, offers)
        evening = [r["event"] for r in pa.Store(self.room/"a").read() if r["event"]["kind"] == "evening"][3]
        (line,) = [r for r in evening["rows"] if r["security"] == "IWM"]
        self.assertEqual((line["instruction"], line["withheld"]), ("withheld", evening["doubts"]))
        self.assertIn("missing price", line["withheld"][0])
        self.assertTrue(any("no single company and sector for AMD" in x for x in line["withheld"][1:]))
        mine = aj.saved(self.room/"a")
        self.assertEqual((mine[3].shares, mine[3].cash), (mine[2].shares, mine[2].cash))
        self.assertGreater(mine[3].nav, 0)
        self.assertTrue(mine[3].questions)


class File(Room):
    def test_a_minimum_commission_is_refused_and_not_guessed(self):
        book = pa.PaperAccount(self.room/"m", minimum=1)
        book.learn([f for f in [*ev.ROSTER, *ev.market()] if f.available <= cr.decided_at(ev.DAYS[0])])
        book.evening(ev.DAYS[0], ev.offer(0))
        book.learn([f for f in ev.market() if cr.decided_at(ev.DAYS[0]) < f.available <= cr.decided_at(ev.DAYS[1])])
        book.evening(ev.DAYS[1], ev.offer(1))
        with self.assertRaisesRegex(ValueError, "minimum commission"):
            aj.saved(self.room/"m")

    def test_saved_costs_that_nothing_explains_are_a_question(self):
        self.book("a", [*ev.ROSTER, *ev.market()], 4, ev.offer)
        records = pa.Store(self.room/"a").read()
        records[-1]["event"]["worlds"][0]["fees"] = "99"
        with patch.object(pa.Store, "read", return_value=records):
            self.assertIn("do not explain", aj.saved(self.room/"a")[-1].questions[0])

    def test_a_purchase_that_was_never_made_takes_its_costs_with_it(self):
        self.book("a", [*ev.ROSTER, *ev.market()], 8, ev.offer)
        records = pa.Store(self.room/"a").read()
        whole = aj.saved(self.room/"a")
        self.assertTrue(whole[-1].spread and not whole[-1].shares)
        (w,) = records[-1]["event"]["worlds"]
        w.update(voided=["one"], exits=[], fees="0")             # Late news: it was for shares that no longer existed.
        with patch.object(pa.Store, "read", return_value=records):
            e = aj.saved(self.room/"a")[-1]
        self.assertEqual((e.spread, e.slippage, e.questions), (0, 0, ()))
        records[-1]["event"]["worlds"].append(w)
        with patch.object(pa.Store, "read", return_value=records):
            self.assertEqual(aj.saved(self.room/"a")[-1].questions, ("2 possible histories",))

    def test_a_dividend_on_its_own_day_is_paid_once(self):
        days = ev.DAYS[:3]
        for pays, cash, owed in ((days[1], F(20), 0), (days[2], F(0), F(20))):
            free = replace(POLICY, spread=0, slippage=0)
            got = aj.rebuild([(days[0], "swing", "AAA", 10, F(100), F(0))], [E(days[1], "AAA", "dividend", F(2), pays)], lambda name, day: (F(100), F(100)), days, free)
            self.assertEqual([(e.cash, e.owed, e.nav) for e in got], [(9000, 0, 10_000), (9000+cash, owed, 10_020), (9020, 0, 10_020)])

    def test_a_record_survives_being_written(self):
        x, *_ = together()
        for e in aj.independent(x, POLICY)[:5]:
            self.assertEqual(aj.unpack(json.loads(json.dumps(aj.pack(e)))), e)

    def test_money_between_the_evenings_is_not_lost(self):
        """8 March 2025 is a Saturday. Interest or a trade dated then would have been left out in silence."""
        days, flat = [date(2025, 3, 7), date(2025, 3, 10)], lambda name, day: (F(100), F(100))
        for more in (dict(interest=[(date(2025, 3, 8), 5)]), dict(interest=[(date(2025, 3, 6), 5)]), dict(fills=[(date(2025, 3, 8), "core", "X", 1, 100)])):
            with self.subTest(more), self.assertRaisesRegex(ValueError, "none of these evenings"):
                aj.rebuild(more.get("fills", ()), (), flat, days, POLICY, interest=more.get("interest", ()))
        later = aj.rebuild([(date(2025, 3, 11), "core", "X", 1, 100)], (), flat, days, POLICY, interest=[(days[1], 5), (date(2025, 3, 11), 7)])
        self.assertEqual((later[-1].cash, later[-1].funding, later[-1].shares), (9995, 5, {}))                   # After the last evening is only not yet.
        self.assertEqual(aj.rebuild((), (), flat, [], POLICY, interest=[(days[0], 5)]), [])

    def test_what_can_be_read_only_once_is_still_read_whole(self):
        """One share for 100 with a fee of 0.05, then two shares at 50."""
        a, b = date(2025, 3, 3), date(2025, 3, 4)
        fills, events, price = [(a, "swing", "X", 1, 100)], [E(b, "X", "split", ratio=F(2))], lambda name, day: (100, 100) if day == a else (50, 50)
        want = aj.rebuild(fills, events, price, [a, b], POLICY, interest=[(b, 1)])
        self.assertEqual((want[-1].shares, want[-1].cash, want[-1].nav), ({"swing X": 2}, F("9898.95"), F("9998.95")))
        self.assertEqual(aj.rebuild(iter(fills), iter(events), price, iter([a, b]), POLICY, interest=iter([(b, 1)])), want)
        asked = aj.compare(want, [want[0], replace(want[1], questions=("X has no close",))])
        self.assertEqual((aj.verdict(iter(asked)), aj.verdict(asked)[0], aj.verdict(iter(()))), (aj.verdict(asked), "open", ("not compared", None)))

    def test_an_event_is_neither_skipped_nor_counted_twice(self):
        a, b, c = (date(2025, 3, n) for n in (3, 4, 5))
        run = lambda events, days=(a, b, c): aj.rebuild([(a, "core", "X", 1, 100)], events, lambda name, day: (F(100), F(100)), days, POLICY)[-1].shares
        split, paid = E(b, "X", "split", ratio=F(2)), E(b, "X", "dividend", F(1), b)
        for events in ((split, split), (split, paid), (paid, paid), (E(b, "X", "merger", ratio=F(1), into="Y"), E(b, "Y", "split", ratio=F(2))), (E(b, "X", "merger", F(1), b), E(b, "X", "delisting"))):
            for order in (events, events[::-1]):
                with self.assertRaisesRegex(ValueError, "Two events for one share"):
                    run(order)
        with self.assertRaisesRegex(ValueError, "X has an event on 2025-03-04"):
            run([split], (a, c))
        self.assertEqual(run([split, E(c, "X", "split", ratio=F(3)), E(b, "Z", "split", ratio=F(2))]), {"core X": 6})      # Another day or another share is another event.
        self.assertEqual(run([split], (a,)), {"core X": 1})                                                      # Still to come.
        self.assertEqual(run([E(date(2025, 2, 28), "X", "split", ratio=F(2)), E(date(2025, 3, 1), "X", "split", ratio=F(2))]), {"core X": 1})      # From before it was bought.
        for days in ((b, a), (a, a), (a, date(2025, 3, 8))):
            with self.assertRaisesRegex(ValueError, "in order"):
                run((), days)

    def test_the_last_evening_of_the_calendar(self):
        """It can be closed without a next session. A part of a share is still owed then, and counts."""
        a, b = sessions.DAYS[-2:]
        run = lambda ratio: aj.rebuild([(a, "swing", "X", 1, 100)], [E(b, "X", "split", ratio=ratio)], lambda name, day: (F(100), F(100)), [a, b], POLICY)[-1]
        self.assertEqual(run(F(2)).shares, {"swing X": 2})
        half = run(F(3, 2))
        self.assertEqual((half.shares, half.owed, half.nav), ({"swing X": 1}, 50, run(F(2)).nav-50))             # One and a half shares at 100, against two.
        self.assertEqual(aj.rebuild((), (), lambda *_: None, [b], POLICY)[-1].nav, 10000)

    def test_an_evening_that_both_sides_lack_is_not_agreed(self):
        e = lambda n: aj.Evening(date(2025, 3, n), date(2025, 3, n), {}, (), *([F(0)]*8))
        rows = aj.compare([e(3), e(5)], [e(3), e(5)])
        self.assertEqual([(str(r["session"]), r["state"]) for r in rows], [("2025-03-03", "agrees"), ("2025-03-04", "not compared"), ("2025-03-05", "agrees")])
        self.assertEqual((aj.verdict(rows)[0], rows[1]["questions"]), ("not compared", ("neither side has this evening",)))
        self.assertEqual(aj.verdict(aj.compare([e(7), e(10)], [e(7), e(10)]))[0], "agrees")                        # A weekend is no gap.
        self.assertEqual(aj.compare([], []), [])

    def test_the_demo(self):
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(aj.main(["--demo"]), 0)
        self.assertIn("agrees on 30 of 30 evenings", out.getvalue())
        self.assertIn("no orders", out.getvalue())


if __name__ == "__main__":
    unittest.main()
