"""The forward journal: time, order, restarts, damage and the wall between practice and counted. Invented data in temporary folders."""
from collections import Counter
from contextlib import closing, redirect_stderr, redirect_stdout
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from io import StringIO
import json
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import forward_check
import forward_invented as invented
import forward_journal as journal
import forward_page
import forward_prices as prices
import forward_report as report
import forward_rules as rules
import forward_run
import forward_settle as settle
import forward_watch
import price_sources
import sessions
import snapshots

FIRST = rules.earliest(invented.EXAMPLE)                      # The first session that counts in the rehearsal. Nothing real has a date.


class Case(unittest.TestCase):
    """One small run of 100 companies, three counted sessions and their results. Made once and copied for every test."""
    made = {}

    @classmethod
    def setUpClass(cls):
        if not Case.made:
            Case.keep = TemporaryDirectory()
            unittest.addModuleCleanup(Case.forget)
            with patch.object(socket, "socket", side_effect=AssertionError("a network was used")):
                Case.made.update(whole=forward_run.rehearse(Path(Case.keep.name)/"base", 6, 100, 3))
        cls.books, cls.when, cls.bars = Case.made["whole"]
        cls.whole = cls.books[journal.COUNTED]

    @staticmethod
    def forget():
        """The folder and what is known about it go together. Another module may run between two classes of this one."""
        Case.made.clear()
        Case.keep.cleanup()

    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.base, self.clock = Path(self.folder.name).resolve(), [self.when[0]]

    def begin(self, run=journal.COUNTED, first=FIRST, last=None, seed=True, **sources):
        self.clock[0] = rules.opening(first)-timedelta(hours=3)
        book = journal.Journal(self.base/"journals", run, self.base/"slips", lambda: self.clock[0])
        ready = Case.made.get((run, first, last)) if seed and not sources else None
        if ready:                                            # The same start and the same past prices, copied file by file.
            shutil.copytree(ready[0], book.store.folder, copy_function=shutil.copy2)
            shutil.copytree(ready[1], book.slips)
            return book
        book.start(self.whole.state()[1], dict(invented.SOURCES, **sources), first, last, practice=self.books[journal.PRACTICE] if run == journal.COUNTED and not sources else None)
        if seed:
            forward_run.seed(book, self.bars, [], first, self.clock)
            store = Path(Case.keep.name)/f"seeded-{len(Case.made)}"
            Case.made[run, first, last] = shutil.copytree(book.store.folder, store/"book"), shutil.copytree(book.slips, store/"slips")
        return book

    def night(self, book, day=FIRST, **more):
        forward_run.evening(book, self.bars, [], day, self.clock, **more)


class Time(Case):
    def test_only_between_the_final_volume_and_the_next_opening(self):
        book = self.begin()
        begin, end = rules.window(FIRST)
        for when in (sessions.close(FIRST), begin-timedelta(microseconds=1), end, end+timedelta(days=1)):
            self.clock[0] = max(when, self.clock[0])
            count = len(book.records())
            with self.assertRaisesRegex(ValueError, "can only be decided from"):
                book.decide()
            self.assertEqual(len(book.records()), count)
        self.assertRegex(book.miss("The computer was off") and book.history()[-1]["session"], str(FIRST))
        book.miss("Still off")                                                            # A day later the second session has gone as well.
        with self.assertRaisesRegex(ValueError, "can still be decided"):
            book.miss("Too early")

    def test_a_missed_day_can_never_be_filled_in(self):
        book = self.begin()
        second = rules.after(FIRST)
        self.clock[0] = rules.window(second)[0]+timedelta(minutes=5)
        book.add(invented.price_batch(self.bars, FIRST, self.clock[0]))                    # It arrived too late for its decision.
        with self.assertRaisesRegex(ValueError, f"{FIRST} can only be decided"):
            book.decide()
        book.miss("The answer came after the opening")
        self.night(book, second)
        self.assertEqual([e["kind"] for e in book.history() if e["kind"] in ("session", "missed")], ["missed", "session"])
        self.assertEqual(report.acceptance(book, last=second)[0][1], "FAILED")
        book.verify()

    def test_the_opening_during_the_save_stops_it(self):
        book, (begin, end) = self.begin(), rules.window(FIRST)
        self.clock[0] = end-timedelta(seconds=1)
        times = iter([end-timedelta(seconds=1), end])
        book.store.clock = lambda: next(times)
        with self.assertRaisesRegex(ValueError, "Nothing was saved"):
            book.decide()
        book.store.clock = lambda: self.clock[0]
        self.assertEqual(book.history()[-1]["kind"], "batch")

    def test_a_clock_that_runs_back_is_refused(self):
        book = self.begin()
        self.clock[0] -= timedelta(seconds=1)
        with self.assertRaisesRegex(ValueError, "moved back"):
            book.add(invented.price_batch(self.bars, rules.after(FIRST, -1), self.clock[0]))

    def test_a_later_price_never_reaches_an_earlier_decision(self):
        """Decided twice: once as it was, and once with the future already known to the program but not to the journal."""
        one = self.begin()
        self.night(one)
        kept = [e for e in one.history() if e["kind"] == "session"]
        self.night(one, rules.after(FIRST))
        again = one.verify()
        self.assertEqual((again["sessions"], [e for e in one.history() if e["kind"] == "session"][:1]), (2, kept))

    def test_a_start_after_the_close_is_refused(self):
        self.clock[0] = sessions.close(FIRST)
        for run in (journal.COUNTED, journal.PRACTICE):
            with self.assertRaisesRegex(ValueError, "has closed"):
                journal.Journal(self.base, run, None, lambda: self.clock[0]).start(self.whole.state()[1], invented.SOURCES, FIRST)

    def test_practice_may_begin_on_any_day_with_the_companies_of_the_month_before(self):
        universe = self.whole.state()[1]
        for n, (first, words) in enumerate(((date(2027, 1, 12), None), (date(2027, 1, 29), None), (date(2027, 2, 1), "up to 2027-01-29"), (date(2026, 12, 31), "up to 2026-11-30"))):
            with self.subTest(first=first):
                self.clock[0] = max(rules.opening(first), rules.moment(universe["selected"])+timedelta(seconds=1)) if words is None else rules.opening(first)
                book = journal.Journal(self.base/str(n), journal.PRACTICE, None, lambda: self.clock[0])
                if words is None:
                    book.start(universe, invented.SOURCES, first)
                    self.assertEqual(book.history()[0]["first"], str(first))
                else:
                    with self.assertRaisesRegex(ValueError, words+"|chosen after"):
                        book.start(universe, invented.SOURCES, first)


