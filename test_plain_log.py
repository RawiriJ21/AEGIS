"""The small append-only log. Invented records only, never the private folder."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import plain_log
from plain_log import Log
import snapshots


class PlainLog(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()/"AEGIS"
        self.now = datetime(2027, 5, 4, tzinfo=timezone.utc)
        self.log = Log(self.root, "test", lambda: self.now)
        for n in (1, 2):
            self.log.append(lambda events, now: dict(n=n, seen=len(events)))

    def edit(self, sql):
        with closing(sqlite3.connect(self.log.folder/"daily.sqlite3")) as db:
            db.executescript(sql)

    def test_what_is_saved_comes_back(self):
        self.assertEqual(self.log.events(), [dict(n=1, seen=0), dict(n=2, seen=1)])
        self.assertEqual(Log(self.root, "other").events(), [])
        with self.assertRaises(ValueError):
            self.log.append(lambda events, now: dict(x=float("nan")))
        with self.assertRaises(ZeroDivisionError):
            self.log.append(lambda events, now: 1/0)
        self.assertEqual(len(self.log.events()), 2)

    def test_never_in_the_private_folder(self):
        for root in (snapshots.ROOT, snapshots.ROOT/"x", snapshots.ROOT.parent, Path("/")):
            with self.subTest(root), self.assertRaisesRegex(ValueError, "private"):
                Log(root, "test")

    def test_records_cannot_change(self):
        for sql in ("UPDATE events SET digest='x'", "DELETE FROM events"):
            with self.assertRaisesRegex(sqlite3.DatabaseError, "append only"):
                self.edit(sql)
        self.edit("DROP TRIGGER events_update; UPDATE events SET payload=replace(payload, '\"n\":2', '\"n\":3')")
        with self.assertRaisesRegex(ValueError, "damaged"):
            self.log.records()

    def test_a_record_that_names_another_one_before_it_is_noticed(self):
        """Its own digest is right, and the note beside the log too. Only the chain shows it."""
        text = plain_log.encode(dict({k: v for k, v in self.log.records()[1].items() if k != "digest"}, before="0"*64))
        digest = plain_log.sha256(text.encode()).hexdigest()
        self.edit(f"DROP TRIGGER events_update; UPDATE events SET payload='{text}', digest='{digest}' WHERE seq=2")
        self.log.note.write_text(plain_log.encode(dict(records=2, digest=digest)))
        with self.assertRaisesRegex(ValueError, "damaged"):
            self.log.records()

    def test_a_log_cut_short_or_gone_is_noticed(self):
        self.edit("DROP TRIGGER events_delete; DELETE FROM events WHERE seq=2")
        with self.assertRaisesRegex(ValueError, "shorter"):
            self.log.records()
        with self.assertRaisesRegex(ValueError, "shorter"):
            self.log.append(lambda events, now: {})
        self.log.folder.rename(self.root/"away")
        with self.assertRaisesRegex(ValueError, "shorter"):
            self.log.records()
        self.log.note.write_text("{")
        with self.assertRaisesRegex(ValueError, "cannot be read"):
            self.log.records()

    def test_a_note_that_failed_is_written_with_the_next_record(self):
        with patch.object(plain_log.os, "replace", side_effect=OSError):
            self.log.append(lambda events, now: dict(n=3))
        self.assertEqual((len(self.log.records()), self.log._expected()[0]), (3, 2))
        self.log.append(lambda events, now: dict(n=4))
        self.assertEqual(self.log._expected()[0], 4)

    def test_the_clock_may_not_go_back(self):
        self.now -= timedelta(seconds=1)
        with self.assertRaisesRegex(ValueError, "moved back"):
            self.log.append(lambda events, now: {})
        self.now = self.now.replace(tzinfo=None)
        with self.assertRaisesRegex(ValueError, "offset"):
            self.log.append(lambda events, now: {})


if __name__ == "__main__":
    unittest.main()
