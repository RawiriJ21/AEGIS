from contextlib import closing, redirect_stderr, redirect_stdout
from datetime import datetime, timedelta
from io import StringIO
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch

import feeds
import forward_paper as v1
import paper_journal as pj
import paper_rules as rules
from paper_fakes import Market

DEC, JAN = rules._months()[:2]
W = v1.schedule(DEC)

CRASH = """
import os, sys
sys.path.insert(0, {here!r})
import forward_paper as v1, paper_journal as pj, paper_rules as rules
day = rules._months()[0]
calls = []
def clock():
    calls.append(1)
    if len(calls) == 2:
        os._exit(9)      # The record is written but not committed.
    return v1.schedule(day)["ready"]
pj.Journal({root!r}, clock).decide(day, rules.fixtures(day), source="invented", captured=v1.schedule(day)["ready"])
"""


class Case(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()/"AEGIS"
        self.now = W["ready"]
        self.j = pj.Journal(self.root, lambda: self.now)

    def decide(self, day=DEC):
        self.now = v1.schedule(day)["ready"]
        return self.j.decide(day, rules.fixtures(day), source="invented", captured=self.now)

    def execute(self, day=DEC):
        self.now = rules.marks_window(v1.schedule(day))[0]
        names = {k for k, _ in self.j.history()[-1]["ranking"]}
        return self.j.execute(day, {k: 10_000_000 for k in names}, {}, source="invented")

    def damage(self, *changes):
        with closing(sqlite3.connect(self.j.path)) as db:
            for t in ("events", "inputs"):
                db.executescript(f"DROP TRIGGER IF EXISTS {t}_update; DROP TRIGGER IF EXISTS {t}_delete;")
            db.executescript(";".join(changes))


class Saving(Case):
    def test_a_killed_process_leaves_nothing_and_work_continues(self):
        done = subprocess.run([sys.executable, "-B", "-c", CRASH.format(here=str(Path(pj.__file__).parent), root=str(self.root))], capture_output=True)
        self.assertEqual((done.returncode, done.stderr), (9, b""))
        self.assertTrue(self.j.path.exists())
        self.assertEqual(self.j.records(), [])
        self.decide()
        self.assertEqual(self.j.verify()["records"], 1)

    def test_the_deadline_is_checked_again_just_before_saving(self):
        times = iter([W["ready"], W["opening"]])
        late = pj.Journal(self.root, lambda: next(times))
        with self.assertRaisesRegex(ValueError, "deadline passed"):
            late.decide(DEC, rules.fixtures(DEC), source="invented", captured=W["ready"])
        self.assertEqual(self.j.records(), [])

    def test_two_writers_cannot_both_decide(self):
        results = []
        def write():
            try:
                pj.Journal(self.root, lambda: W["ready"]).decide(DEC, rules.fixtures(DEC), source="invented", captured=W["ready"])
                results.append("saved")
            except (ValueError, sqlite3.Error, FileExistsError):
                results.append("refused")
        threads = [threading.Thread(target=write) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(results), ["refused"]*3+["saved"])
        self.assertEqual(len(self.j.records()), 1)

    def test_a_clock_that_moves_back_is_refused(self):
        self.decide()
        self.now -= timedelta(seconds=1)
        with self.assertRaisesRegex(ValueError, "clock"):
            self.j.note(self.j.records()[0]["digest"], "Made-up note")

    def test_records_cannot_be_edited_or_deleted(self):
        self.decide()
        with closing(sqlite3.connect(self.j.path)) as db:
            for sql in ("UPDATE events SET payload='{}'", "DELETE FROM events", "UPDATE inputs SET payload=x''", "DELETE FROM inputs"):
                with self.subTest(sql=sql), self.assertRaisesRegex(sqlite3.DatabaseError, "append only"):
                    db.execute(sql)

    def test_only_the_owner_can_read_it(self):
        self.decide()
        self.assertEqual((self.j.path.stat().st_mode & 0o077, self.j.folder.stat().st_mode & 0o077), (0, 0))

    def test_notes_do_not_change_results(self):
        first = self.decide()
        before = self.j.history()
        self.j.note(first, "Made-up correction")
        self.assertEqual((self.j.history(), len(self.j.records())), (before, 2))
        for about, text in (("missing", "x"), (first, " "), (first, "x"*2001)):
            with self.assertRaises(ValueError):
                self.j.note(about, text)
        self.execute()
        self.assertEqual(self.j.verify(first)["records"], 3)


class Trail(Case):
    """Full steps through the invented provider, so the journal keeps what a reviewer would ask for."""
    def setUp(self):
        super().setUp()
        self.market = Market(DEC)

    def roster(self):
        return dict(schema=1, source="invented", captured=self.now.isoformat(), rows=self.market.listings())

    def take(self, day=DEC, **more):
        self.market.today = day
        self.now = v1.schedule(day)["ready"]
        return pj.take_decision(self.j, day, self.roster(), self.market, **more)

    def open(self, day=DEC, events=None):
        w = v1.schedule(day)
        self.market.today, self.now = w["opening"].date(), rules.marks_window(w)[0]
        return pj.take_opening(self.j, day, self.market, source="invented", events=events)

    def test_decision_facts_survive(self):
        roster, halted = self.roster(), str(W["liquid"][3])
        roster["rows"][0]["checked"] = "2026-01-05"            # Old evidence. This stock is too small to matter.
        self.market.halted["ASZ"] = {W["liquid"][3]}
        halts = {"ASZ": {halted: dict(kind="full-day halt", source="invented halt notice", published="2026-12-01T09:30:00-05:00")}}
        digest, _ = pj.take_decision(self.j, DEC, roster, self.market, halts=halts)
        trail = self.j.audit(digest)
        self.assertEqual((trail["roster"], trail["halts"]), (roster, halts))
        self.assertEqual((trail["started"], trail["finished"], trail["refused"], trail["rejected"]), (self.now.isoformat(),)*2+([], []))
        self.assertTrue(trail["asked"] and all(a[1] <= a[2] <= str(DEC) for a in trail["asked"]))
        event = self.j.history()[0]
        self.assertEqual((trail["roster"]["rows"][0]["kind"], event["excluded"]["ID0000"]), ("common", "too small to matter: type unknown"))
        self.assertEqual(self.j.verify()["unaudited"], 0)

    def test_rejected_bars_and_refused_symbols_are_kept(self):
        thin = {"id": "THIN", "symbol": "THIN", "issuer": "THIN", "sector": "x", "kind": "common", "listed": "2015-01-02", "evidence": "invented",
                "checked": str(DEC)}
        def send(request, symbols, token):
            if "ODD" in symbols:
                raise feeds.FeedError("HTTP 400")
            doc = json.loads(self.market(request, symbols, token))
            for bar in doc["bars"].get("THIN", []):
                bar.update(v=1)
            for bar in doc["bars"].get("THIN", [])[:1]:
                bar.update(h=0.01)
            return json.dumps(doc).encode()
        roster = self.roster()
        roster["rows"] += [thin, dict(thin, id="ODD", symbol="ODD", kind="unknown", evidence="", checked=None)]
        with self.assertRaisesRegex(ValueError, "ODD"):      # Refused by the provider, so nothing is known about it.
            pj.take_decision(self.j, DEC, roster, send)
        roster["rows"].pop()
        digest, rejected = pj.take_decision(self.j, DEC, roster, send)
        first = rejected[0]
        self.assertEqual((first["symbol"], first["session"], first["reason"], first["bar"]["h"]),
                         ("THIN", str(W["liquid"][0]), "open or close outside the day's range", "0.01"))
        self.assertEqual(self.j.audit(digest)["rejected"], rejected)
        self.j.verify()

    def test_opening_facts_survive_and_replay(self):
        self.take()
        self.open()
        held = sorted(self.j.history()[-1]["books"]["momentum.original"]["holdings"])
        name = self.j.history()[0]["symbols"][held[0]]
        self.market.dividends[name] = (v1.schedule(JAN)["liquid"][-3], v1.Fraction(1, 100))
        self.take(JAN)
        events = {held[0]: self.market.events(name)}
        digest, _ = self.open(JAN, events)
        trail = self.j.audit(digest)
        self.assertEqual((trail["events"], trail["revised"], len(trail["prices"][held[0]]["split"])), (events, {}, 2))
        self.assertEqual(self.j.verify(), dict(records=4, receipt=digest, unaudited=0))
        with self.assertRaisesRegex(ValueError, "No audit trail"):
            self.j.audit("missing")

    def test_a_trail_that_does_not_lead_to_the_inputs_is_caught(self):
        self.take()
        self.open()
        records = self.j.records()
        opened = self.j.audit(records[1]["digest"])
        self.assertEqual(opened["prices"], {})
        with closing(sqlite3.connect(self.j.path)) as db:
            data = {c: json.loads(raw) for c, raw in pj.Journal._stored(db).items()}
        decision, rows, trail = records[0]["event"], data[records[0]["inputs"]], data[records[0]["audit"]]
        pj.check_audit([], decision, rows, trail)
        last = str(W["liquid"][5])
        def with_row(**change):
            doc = json.loads(json.dumps(trail))
            doc["roster"]["rows"][9].update(change)
            return doc
        for bad in (with_row(kind="reit"), with_row(issuer="Other"), with_row(checked="2026-01-05"), dict(trail, halts={"ASZ": {last: dict(kind="full-day halt", source="invented halt notice", published="2026-12-01T09:30:00-05:00")}}),
                    dict(trail, rejected=[dict(symbol="ASZ", session=last, adjustment="raw", reason="x", bar={})])):
            with self.assertRaisesRegex(ValueError, "does not lead"):
                pj.check_audit([], decision, rows, bad)
        past = self.j.history()
        key = next(iter(past[1]["books"]["momentum.original"]["holdings"]))
        mark = past[1]["marks"][key]
        event = dict(kind="rebalance", day=str(JAN))
        flat = dict(raw=[mark, mark], split=[mark, mark], all=[mark, mark])
        rest = {k: "no opening price" for k in pj.inputs.mark_days(past) if k != key}
        good = dict(prices={key: flat}, events={}, revised={}, renamed={}, unchecked=rest)
        pj.check_audit(past, event, dict(opens={key: mark}, actions={}), good)
        for data, bad in ((dict(opens={key: mark+1}, actions={}), good), (dict(opens={key: mark}, actions={key: {}}), good),
                          (dict(opens={key: mark}, actions={}), dict(good, revised={key: {}})), (dict(opens={key: mark}, actions={}), dict(good, unchecked={})),
                          (dict(opens={key: mark}, actions={}), dict(good, unchecked=dict(rest, **{key: "no opening price"}))),
                          (dict(opens={key: mark}, actions={}), {k: v for k, v in good.items() if k != "unchecked"}),
                          (dict(opens={key: mark}, actions={}), dict(good, prices={key: dict(flat, raw=[mark+50, mark])}))):
            with self.assertRaisesRegex(ValueError, "does not lead"):
                pj.check_audit(past, event, data, bad)

    def test_a_rewritten_or_missing_trail_fails_the_check(self):
        """Every checksum is repaired, so only the comparison with the saved inputs can notice."""
        self.take()
        record = self.j.records()[0]
        record.pop("digest")
        trail = self.j.audit(self.j.records()[0]["digest"])
        trail["roster"]["rows"][9]["kind"] = "reit"
        raw = v1.encode(trail).encode()
        packed = pj.zlib.compress(raw)
        original = self.j.path.read_bytes()
        for content, keep in ((pj.sha256(raw).hexdigest(), True), ("0"*64, False)):
            payload = v1.encode(dict(record, audit=content))
            with closing(sqlite3.connect(self.j.path)) as db, db:
                db.execute("DROP TRIGGER events_update")
                db.execute("UPDATE events SET payload=?, digest=?", (payload, pj.sha256(payload.encode()).hexdigest()))
                if keep:
                    db.execute("INSERT INTO inputs VALUES (?,?,?)", (content, packed, pj.sha256(packed).hexdigest()))
            with self.assertRaisesRegex(ValueError, "does not lead" if keep else "inputs are missing"):
                self.j.verify()
            self.j.path.write_bytes(original)

    def test_records_without_a_trail_are_counted(self):
        self.decide()
        self.assertEqual(self.j.verify()["unaudited"], 1)

    def test_a_decision_stops_asking_once_the_market_opens(self):
        times = iter([W["ready"]]*4)
        slow = pj.Journal(self.root, lambda: next(times, W["opening"]))
        with self.assertRaisesRegex(ValueError, "No further request"):
            pj.take_decision(slow, DEC, self.roster(), self.market)
        self.assertEqual((len(self.market.log) > 0, self.j.records()), (True, []))

    def test_late_or_early_openings_make_no_request(self):
        self.take()
        asked, (first, final) = len(self.market.log), rules.marks_window(W)
        for when in (first-timedelta(seconds=1), final+timedelta(seconds=1)):
            self.now = when
            with self.assertRaisesRegex(ValueError, "No request was made"):
                pj.take_opening(self.j, DEC, self.market, source="invented")
        with self.assertRaisesRegex(ValueError, "next month"):
            pj.take_opening(self.j, JAN, self.market, source="invented")
        self.assertEqual((len(self.market.log), len(self.j.records())), (asked, 1))

    def test_time_can_run_out_between_requests_or_before_saving(self):
        self.take()
        first, final = rules.marks_window(W)
        asked = len(self.market.log)
        times = iter([first]*4)
        slow = pj.Journal(self.root, lambda: next(times, final))
        with self.assertRaisesRegex(ValueError, "No further request"):
            pj.take_opening(slow, DEC, self.market, source="invented")
        self.assertGreater(len(self.market.log), asked)
        decision, tried = self.j.history()
        self.assertEqual((tried["kind"], tried["requests"]), ("attempt", len(self.market.log)-asked))   # The try itself is kept.
        names = {k for k, _ in decision["ranking"]}
        times = iter([final, final+timedelta(seconds=1)])
        slow = pj.Journal(self.root, lambda: next(times))
        with self.assertRaisesRegex(ValueError, "deadline passed"):
            slow.execute(DEC, {k: 10_000_000 for k in names}, {}, source="invented")
        self.assertEqual(len(self.j.records()), 2)


class Checking(Case):
    def test_damage_is_found(self):
        first = self.decide()
        self.execute()
        original = self.j.path.read_bytes()
        for change, message in (("UPDATE events SET payload=replace(payload,'invented','changed')", "damaged or edited"),
                                ("DELETE FROM events WHERE seq=1", "damaged or edited"),
                                ("UPDATE inputs SET payload=x'00'", "Saved inputs are damaged"),
                                ("DELETE FROM inputs", "Saved inputs are missing")):
            self.damage(change)
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, message):
                self.j.verify()
            self.j.path.write_bytes(original)
        self.damage("DELETE FROM events WHERE seq=2")
        with self.assertRaisesRegex(pj.Missing, "shorter than before"):
            self.j.verify(first)
        note = self.j.marker.read_bytes()
        self.j.marker.unlink()
        self.assertEqual(self.j.verify(first)["records"], 1)   # Without that note and the later receipt, a shorter journal looks fine.
        self.j.marker.write_bytes(note)
        self.j.path.write_bytes(original)
        last = self.j.verify()["receipt"]
        self.damage("DELETE FROM events WHERE seq=2")
        with self.assertRaisesRegex(ValueError, "not in this journal"):
            self.j.verify(last)

    def test_a_careful_forgery_is_caught_by_recalculating(self):
        """Rewrite a result and repair every checksum. The saved inputs still give the true answer."""
        self.decide()
        self.execute()
        record = self.j.records()[-1]
        record.pop("digest")
        record["event"]["books"]["momentum.original"]["value"] += 0.5
        payload = v1.encode(record)
        with closing(sqlite3.connect(self.j.path)) as db, db:
            db.execute("DROP TRIGGER events_update")
            db.execute("UPDATE events SET payload=?, digest=? WHERE seq=2", (payload, pj.sha256(payload.encode()).hexdigest()))
        self.assertEqual(len(self.j.records()), 2)
        with self.assertRaisesRegex(ValueError, "cannot be reproduced"):
            self.j.verify()

    def test_rewriting_an_earlier_record_breaks_the_chain(self):
        first = self.decide()
        self.j.note(first, "Made-up note")
        self.j.note(first, "Another note")
        record = self.j.records()[1]
        record.pop("digest")
        record["event"]["text"] = "Changed later"
        payload = v1.encode(record)
        with closing(sqlite3.connect(self.j.path)) as db, db:
            db.execute("DROP TRIGGER events_update")
            db.execute("UPDATE events SET payload=?, digest=? WHERE seq=2", (payload, pj.sha256(payload.encode()).hexdigest()))
        with self.assertRaisesRegex(ValueError, "damaged or edited"):
            self.j.records()

    def test_regime_is_unknown_while_it_would_need_april(self):
        notes = {str(d): pj.regime_note(d) for d in rules._months()[:6]}
        self.assertEqual([d for d, n in notes.items() if "April" in n], ["2026-12-31", "2027-01-29", "2027-02-26"])
        self.decide()
        self.assertIn("April", self.j.records()[0]["regime"])

    def test_empty_journal(self):
        self.assertEqual(self.j.verify(), dict(records=0, receipt=None))
        self.assertFalse(self.root.exists())
        with self.assertRaisesRegex(ValueError, "not in this journal"):
            self.j.verify("abc")