class Batches(Case):
    def test_what_is_no_final_raw_known_price_is_refused(self):
        book, day = self.begin(seed=False), rules.after(FIRST, -1)
        good = invented.price_batch(self.bars, day, self.clock[0])
        for change, words in ((dict(session="2026-04-30"), "April 2026"), (dict(session="2027-01-18"), "no US session"), (dict(adjustment="split"), "unadjusted"), (dict(currency="NZD"), "US dollars"), (dict(received=(self.clock[0]+timedelta(seconds=1)).isoformat()), "from the future"), (dict(session=str(FIRST)), "are final from"),
                              (dict(rows=dict(good["rows"], OTHER=["1", "1", "1", "1", 1])), "outside the frozen universe"), (dict(errors={"SPY": "x"}), "both a price and an error"), (dict(nature="real"), "not a known source"), (dict(provider="Alpaca SIP daily bars", nature="real"), "holds invented data only"), (dict(provider="Somebody"), "not a known source"), (dict(extra=1), "complete batch")):
            with self.subTest(words), self.assertRaisesRegex(ValueError, words):
                book.add(dict(good, **change))
        book.add(good)
        with self.assertRaisesRegex(ValueError, "already saved"):
            book.add(good)
        self.assertEqual(len(book.records()), 2)

    def test_what_is_no_clear_notice_is_refused(self):
        book, day = self.begin(seed=False), rules.after(FIRST, -1)
        key = next(k for k in self.bars if k != "SPY")
        row = invented.action(key, prices.SPLIT, day, self.clock[0], ratio=["2", "1"])
        good = invented.action_batch([row], day, FIRST, self.clock[0], list(self.bars))
        for rows, words in (([dict(row, ratio=None)], "ratio"), ([dict(row, ratio=["0", "1"])], "ratio"), ([dict(row, amount="1")], "amount"), ([dict(row, ex="2026-05-04")], "outside the days"), ([dict(row, published=(self.clock[0]+timedelta(days=1)).isoformat())], "published later"), ([row, row], "twice"), ([dict(row, kind="gift")], "another form"), ([dict(row, security_id="OTHER")], "another form")):
            with self.subTest(words), self.assertRaisesRegex(ValueError, words):
                book.add(dict(good, rows=rows))
        with self.assertRaisesRegex(ValueError, "April 2026"):
            book.add(dict(good, first="2026-04-29"))
        book.add(good)

    def test_an_outage_leaves_unknown_and_not_a_calm_day(self):
        book = self.begin()
        self.clock[0] = rules.window(FIRST)[0]
        book.decide()
        e = book.history()[-1]
        self.assertEqual((Counter(v[0] for v in e["passed"].values()), e["plans"], bool(e["benchmark"])), (Counter(unknown=100), [], True))
        states = {k: v for k, v, _ in report.acceptance(book, last=FIRST)}
        self.assertEqual({states[k] for k in ("At least 99% valid coverage", "SPY was always there", "No hidden price gap")}, {"FAILED"})
        page = forward_page.page(forward_page.build(book, self.clock[0]))
        self.assertIn("SPY has no usable price", page)
        self.assertNotIn("Doing nothing is the answer today", page)


class Order(Case):
    def test_everything_is_worked_out_again(self):
        checked = self.whole.verify()
        self.assertEqual((checked["sessions"], checked["without_receipt"]), (3, 0))
        for e in (x for x in self.whole.history() if x["kind"] == "session"):
            self.assertEqual(len(e["plans"])+len(e["passed"]), 100)
            for p in e["plans"]:
                self.assertEqual(set(p["components"]), {"liquidity", "trend", "momentum", "structure", "reward_risk", "market"})

    def test_results_wait_for_the_longest_trade_and_come_once(self):
        book = self.begin(last=FIRST)
        self.night(book)
        day = next(e["session"] for e in book.history() if e["kind"] == "session")
        for d in rules.between(rules.after(FIRST), rules.after(FIRST, 4)):
            self.night(book, d, decide=False)
            with self.assertRaisesRegex(ValueError, "are complete from"):
                book.settle(day)
        with self.assertRaisesRegex(ValueError, "last session of this run is over"):
            book.decide()
        self.night(book, rules.matures(FIRST), decide=False)
        self.assertEqual(book.history()[-1]["kind"], "results")
        with self.assertRaisesRegex(ValueError, "Nothing new"):
            book.settle(day)
        self.assertEqual(book.waiting(self.clock[0]), [])

    def test_an_unknown_can_be_settled_later_and_a_known_result_stands(self):
        book, holes = self.begin(last=FIRST), deepcopy(self.bars)
        self.night(book)
        plans = next(e for e in book.history() if e["kind"] == "session")["plans"]
        self.assertGreater(len(plans), 1)
        late, day = plans[0]["security_id"], rules.after(FIRST)
        del holes[late][day]
        for d in rules.between(day, rules.matures(FIRST)):
            self.night(book, d, decide=False, primary=holes, second=holes)
        first = journal.outcomes(book.history())
        self.assertEqual((first[plans[0]["id"]]["result"], first[plans[0]["id"]]["doubt"]), ("unknown", "participation"))
        self.clock[0] += timedelta(hours=1)
        book.add(invented.price_batch(self.bars, day, self.clock[0], names=[late]))
        book.settle(FIRST)
        now = journal.outcomes(book.history())
        self.assertNotEqual(now[plans[0]["id"]]["result"], "unknown")
        self.assertEqual({k: v for k, v in now.items() if k != plans[0]["id"]}, {k: v for k, v in first.items() if k != plans[0]["id"]})
        known = next(p for p in plans if now[p["id"]]["result"] == "no entry")             # Its price is contradicted after the result.
        wrong = {k: dict(v) for k, v in self.bars.items()}
        wrong[known["security_id"]][day] = [f"{float(x)*1.05:.2f}" for x in wrong[known["security_id"]][day][:4]]+[5]
        self.clock[0] += timedelta(hours=1)
        book.add(invented.price_batch(wrong, day, self.clock[0], names=[known["security_id"]]))
        with self.assertRaisesRegex(ValueError, "Nothing new"):
            book.settle(FIRST)
        self.assertEqual([c["id"] for c in book.challenged()], [known["id"]])
        self.assertIn("contradicted later", " ".join(forward_page.build(book, self.clock[0])["warnings"]))
        book.verify()

    def test_two_calculations_that_differ_give_no_result(self):
        book, real = self.begin(last=FIRST), forward_check.second
        self.night(book)
        with patch.object(forward_check, "second", lambda *a: dict(real(*a), result="traded", net_bp=1.0, gross_bp=1, spread_bp=0, slippage_bp=0, borrow_bp=0, r=1, dividend_bp=0, net_with_dividends_bp=0, spy_bp=0, beyond_spy_bp=0)):
            for d in rules.between(rules.after(FIRST), rules.matures(FIRST)):
                self.night(book, d, decide=False)
        found = journal.outcomes(book.history())
        self.assertEqual({o["result"] for o in found.values()}, {"withheld"})
        self.assertTrue(all(o["differences"] for o in found.values()))
        self.assertEqual({k: v for k, v, _ in report.acceptance(book, last=FIRST)}["Every settled trade agrees in both calculations"], "FAILED")
        self.assertEqual(report.summary(book, self.clock[0])["groups"]["both"]["closed"], 0)
        self.assertIn("withheld", " ".join(forward_page.build(book, self.clock[0])["warnings"]))

    def test_changed_code_is_another_experiment(self):
        book = self.begin(seed=False)
        with patch.object(rules, "code", return_value="0"*64):
            for step in (book.decide, book.verify, lambda: book.settle(FIRST)):
                with self.assertRaisesRegex(ValueError, "another experiment"):
                    step()

    def test_one_trade_for_each_security(self):
        """Counted here without the program's own rule: until its result is known, a taken plan blocks its security."""
        book, taken = self.whole, {}
        for e in (x for x in book.history() if x["kind"] == "session"):
            for p in e["plans"]:
                if p["action"] == "enter":
                    o = journal.outcomes(book.history())[p["id"]]
                    self.assertLessEqual(taken.get(p["security_id"], ""), e["session"])
                    taken[p["security_id"]] = o.get("exited") or (str(rules.matures(rules.session(e["session"]))) if o["result"] == "unknown" else e["session"])
        self.assertEqual({k: v for k, v, _ in report.acceptance(book, last=rules.after(FIRST, 2))}["No position or charge twice"], "passed")


