"""Thena's second check of 23 December 2026. Failed tries at opening prices, exchanges and restated payouts. Invented data only."""
from contextlib import closing, redirect_stdout
import copy
from datetime import date, timedelta
import errno
import ast
import http.client
import io
import json
from pathlib import Path
import re
import socket
import sqlite3
import ssl
import subprocess
import sys
import unittest
from unittest import mock

import feeds
import forward_paper as v1
import paper_inputs as pi
import paper_journal as pj
import paper_rules as rules
import stock_list as sl
from paper_fakes import Market
from test_paper_consolidation import AS_OF, EVENT, FACTS, LISTING, W, listed, proof
from test_paper_findings import Case, FIRST, SECOND

START, END = rules.marks_window(W)
DOWNLOAD = feeds.download  # The real one. The fixture replaces it.
LATE = END+rules.SLACK
SECONDS = lambda n: timedelta(seconds=n)


class Tries(Case):
    def setUp(self):
        super().setUp()
        self.take(FIRST)
        self.now, self.market.today = START, W["opening"].date()

    def fail(self, msg=None):
        """The independent script of 23 December calls `broken_try` by this name. Anything but a provider is `unittest` reporting a failure."""
        return self.broken_try(msg) if callable(msg) else super().fail(msg)

    def broken_try(self, send, error=(ValueError, OSError), **more):
        with self.assertRaises(error):
            pj.take_opening(self.j, FIRST, send, source="invented", **more)

    def down(self, *_):
        raise feeds.FeedError("HTTP 503")

    def causes(self):
        return [e["cause"] for e in self.j.history() if e["kind"] == "attempt"]


class Open(Tries):
    """A month cannot be closed while a try has not said how it ended."""
    def test_no_reason_is_accepted_while_a_request_is_out(self):
        self.broken_try(self.down)
        self.now, refused = END-SECONDS(1), []
        def retry(*_):
            for t in (END+SECONDS(1), LATE):
                self.now = t
                for reason in (rules.WITHHELD, rules.DISCRETIONARY):
                    with self.assertRaisesRegex(ValueError, "has not finished yet"):
                        self.j.miss(FIRST, reason)
                    refused.append(reason)
            raise feeds.FeedError("HTTP 502")
        self.broken_try(retry)
        self.assertEqual((len(refused), self.causes()), (4, [rules.PROVIDER]*2))
        self.j.miss(FIRST, rules.WITHHELD)                             # Both have ended, so the latest one decides at once.
        self.assertEqual(self.j.verify(), dict(records=4, receipt=self.j.records()[-1]["digest"], unaudited=0))

    def crash(self):
        def stop(*_):
            raise KeyError("the program stopped")                      # Not an error we save, like a crash or a closed laptop.
        self.broken_try(stop, KeyError)

    def test_a_crash_never_becomes_a_provider_failure(self):
        self.broken_try(self.down)
        self.crash()
        self.assertEqual(self.causes(), [rules.PROVIDER])              # The crash left only the note made before it.
        for now, text in ((END+SECONDS(1), "has not finished yet"), (LATE, "has not finished yet"), (LATE+SECONDS(1), "never said how it ended")):
            self.now = now
            with self.subTest(now=now), self.assertRaisesRegex(ValueError, text):
                self.j.miss(FIRST, rules.WITHHELD)
        self.j.miss(FIRST, rules.DISCRETIONARY)
        self.assertEqual(self.j.verify()["records"], 3)

    def test_a_finished_try_after_a_crash_decides(self):
        self.crash()
        self.broken_try(self.down)
        self.now = LATE+SECONDS(1)
        self.j.miss(FIRST, rules.WITHHELD)
        self.assertEqual(self.j.verify()["records"], 3)

    def test_a_crash_does_not_stop_the_month(self):
        self.crash()
        self.open(FIRST)
        self.take(SECOND)
        self.assertEqual([e["kind"] for e in self.j.history()], ["decision", "rebalance", "decision"])
        self.assertEqual(self.j.verify()["unaudited"], 0)

    def test_the_five_minutes_are_only_for_saving(self):
        def slow(*_):
            self.now = LATE
            return self.down()
        self.now = END-SECONDS(1)
        self.broken_try(slow)
        self.assertEqual(self.causes(), [rules.PROVIDER])
        for now in (END, END+SECONDS(1), LATE):
            self.now, log = now, len(self.market.log)
            self.broken_try(self.market)
            self.assertEqual((len(self.market.log), len(self.j.records())), (log, 2))
        self.now = END-SECONDS(1)
        def answered(*args):
            self.now = END+SECONDS(1)                                  # Good prices, but the next request would be too late.
            return self.market(*args)
        with self.assertRaisesRegex(ValueError, "clock has moved back|No further request|could not be saved") as got:
            pj.take_opening(self.j, FIRST, answered, source="invented")
        self.assertNotIn("rebalance", [e["kind"] for e in self.j.history()], got)

    def test_a_removed_or_changed_note_is_noticed(self):
        self.broken_try(self.down)
        good = self.j.path.read_bytes()
        for change in ("DELETE FROM sent", "UPDATE sent SET payload=replace(payload,'raw','all')", "DROP TABLE sent"):
            with closing(sqlite3.connect(self.j.path)) as db, db:
                if "DROP" not in change:
                    db.execute("DROP TRIGGER sent_update")
                    db.execute("DROP TRIGGER sent_delete")
                db.execute(change)
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "removed or replaced|damaged or edited"):
                self.j.verify()
            self.j.path.write_bytes(good)
        with closing(sqlite3.connect(self.j.path)) as db, db, self.assertRaisesRegex(sqlite3.IntegrityError, "append only"):
            db.execute("DELETE FROM sent")