class Rehearsal(unittest.TestCase):
    def test_every_check_passes(self):
        with patch("socket.socket", side_effect=AssertionError("network")):
            checks, history = pj.rehearse()
        self.assertEqual([text for text, ok in checks if not ok], [])
        self.assertEqual(len(checks), 18)
        self.assertEqual([e["kind"] for e in history],
                         ["decision", "rebalance", "decision", "attempt", "rebalance", "missed", "review", "decision", "rebalance", "missed", "decision", "rebalance"])

    def test_commands(self):
        with TemporaryDirectory() as folder:
            journal = pj.Journal(Path(folder).resolve()/"AEGIS", lambda: W["ready"])
            with patch.object(pj, "Journal", lambda: journal), patch("socket.socket", side_effect=AssertionError("network")):
                for args, code, text in ((["--status"], 0, "LOCKED"), (["--verify"], 0, "empty"), (["--report"], 1, ""), (["--verify", "abc"], 1, "")):
                    with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()):
                        self.assertEqual(pj.main(args), code)
                    self.assertIn(text, out.getvalue())
                journal.decide(DEC, rules.fixtures(DEC), source="invented", captured=W["ready"])
                with redirect_stdout(StringIO()) as out:
                    self.assertEqual((pj.main(["--status"]), pj.main(["--verify"]), pj.main(["--report"])), (0, 0, 0))
                self.assertIn("record opening prices for 2026-12-31 · 05 Jan 2027 11:00 to 12 Jan 2027 11:00", out.getvalue())
                self.assertIn("1 records recalculated", out.getvalue())


if __name__ == "__main__":
    unittest.main()