class Ready(Case):
    """Counting may begin when practice has passed, and never because of a date."""
    def again(self, run, **more):
        """A practice of one's own on the sample prices: `most` evenings, some of them missed or changed."""
        first = invented.EXAMPLE
        self.clock[0] = rules.opening(first)-timedelta(hours=3)
        book = journal.Journal(self.base/"journals", journal.PRACTICE, self.base/"slips", lambda: self.clock[0])
        book.start(self.whole.state()[1], invented.SOURCES, first)
        forward_run.seed(book, self.bars, [], first, self.clock)
        run(book)
        return book

    def states(self, book):
        return {k: state for k, state, _ in report.readiness(book, self.clock[0])[0]}

    def attempt(self, practice, first=None, **more):
        book = journal.Journal(self.base/"counted", journal.COUNTED, None, lambda: self.clock[0])
        book.start(**dict(dict(universe=self.whole.state()[1], sources=invented.SOURCES, first=first or rules.upcoming(self.clock[0]), practice=practice), **more))
        return book.history()[0]

    def test_the_counted_run_names_the_practice_it_rests_on(self):
        practice, start = self.books[journal.PRACTICE], self.whole.history()[0]
        self.assertEqual((start["first"], start["practice"]["receipt"], start["practice"]["records"]), (str(FIRST), practice.records()[-1]["digest"], len(practice.records())))
        self.assertEqual((start["practice"]["first"], start["practice"]["last"], start["practice"]["evening"]), ("2027-01-04", "2027-01-08", "2027-01-15"))
        self.assertGreater(start["practice"]["trades"], 0)
        self.assertIsNone(practice.history()[0]["practice"])

    def test_without_a_passed_practice_nothing_counts(self):
        self.clock[0] = rules.opening(FIRST)
        with self.assertRaisesRegex(ValueError, "needs a practice run"):
            self.attempt(None)
        with self.assertRaisesRegex(ValueError, "Only a practice run"):
            self.attempt(self.whole)
        with self.assertRaisesRegex(ValueError, "rests on nothing"):
            journal.Journal(self.base/"p", journal.PRACTICE, None, lambda: self.clock[0]).start(self.whole.state()[1], invented.SOURCES, FIRST, practice=self.books[journal.PRACTICE])
        for key, value in dict(trades=0, last="2027-01-07", over="2027-01-15T06:00:00+00:00", evening=str(FIRST), same="0"*64, receipt="x").items():
            with self.subTest(key=key), patch.object(report, "practised", lambda *a: dict(self.whole.history()[0]["practice"], **{key: value})), self.assertRaises(ValueError):
                self.attempt("patched")
        self.attempt(self.books[journal.PRACTICE])

    def test_only_the_next_session_can_be_the_first(self):
        practice = self.books[journal.PRACTICE]
        self.clock[0] = rules.opening(FIRST)
        with self.assertRaisesRegex(ValueError, f"That is {FIRST}"):
            self.attempt(practice, rules.after(FIRST))
        self.clock[0] = sessions.close(FIRST)                                              # One day later is fine. The practice evening is not over yet.
        self.assertEqual(self.attempt(practice)["first"], str(rules.after(FIRST)))

    def test_an_old_practice_proves_nothing_about_today(self):
        practice = self.books[journal.PRACTICE]
        self.clock[0] = rules.window(FIRST)[1]
        with self.assertRaisesRegex(ValueError, f"{FIRST} was not recorded"):
            self.attempt(practice)

    def test_a_practice_without_all_its_receipts_proves_nothing(self):
        """Only a receipt shows that a record was not rewritten later. `recover` writes a new one, and the list says that it came later."""
        source = self.books[journal.PRACTICE]
        book = journal.Journal(self.base/"copy", journal.PRACTICE, self.base/"copies", lambda: self.clock[0])
        shutil.copytree(source.store.folder, book.store.folder)
        shutil.copytree(source.slips, book.slips)
        self.clock[0] = rules.opening(FIRST)-timedelta(hours=3)
        for lost in (3, len(book.records())):
            sorted(book.slips.glob("*.json"))[lost-1].unlink()
            with self.subTest(lost=lost), self.assertRaisesRegex(ValueError, "Every record has its receipt .FAILED"):
                self.attempt(book)
            book.recover()
        detail = {k: why for k, _, why in report.readiness(book, self.clock[0])[0]}["Every record has its receipt"]
        self.assertEqual(detail, f"{len(book.records())} of {len(book.records())}, 2 of them written later")
        self.attempt(book)

    def test_a_practice_is_worked_out_again_before_it_counts(self):
        """Its chain and its receipts are whole, but one record does not follow from what was saved."""
        def run(book):
            for day in rules.between(invented.EXAMPLE, rules.after(FIRST, -1)):
                self.night(book, day)
            book.backup(self.base/"copy")
            report.practised(book, self.clock[0])
            book.store._append(lambda h, now: dict(kind="backup", records=1, receipt="0"*64, checked=True))
        practice = self.again(run)
        self.assertEqual(set(self.states(practice).values()), {"passed"})
        with self.assertRaisesRegex(ValueError, "backup record .* does not follow"):
            self.attempt(practice)

    def test_other_companies_sources_or_code_were_not_practised(self):
        practice, universe = self.books[journal.PRACTICE], self.whole.state()[1]
        self.clock[0] = rules.opening(FIRST)
        other = deepcopy(universe)
        other["members"][0]["name"] = "Another name"
        for more in (dict(universe=other), dict(sources=dict(invented.SOURCES, second=None))):
            with self.subTest(more=list(more)), self.assertRaisesRegex(ValueError, "Practice had other"):
                self.attempt(practice, **more)
        with patch.object(rules, "code", return_value="0"*64), self.assertRaisesRegex(ValueError, "FAILED|code has changed"):
            self.attempt(practice)

    def test_a_missed_evening_postpones_the_start_and_keeps_every_record(self):
        """The third evening fails. Practice goes on, nothing is repeated or deleted, and five new evenings are needed after it."""
        first, copies = invented.EXAMPLE, []
        bad = rules.after(first, 2)
        def run(book):
            for day in rules.between(first, rules.after(bad, 11)):
                if day == bad:
                    self.clock[0] = rules.window(day)[1]
                    book.miss("The computer was off")
                    copies.append(book.records())
                    book.add(invented.price_batch(self.bars, day, self.clock[0]))          # Its prices come a day later, and its decision never does.
                    book.add(invented.price_batch(self.bars, day, self.clock[0], "Invented bars, second"))
                    continue
                self.night(book, day)
                if day == rules.after(first, 4):
                    book.backup(self.base/"early")                                         # Before any result, so it proves nothing.
                if day == rules.after(bad, 9):                                             # The missed evening is one of the last five that are over.
                    self.assertEqual(self.states(book)["Every scheduled session recorded on time"], "FAILED")
                    with self.assertRaisesRegex(ValueError, "missed 2027-01-06"):
                        self.attempt(book)
                if day == rules.after(bad, 10):
                    self.assertEqual({k for k, v in self.states(book).items() if v != "passed"}, {"The backup holds a settled trade"})
                    with self.assertRaisesRegex(ValueError, "Practice has not passed yet"):
                        self.attempt(book)
                    book.backup(self.base/"copy")
                    self.assertEqual(set(self.states(book).values()), {"passed"})
                    self.assertEqual(book.records()[:len(copies[0])], copies[0])
                    self.assertEqual(self.attempt(book)["first"], str(rules.after(day)))
                    return
        self.again(run)

    def test_every_reason_to_wait(self):
        """The passed sample, changed in one place each time. None of them may count as ready."""
        practice = self.books[journal.PRACTICE]
        history, universe, view, batches = practice.state()
        self.clock[0] = rules.opening(FIRST)
        def state(change, moment=None):
            changed = deepcopy(history)
            change(changed)
            with patch.object(journal.Journal, "state", lambda b: (changed, universe, view, batches)), patch.object(journal.Journal, "history", lambda b: changed):
                return {k for k, s, _ in report.readiness(practice, moment or self.clock[0])[0] if s != "passed"}
        self.assertEqual(state(lambda h: None), set())
        nights = [i for i, e in enumerate(history) if e["kind"] == "session"]
        def unknown(h, i, n):
            for k in list(h[i]["passed"])[:n]:
                h[i]["passed"][k] = ["unknown", "x"]
        def withheld(h):
            e = next(e for e in h if e["kind"] == "results")
            e["results"][next(iter(e["results"]))] = dict(result="withheld", reason="x", differences=["x"])
        def unfilled(h):
            for e in h:
                for o in e.get("results", {}).values():
                    o.update(result="no entry", reason="x")
        for what, change in {"At least 99% valid coverage": lambda h: unknown(h, nights[-1], 11),       # After the five evenings, and it still counts.
                             "SPY was always there": lambda h: h[nights[-1]].update(benchmark="Missing"), "No difference between the two calculations is open": withheld,
                             "At least one filled trade went from its entry to its result": unfilled, "Every trade that is over has a result": lambda h: h.pop(max(i for i, e in enumerate(h) if e["kind"] == "results")),
                             "The backup holds a settled trade": lambda h: h.pop(max(i for i, e in enumerate(h) if e["kind"] == "backup"))}.items():
            with self.subTest(what):
                self.assertIn(what, state(change))
        self.assertEqual(state(lambda h: None, rules.window(rules.after(invented.EXAMPLE, 9))[0]-timedelta(seconds=1)), {"5 evenings whose trades are all over"})

    def test_the_page_of_practice_shows_what_is_missing(self):
        practice = self.books[journal.PRACTICE]
        html = forward_page.page(forward_page.build(practice, self.when[0]))
        self.assertIn("Ready to count?", html)
        self.assertIn("was not recorded", html)                                            # It is days later now, and practice has stopped.
        self.assertIn("The first 14 counted sessions", forward_page.page(forward_page.build(self.whole, self.when[0])))

    def test_a_trade_that_ended_early_and_waits_is_no_double_position(self):
        """Its place is free again, but its result comes later. Until then the check has no answer, and it does not fail."""
        practice = self.books[journal.PRACTICE]
        history, universe, view, batches = practice.state()
        nights, plan = [i for i, e in enumerate(history) if e["kind"] == "session"], next(p for e in history if e["kind"] == "session" for p in e["plans"] if p["action"] == "enter")
        def state(outcome):
            changed = [e for e in deepcopy(history) if e["kind"] not in ("results",)]
            for n, day in enumerate((invented.EXAMPLE, rules.after(invented.EXAMPLE, 3))):
                e = next(e for e in changed if e.get("session") == str(day) and e["kind"] == "session")
                e["plans"] = [dict(plan, id=str(n), session=str(day))]
            if outcome:
                changed.append(dict(kind="results", session="x", results={"0": outcome}))
            with patch.object(journal.Journal, "state", lambda b: (changed, universe, view, batches)):
                return {k: s for k, s, _ in report.acceptance(practice, invented.EXAMPLE, rules.after(invented.EXAMPLE, 4))}["No position or charge twice"]
        cost = dict(result="traded", spread_bp=1, slippage_bp=1, borrow_bp=0, sessions=1)
        self.assertEqual([state(None), state(dict(cost, exited="2027-01-06")), state(dict(cost, exited="2027-01-08")), state(dict(result="unknown"))], ["not yet", "not yet", "FAILED", "FAILED"])


