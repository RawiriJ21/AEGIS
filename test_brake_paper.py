"""T91. The second paper portfolio, prepared with invented prices. No network and no private folder."""
from contextlib import closing, redirect_stdout
from copy import deepcopy
from datetime import date, timedelta
from fractions import Fraction as F
from functools import lru_cache
import io
from math import fsum
from pathlib import Path
from random import Random
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import brake_paper as bp
import brake_signal
import forward_paper as v1
import paper_rules as rules
import plain_log
import snapshots

APR, MAY, JUN = date(2027, 4, 30), date(2027, 5, 28), date(2027, 6, 30)


@lru_cache(None)
def base():
    return rules.demo()


class Books(unittest.TestCase):
    def test_with_everything_in_shares_it_is_the_first_portfolio(self):
        """Six months with a takeover, a split, a halt and the missed April. Every number, to the last bit."""
        history = base()
        before = deepcopy(history)
        played, done = bp.play(history, {history[0]["day"]: 1}), [e for e in history if e["kind"] == "rebalance"]
        self.assertEqual(len(played), len(done))
        for p, e in zip(played, done):
            for case in rules.CASES:
                for name in ("brake", "full"):
                    self.assertEqual(p["books"][f"{name}.{case}"], e["books"][f"momentum.{case}"])
        self.assertEqual(history, before)

    def test_the_part_in_shares_is_exact_and_money_is_kept(self):
        history = base()
        days = [e["day"] for e in history if e["kind"] == "rebalance"]
        parts = {d: s for d, s in zip(days, (F(1, 3), F(1), F(7, 15), F(1, 3), F(4, 5)))}
        played = bp.play(history, parts)
        for n, p in enumerate(played):
            for name, part in (("brake", float(parts[p["day"]])), ("full", 1), ("fixed", 0.76)):
                for case, (cost, yearly) in rules.CASES.items():
                    b = p["books"][f"{name}.{case}"]
                    idle = fsum(b["holdings"][k] for k in b["stuck"])
                    stock = fsum(b["holdings"].values())
                    self.assertAlmostEqual(stock+b["cash"], b["value"], 12)
                    self.assertAlmostEqual(b["value"]+b["fees"], b["before"], 12)
                    self.assertAlmostEqual(b["fees"], b["traded"]*cost/10000, 15)
                    self.assertAlmostEqual(stock-idle, part*(b["value"]-idle), 12)      # Every pick has a price in this history.
                    self.assertGreaterEqual(b["cash"], -1e-12)

    def test_a_second_count_in_shares(self):
        """Numbers of shares and prices in place of values. The takeover and the split are worked in by hand."""
        history = base()
        done = [e for e in history if e["kind"] == "rebalance"]
        parts = {e["day"]: s for e, s in zip(done, (F(3, 5), F(1, 3), F(1), F(1, 3), F(11, 15)))}
        played = bp.play(history, parts)
        own, cash, value, last = {}, 1.0, None, None
        for p, e in zip(played, done):
            if last:
                cash -= value*0.05*(date.fromisoformat(e["session"])-date.fromisoformat(last)).days/365
                for k, a in e["actions"].items():
                    if k in own:
                        q = own.pop(k)
                        cash += q*a["cash"]
                        if a["into"]:
                            own[a["into"]] = q*a["ratio"][0]/a["ratio"][1]
            total = cash+sum(q*e["marks"][k] for k, q in own.items())
            b = p["books"]["brake.original"]
            self.assertAlmostEqual(total, b["before"], 12)
            new = {k: v/e["marks"][k] for k, v in b["holdings"].items()}
            traded = sum(abs(new.get(k, 0)-own.get(k, 0))*e["marks"][k] for k in {*new, *own})
            self.assertAlmostEqual(traded, b["traded"], 12)
            own, cash = new, total-traded*0.0005-sum(b["holdings"].values())
            self.assertAlmostEqual(cash, b["cash"], 12)
            value, last = b["value"], e["session"]

    def test_the_arithmetic_equals_the_frozen_one_with_a_part_of_one(self):
        r = Random(1)
        for _ in range(200):
            names = [f"S{i}" for i in range(12)]
            held = {k: r.random()/12 for k in r.sample(names, 5)}
            stuck = {k: r.random()/50 for k in r.sample([n for n in names if n not in held], 2)}
            opens = {k: 1 for k in names if k not in stuck and r.random() < 0.9 or k in held}
            args = (held, stuck, r.random()/2, r.sample(names, 6), 6, opens, r.choice((5, 10)))
            self.assertEqual(bp.rebalance(*args, 1.0), rules._rebalance(*args))

    def test_a_month_without_a_decision_keeps_the_part_and_is_counted(self):
        done = [e["day"] for e in base() if e["kind"] == "rebalance"]
        played = bp.play(base(), {done[0]: F(1, 3), done[2]: F(1), "2027-04-30": F(3, 5), "2030-01-01": F(1)})
        self.assertEqual([round(p["share"], 4) for p in played], [0.3333, 0.3333, 1, 1, 0.6])       # The decision of April counts, although the first portfolio missed that month.
        self.assertEqual([p["kept"] for p in played], [False, True, False, True, True])
        self.assertEqual(bp.report(played)["kept"], [done[1], done[3], done[4]])

    def test_it_begins_with_its_first_decision_and_in_cash(self):
        done = [e for e in base() if e["kind"] == "rebalance"]
        played = bp.play(base(), {done[1]["day"]: F(1, 3), done[2]["day"]: None})
        self.assertEqual(played[0]["day"], done[1]["day"])
        for name in bp.BOOKS:
            self.assertEqual(played[0]["books"][name+".original"]["before"], 1)
        self.assertEqual(bp.play(base(), {}), [])
        self.assertEqual(bp.report([]), dict(months=0))

    def test_an_impossible_part_is_refused(self):
        for bad in (0, F(-1, 3), F(11, 10)):
            with self.subTest(bad), self.assertRaises(ValueError):
                bp.play(base(), {base()[0]["day"]: bad})

    def test_spin_offs_and_waiting_holdings_as_in_the_first_portfolio(self):
        """One pick spins off a share with a price. Another waits a month for the price of its new share, and then gets it."""
        history = []
        for n, day in enumerate(rules._months()[:4]):
            w = v1.schedule(day)
            history.append(rules.decide(history, day, rules.fixtures(day), source="invented", captured=w["ready"], now=w["ready"]))
            names = [k for k, _ in history[-1]["ranking"]]
            opens, actions = {k: 10_000_000+(int(k[2:])*(n+2) % 17-8)*90_000 for k in names}, {}
            split = lambda new: dict(into=None, ratio=[0, 1], cash=0, evidence="invented", spun={new: [1, 2]})
            if n == 0:
                a, b = names[3], names[5]                    # Both held by both books from the first month on.
            if n == 1:
                actions = {a: dict(split("NEWA"), into=a, ratio=[1, 1], cash=70_000), b: dict(split("NEWB"), into=b, ratio=[1, 1])}
                opens.update(NEWA=6_000_000)
            if n == 2:
                actions = {b: dict(split("NEWB"), into=b, ratio=[1, 1])}
                opens.update(NEWB=9_000_000)
            history.append(rules.execute(history, day, opens, actions, observed=rules.marks_window(w)[0], source="invented"))
        done = [e for e in history if e["kind"] == "rebalance"]
        self.assertEqual([e["carried"] for e in done], [[], [b], [], []])
        self.assertIn(b, done[1]["books"]["momentum.original"]["stuck"])
        for p, e in zip(bp.play(history, {history[0]["day"]: 1}), done):
            for case in rules.CASES:
                self.assertEqual(p["books"][f"brake.{case}"], e["books"][f"momentum.{case}"])
        low = bp.play(history, {history[0]["day"]: F(1, 3)})[1]["books"]["brake.original"]
        self.assertEqual(low["stuck"], [b])
        self.assertAlmostEqual(fsum(low["holdings"].values())-low["holdings"][b], (low["value"]-low["holdings"][b])/3, 12)

    def test_a_pick_that_another_book_is_waiting_for_is_not_bought_here_either(self):
        import test_spin_pick
        case = test_spin_pick.SpinPick()
        case.setUp()
        waits = case.waits()
        self.assertNotEqual(waits["marked"][case.key], waits["session"])
        book = bp.play(case.h, {case.h[0]["day"]: 1})[1]["books"]["brake.original"]
        self.assertNotIn(case.key, book["holdings"])
        self.assertEqual(book, waits["books"]["momentum.original"])

    def test_the_report_by_hand(self):
        book = lambda v: dict(value=v, fees=0.01, traded=2.0, cash=v/4)
        played = [dict(day=str(n), session="", share=0.5, kept=False, books={f"{k}.original": book(v) for k, v in zip(bp.BOOKS, row)}) for n, row in enumerate(((1.0, 1.0, 1.0), (0.9, 0.8, 0.9), (0.99, 1.0, 0.9), (1.1, 1.0, 1.0)))]
        doc = bp.report(played)
        self.assertEqual(doc["months"], 3)
        self.assertAlmostEqual(doc["books"]["brake"]["worst_fall"], -0.1)
        self.assertEqual((doc["books"]["brake"]["below_peak"], doc["books"]["brake"]["longest_below"]), (2, 2))
        self.assertEqual((doc["books"]["full"]["below_peak"], doc["books"]["full"]["longest_below"]), (1, 1))
        self.assertAlmostEqual(doc["books"]["brake"]["in_cash"], 0.25)
        self.assertAlmostEqual(doc["books"]["brake"]["fees"], 0.04)
        a = doc["against"]["full"]                           # Month by month: −10 against −20, +10 against +25, +11.1 against 0.
        self.assertAlmostEqual(a["losses_avoided"], 0.1+(1.1/0.99-1))
        self.assertAlmostEqual(a["profits_missed"], 0.15)
        self.assertAlmostEqual(a["difference"], 0.1)