class Clock(Tries):
    """Thena's third check of 23 December. The deadline could pass while the note was being saved, and the request still left."""
    def slow_note(self, by):
        begin = self.j.begin
        def slow(*args):
            key = begin(*args)
            self.now = by
            return key
        return mock.patch.object(self.j, "begin", slow)

    def test_the_clock_is_read_again_after_the_note(self):
        for by, leaves in ((END-timedelta(microseconds=1), True), (END, False), (END+SECONDS(1), False)):
            with self.subTest(by=by):
                self.setUp()
                self.now, log = END-SECONDS(1), []
                def vendor(*_):
                    log.append(self.now)
                    raise feeds.FeedError("HTTP 503")
                with self.slow_note(by):
                    self.broken_try(vendor)
                self.assertEqual((len(log), self.causes()), (int(leaves), [rules.PROVIDER if leaves else rules.NOT_SENT]))
                self.assertEqual([e["requests"] for e in self.j.history() if e["kind"] == "attempt"], [int(leaves)])
                self.assertEqual(self.j.verify()["unaudited"], 0)

    def test_a_request_that_never_left_decides_nothing(self):
        def run(*before):
            self.setUp()
            for send in before:
                self.broken_try(send)
            self.now = END-SECONDS(1)
            with self.slow_note(END):
                self.broken_try(self.market)
            self.now = LATE+SECONDS(1)
            for reason in (rules.WITHHELD, rules.DISCRETIONARY):
                try:
                    self.j.miss(FIRST, reason)
                    self.assertEqual(self.j.verify()["unaudited"], 0)
                    return reason, self.j.history()[-1]["attempts"]
                except ValueError:
                    continue
        def denied(*_):
            raise feeds.FeedError("HTTP 401")
        self.assertEqual(run(), (rules.DISCRETIONARY, 0))
        self.assertEqual(run(self.down), (rules.WITHHELD, 1))                # The real try before it still decides.
        self.assertEqual(run(self.down, denied), (rules.DISCRETIONARY, 2))

    def test_an_unsent_request_cannot_be_claimed(self):
        """It would hide a failure of ours, so its deadline must really have passed."""
        self.now = END-SECONDS(1)
        with self.slow_note(END):
            self.broken_try(self.market)
        record, past = self.j.records()[-1], self.j.history()[:1]
        event, audit = record["event"], self.j.audit(record["digest"])
        pj.check_audit(past, event, None, audit)
        line = audit["asked"][0]
        for bad in (dict(finished=(END-SECONDS(1)).isoformat()), dict(asked=[line, line]), dict(asked=[[*line[:-1], "failed"]]), dict(asked=[[*line[:-1], "done"], [*line[:-1], "unsent"]]), dict(fault=rules.OURS)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                pj.check_audit(past, event, None, dict(audit, **bad))
        pi.replay(FIRST, past, audit)
        with self.assertRaisesRegex(ValueError, "do not follow"):            # Only the very first request can be held back.
            pi.replay(FIRST, past, dict(audit, asked=[[*line[:-1], "more"], line]))
        for bad in (dict(event, requests=1), dict(event, cause=rules.PROVIDER, requests=1), dict(event, cause=rules.OURS)):
            with self.subTest(bad=bad["cause"]), self.assertRaises(ValueError):
                pj.check_audit(past, bad, None, audit)
        for cause, requests in ((rules.NOT_SENT, 1), (rules.PROVIDER, 0), (rules.OURS, 0), (rules.NOT_SENT, -1)):
            with self.assertRaisesRegex(ValueError, "only if prices were requested"):
                rules.attempt(past, FIRST, "x", requests, START, START, cause)

    def test_waiting_between_requests_comes_before_the_clock(self):
        """The real provider paused after the clock was read, so a request could leave after the bell."""
        order = []
        class Slow:
            def pace(_):
                order.append("wait")
                self.now += SECONDS(0.6)
            def __call__(_, *args):
                order.append("sent")
                self.assertLess(self.now, END)
                return self.market(*args)
        self.now = END-SECONDS(2)
        with self.assertRaisesRegex(ValueError, "deadline has passed"):
            pj.take_opening(self.j, FIRST, Slow(), source="invented")
        self.assertEqual(order, ["wait", "sent"]*3+["wait"])
        waits = []
        with mock.patch.object(pi, "ACTIVE", True), mock.patch.object(feeds, "download", lambda *a, **k: b"{}"):
            real = pi.Alpaca(("made-up", "made-up"), pause=waits.append)
            real(pi.Request("raw", FIRST, FIRST), ["AAA"], None)
            self.assertEqual(waits, [])
            real.pace()
        self.assertEqual(waits, [pi.PAUSE])


class Together(Tries):
    """Thena's third check of 23 December. With two tries at once, the slower one decided the month."""
    def test_a_second_try_is_refused_while_one_runs(self):
        inner = []
        def slow(*_):
            for journal in (self.j, pj.Journal(self.j.folder.parent, lambda: self.now)):      # The same program, and another one.
                with self.assertRaisesRegex(ValueError, "still running"):
                    pj.take_opening(journal, FIRST, inner.append, source="invented")
            raise feeds.FeedError("HTTP 503")
        self.broken_try(slow)
        self.assertEqual((inner, self.causes()), ([], [rules.PROVIDER]))
        self.broken_try(self.down)                                                                   # Free again afterwards.
        self.assertEqual(self.j.verify()["records"], 3)

    def test_another_program_is_refused_and_a_crash_frees_the_lock(self):
        hold = ("import sys, time\nfrom pathlib import Path\nfrom paper_journal import Journal\nwith Journal(Path(sys.argv[1])).alone():\n"
                "    print('held', flush=True)\n    time.sleep(60)\n")
        other = subprocess.Popen([sys.executable, "-B", "-c", hold, str(self.j.folder.parent)], stdout=subprocess.PIPE, text=True, cwd=Path(pj.__file__).parent)
        try:
            self.assertEqual(other.stdout.readline(), "held\n")
            with self.assertRaisesRegex(ValueError, "still running"):
                pj.take_opening(self.j, FIRST, self.market, source="invented")
        finally:
            other.kill()
            other.wait()
            other.stdout.close()
        self.open(FIRST)
        self.assertEqual(self.j.verify()["records"], 2)

    def test_the_newest_start_decides_whoever_finishes_last(self):
        """The lock prevents this order. If it ever got into a record, the answer would still not depend on how slow a request was."""
        plan = self.j.history()
        def tried(start, end, cause):
            return rules.attempt(plan, FIRST, "x", 1, START+SECONDS(start), START+SECONDS(end), cause)
        for tries, want in (([tried(5, 6, rules.OURS), tried(1, 9, rules.PROVIDER)], False), ([tried(5, 6, rules.PROVIDER), tried(1, 9, rules.OURS)], True), ([tried(1, 6, rules.OURS), tried(5, 9, rules.PROVIDER)], True),
                            ([tried(1, 2, rules.OURS), tried(1, 3, rules.PROVIDER)], True), ([tried(1, 2, rules.PROVIDER), tried(1, 3, rules.OURS)], False)):
            with self.subTest(want=want):
                try:
                    rules.miss([*plan, *tries], FIRST, rules.WITHHELD, LATE)
                    self.assertTrue(want)
                except ValueError as exc:
                    self.assertIn("failed on our side", str(exc))
                    self.assertFalse(want)

    def test_a_clock_that_moved_back_cannot_change_the_order(self):
        self.now = START+SECONDS(60)
        self.broken_try(self.down)
        self.now, log = START, len(self.market.log)
        self.broken_try(self.market)
        self.assertEqual((len(self.market.log), self.causes()), (log, [rules.PROVIDER]))
        key = [self.j.records()[0]["digest"]]
        with self.assertRaisesRegex(ValueError, "clock has moved back"):
            self.j.begin(FIRST, START+SECONDS(59), ["raw", "x", "x", 1, "AAA", (START+SECONDS(61)).isoformat()])
        self.assertEqual([r["digest"] for r in self.j.records()][:1], key)


class Made(Tries):
    """A failed try has to follow, request by request, from the frozen decision."""
    def real(self):
        self.broken_try(self.down)
        record = self.j.records()[-1]
        return record["event"], self.j.audit(record["digest"])

    def test_a_try_typed_in_by_hand_is_refused(self):
        event, audit = self.real()
        key = next(iter(self.j.records()[-1]["sent"]))
        self.assertEqual(audit["asked"][0][:3], ["raw", str(W["opening"].date())]+[str(W["opening"].date())])
        put = lambda sent, **change: self.j.attempt(FIRST, "FeedError: HTTP 503", 1, START, cause=rules.PROVIDER, audit=dict(audit, **change), sent=sent)
        for sent, text in ((None, "A person cannot add one"), ("0"*64, "never started"), (key, "already recorded")):
            with self.subTest(sent=sent), self.assertRaisesRegex(ValueError, text):
                put(sent)
        first = audit["asked"][0][:-1]
        for bad in (first[:3]+[0, "", first[5]], first[:3]+[50, "ZZZ", first[5]], first[:3]+[51, first[4], first[5]]):   # Even with a note made by hand.
            sent = self.j.begin(FIRST, START, bad)
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "do not follow from the frozen decision"):
                put(sent, asked=[[*bad, "failed"]])
        self.assertEqual(self.causes(), [rules.PROVIDER])

    def test_a_note_cannot_be_made_outside_the_window(self):
        first = ["raw", "x", "x", 1, "AAA"]
        for started, sent in ((START-SECONDS(1), START), (START, END), (START+SECONDS(5), START), (END, END+SECONDS(1))):
            with self.subTest(started=started, sent=sent), self.assertRaisesRegex(ValueError, "Outside the window"):
                self.j.begin(FIRST, started, [*first, sent.isoformat()])
        with self.assertRaisesRegex(ValueError, "next month"):
            self.j.begin(SECOND, START, [*first, START.isoformat()])

    def test_every_change_to_the_requests_is_caught(self):
        n = 0
        def third(request, symbols, token):
            nonlocal n
            n += 1
            self.now += SECONDS(1)
            return self.market(request, symbols, token) if n < 6 else self.down()
        self.broken_try(third)
        record = self.j.records()[-1]
        event, audit, past = record["event"], self.j.audit(record["digest"]), self.j.history()[:1]
        self.assertEqual([a[-1] for a in audit["asked"]], ["more", "done", "more", "done", "more", "failed"])
        pj.check_audit(past, event, None, audit)
        def change(f):
            doc = copy.deepcopy(audit)
            f(doc)
            return doc
        asked = lambda i, j, value: change(lambda d: d["asked"][i].__setitem__(j, value))
        swap = lambda d: d["asked"].__setitem__(slice(0, 4), d["asked"][2:4]+d["asked"][:2])
        for name, bad in dict(kind=asked(0, 0, "all"), day=asked(1, 1, "2026-12-31"), count=asked(2, 3, 49), symbol=asked(2, 4, "ZZZ"), early=asked(0, 5, (START-SECONDS(1)).isoformat()), order=asked(3, 5, END.isoformat()),
                              late=change(lambda d: (d["asked"][-1].__setitem__(5, END.isoformat()), d.update(finished=END.isoformat()))), answer=asked(5, 6, "done"), refused=asked(0, 6, "refused"), stopped=asked(1, 6, "failed"), odd=asked(1, 6, "fine"),
                              swapped=change(swap), short=change(lambda d: d["asked"].pop(0)), names=change(lambda d: d["fetches"][0][3].pop()), other=change(lambda d: d["fetches"][0][3].__setitem__(0, "ZZZ")), none=change(lambda d: d.update(fetches=[])),
                              more=change(lambda d: d["fetches"].append(["all", "2026-12-30", "2026-12-30", ["AAA"]])), hidden=change(lambda d: d.update(refused=["AAA"])), renamed=change(lambda d: d.update(renamed={self.j.history()[0]["ranking"][0][0]: "ZZZ"})),
                              ours=change(lambda d: d.update(fault=rules.OURS)), prices=change(lambda d: d.update(missing=True)), ended=change(lambda d: d.update(finished=START.isoformat()))).items():
            with self.subTest(name=name), self.assertRaises(ValueError):
                pj.check_audit(past, event, None, bad)
        late = change(lambda d: (d["asked"][-1].__setitem__(5, END.isoformat()), d.update(finished=END.isoformat())))
        with self.assertRaisesRegex(ValueError, "do not follow"):      # Also when it was saved late enough.
            pi.replay(FIRST, past, late)
        with self.assertRaisesRegex(ValueError, "do not follow"):
            pi.replay(FIRST, past, asked(-1, 6, "fine"))
        for bad in (dict(event, requests=5), dict(event, error="FeedError: HTTP 401"), dict(event, cause=rules.OURS), dict(event, cause=rules.MISSING), dict(event, started=END.isoformat())):
            with self.subTest(bad=bad["error"]), self.assertRaises(ValueError):
                pj.check_audit(past, bad, None, audit)

    def test_a_rebalance_needs_its_own_note_and_every_answer(self):
        self.open(FIRST)
        record, past = self.j.records()[-1], self.j.records()[:1]
        audit = self.j.audit(record["digest"])
        with self.j._read() as db:
            notes = self.j._sent(db)
        check = lambda audit, key=record["try"]: pj.check_try(past, notes, record["event"], key, audit, self.now)
        check(audit)
        note = notes[record["try"]]
        for change in (dict(day=str(SECOND)), dict(decision="0"*64), dict(started=END.isoformat()), dict(first=audit["asked"][2][:-1])):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "never started"):
                pj.check_try(past, {record["try"]: dict(note, **change)}, record["event"], record["try"], audit, self.now)
        for bad, key, text in ((audit, None, "noted before its first request"), (dict(audit, asked=audit["asked"][:-1]), record["try"], "before every request was answered"), (dict(audit, fetches=audit["fetches"][:2], asked=[a for a in audit["asked"] if a[0] != "all"]), record["try"], "before every request was answered")):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, text):
                check(bad, key)

    def test_later_months_ask_for_the_old_prices_too(self):
        self.open(FIRST)
        self.take(SECOND)
        self.open(SECOND)
        self.assertEqual(self.j.verify()["records"], 4)
        audit, past = self.j.audit(self.j.records()[-1]["digest"]), self.j.history()[:3]
        self.assertEqual([f[0] for f in audit["fetches"]], ["raw", "split", "all"]*2)
        self.assertEqual(pi.replay(SECOND, past, audit), ([], True))
        other = copy.deepcopy(audit)
        for f in other["fetches"][3:]:
            f[3][5] += "A"                                             # Same size, order and first name, but not a holding.
        with self.assertRaisesRegex(ValueError, "do not follow"):
            pi.replay(SECOND, past, other)
        for n, f in enumerate((lambda f: f[3].pop(), lambda f: f.__setitem__(1, "2027-01-05"), lambda f: f.__setitem__(0, "all"), lambda f: f[3].reverse(), lambda f: f[3].append("ZZZ"))):
            bad = copy.deepcopy(audit)
            f(bad["fetches"][3])
            with self.subTest(n=n), self.assertRaises(ValueError):
                pi.replay(SECOND, past, bad)

    def test_events_must_be_plain_before_anything_is_asked(self):
        key = self.j.history()[0]["ranking"][0][0]
        for bad in ({key: [dict(ex=date(2027, 1, 4))]}, {key: {1, 2}}):
            with self.assertRaisesRegex(ValueError, "No request was made"):
                pj.take_opening(self.j, FIRST, self.market, source="invented", events=bad)
        self.assertEqual(len(self.j.records()), 1)