class Door(Case):
    """What a real connection will have to do, tried with invented ones that misbehave."""
    def test_a_provider_that_fails_and_comes_back_in_the_same_evening(self):
        book, calls = self.begin(), []
        class Shaky(invented.Source):
            def prices(self, first, last):
                calls.append((first, last))
                if len(calls) == 1:
                    raise OSError("the line is down")
                return super().prices(first, last)
        self.clock[0] = rules.window(FIRST)[0]+timedelta(minutes=5)
        source, before = Shaky("Invented bars", self.bars, self.clock), book.records()
        with self.assertRaises(OSError):
            forward_run.save(book, source, "prices", FIRST, FIRST)
        self.assertEqual(book.records(), before)                                           # A failed call leaves nothing behind.
        self.clock[0] += timedelta(minutes=30)
        forward_run.save(book, source, "prices", FIRST, FIRST)
        with self.assertRaisesRegex(ValueError, "already saved"):                          # The very same answer again is no second record.
            forward_run.save(book, source, "prices", FIRST, FIRST)
        book.decide()
        self.assertEqual((len(calls), [e["session"] for e in book.history() if e["kind"] == "session"]), (3, [str(FIRST)]))

    def test_an_answer_that_is_not_what_was_agreed_is_not_saved(self):
        book, day = self.begin(), rules.after(FIRST, -1)
        source = invented.Source("Invented bars", self.bars, self.clock)
        good, = source.prices(day, day)
        for change in (dict(provider="Somebody"), dict(nature="real"), dict(session=str(FIRST)), dict(adjustment="all"), dict(rows=dict(good["rows"], NEW=["1", "1", "1", "1", 1]))):
            with self.subTest(change=list(change)), patch.object(source, "prices", lambda *a: [dict(good, **change)]), self.assertRaises(ValueError):
                forward_run.save(book, source, "prices", day, day)

    def test_every_request_of_the_rehearsal_goes_through_the_gate(self):
        asked, book = [], self.begin()
        with patch.object(prices, "ask", lambda source, kind, first, last: asked.append((source.provider, kind, first, last)) or getattr(source, kind)(first, last)):
            self.night(book)
        self.assertEqual([(p, k) for p, k, *_ in asked], [("Invented bars", "prices"), ("Invented bars, second", "prices"), ("Invented actions", "actions")])
        with self.assertRaisesRegex(ValueError, "April 2026"):
            forward_run.save(book, invented.Source("Invented bars", self.bars, self.clock), "prices", date(2026, 4, 30), FIRST)


