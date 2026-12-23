from contextlib import closing, redirect_stderr, redirect_stdout
from datetime import datetime, timedelta
from io import StringIO
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch

import forward_paper as v1
import paper_journal as pj
import paper_rules as rules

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
        with self.assertRaisesRegex(ValueError, "opened before"):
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
        self.assertEqual(self.j.verify(first)["records"], 1)   # A shorter journal looks fine without the later receipt.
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
        self.assertEqual(len(checks), 11)
        self.assertEqual([e["kind"] for e in history],
                         ["decision", "rebalance"]*2+["missed"]+["decision", "rebalance", "missed", "decision", "rebalance"])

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