class Whose(Tries):
    """A refused request or a local failure is not a missing price."""
    def names(self, n, start=0):
        plan = self.j.history()[0]
        return [plan["symbols"][k] for k, _ in plan["ranking"][start:start+n]]

    def run_with(self, refused, halted):
        self.market.halted = {s: {W["opening"].date()} for s in halted}
        def vendor(request, symbols, token):
            if set(refused) & set(symbols):
                raise feeds.FeedError("HTTP 400")
            return self.market(request, symbols, token)
        self.broken_try(vendor)
        return self.causes()[-1]

    def test_refused_symbols_are_never_counted_as_missing_prices(self):
        a, b = self.names(12), self.names(12, 200)
        for refused, halted, want in ((a[:6], [], rules.OURS), (b[:6], [], rules.OURS), ([], a[:6], rules.MISSING), ([], b[:6], rules.MISSING), (a[:1], a[1:6], rules.OURS), (a[:1], a[1:7], rules.MISSING), (a[:6], b[:6], rules.MISSING), (a[:3], b[:3], rules.OURS)):
            with self.subTest(refused=len(refused), halted=len(halted)):
                self.assertEqual(self.run_with(refused, halted), want)
        self.assertEqual(self.j.verify()["unaudited"], 0)
        self.now = END+SECONDS(1)
        with self.assertRaisesRegex(ValueError, "failed on our side"):
            self.j.miss(FIRST, rules.WITHHELD)

    def test_the_weight_limit_sets_refused_symbols_aside_too(self):
        parts = [[0.03, ["A"]], [0.02, ["B", "C"]], [0.01, ["D"]]]
        for ours, want in (((), True), (("A",), False), (("B",), True), (("B", "C"), False), (("D",), False)):
            self.assertEqual(rules.lacking(parts, 0.05+1e-9, ours), want, ours)

    def test_the_saved_shortage_is_worked_out_again(self):
        self.assertEqual(self.run_with([], self.names(6)), rules.MISSING)
        record = self.j.records()[-1]
        event, audit, past = record["event"], self.j.audit(record["digest"]), self.j.history()[:1]
        pj.check_audit(past, event, None, audit)
        short, some = audit["short"], next(iter(audit["opens"]))
        less = {k: v for k, v in audit["opens"].items() if k != some}
        for bad in (dict(short=dict(short, limit=4)), dict(short=dict(short, parts=short["parts"][:-1])), dict(short=None), dict(opens=less), dict(opens={**audit["opens"], **{k: 10_000_000 for _, names in short["parts"] for k in names}}, short=dict(short, parts=short["parts"][:-1]))):
            with self.subTest(bad=list(bad)), self.assertRaises(ValueError):
                pj.check_audit(past, event, None, dict(audit, **bad))

    def test_an_adjusted_price_that_is_missing_or_refused(self):
        self.open(FIRST)
        self.take(SECOND)
        w = v1.schedule(SECOND)
        self.now, self.market.today = rules.marks_window(w)[0], w["opening"].date()
        one, two = self.names(2)
        def vendor(refused, gone):
            def send(request, symbols, token):
                if request.adjustment == "all" and refused in symbols:
                    raise feeds.FeedError("HTTP 400")
                doc = json.loads(self.market(request, symbols, token))
                if request.adjustment == "all":
                    doc["bars"].pop(gone, None)
                return json.dumps(doc).encode()
            return send
        for refused, gone, want in ((None, two, rules.MISSING), (one, None, rules.OURS), (one, two, rules.MISSING)):
            with self.subTest(refused=refused, gone=gone), self.assertRaisesRegex(rules.Withheld, f"No adjusted price for {two if gone else one}"):
                pj.take_opening(self.j, SECOND, vendor(refused, gone), source="invented")
            self.assertEqual(self.causes()[-1], want)
        self.assertEqual(self.j.verify()["unaudited"], 0)

    def test_only_known_failures_of_the_service_are_the_providers(self):
        """Thena's third check of 23 December. Any error without a known local cause was called an outage."""
        for error in (ValueError("Invalid local settings before transport"), ValueError("HTTP 503"), KeyError("x"), feeds.FeedError("unapproved symbol"), feeds.FeedError("HTTP 404"), feeds.FeedError("HTTP 4290"), feeds.FeedError("Our settings, not a timeout while waiting"),
                      feeds.ProviderUnavailable("Blocked unsafe credential destination or TLS logging"), feeds.ProviderUnavailable("TLS trust setup failed"), feeds.ProviderUnavailable("TLS certificate verification failed (code 10)"),
                      feeds.ProviderUnavailable("DNS lookup failed"), feeds.ProviderUnavailable("network or host unreachable"), feeds.ProviderUnavailable("network access denied"), feeds.ProviderUnavailable("Alpaca denied access. Check paper credentials"),
                      OSError(errno.EIO, "Input/output error"), OSError(errno.EBADF, "Bad file descriptor"), OSError("Local cache locked"), feeds.FeedError("network error while reading response"), feeds.FeedError("network error while connecting or sending request"), UnicodeError("x"), RuntimeError("timeout while waiting")):
            with self.subTest(error=error):
                self.assertEqual(pi.blame(pi.told(error)), rules.OURS)
        for error in (feeds.FeedError("HTTP 500"), feeds.FeedError("HTTP 302"), feeds.FeedError("HTTP 429"), feeds.FeedError("HTTP 408"), feeds.RateLimit("rate limited; try later"), feeds.FeedError("HTTP 504"),
                      feeds.FeedError("unexpected compression"), feeds.FeedError("empty or oversized response"), feeds.FeedError("Invalid price response. Nothing was kept"),
                      feeds.FeedError("Invalid page token"), feeds.FeedError("Page limit reached")):
            with self.subTest(error=error):
                self.assertEqual(pi.blame(pi.told(error)), rules.PROVIDER)
                self.assertIsNone(rules.technical(pi.told(error)))
        for error in (feeds.ProviderUnavailable("connection refused"), ConnectionRefusedError(errno.ECONNREFUSED, "Connection refused"), ConnectionRefusedError(), feeds.FeedError("timeout while waiting for headers"), TimeoutError("timed out"), TimeoutError(),
                      feeds.FeedError("connection interrupted while reading response"), feeds.FeedError("TLS error while reading response"), feeds.FeedError("truncated response"), feeds.FeedError("invalid or incomplete HTTP response"), http.client.IncompleteRead(b"{", 40), http.client.BadStatusLine("bad"), http.client.RemoteDisconnected("closed"), ConnectionResetError(errno.ECONNRESET, "reset"), ConnectionAbortedError(errno.ECONNABORTED, "aborted"), BrokenPipeError(errno.EPIPE, "pipe")):
            with self.subTest(error=error):
                self.assertEqual(pi.blame(pi.told(error)), rules.UNCLEAR)
                self.assertTrue(rules.technical(pi.told(error)))

    def test_a_local_cause_behind_a_service_message_is_ours(self):
        for said in ("timeout while waiting for headers", "connection interrupted while reading response", "connection refused", "TLS error while reading response", "HTTP 503"):
            local = [OSError(getattr(errno, n), "private") for n in ("ENOENT", "EACCES", "ENOMEM", "EMFILE", "ENOSPC", "EROFS", "EADDRNOTAVAIL", "ENETDOWN", "ENETUNREACH", "EHOSTUNREACH")]
            for cause in (*local, socket.gaierror(8, "not known"), PermissionError("private")):
                error = feeds.FeedError(said)
                error.__cause__ = cause
                with self.subTest(said=said, cause=cause):
                    self.assertEqual(pi.blame(pi.told(error)), rules.OURS)
        error = ValueError("Our own check failed")                           # The error itself decides, not a service message behind it.
        error.__cause__ = TimeoutError("timed out")
        self.assertEqual(pi.blame(pi.told(error)), rules.OURS)

    def test_errors_of_this_computer_are_ours(self):
        """Each one goes through the real `feeds.download`, so the words are the ones it really uses. No socket is opened."""
        def hidden(cause):
            def send(*_):
                with mock.patch("feeds.http.client.HTTPSConnection", side_effect=cause):
                    return DOWNLOAD("offline.invalid", "/")
            return send
        def plain(error):
            def send(*_):
                raise error
            return send
        offline = socket.gaierror(8, "nodename nor servname provided, or not known")
        for send, want in ((hidden(offline), rules.OURS), (hidden(OSError(errno.ENETUNREACH, "Network is unreachable")), rules.OURS), (hidden(OSError(errno.ENETDOWN, "Network is down")), rules.OURS), (hidden(OSError(errno.EIO, "Input/output error")), rules.OURS), (hidden(OSError(errno.EBADF, "Bad file descriptor")), rules.OURS), (hidden(OSError("Local cache locked")), rules.OURS), (hidden(TimeoutError("timed out")), rules.UNCLEAR),
                           (hidden(ConnectionResetError(errno.ECONNRESET, "reset")), rules.UNCLEAR), (hidden(ConnectionRefusedError(errno.ECONNREFUSED, "refused")), rules.UNCLEAR), (plain(OSError("Local cache locked")), rules.OURS), (plain(OSError(errno.ENOSPC, "No space left on device")), rules.OURS),
                           (plain(PermissionError("Local file inaccessible")), rules.OURS), (plain(TimeoutError("timed out")), rules.UNCLEAR), (plain(feeds.FeedError("HTTP 404")), rules.OURS), (plain(feeds.FeedError("HTTP 503")), rules.PROVIDER)):
            self.broken_try(send)
            with self.subTest(error=self.j.history()[-1]["error"]):
                self.assertEqual(self.causes()[-1], want)
        self.assertIn("gaierror", self.j.history()[1]["error"])        # The real reason is kept in words.
        self.assertEqual(self.j.verify()["records"], 16)