class Walls(Case):
    def test_practice_and_counted_never_meet(self):
        practice, counted = self.books[journal.PRACTICE], self.whole
        self.assertNotEqual(practice.store.folder, counted.store.folder)
        self.assertNotEqual(practice.slips, counted.slips)
        ids = lambda b: {p["id"] for e in b.history() if e["kind"] == "session" for p in e["plans"]}
        self.assertFalse(ids(practice) & ids(counted))
        for book in (practice, counted):
            other = journal.PRACTICE if book is counted else journal.COUNTED
            self.assertEqual({r["event"].get("run", book.run) for r in book.records()}, {book.run})
            moved = journal.Journal(self.base/f"moved-{other}", other, self.base/"slips", lambda: self.clock[0])
            with snapshots.database(book.store.folder, False) as db, snapshots.database(moved.store.folder, True) as new:
                db.backup(new)
            with self.assertRaisesRegex(ValueError, "in the wrong place"):
                moved.history()
            with self.assertRaises(ValueError):
                moved.decide()

    def test_invented_and_real_never_meet(self):
        with self.assertRaisesRegex(ValueError, "Locked"):
            journal.Journal(snapshots.ROOT, journal.COUNTED, nature=prices.REAL)
        with patch.object(rules, "ACTIVE", True):
            with self.assertRaisesRegex(ValueError, "stay out of the private"):
                journal.Journal(self.base, journal.COUNTED, nature=prices.REAL)
            with patch.object(snapshots, "ROOT", self.base/"private"):
                self.clock[0] = rules.opening(FIRST)-timedelta(hours=1)
                book = journal.Journal(self.base/"private", journal.COUNTED, None, lambda: self.clock[0], prices.REAL)
                real = dict(prices="Alpaca SIP daily bars", second=None, actions="Alpaca corporate actions", actions_second=None)
                with self.assertRaisesRegex(ValueError, "Rawiri's own approval"):
                    book.start(self.whole.state()[1], real, FIRST)
                with self.assertRaisesRegex(ValueError, "both real"):
                    book.start(self.whole.state()[1], invented.SOURCES, FIRST, approval=dict(by="a test", on="2027-01-10", words="a test"))
                self.assertFalse((self.base/"private"/journal.FOLDER/"counted"/"daily.sqlite3").exists() and book.records())
        with self.assertRaisesRegex(ValueError, "stay out of the private"):
            journal.Journal(snapshots.ROOT/"x", journal.COUNTED)
        with self.assertRaisesRegex(ValueError, "Git repository"):
            journal.Journal(rules.HERE, journal.COUNTED)

    def test_real_prices_are_never_called_invented(self):
        """What a real run would save, on invented numbers: every record and the page say that the source is real."""
        with patch.object(rules, "ACTIVE", True), patch.object(snapshots, "ROOT", self.base/"private"):
            self.clock[0] = rules.opening(FIRST)-timedelta(hours=1)
            book = journal.Journal(self.base/"private", journal.COUNTED, None, lambda: self.clock[0], prices.REAL)
            sources, start = dict(prices="Alpaca SIP daily bars", second=None, actions="Alpaca corporate actions", actions_second=None), self.whole.history()[0]
            same = rules.digest([start["universe"], sources, prices.REAL, start["code"], start["specification"]])
            with patch.object(report, "practised", lambda *a: dict(start["practice"], same=same)):
                for day in ("2027-01-15", "2027-01-21", "soon"):                       # Practice was over on Saturday evening in New Zealand, the 16th.
                    with self.assertRaises(ValueError):
                        book.start(self.whole.state()[1], sources, FIRST, approval=dict(by="a test", on=day, words="a test"), practice="patched")
                book.start(self.whole.state()[1], sources, FIRST, approval=dict(by="a test", on="2027-01-16", words="a test"), practice="patched")
            book.add(dict(invented.price_batch(self.bars, rules.after(FIRST, -1), self.clock[0]), provider="Alpaca SIP daily bars", nature="real"))
            with self.assertRaisesRegex(ValueError, "holds real data only"):
                book.add(invented.price_batch(self.bars, rules.after(FIRST, -1), self.clock[0]))
            saved = json.dumps(book.records())
            self.assertEqual((book.history()[0]["nature"], "invented" in saved.lower(), "generated" in saved.lower()), ("real", False, False))
            label = re.search("<div class=label>(.*?)</div>", forward_page.page(forward_page.build(book, self.clock[0])))[1]
            self.assertEqual(label, "COUNTED SIMULATION · ORDERS ARE DISABLED")