class Case(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()/"AEGIS"
        self.now = v1.schedule(APR)["ready"]-timedelta(days=3)
        self.s = bp.Signals(self.root, lambda: self.now)
        self.levels = bp.invented(8)[1]

    def closes(self, day, **change):
        return {d: change.get(str(d), self.levels[d]) for d in brake_signal.month_ends(day)}

    def decide(self, day, closes=None, second=(), late=timedelta(hours=1), **source):
        self.now = v1.schedule(day)["ready"]+late
        stamp = (self.now-timedelta(minutes=5)).isoformat()
        return self.s.decide(day, closes or self.closes(day), dict(dict(source="Fund prices A", asked=stamp, answered=stamp), **source), second)


class Decisions(Case):
    def test_in_order_and_before_the_opening(self):
        with self.assertRaisesRegex(ValueError, "Start"):
            self.decide(APR)
        self.now = v1.schedule(APR)["ready"]-timedelta(days=3)
        self.s.start()
        with self.assertRaisesRegex(ValueError, "already begun"):
            self.s.start()
        with self.assertRaisesRegex(ValueError, "next month is 2027-04-30"):
            self.decide(MAY)
        self.now = v1.schedule(APR)["ready"]
        for late in (-timedelta(seconds=1), v1.schedule(APR)["opening"]-v1.schedule(APR)["ready"]):
            log, self.s = self.s, bp.Signals(self.root/str(late.total_seconds()).replace(".", ""), lambda: self.now)
            self.now = v1.schedule(APR)["ready"]-timedelta(days=3)
            self.s.start()
            with self.assertRaisesRegex(ValueError, "before the next opening"):
                self.decide(APR, late=late)
            self.s = log
        got = self.decide(APR)
        self.assertEqual((got["share"], got["day"], got["revised"]), ("1", "2027-04-30", []))
        with self.assertRaisesRegex(ValueError, "next month is 2027-05-28"):
            self.decide(APR)
        self.decide(MAY)
        self.assertEqual(bp.saved(self.s), {str(APR): 1, str(MAY): 1})

    def test_too_late_to_start(self):
        self.now = v1.schedule(APR)["opening"]
        with self.assertRaisesRegex(ValueError, "Too late"):
            self.s.start()

    def test_levels_come_from_one_answer_after_the_close(self):
        self.s.start()
        ready, now = v1.schedule(APR)["ready"], v1.schedule(APR)["ready"]+timedelta(hours=1)
        for bad in (dict(asked=(ready-timedelta(seconds=1)).isoformat()), dict(answered=(now+timedelta(seconds=1)).isoformat()), dict(asked=now.isoformat(), answered=ready.isoformat()),
                    dict(asked="2027-04-30T22:00:00"), dict(asked=None), dict(source=" . "), dict(source=""), dict(extra=1)):
            with self.subTest(bad), self.assertRaises(ValueError):
                self.decide(APR, **bad)
        self.assertEqual(len(self.s.log.records()), 1)

    def test_a_missing_or_protected_month_is_refused(self):
        self.s.start()
        closes = self.closes(APR)
        self.assertNotIn(4, {d.month for d in closes if d.year == 2026})
        closes.pop(min(closes))
        with self.assertRaisesRegex(ValueError, "Missing: 2026-05-29"):
            self.decide(APR, closes)
        with self.assertRaisesRegex(ValueError, "Not wanted: 2026-04-30"):
            self.decide(APR, {**self.closes(APR), date(2026, 4, 30): 5})
        self.assertGreaterEqual(bp.FIRST, date(2027, 4, 30))
        with self.assertRaisesRegex(ValueError, "April 2026"):
            brake_signal.decide(date(2027, 3, 31), {})

    def test_a_large_move_needs_the_same_move_from_another_source(self):
        self.s.start()
        day, before = brake_signal.month_ends(APR)[-1], brake_signal.month_ends(APR)[-2]
        closes = self.closes(APR)
        closes[day] = closes[before]*6//10
        with self.assertRaisesRegex(ValueError, "second source"):
            self.decide(APR, closes)
        read = (v1.schedule(APR)["ready"]+timedelta(minutes=30)).isoformat()
        good = dict(source="Exchange B", read=read, before=1000, level=600)
        for bad in (dict(source="fund PRICES a"), dict(source="Fund prices A, second page"), dict(level=620), dict(level=0), dict(read="2027-04-30T10:00:00-04:00"), dict(read="2027-05-01T23:00:00+00:00"), dict(before=600.0), dict(more=1)):
            with self.subTest(bad), self.assertRaises(ValueError):
                self.decide(APR, closes, {day: {**good, **bad}})
        got = self.decide(APR, closes, {day: good})
        self.assertEqual(got["share"], "1/3")
        self.assertEqual(got["second"], {str(day): good})
        self.assertEqual(bp.saved(self.s), {str(APR): F(1, 3)})

    def test_the_first_month_end_has_no_move_to_confirm(self):
        self.s.start()
        first = brake_signal.month_ends(APR)[0]
        with self.assertRaisesRegex(ValueError, "not part"):
            self.decide(APR, second={first: dict(source="B", read="2027-04-01T00:00:00+00:00", before=1, level=1)})

    def test_a_changed_past_is_shown_and_a_new_scale_is_not(self):
        self.s.start()
        self.decide(APR)
        closes = {d: v*3//4 for d, v in self.closes(MAY).items()}
        closes[date(2026, 11, 30)] = closes[date(2026, 11, 30)]*1002//1000
        self.assertEqual(self.decide(MAY, closes)["revised"], ["2026-11-30", "2026-12-31"])

    def test_nobody_can_skip_a_month_in_silence_or_too_early(self):
        self.s.start()
        self.now = v1.schedule(APR)["opening"]-timedelta(seconds=1)
        with self.assertRaisesRegex(ValueError, "still be made"):
            self.s.none(APR, "The computer was off all day")
        self.now = v1.schedule(APR)["opening"]
        with self.assertRaisesRegex(ValueError, "10 to 500"):
            self.s.none(APR, "late")
        self.s.none(APR, "The computer was off all day")
        self.decide(MAY)
        self.assertEqual(list(bp.saved(self.s)), [str(MAY)])

    def test_changed_rules_need_another_portfolio(self):
        self.s.start()
        with patch.dict(bp.PROTOCOL, cash_interest="3%"), self.assertRaisesRegex(ValueError, "another portfolio"):
            self.decide(APR)

    def test_the_rules_are_pinned(self):
        """A change here is a new portfolio with a new name. Change both, and say so in BRAKE_PAPER.md."""
        self.assertEqual(plain_log.digest_of(bp.PROTOCOL), "ade19756ffbc9f63130a962a609111b4e00d9e1e7078e63b4e7a770cc344feda")
        self.assertFalse(bp.ACTIVE)

    def test_a_saved_part_must_follow_from_its_levels(self):
        self.s.start()
        self.decide(APR)
        real = self.s.log.events
        with patch.object(self.s.log, "events", lambda: [dict(e, share="1/3") if e["kind"] == "signal" else e for e in real()]), self.assertRaisesRegex(ValueError, "does not follow"):
            bp.saved(self.s)

    def test_the_demo(self):
        text = io.StringIO()
        with redirect_stdout(text):
            played, doc = bp.demo()
        self.assertEqual(played[0]["day"], "2027-05-28")     # April is a planned miss of the first portfolio.
        self.assertEqual(played[0]["session"], "2027-06-01")
        self.assertEqual(doc["kept"], [])
        self.assertGreater(doc["against"]["full"]["profits_missed"], 0)
        self.assertIn("NOT SWITCHED ON", text.getvalue())


class Writing(Case):
    def test_never_in_the_private_folder(self):
        for root in (snapshots.ROOT, snapshots.ROOT/"x", snapshots.ROOT.parent, Path("/")):
            with self.subTest(root), self.assertRaisesRegex(ValueError, "private"):
                bp.Signals(root, None)

    def edit(self, sql):
        with closing(sqlite3.connect(self.s.log.folder/"daily.sqlite3")) as db:
            db.executescript(sql)

    def test_records_cannot_change(self):
        self.s.start()
        self.decide(APR)
        for sql in ("UPDATE events SET digest='x'", "DELETE FROM events"):
            with self.assertRaisesRegex(sqlite3.DatabaseError, "append only"):
                self.edit(sql)
        self.edit("DROP TRIGGER events_update; UPDATE events SET payload=replace(payload, '\"share\":\"1\"', '\"share\":\"1/3\"')")
        with self.assertRaisesRegex(ValueError, "damaged"):
            self.s.log.records()

    def test_a_record_that_names_another_one_before_it_is_noticed(self):
        """Its own digest is right, and the note beside the log too. Only the chain shows it."""
        self.s.start()
        self.decide(APR)
        body = {k: v for k, v in self.s.log.records()[1].items() if k != "digest"}
        text = plain_log.encode(dict(body, before="0"*64))
        digest = plain_log.sha256(text.encode()).hexdigest()
        self.edit(f"DROP TRIGGER events_update; UPDATE events SET payload='{text}', digest='{digest}' WHERE seq=2")
        self.s.log.note.write_text(plain_log.encode(dict(records=2, digest=digest)))
        with self.assertRaisesRegex(ValueError, "damaged"):
            self.s.log.records()

    def test_a_log_cut_short_or_gone_is_noticed(self):
        self.s.start()
        self.decide(APR)
        self.edit("DROP TRIGGER events_delete; DELETE FROM events WHERE seq=2")
        with self.assertRaisesRegex(ValueError, "shorter"):
            self.s.log.records()
        with self.assertRaisesRegex(ValueError, "shorter"):
            self.decide(APR)
        self.s.log.folder.rename(self.root/"away")
        with self.assertRaisesRegex(ValueError, "shorter"):
            self.s.log.records()
        self.s.log.note.write_text("{")
        with self.assertRaisesRegex(ValueError, "cannot be read"):
            self.s.log.records()

    def test_a_note_that_failed_is_written_with_the_next_record(self):
        self.s.start()
        with patch.object(plain_log.os, "replace", side_effect=OSError):
            self.decide(APR)
        self.assertEqual(len(self.s.log.records()), 2)
        self.decide(MAY)
        self.assertEqual(self.s.log._expected()[0], 3)

    def test_a_refused_record_leaves_nothing(self):
        self.s.start()
        before = self.s.log.records()
        with self.assertRaises(ValueError):
            self.decide(MAY)
        self.assertEqual(self.s.log.records(), before)

    def test_the_clock_may_not_go_back(self):
        self.s.start()
        self.now -= timedelta(seconds=1)
        with self.assertRaisesRegex(ValueError, "moved back"):
            self.s.log.append(lambda events, now: {})
        self.now = self.now.replace(tzinfo=None)
        with self.assertRaisesRegex(ValueError, "offset"):
            self.s.log.append(lambda events, now: {})


if __name__ == "__main__":
    unittest.main()