# Every way a connection can end without an answer, with the technical reason that is reported.
SILENT = {"connection refused": ConnectionRefusedError(errno.ECONNREFUSED, "Connection refused"), "timeout": TimeoutError("timed out"), "connection reset": ConnectionResetError(errno.ECONNRESET, "Connection reset by peer"),
          "connection aborted": ConnectionAbortedError(errno.ECONNABORTED, "Software caused connection abort"), "broken pipe": BrokenPipeError(errno.EPIPE, "Broken pipe"),
          "closed without an answer": http.client.RemoteDisconnected("Remote end closed connection without response"), "TLS error": ssl.SSLEOFError(8, "EOF occurred in violation of protocol"),
          "incomplete read": http.client.IncompleteRead(b'{"bars":', 40), "malformed status line": http.client.BadStatusLine("bad"), "malformed answer": http.client.LineTooLong("header line")}


class Answers(Tries):
    """A connection that ends without an answer looks the same whichever side caused it. Alone it is no excuse for missing prices."""
    def silent(self, error, stage="connect"):
        """Through the real `feeds.download`, at any point of the request. No socket is opened."""
        def send(*_):
            conn = mock.Mock()
            step = dict(send=conn.request, headers=conn.getresponse, read=conn.getresponse.return_value.read).get(stage)
            conn.getresponse.return_value.configure_mock(status=200, length=0, getheader=lambda *_: "identity")
            if step:
                step.side_effect = error
            with mock.patch("feeds.http.client.HTTPSConnection", **(dict(return_value=conn) if step else dict(side_effect=error))):
                return DOWNLOAD("offline.invalid", "/")
        return send

    def local(self, *_):
        raise OSError(errno.ENOSPC, "No space left on device")

    def refuse(self, *_):
        with mock.patch("feeds.http.client.HTTPSConnection", side_effect=ConnectionRefusedError(errno.ECONNREFUSED, "Connection refused")):
            return DOWNLOAD("offline.invalid", "/")

    def denied(self, *_):
        raise feeds.FeedError("HTTP 401")

    def crash(self, *_):
        raise KeyError("the program stopped")

    def short(self, *args):
        self.market.halted = {Market.symbol(i): {W["opening"].date()} for i in range(20)}
        try:
            return self.market(*args)
        finally:
            self.market.halted = {}

    def half(self, *args):
        """The provider answers the first request, and refuses the next. The answer shows that it works, not that it failed."""
        self.count = getattr(self, "count", 0)+1
        return self.market(*args) if self.count == 1 else self.refuse()

    def closed(self, *sends):
        """The reason the month may be closed with after these tries, in order."""
        self.setUp()
        for send in sends:
            self.now += SECONDS(1)
            self.broken_try(send, KeyError if send == self.crash else (ValueError, OSError))
        self.now = LATE+SECONDS(1)
        try:
            self.j.miss(FIRST, rules.WITHHELD)
        except ValueError as exc:
            self.j.miss(FIRST, rules.DISCRETIONARY)
            self.assertEqual(self.j.verify()["unaudited"], 0)
            return str(exc)
        self.assertEqual(self.j.verify()["unaudited"], 0)
        return rules.WITHHELD

    def raw(self, sent):
        """Exactly these bytes, read by the real connection and Python's own HTTP code. Only the socket is replaced, and nothing is sent."""
        def connect(conn):
            conn.sock = mock.Mock(makefile=lambda *_, **__: io.BytesIO(sent))
        def send(*_):
            with mock.patch.object(http.client.HTTPSConnection, "connect", connect):
                return DOWNLOAD("offline.invalid", "/")
        return send