class Damage(Case):
    def copy(self):
        self.clock[0] = self.when[0]+timedelta(hours=1)
        book = journal.Journal(self.base/"j", journal.COUNTED, self.base/"slips", lambda: self.clock[0])
        with snapshots.database(self.whole.store.folder, False) as db, snapshots.database(book.store.folder, True) as new:
            db.backup(new)
        book.slips.mkdir(parents=True)
        for path in self.whole.slips.glob("*.json"):
            (book.slips/path.name).write_bytes(path.read_bytes())
        return book

    def test_nothing_can_be_changed_in_place(self):
        book = self.copy()
        with closing(sqlite3.connect(book.store.folder/"daily.sqlite3")) as db:
            for sql in ("UPDATE events SET payload='{}' WHERE seq=2", "DELETE FROM events WHERE seq=2", "DELETE FROM inputs", "UPDATE inputs SET payload=''"):
                with self.assertRaisesRegex(sqlite3.Error, "append only"):
                    db.execute(sql)

    def test_edits_losses_and_bad_receipts_are_noticed(self):
        def edit(sql, *values):
            def change(book):
                with closing(sqlite3.connect(book.store.folder/"daily.sqlite3")) as db, db:
                    for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type='trigger'").fetchall():
                        db.execute(f"DROP TRIGGER {name}")
                    db.execute(sql, values)
            return change
        slip = lambda b: sorted(b.slips.glob("*.json"))[-1]
        for n, (change, words) in enumerate(((edit("UPDATE events SET payload=replace(payload,'\"score\":','\"score\":1') WHERE seq=(SELECT max(seq) FROM events WHERE payload LIKE '%\"score\":%')"), "damaged"), (edit("DELETE FROM events WHERE seq=(SELECT max(seq) FROM events)"), "Records were lost"), (edit("DELETE FROM events WHERE seq=5"), "damaged"),
                                             (edit("UPDATE inputs SET payload=? WHERE rowid=3", b"x"), ""), (lambda b: slip(b).write_text("{"), "damaged"), (lambda b: slip(b).write_text(slip(b).read_text()[:40]), "damaged"), (lambda b: slip(b).write_text(slip(b).read_text().replace('"digest": "', '"digest": "0')), "damaged"))):
            with self.subTest(n=n, words=words):
                self.setUp()
                book = self.copy()
                change(book)
                with self.assertRaisesRegex(Exception, words):
                    book.verify()

    def test_a_lost_receipt_stops_the_next_save_until_it_is_written_again(self):
        book = self.copy()
        sorted(book.slips.glob("*.json"))[4].unlink()
        with self.assertRaisesRegex(ValueError, "Call recover"):
            book.settle(FIRST)
        self.assertEqual(book.recover(), (False, [5]))
        self.assertTrue(json.loads(sorted(book.slips.glob("*.json"))[4].read_text())["late"])
        book.verify()

    def test_a_kill_in_the_middle_of_a_save(self):
        """A real process is killed at three places: before the record, inside the transaction, and between the record and its receipt."""
        code = """
import os, signal, sys
from datetime import datetime, timedelta
from pathlib import Path
import forward_journal as j, forward_rules as r, shadow_journal as s
where, base = sys.argv[1], Path(sys.argv[2])
book = j.Journal(base/"j", "counted", base/"slips", lambda: datetime.fromisoformat(sys.argv[3]))
die = lambda *a, **k: os.kill(os.getpid(), signal.SIGKILL)
if where == "before": j._decide = die
elif where == "receipt": s.Journal._slip = die
else:
    real = s.sha256
    class Late:
        def __init__(self, x): self.x = real(x)
        def hexdigest(self): return self.x.hexdigest()
    old = s.Journal._now
    calls = []
    def now(self):
        calls.append(1)
        if len(calls) == 2: die()
        return old(self)
    s.Journal._now = now
book.decide()
"""
        for where, saved in (("before", 0), ("inside", 0), ("receipt", 1)):
            with self.subTest(where):
                self.setUp()
                book = self.begin()
                self.clock[0] = rules.window(FIRST)[0]+timedelta(minutes=5)
                book.add(invented.price_batch(self.bars, FIRST, self.clock[0]))
                before = book.records()
                (self.base/"journals").rename(self.base/"j")
                done = subprocess.run([sys.executable, "-B", "-c", code, where, str(self.base), self.clock[0].isoformat()], cwd=rules.HERE, capture_output=True)
                self.assertEqual(done.returncode, -signal.SIGKILL, done.stderr.decode()[-300:])
                again = journal.Journal(self.base/"j", journal.COUNTED, self.base/"slips", lambda: self.clock[0])
                again.recover()
                self.assertEqual((again.records()[:len(before)], len(again.records())), (before, len(before)+saved))
                if not saved:
                    again.decide()
                with self.assertRaisesRegex(ValueError, "can only be decided"):             # Never two decisions for one day.
                    again.decide()
                again.verify()

    def test_a_backup_is_opened_and_goes_on_alone(self):
        book = self.copy()
        book.backup(self.base/"copy")
        self.assertEqual(book.history()[-1]["kind"], "backup")
        with self.assertRaisesRegex(ValueError, "already a journal"):
            book.backup(self.base/"copy")
        old = journal.Journal(self.base/"copy", journal.COUNTED, self.base/"slips", lambda: self.clock[0])
        with self.assertRaises(journal.Missing):                                           # The copy is one record behind, and the receipts say so.
            old.records()
        alone = journal.Journal(self.base/"copy", journal.COUNTED, self.base/"copied-slips", lambda: self.clock[0])
        alone.slips.mkdir(parents=True)
        for path in sorted(book.slips.glob("*.json"))[:-1]:
            (alone.slips/path.name).write_bytes(path.read_bytes())
        self.assertEqual(alone.verify()["records"], len(book.records())-1)


class Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags, self.words, self.ids, self.points = Counter(), [], [], []
    def handle_starttag(self, tag, attrs):
        self.tags[tag] += 1
        a = dict(attrs)
        self.ids += [a["id"]] if "id" in a else []
        self.points += [a["aria-controls"]] if "aria-controls" in a else []
        assert not {k for k in a if k.startswith("on") or k in ("href", "src", "action", "style")}, (tag, a)
    def handle_data(self, data):
        self.words.append(data)


class Page(Case):
    def test_older_v1_pages_without_block_counts_do_not_reuse_old_ranges(self):
        doc = forward_page.build(self.whole, self.when[0])
        for group in doc["summary"]["groups"].values():
            for key in ("quick", "safe"):
                group[key] = dict(low=87654, high=98765, occupied=8, value=90000, withheld=None)
        html = forward_page.page(doc)
        self.assertIn("Rebuild the report", html)
        self.assertNotIn("87654", html)

    def test_block_spread_on_page_is_descriptive(self):
        doc = forward_page.build(self.whole, self.when[0])
        doc["summary"]["groups"]["both"]["safe"].update(effective_blocks=900/142, occupied=16)
        html = forward_page.page(doc)
        self.assertIn("6.34 of 16", html)
        self.assertIn("can be too narrow", html)

    def test_it_is_closed_and_says_what_it_is(self):
        doc = forward_page.build(self.whole, self.when[0])
        html = forward_page.page(json.loads(json.dumps(doc)))
        seen = Text()
        seen.feed(html)
        self.assertFalse({"img", "iframe", "form", "input", "link", "object", "embed", "base", "a"} & set(seen.tags))
        self.assertEqual((seen.tags["script"], seen.tags["style"], len(seen.ids), sorted(seen.points)), (1, 1, len(set(seen.ids)), sorted(["Today", "New", "Open", "Closed", "Missed", "Evidence"])))
        self.assertIn("default-src 'none'", html)
        self.assertNotRegex(html, r"https?:|@import|url\(|fetch\(|XMLHttp|WebSocket|localStorage|sendBeacon")
        words = " ".join(seen.words)
        for must in ("INVENTED COMPANIES AND PRICES", "ORDERS ARE DISABLED", "swing.daily.v1", "NZ", "The first 14 counted sessions", "Long-term market label", "not before Wed 17 Mar 2027", "Losses avoided", "Winners missed", "S08", "Fills proven by an order"):
            self.assertIn(must, words)

    def test_names_from_a_list_cannot_become_code(self):
        doc = forward_page.build(self.whole, self.when[0])
        bad = '<img src=x onerror="alert(1)">'
        text = json.loads(json.dumps(doc).replace("Invented Company", json.dumps(bad)[1:-1]))
        text["warnings"].append(bad)
        seen = Text()
        seen.feed(forward_page.page(text))
        self.assertEqual(seen.tags["img"], 0)
        self.assertTrue(any(bad in w for w in seen.words))
        for change in (dict(orders=True), dict(schema="x"), dict(invented=None)):
            with self.assertRaises(ValueError):
                forward_page.page(dict(doc, **change))

    def test_the_page_follows_an_evening(self):
        book = self.begin()
        text = lambda: forward_page.build(book, self.clock[0])
        self.assertIn("There is no checked backup yet", text()["warnings"])
        self.clock[0] = rules.window(FIRST)[0]+timedelta(minutes=1)
        self.assertIn("is not saved yet", " ".join(text()["warnings"]))
        self.night(book)
        doc, e = text(), next(e for e in book.history() if e["kind"] == "session")
        self.assertEqual((len(doc["new"]), len(doc["skipped"]), doc["session"]), (sum(p["action"] == "enter" for p in e["plans"]), sum(p["action"] == "abstain" for p in e["plans"]), str(FIRST)))
        self.assertTrue(all(p["low"] <= p["high"] and p["session"] == str(FIRST) for p in doc["new"]))
        self.assertFalse(doc["opened"])
        self.clock[0] = rules.window(FIRST)[1]
        self.assertTrue(text()["opened"])
        self.clock[0] = rules.window(rules.after(FIRST))[1]
        self.assertIn("was missed. It cannot be added later", " ".join(text()["warnings"]))

    def test_yesterdays_setups_are_not_offered_today(self):
        book = self.begin()
        self.night(book)
        self.assertTrue(forward_page.build(book, self.clock[0])["new"])
        self.clock[0] = rules.window(rules.after(FIRST))[0]+timedelta(minutes=1)
        book.add(invented.price_batch(self.bars, rules.after(FIRST), self.clock[0]))       # The new prices are in, and the decision is not.
        doc = forward_page.build(book, self.clock[0])
        self.assertEqual((doc["new"], doc["skipped"], doc["nothing"]), ([], [], "There is no decision for the latest session."))

    def test_the_monitor_changes_nothing(self):
        before, digest = forward_page.build(self.whole, self.when[0]), self.whole.verify()
        now = datetime(2027, 1, 12, 16, tzinfo=timezone.utc)
        opened = datetime(2027, 1, 12, 14, 30, tzinfo=timezone.utc).isoformat()
        positions = [dict(security_id="A", ticker="AAA", side="long", stop=9700, target=10600, entered=opened), dict(security_id="B", ticker="BBB", side="short", stop=10300, target=9400, entered=opened), dict(security_id="C", ticker="CCC", side="long", stop=1, target=2, entered=opened),
                     dict(security_id="D", ticker="AAA", side="long", stop=9700, target=10600, entered=(now+timedelta(microseconds=1)).isoformat()), dict(security_id="E", ticker="AAA", side="long", stop=9700, target=10600, entered=now.isoformat())]
        found = price_sources.compare([price_sources.typed("AAA", "96.50", now), price_sources.typed("BBB", "100", now)], now)
        got = forward_watch.notes(positions, found, now)
        self.assertIn("past the invalidation", got["A"])
        self.assertIn("between", got["B"])
        self.assertEqual(got["C"], "No delayed price to show")
        self.assertEqual(got["D"], "Quote predates entry. It says nothing about this trade")   # The same price counts for one trade and not for the other.
        self.assertIn("past the invalidation", got["E"])
        self.assertFalse(forward_watch.ACTIVE)
        forward_page.page(forward_page.build(self.whole, self.when[0], got))
        self.assertEqual((forward_page.build(self.whole, self.when[0]), self.whole.verify()), (before, digest))


class Commands(unittest.TestCase):
    def test_every_command(self):
        for args, code, words in ((["--schedule", "2027-01-04"], 0, "counted   2027-02-05"), (["--readiness"], 1, "NO   Thena has reviewed")):
            with redirect_stdout(StringIO()) as out:
                self.assertEqual(forward_run.main(args), code)
            self.assertIn(words, out.getvalue())
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            path = Path(folder)/"page.html"
            path.write_text("mine")
            with patch.object(forward_run, "rehearse", return_value=({journal.COUNTED: None}, [None], None)), patch.object(forward_page, "build"), patch.object(forward_page, "page", return_value="x"):
                self.assertEqual((forward_run.main(["--page", str(path)]), path.read_text()), (1, "mine"))      # Never over an old file.
                self.assertEqual((forward_run.main(["--page", str(path)+"2"]), os.stat(str(path)+"2").st_mode & 0o777), (0, 0o600))

    def test_real_data_cannot_be_asked_for_by_a_command(self):
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            forward_run.main(["--real"])


class Figures(unittest.TestCase):
    """The statistics on rows whose answers are known by hand."""
    def row(self, n, net, side="long", day=None, company="A", tougher=None, **o):
        day = day or rules.after(FIRST, n)
        views = dict.fromkeys(report.VIEWS, net-10.0) | dict(borrow_shown=False)
        return dict(id=str(n), security_id=company, ticker=company, sector="S", session=str(day), side=side, action="enter", why="x", label="unknown", hold=5,
                    outcome=dict(dict(result="traded", net_bp=float(net), gross_bp=net+10.0, r=net/100, spread_bp=4.0, slippage_bp=6.0, borrow_bp=0.0, beyond_spy_bp=net-5.0, entered=str(rules.after(day)), exited=str(rules.after(day, 2)), sessions=2, entry=100, gap_bp=3, tougher=views), **o))

    def test_by_hand(self):
        rows = [self.row(i, x) for i, x in enumerate((100, -50, 300, -100, 50))]
        d = report.describe(rows, str(FIRST))
        self.assertEqual((d["closed"], d["net_bp"], d["expectancy_r"], d["win_rate"], d["average_win_bp"], d["average_loss_bp"], d["profit_factor"], d["costs_bp"], d["beyond_spy_bp"]), (5, 60, .6, .6, 150, -75, 3, 10, 55))
        self.assertAlmostEqual(d["worst_fall_r"], -1)
        self.assertEqual((d["without_best"], d["without_worst"], d["overlap"][0], d["tougher"]["borrow_30"]["net_bp"]), (-75, 200, 2, 50))
        self.assertIsNone(d["quick"]["low"])                                               # One block is no range.

    def test_unknown_results_are_counted_and_widen_the_answer(self):
        rows = [self.row(0, 100), self.row(1, 0)]
        rows[1]["outcome"] = dict(result="unknown", doubt="payoff", cause="both", reason="x", limits=[-300.0, 500.0], indicated=None)
        d = report.describe(rows, str(FIRST))
        self.assertEqual((d["net_bp"], d["worst_case"], d["best_case"], d["unknown"]["share"]), (100, -100, 300, .5))
        rows.append(self.row(2, 0))
        rows[2]["outcome"] = dict(result="unknown", doubt="payoff", cause="missing", reason="x", limits=None, indicated=None)
        d = report.describe(rows, str(FIRST))
        self.assertEqual((d["worst_case"], d["best_case"], d["unknown"]["neither"]), (None, None, 1))    # Without a limit nobody knows how bad it was.

    def test_each_side_has_its_own_count(self):
        rows = [self.row(i % 20, 1) for i in range(100)]+[self.row(i % 20, 1, "short") for i in range(24)]
        m = report.milestones(rows, str(FIRST), date(2027, 3, 1))
        self.assertEqual({k: (v["closed"], v["reached"]) for k, v in m.items()}, dict(both=(124, report.MILESTONES[2][2]), long=(100, report.MILESTONES[2][2]), short=(24, None)))
        many = [self.row(i % 60, 1) for i in range(600)]
        for day, want in ((date(2027, 7, 18), 2), (date(2027, 7, 19), 3), (date(2028, 1, 18), 3), (date(2028, 1, 19), 4)):
            self.assertEqual(report.milestones(many, str(FIRST), day)["long"]["reached"], report.MILESTONES[want][2], day)

    def test_the_range_treats_a_block_as_one(self):
        rows = [self.row(i, 100 if i//12 % 2 else -100, day=rules.after(FIRST, i)) for i in range(120)]
        same = rows*10                                                                     # Ten copies are no new evidence.
        a, b = report.span(rows, str(FIRST), 12), report.span(same, str(FIRST), 12)
        self.assertEqual((a["occupied"], a["low"], a["high"]), (10, b["low"], b["high"]))
        self.assertLess(a["low"], -60)

    def test_losses_avoided_stand_beside_winners_missed(self):
        rows = [dict(self.row(i, x), action="abstain", why="Score below 60") for i, x in enumerate((-100, -50, 400))]
        self.assertEqual(report.skipped(rows)["Score below 60"], dict(skipped=3, avoided=2, avoided_bp=150, missed=1, missed_bp=400, never_filled=0, unknown=0, waiting=0))
        self.assertEqual(report.describe(rows, str(FIRST))["taken"], 0)

    def test_unknown_market_has_its_own_group(self):
        rows = [self.row(0, 1), dict(self.row(1, 2), label="mixed")]
        self.assertEqual({k: v["closed"] for k, v in report.label_groups(rows).items()}, dict(unknown=1, mixed=1))


if __name__ == "__main__":
    unittest.main()