class Refused(Answers):
    """One try, and what comes before and after it."""
    def test_a_refusal_alone_is_not_an_excuse(self):
        for sends in ((self.refuse,), (self.refuse, self.refuse), (self.half,)):
            self.count = 0
            with self.subTest(sends=len(sends)):
                self.assertIn("does not show that the provider failed", self.closed(*sends))
                self.assertEqual((self.causes(), self.j.history()[-1]["attempts"]), ([rules.UNCLEAR]*len(sends), len(sends)))

    def test_the_stage_makes_no_difference(self):
        for name, error in SILENT.items():
            for stage in ("send", "headers", "read"):
                with self.subTest(name=name, stage=stage):
                    try:
                        self.silent(error, stage)()
                    except ValueError as exc:
                        said = pi.told(exc)
                    self.assertEqual((pi.blame(said), rules.technical(said)), (rules.UNCLEAR, name))

    def test_an_answer_is_still_evidence(self):
        """The provider's own HTTP 503 counts, through the same code."""
        def send(*_):
            conn = mock.Mock()
            conn.getresponse.return_value.configure_mock(status=503)
            with mock.patch("feeds.http.client.HTTPSConnection", return_value=conn):
                return DOWNLOAD("offline.invalid", "/")
        self.assertEqual(self.closed(send), rules.WITHHELD)
        self.assertEqual(self.causes(), [rules.PROVIDER])

    def test_only_a_complete_answer_is_evidence(self):
        """Thena's check of T36. An answer cut off or garbled on the way can be this side's network."""
        ok = b"HTTP/1.1 200 OK\r\n"
        for sent, cause, why in ((b"", rules.UNCLEAR, "closed without an answer"), (b"garbage\r\n", rules.UNCLEAR, "malformed status line"), (b"HTTP/1.1 5", rules.UNCLEAR, "malformed status line"),
                                 (ok+b"Content-Length: 40\r\n\r\n{", rules.UNCLEAR, "truncated response"), (ok+b"Content-Length: 40\r\n\r\n", rules.UNCLEAR, "truncated response"),
                                 (ok+b"Transfer-Encoding: chunked\r\n\r\n40\r\n{", rules.UNCLEAR, "incomplete read"), (ok+b"X: "+b"y"*70000, rules.UNCLEAR, "malformed answer"),
                                 (ok+b"Content-Length: 0\r\n\r\n", rules.PROVIDER, None), (b"HTTP/1.1 503 Busy\r\n\r\n", rules.PROVIDER, None), (b"HTTP/1.1 429 Slow\r\n\r\n", rules.PROVIDER, None),
                                 (b"HTTP/1.1 401 No\r\n\r\n", rules.OURS, None)):
            with self.subTest(sent=sent[:60]):
                with self.assertRaises(ValueError) as caught:
                    self.raw(sent)()
                said = pi.told(caught.exception)
                self.assertEqual((pi.blame(said), rules.technical(said)), (cause, why))
        self.assertEqual(self.raw(ok+b"Content-Length: 2\r\n\r\n{}")(), b"{}")

    def test_only_the_final_status_can_establish_an_outage(self):
        hint = b"HTTP/1.1 103 Early Hints\r\nLink: </a>; rel=preload\r\n\r\n"
        ok = b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\n{}"
        busy = b"HTTP/1.1 503 Busy\r\nContent-Length: 4\r\n\r\nbusy"
        denial = b"HTTP/1.1 401 Unauthorized\r\n\r\n"
        self.assertEqual(self.raw(hint*2+ok)(), b"{}")
        for reply in (hint, hint+busy[:-1], b"HTTP/1.1 102 Processing\r\n\r\n",
                      b"HTTP/1.1 101 Switching Protocols\r\n\r\n", hint*9+ok):
            with self.subTest(reply=reply):
                with self.assertRaises(feeds.FeedError) as caught:
                    self.raw(reply)()
                self.assertEqual(pi.blame(pi.told(caught.exception)), rules.UNCLEAR)
        self.assertIn("failed on our side", self.closed(self.down, self.raw(hint+denial)))
        self.assertEqual(self.closed(self.local, self.raw(hint+busy)), rules.WITHHELD)
        self.assertIn("503", rules.report(self.j.history())["attempts"][-1]["error"])

    def test_a_change_of_protocol_is_unclear_whatever_follows_it(self):
        """Thena's T45. AEGIS never asks to change protocol, so nothing after an HTTP 101 answers its request."""
        switch = b"HTTP/1.1 101 Switching Protocols\r\nConnection: Upgrade\r\nUpgrade: other\r\n\r\n"
        busy = b"HTTP/1.1 503 Busy\r\nContent-Length: 4\r\n\r\nbusy"
        self.assertEqual(pi.blame("FeedError: HTTP 503"), rules.PROVIDER)      # On its own, a whole 503 is the provider's.
        for name, after in {"503": busy, "a hint, then 503": b"HTTP/1.1 103 Early Hints\r\n\r\n"+busy, "429": b"HTTP/1.1 429 Slow\r\nContent-Length: 0\r\n\r\n",
                            "401": b"HTTP/1.1 401 Unauthorized\r\n\r\n", "good prices": b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\n{}"}.items():
            with self.subTest(name):
                with self.assertRaises(feeds.FeedError) as caught:
                    self.raw(switch+after)()
                said = pi.told(caught.exception)
                self.assertEqual(pi.blame(said), rules.UNCLEAR)
                self.assertNotRegex(said, "503|429|401")
        hint = b"HTTP/1.1 103 Early Hints\r\n\r\n"                             # Thena's T46: the 101 need not come first.
        for hints in (1, 3):
            with self.subTest("hints, then 101, then 503", hints=hints):
                with self.assertRaises(feeds.FeedError) as caught:
                    self.raw(hint*hints+switch+busy)()
                said = pi.told(caught.exception)
                self.assertEqual(pi.blame(said), rules.UNCLEAR)
                self.assertNotIn("503", said)
        with self.subTest("the month"):
            self.assertEqual(self.closed(self.raw(busy)), rules.WITHHELD)
            self.assertIn("does not show that the provider failed", self.closed(self.raw(hint+switch+busy)))
            self.assertEqual(rules.report(self.j.history())["attempts"][-1]["cause"], rules.UNCLEAR)
            self.assertIn("does not show that the provider failed", self.closed(self.raw(switch+busy)))
            self.assertEqual(rules.report(self.j.history())["attempts"][-1]["cause"], rules.UNCLEAR)

    def test_a_declared_end_is_checked_before_an_answer_is_evidence(self):
        """Thena's T38. The status and headers must be whole, and so must the body if the answer says where it ends."""
        ok, busy, slow = b"HTTP/1.1 200 OK\r\n", b"HTTP/1.1 503 Busy\r\n", b"HTTP/1.1 429 Slow\r\n"
        chunked, size = b"Transfer-Encoding: chunked\r\n\r\n", b"Content-Length: "
        unclear = {
            "status without its end": b"HTTP/1.1 503", "reason cut off": b"HTTP/1.1 503 Bu", "no headers": busy, "header name cut off": ok+b"Content-Leng", "header cut off": busy+b"X-Request: abc",
            "no blank line": busy+b"X-Request: abc\r\n", "half a blank line": busy+b"X-Request: abc\r\n\r", "second answer cut off": b"HTTP/1.1 100 Continue\r\n\r\n"+busy,
            "line that is no header": busy+b"garbage\r\n"+size+b"40\r\n\r\nshort", "continued from nothing": busy+b" X: abc\r\n\r\n",
            "503 short": busy+size+b"40\r\n\r\nshort", "503 without its body": busy+size+b"40\r\n\r\n", "429 short": slow+size+b"40\r\n\r\nshort", "302 short": b"HTTP/1.1 302 Found\r\n"+size+b"40\r\n\r\n",
            "408 short": b"HTTP/1.1 408 Late\r\n"+size+b"40\r\n\r\n", "compressed and short": ok+b"Content-Encoding: gzip\r\n"+size+b"40\r\n\r\nshort",
            "length is a word": busy+size+b"many\r\n\r\nbusy", "length below zero": busy+size+b"-4\r\n\r\nbusy", "two lengths": busy+size+b"4\r\n"+size+b"40\r\n\r\nbusy", "unknown coding": busy+b"Transfer-Encoding: gzip, chunked\r\n\r\nbusy",
            "too long to check": busy+size+b"600000\r\n\r\n"+b"x"*600000, "chunks too long to check": busy+chunked+b"927c0\r\n"+b"x"*600000+b"\r\n0\r\n\r\n", "coding twice": busy+b"Transfer-Encoding: chunked\r\n"+chunked+b"0\r\n\r\n", "no chunk": busy+chunked, "chunk short": busy+chunked+b"4\r\nbu", "chunk without its end": busy+chunked+b"4\r\nbusy", "no last chunk": busy+chunked+b"4\r\nbusy\r\n",
            "last chunk cut off": busy+chunked+b"4\r\nbusy\r\n0", "no end after the last chunk": busy+chunked+b"4\r\nbusy\r\n0\r\n", "trailer cut off": busy+chunked+b"0\r\nX: a", "chunk longer than it says": busy+chunked+b"4\r\nbusyXX0\r\n\r\n",
            "chunk below zero": busy+chunked+b"-4\r\nbusy\r\n0\r\n\r\n", "429 in chunks": slow+chunked+b"4\r\nslow\r\n", "200 in chunks": ok+chunked+b"2\r\n{}\r\n0\r\n", "huge chunk, little sent": ok+chunked+b"fffffff\r\n{", "empty without an end": ok+b"\r\n"}
        whole = {
            "503 alone": busy+b"\r\n", "503 with its length": busy+size+b"4\r\n\r\nbusy", "503 with no body": busy+size+b"0\r\n\r\n", "503 in chunks": busy+chunked+b"4\r\nbusy\r\n0\r\n\r\n", "503 with a trailer": busy+chunked+b"4;a=b\r\nbusy\r\n0\r\nX: a\r\n\r\n",
            "503 until closed": busy+b"\r\nbusy", "same length twice": busy+size+b"4\r\n"+size+b"4\r\n\r\nbusy", "429": slow+size+b"4\r\n\r\nslow", "compressed": ok+b"Content-Encoding: gzip\r\n"+size+b"4\r\n\r\nabcd",
            "200 in chunks but empty": ok+chunked+b"0\r\n\r\n", "200 too long": ok+size+b"600000\r\n\r\n"+b"x"*600000, "chunks too long": ok+chunked+b"927c0\r\n"+b"x"*600000+b"\r\n0\r\n\r\n"}
        ours = {"401": b"HTTP/1.1 401 No\r\n\r\n", "404 short": b"HTTP/1.1 404 No\r\n"+size+b"40\r\n\r\nshort"}    # Our own request is at fault, whatever the rest said.
        for cause, group in ((rules.UNCLEAR, unclear), (rules.PROVIDER, whole), (rules.OURS, ours)):
            for name, sent in group.items():
                with self.subTest(name=name):
                    with self.assertRaises(ValueError) as caught:
                        self.raw(sent)()
                    said = pi.told(caught.exception)
                    self.assertEqual((pi.blame(said), bool(rules.technical(said))), (cause, cause == rules.UNCLEAR), said)
                    self.assertEqual(isinstance(caught.exception, feeds.RateLimit), name.startswith("429"))    # A cut-off 429 still means: slow down.
        for sent in (ok+size+b"2\r\n\r\n{}", ok+chunked+b"1\r\n{\r\n1\r\n}\r\n0\r\n\r\n", ok+b"\r\n{}", b"HTTP/1.1 100 Continue\r\n\r\n"+ok+size+b"2\r\n\r\n{}"):
            self.assertEqual(self.raw(sent)(), b"{}")

    def test_a_senseless_answer_without_an_end_is_unclear(self):
        """Thena's decision on U49. Without a declared end, nothing shows whether it was cut off."""
        ok = b"HTTP/1.1 200 OK\r\n"
        for body in (b'{"bars":', b'{"bars":[]}', b'{"bars":null,"next_page_token":7}', b"\xff", b"busy"):
            size = b"Content-Length: %d\r\n" % len(body)
            for sent, cause in ((ok+b"\r\n"+body, rules.UNCLEAR), (ok+size+b"\r\n"+body, rules.PROVIDER)):
                with self.subTest(body=body, cause=cause):
                    self.setUp()
                    self.broken_try(self.raw(sent))
                    event = rules.report(self.j.history())["attempts"][-1]
                    self.assertEqual((event["cause"], event["technical"]), (cause, "end not verifiable" if cause == rules.UNCLEAR else None))
                    self.assertEqual(self.j.verify()["unaudited"], 0)          # Worked out again from the saved words.
        for sent in (ok+b'\r\n{"bars":', b"HTTP/1.1 503 Busy\r\nContent-Length: 40\r\n\r\nshort", b"HTTP/1.1 503"):
            for sends, want in (((self.local,), "failed on our side"), ((self.down, self.local), "failed on our side"), ((self.down, self.crash), "never said how it ended"), ((self.down,), rules.WITHHELD), ((), "does not show")):
                with self.subTest(sent=sent, sends=len(sends)):
                    self.assertIn(want, self.closed(*sends, self.raw(sent)))

    def test_a_certificate_failure_is_found_wherever_it_hides(self):
        def behind(outer, link, deep=1):
            inner = ssl.SSLCertVerificationError(1, "self-signed certificate")
            for n in range(deep):
                error = outer if n == deep-1 else RuntimeError("wrapped")
                setattr(error, link, inner)
                inner = error
            return inner
        for link in ("__cause__", "__context__"):
            for outer in (ssl.SSLError("handshake failed"), TimeoutError("timed out"), ConnectionResetError("reset"), http.client.RemoteDisconnected("closed"), OSError(errno.EIO, "x"), http.client.BadStatusLine("x"), feeds.FeedError("HTTP 503")):
                for deep in (1, 6):
                    with self.subTest(link=link, outer=type(outer).__name__, deep=deep):
                        bad = behind(outer, link, deep)
                        with self.assertRaisesRegex(feeds.ProviderUnavailable, "certificate verification failed"):
                            self.silent(bad)()
                        self.assertEqual(pi.blame(pi.told(bad)), rules.OURS)          # Also if it never went through `feeds.download`.
                        self.assertIsNone(rules.technical(pi.told(bad)))
                        self.assertLessEqual(len(pi.told(bad)), 500)
        for error in (ssl.SSLError(1, "[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed"), ssl.SSLCertVerificationError(1, "bad")):
            with self.assertRaises(feeds.ProviderUnavailable) as caught:              # The general form is named in full too, and only once.
                self.silent(error)()
            self.assertEqual(pi.told(caught.exception).count("TLS certificate verification failed"), 1)
        old = "FeedError: TLS error while reading response · SSLError: [SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed"
        self.assertEqual((pi.blame(old), rules.technical(old)), (rules.OURS, None))    # Words saved before this check existed.
        group = ExceptionGroup("several", [ValueError("x"), ssl.SSLCertVerificationError(1, "bad")])
        loop = TimeoutError("timed out")
        loop.__context__ = RuntimeError("x")
        loop.__context__.__context__ = loop
        self.assertIsNotNone(feeds.untrusted(group))
        self.assertIsNone(feeds.untrusted(loop))
        wrapped = behind(TimeoutError("timed out"), "__context__")
        for sends in ((self.silent(wrapped),), (self.down, self.silent(wrapped)), (self.down, self.silent(wrapped), self.refuse)):
            self.assertIn("failed on our side", self.closed(*sends))

    def test_a_cut_off_answer_hides_nothing(self):
        cut = self.raw(b"HTTP/1.1 200 OK\r\nContent-Length: 40\r\n\r\n")
        for sends, want in (((cut,), "does not show that the provider failed"), ((self.down, self.local, cut), "failed on our side"), ((self.down, self.crash, cut), "never said how it ended"),
                            ((self.down, cut), rules.WITHHELD), ((cut, self.down), rules.WITHHELD)):
            with self.subTest(sends=len(sends)):
                self.assertIn(want, self.closed(*sends))

    def test_a_failed_certificate_check_is_a_security_stop(self):
        """Nothing is accepted, it is never an excuse, and a later unclear try does not hide it."""
        for error in (ssl.SSLCertVerificationError(1, "[SSL: CERTIFICATE_VERIFY_FAILED] self-signed certificate"), ssl.SSLError(1, "[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed")):
            bad = self.silent(error)
            for sends in ((bad,), (self.down, bad), (self.down, bad, self.refuse)):
                with self.subTest(error=type(error).__name__, sends=len(sends)):
                    self.assertIn("failed on our side", self.closed(*sends))
                    self.assertIn(rules.OURS, self.causes())
                    self.assertIsNone(rules.report(self.j.history())["attempts"][len(sends)-1 if sends[-1] is bad else 1]["technical"])

    def test_the_report_keeps_the_technical_reason_apart(self):
        for n, (name, error) in enumerate(SILENT.items()):
            self.now += SECONDS(1)
            self.broken_try(self.silent(error))
        for send in (self.down, self.denied):
            self.now += SECONDS(1)
            self.broken_try(send)
        doc = rules.report(self.j.history())["attempts"]
        self.assertEqual([(a["cause"], a["technical"]) for a in doc], [(rules.UNCLEAR, name) for name in SILENT]+[(rules.PROVIDER, None), (rules.OURS, None)])
        self.assertIn("Remote end closed", doc[5]["error"])                   # The exact words stay on the record.
        self.assertNotIn("technical", self.j.history()[-1])                   # Worked out for the report, never saved as a fact.
        out = io.StringIO()
        with redirect_stdout(out):
            rules.terminal(self.j.history())
        for text in ("unclear whose failure · broken pipe", "unclear whose failure · timeout", "the provider failed · FeedError: HTTP 503", "our side · FeedError: HTTP 401"):
            self.assertIn(text, out.getvalue())

    def test_another_try_can_show_whose_failure_it_was(self):
        for sends in ((self.down, self.refuse), (self.refuse, self.down), (self.short, self.refuse), (self.denied, self.down, self.refuse)):
            with self.subTest(sends=[s.__name__ for s in sends]):
                self.assertEqual(self.closed(*sends), rules.WITHHELD)
        for sends in ((self.denied, self.refuse), (self.refuse, self.denied), (self.down, self.denied, self.refuse)):
            with self.subTest(sends=[s.__name__ for s in sends]):
                self.assertIn("failed on our side", self.closed(*sends))

    def test_a_refusal_never_hides_a_crash(self):
        for sends in ((self.down, self.crash, self.refuse), (self.crash, self.refuse), (self.down, self.crash)):
            with self.subTest(sends=[s.__name__ for s in sends]):
                self.assertRegex(self.closed(*sends), "never said how it ended|does not show that the provider")
        self.assertEqual(self.closed(self.crash, self.down, self.refuse), rules.WITHHELD)

    def test_a_request_that_never_left_does_not_hide_a_crash(self):
        self.broken_try(self.down)
        self.now += SECONDS(1)
        self.broken_try(self.crash, KeyError)
        self.now, begin = END-SECONDS(1), self.j.begin
        def slow(*args):
            key = begin(*args)
            self.now = END
            return key
        with mock.patch.object(self.j, "begin", slow):
            self.broken_try(self.market)
        self.now = LATE+SECONDS(1)
        self.assertEqual(self.causes(), [rules.PROVIDER, rules.NOT_SENT])
        with self.assertRaisesRegex(ValueError, "never said how it ended"):
            self.j.miss(FIRST, rules.WITHHELD)

    def test_a_refusal_cannot_be_relabelled(self):
        self.now += SECONDS(1)
        self.broken_try(self.refuse)
        record = self.j.records()[-1]
        event, audit = record["event"], self.j.audit(record["digest"])
        pj.check_audit(self.j.history()[:1], event, None, audit)
        for cause in (rules.PROVIDER, rules.MISSING, rules.OURS):
            with self.subTest(cause=cause), self.assertRaises(ValueError):
                pj.check_audit(self.j.history()[:1], dict(event, cause=cause), None, dict(audit, fault=cause))


class Silent(Answers):
    """Every way of ending. Apart, so that it can run beside the others."""
    def test_no_silent_ending_is_an_excuse_or_hides_anything(self):
        for name, error in SILENT.items():
            send = self.silent(error)
            for sends, want in (((send,), "does not show that the provider failed"), ((self.down, send), rules.WITHHELD), ((send, self.down), rules.WITHHELD),
                                ((self.down, self.local, send, send), "failed on our side"), ((self.down, self.crash, send, send), "never said how it ended")):
                with self.subTest(name=name, before=len(sends)):
                    self.assertIn(want, self.closed(*sends))
                    self.assertIn(rules.UNCLEAR, self.causes())


class Words(unittest.TestCase):
    def test_no_test_replaces_a_check_of_unittest(self):
        """A helper here was called `fail`. `unittest` calls that itself, so some comparisons that failed were counted as passed."""
        own = {n for n in dir(unittest.TestCase) if not n.startswith("__")}-{"setUp", "tearDown", "setUpClass", "tearDownClass", "maxDiff", "longMessage"}
        found = [(p.name, c.name, x.name) for p in Path(__file__).parent.glob("test*.py") for c in ast.walk(ast.parse(p.read_text())) if isinstance(c, ast.ClassDef)
                 for x in c.body if isinstance(x, ast.FunctionDef) and x.name in own]
        self.assertEqual(found, [("test_paper_tries.py", "Tries", "fail")])     # Kept for the independent script. The next test covers it.

    def test_a_failed_comparison_is_never_swallowed(self):
        case = Clock("test_the_clock_is_read_again_after_the_note")
        self.addCleanup(case.doCleanups)                                     # It replaces `feeds.download`, which other tests need.
        case.setUp()
        for check in (lambda: case.assertEqual((1, 2), (1, 3)), lambda: case.assertEqual([1], []), lambda: case.assertEqual({1: 1}, {}), lambda: case.assertEqual("a", "b"), lambda: case.assertIn(1, []), lambda: case.fail("x"), lambda: case.fail()):
            with self.assertRaises(AssertionError):
                check()

    def test_every_error_of_the_download_has_an_owner(self):
        """A new message in `feeds.download` must be placed on purpose, not by accident."""
        source = Path(feeds.__file__).read_text().split("\ndef download(")[1].split("\ndef ")[0]
        said = set(re.findall(r'raise \w+\(f?"([^"{]+)', source))
        owner = {s: pi.blame("FeedError: "+s+("503" if s == "HTTP " else "")) for s in said}
        ours = {s for s, whose in owner.items() if whose == rules.OURS}
        self.assertEqual({s for s, whose in owner.items() if whose == rules.UNCLEAR}, {"connection refused", "connection interrupted while ", "timeout while ", "TLS error while ", "truncated response", "truncated response with HTTP ", "unverified end of the response with HTTP ", "unverified end of an empty response", "invalid or incomplete HTTP response"})
        self.assertIn("network error while ", ours)                          # `feeds` says it for everything it does not recognise.
        self.assertEqual({s for s, whose in owner.items() if whose == rules.PROVIDER}, {"HTTP ", "empty or oversized response", "rate limited; try later", "unexpected compression"})
        self.assertGreater(len(ours), 5)


class Venues(unittest.TestCase):
    """Two sources can repeat the same mistake, so the exchange itself must be one we know."""
    def why(self, code, **listing):
        facts = dict(FACTS, exchange=code)
        row = {k: v for k, v in listed(110, listing=dict(LISTING, **facts, **listing)).items() if k != "exchange"}
        item = proof(110, was=facts, now=facts)
        said = sl.supported(row, FIRST, AS_OF, item)
        self.assertEqual(pi.proven(row, AS_OF, FIRST, item), "unknown" if said else "common")
        return said

    def test_only_known_exchange_codes_count(self):
        self.assertEqual(sorted(sl.VENUES), ["ARCX", "BATS", "XASE", "XNAS", "XNYS"])
        for code in sl.VENUES:
            self.assertEqual(self.why(code), "", code)
        for code in ("NOT-AN-EXCHANGE", "NYSE", "Nasdaq", "xnys", "XNY", "XLON", "XTSE", "OTCM", "XOTC", "None"):
            with self.subTest(code=code):
                self.assertIn("not an exchange we support", self.why(code))

    def test_a_known_code_still_needs_the_second_source(self):
        facts = dict(FACTS, exchange="XNAS")
        row = {k: v for k, v in listed(110).items() if k != "exchange"}                          # The listing record says XNYS.
        self.assertIn("disagree on exchange", sl.supported(row, FIRST, AS_OF, proof(110, was=facts, now=facts)))


class Restated(unittest.TestCase):
    """USD 1 on one share and USD 0.50 on each of two shares are the same money."""
    DAYS, OPENING = {k: date(2027, 2, 1) for k in "AB"}, date(2027, 3, 1)
    SPLIT = staticmethod(lambda ex, *ratio: dict(ex=ex, kind="split", cash=0, into=None, ratio=list(ratio), evidence="Invented split"))
    MERGER = staticmethod(lambda *ratio: dict(ex="2027-02-12", kind="merger", cash=0, into="B", ratio=list(ratio), evidence="Invented terms"))

    def test_a_split_does_not_make_it_a_new_payout(self):
        own = lambda cash, ref=None: dict(EVENT("2027-02-11", cash, ref), evidence="Second notice")
        for ratio, same, other in (((2, 1), (500_000, 1_000_000), (250_000, 2_000_000)), ((1, 5), (5_000_000,), (4_900_000,)), ((3, 1), (333_333, 330_000), (340_000, 333_334))):
            for cash in (*same, *other):
                items = lambda ref=None, again=None: [EVENT("2027-02-08", 1_000_000, ref), self.SPLIT("2027-02-09", *ratio), own(cash, again)]
                with self.subTest(ratio=ratio, cash=cash):
                    if cash in same:
                        for refs in ((), ("D-1",), (None, "D-2")):
                            with self.assertRaisesRegex(ValueError, "same payout twice"):
                                pi.compose("A", items(*refs), self.DAYS["A"], self.OPENING)
                    got = pi.compose("A", items("D-1", "D-2") if cash in same else items(), self.DAYS["A"], self.OPENING)
                    self.assertEqual(got["cash"], round(1_000_000+cash*v1.Fraction(*ratio)))

    def test_rounding_goes_to_whole_cents_and_no_further(self):
        for cash, amount, same in ((333_333, v1.Fraction(1_000_000, 3), True), (330_000, v1.Fraction(1_000_000, 3), True), (300_000, v1.Fraction(1_000_000, 3), False), (1_000_000, v1.Fraction(4_000_000, 3), False)):
            self.assertEqual(pi.restated(cash, amount), same, cash)

    def test_a_merger_does_not_make_it_a_new_payout(self):
        def both(ratio, cash, *splits, ex="2027-02-15", refs=(None, None)):
            a = [EVENT("2027-02-10", 1_000_000, refs[0]), self.MERGER(*ratio)]
            b = [*splits, dict(EVENT(ex, cash, refs[1]), evidence="B's own notice")]
            return pi.actions_from({}, dict(A=a, B=b), self.DAYS, self.OPENING, {}, {})
        for ratio, cash, *splits in (((2, 1), 500_000), ((2, 1), 1_000_000), ((3, 1), 330_000), ((1, 4), 4_000_000), ((2, 1), 125_000, self.SPLIT("2027-02-16", 4, 1))):
            ex = "2027-02-17" if splits else "2027-02-16"
            with self.subTest(ratio=ratio, cash=cash):
                with self.assertRaisesRegex(ValueError, "same payout"):
                    both(ratio, cash, *splits, ex=ex)
                both(ratio, cash, *splits, ex=ex, refs=("D-1", "D-2"))
        both((2, 1), 400_000, ex="2027-02-16")


if __name__ == "__main__":
    unittest.main()
