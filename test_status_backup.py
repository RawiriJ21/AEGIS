import contextlib
from datetime import date, datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import backup
import sessions
import snapshots
import status

UTC = timezone.utc
# Tuesday morning in New York. The last completed session is Monday 21 December.
NOW = datetime(2026, 12, 22, 14, 0, tzinfo=UTC)


def daily(root, source="market-history", started="2026-12-22T00:00:00+00:00", **extra):
    return snapshots.save(dict(schema=1, source=source, started=started, **extra), root)


class Folder(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.root, self.out = self.base/"live", self.base/"drive"
        self.out.mkdir()
        daily(self.root)
        daily(self.root, "alpaca-iex")
        daily(self.root/"pairs-v1", "alpaca-pairs-v1")

    def make(self, now=NOW):
        return backup.create(self.out, self.root, now)[0]

    def content(self, root):
        result = {}
        for name in backup.stores(root):
            with contextlib.closing(sqlite3.connect(root/name)) as db:
                result[name] = db.execute("SELECT * FROM runs ORDER BY id").fetchall()
        return result


class Receipts(Folder):
    """Thena's check of 23 December. A receipt for no files in no folder counted as a good backup."""
    def setUp(self):
        super().setUp()
        self.folder = self.make()
        self.path = self.root/backup.RECEIPT
        self.good = json.loads(self.path.read_text())

    def look(self, now=NOW, **change):
        self.path.write_text(json.dumps({k: v for k, v in dict(self.good, **change).items() if v != "gone"}))
        return backup.receipt(self.root, now)

    def test_a_good_receipt_names_what_was_saved(self):
        self.assertEqual(self.look(), dict(made=NOW, folder=self.folder, files=backup.stores(self.root)))
        self.path.unlink()
        with self.assertRaises(FileNotFoundError):
            backup.receipt(self.root, NOW)

    def test_every_field_is_checked(self):
        inside = str(self.root/self.folder.name)
        for change in (dict(files=0), dict(files=-1), dict(files=True), dict(files=3.0), dict(files="3"), dict(files=None), dict(files=3), dict(files="gone"), dict(more=1), dict(schema="other"),
                       dict(folder=""), dict(folder=None), dict(folder=self.folder.name), dict(folder=str(self.out)), dict(folder=inside), dict(folder="gone"),
                       dict(created=None), dict(created="soon"), dict(created="2026-12-22"), dict(created="2026-12-22T14:00:00"), dict(created="2026-12-22T14:00:01+00:00"), dict(created="2026-12-21T14:00:00+00:00")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.look(**change)
        self.out.rename(self.base/"unplugged")                     # The receipt is still checked when its drive is away.
        self.assertIsNone(self.look()["files"])
        for change in (dict(files=0), dict(files=-1), dict(folder=str(self.out)), dict(folder=str(self.out/"AEGIS-backup-20261221T140000Z"))):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.look(**change)
        for text in ("", "[]", "{}", "null", "3"):
            self.path.write_text(text)
            with self.subTest(text=text), self.assertRaises(ValueError):
                backup.receipt(self.root, NOW)

    def test_the_backup_itself_is_looked_at(self):
        manifest, name = self.folder/backup.MANIFEST, backup.stores(self.root)[0]
        whole, saved = manifest.read_text(), (self.folder/name).read_bytes()
        for damage in (lambda: manifest.write_text("{}"), lambda: manifest.write_text(whole.replace(NOW.isoformat(), "2026-12-22T13:00:00+00:00")),
                       lambda: (self.folder/name).write_bytes(saved[:-1]), lambda: (self.folder/name).unlink(), lambda: manifest.unlink()):
            damage()
            with self.assertRaisesRegex(ValueError, "does not match its receipt"):
                self.look()
            manifest.write_text(whole)
            (self.folder/name).write_bytes(saved)
        self.assertEqual(self.look()["files"], backup.stores(self.root))
        self.out.rename(self.base/"unplugged")
        self.assertIsNone(self.look()["files"])                    # Not connected is said, and is not the same as good.


class QuickLook(Folder):
    """Thena's second check of 23 December. Links and empty files with matching sizes passed as a good backup."""
    def setUp(self):
        super().setUp()
        for name in backup.stores(self.root):
            os.utime(self.root/name, (NOW.timestamp()-10,)*2)
        self.folder = self.make()
        self.manifest, self.names = self.folder/backup.MANIFEST, backup.stores(self.root)
        self.whole = json.loads(self.manifest.read_text())

    def refused(self, text="", full=True):
        """Neither the quick look nor the full check may accept it."""
        with self.assertRaisesRegex(ValueError, text):
            backup.receipt(self.root, NOW)
        self.assertEqual(status.backups(self.root, NOW)["state"], "CHECK")
        if full:
            with self.assertRaises(ValueError):
                backup.verify(self.folder)

    def listed(self, files):
        self.manifest.write_text(json.dumps(dict(self.whole, files=files)))

    def test_a_good_backup_says_how_far_it_was_checked(self):
        got = status.backups(self.root, NOW)
        self.assertEqual((got["state"], got["detail"]), ("current", "Names and sizes only. backup.py verify reads every record"))

    def test_backup_files_must_be_independent(self):
        for original in (self.folder/self.names[0], self.manifest):
            with self.subTest(path=original.name):
                other = self.base/"outside"
                os.link(original, other)
                try:
                    self.refused("Links are not a backup")
                finally:
                    other.unlink()
        backup.verify(self.folder)

    def test_special_files_are_refused_before_reading(self):
        path = self.folder/self.names[0]
        path.unlink()
        os.mkfifo(path, 0o600)
        with patch.object(Path, "open", side_effect=AssertionError("Should refuse before opening any files")):
            with self.assertRaisesRegex(ValueError, "regular file"):
                backup.verify(self.folder)

    def test_links_are_refused_wherever_they_are(self):
        name = "pairs-v1/history.sqlite3"
        self.assertIn(name, self.names)
        for path in (self.folder/name, self.folder/"pairs-v1", self.manifest):       # A file, a folder and the list itself.
            moved = self.base/"moved"
            path.rename(moved)
            path.symlink_to(moved)
            with self.subTest(path=path.name):
                self.refused("Links are not a backup")
            path.unlink()
            moved.rename(path)
        (self.folder/"more").symlink_to(self.base/"nowhere")
        self.refused("Links are not a backup")
        (self.folder/"more").unlink()
        backup.verify(self.folder)

    def test_a_link_on_the_way_is_refused_even_if_it_leads_nowhere(self):
        for path in (self.folder, self.out):
            moved = self.base/"moved"
            path.rename(moved)
            path.symlink_to(moved)
            with self.subTest(path=path.name):
                self.refused("through a link", full=path == self.folder)
            moved.rename(self.base/"away")
            self.refused("through a link", full=False)
            path.unlink()
            (self.base/"away").rename(path)
        self.assertEqual(backup.receipt(self.root, NOW)["files"], self.names)

    def test_an_indirect_path_is_refused(self):
        note = self.root/backup.RECEIPT
        doc = json.loads(note.read_text())
        for folder in (f"{self.out}/../{self.out.name}/{self.folder.name}", f"{self.out}/./x/../{self.folder.name}"):
            note.write_text(json.dumps(dict(doc, folder=folder)))
            with self.subTest(folder=folder):
                self.refused("indirect path", full=False)

    def test_empty_or_other_files_are_refused_even_if_the_sizes_agree(self):
        saved = {n: (self.folder/n).read_bytes() for n in self.names}
        for content in (b"", b"x", b"x"*4096, backup.HEADER):
            for n in self.names:
                (self.folder/n).write_bytes(content)
            self.listed({n: dict(rows=0, bytes=len(content), sha256=backup.hashlib.sha256(content).hexdigest()) for n in self.names})
            with self.subTest(content=content[:20]):
                self.refused("does not match its receipt")
        for n in self.names:
            (self.folder/n).write_bytes(saved[n])
        self.listed(self.whole["files"])
        backup.verify(self.folder)

    def test_the_list_must_fit_the_folder(self):
        files, first = self.whole["files"], self.names[0]
        facts = files[first]
        without = {k: v for k, v in files.items() if k != first}
        (self.base/"outside.sqlite3").write_bytes((self.folder/first).read_bytes())
        for name in ("../../outside.sqlite3", str(self.base/"outside.sqlite3"), "./"+first, "pairs-v1/../"+first, "daily.txt", "", "."):
            self.listed({**without, name: facts})
            with self.subTest(name=name):
                self.refused("Not a complete AEGIS backup")
        for change in (dict(bytes=0), dict(bytes=-1), dict(bytes=True), dict(bytes=float(facts["bytes"])), dict(rows=-1), dict(rows=None), dict(sha256=""), dict(sha256="A"*64), dict(sha256=None), dict(more=1)):
            self.listed({**files, first: dict(facts, **change)})
            with self.subTest(change=change):
                self.refused("Not a complete AEGIS backup")
        for bad in ([], {}, None, "x", {first: None}, {first: {}}, {**files, first: {k: v for k, v in facts.items() if k != "sha256"}}):
            self.listed(bad)
            with self.subTest(bad=bad):
                self.refused("Not a complete AEGIS backup")
        self.listed(files)
        (self.folder/"notes.txt").write_text("x")
        self.refused("extra files were added · notes.txt")
        (self.folder/"notes.txt").unlink()
        self.folder.chmod(0o755)
        self.refused("only you can open")
        self.folder.chmod(0o700)
        backup.verify(self.folder)

    def test_a_file_in_place_of_the_folder_is_not_a_missing_drive(self):
        self.folder.rename(self.base/"away")
        self.assertIsNone(backup.receipt(self.root, NOW)["files"])
        self.folder.write_text("x")
        self.refused("No such folder")

    def test_only_the_full_check_reads_the_contents(self):
        """The difference is deliberate. Reading every record is slow, so the quick look says what it did not do."""
        path = self.folder/self.names[0]
        raw = bytearray(path.read_bytes())
        raw[-1] ^= 1
        path.write_bytes(raw)
        self.assertEqual(backup.receipt(self.root, NOW)["files"], self.names)
        with self.assertRaisesRegex(ValueError, "has changed"):
            backup.verify(self.folder)
        with patch("backup._hash", side_effect=AssertionError("read a whole file")), patch("backup.inspect", side_effect=AssertionError("opened a database")):
            backup.receipt(self.root, NOW)

    def test_a_database_that_was_not_there_makes_the_backup_old(self):
        (self.root/"later").mkdir()
        (self.root/"later"/"daily.sqlite3").write_bytes((self.root/"daily.sqlite3").read_bytes())
        os.utime(self.root/"later"/"daily.sqlite3", (NOW.timestamp()-9999,)*2)       # Copied in with an old date.
        got = status.backups(self.root, NOW)
        self.assertEqual((got["state"], got["detail"]), ("OLD", "1 database not in the backup"))

    def test_an_empty_live_database_is_named_and_never_copied(self):
        (self.root/"empty.sqlite3").write_bytes(b"")
        with self.assertRaisesRegex(ValueError, "Empty file.*empty.sqlite3"):
            self.make(NOW+timedelta(minutes=1))
        self.assertEqual(list(self.out.iterdir()), [self.folder])


class Backups(Folder):
    def test_round_trip_keeps_every_record_and_leaves_live_data_alone(self):
        before = {n: (self.root/n).read_bytes() for n in backup.stores(self.root)}
        folder = self.make()
        backup.restore(folder, self.base/"back")
        self.assertEqual(self.content(self.base/"back"), self.content(self.root))
        self.assertEqual({n: (self.root/n).read_bytes() for n in backup.stores(self.root)}, before)
        self.assertEqual(snapshots.load("market-history", root=self.base/"back")[1]["schema"], 1)

    def test_only_the_owner_can_read_a_backup_or_restore(self):
        folder = self.make()
        backup.restore(folder, self.base/"back")
        for top in (folder, self.base/"back"):
            for path in (top, *top.rglob("*")):
                self.assertEqual(path.stat().st_mode & 0o077, 0, path)

    def test_copy_is_consistent_while_a_write_is_open(self):
        with contextlib.closing(sqlite3.connect(self.root/"daily.sqlite3")) as db:
            db.execute("INSERT INTO runs(source,payload,digest) VALUES ('x', x'00', 'unfinished')")
            folder = self.make()
            db.rollback()
        self.assertEqual(self.content(folder)["daily.sqlite3"], self.content(self.root)["daily.sqlite3"])

    def test_verify_finds_every_kind_of_change(self):
        def flip(f):
            raw = bytearray((f/"daily.sqlite3").read_bytes())
            raw[-1] ^= 1
            (f/"daily.sqlite3").write_bytes(raw)
        for n, change in enumerate((flip, lambda f: (f/"daily.sqlite3").unlink(), lambda f: (f/"extra.txt").write_text("x"),
                                    lambda f: (f/"manifest.json").unlink(), lambda f: (f/"manifest.json").write_text("{}"),
                                    lambda f: f.chmod(0o755))):
            folder = self.make(NOW+timedelta(minutes=n))
            backup.verify(folder)
            change(folder)
            with self.subTest(n=n), self.assertRaises(ValueError):
                backup.verify(folder)
            with self.subTest(n=n, restore=True), self.assertRaises(ValueError):
                backup.restore(folder, self.base/f"no{n}")
            self.assertFalse((self.base/f"no{n}").exists())

    def test_a_readable_but_edited_copy_is_refused(self):
        # Still a healthy database with the same size, row count and record checksums.
        folder = self.make()
        with contextlib.closing(sqlite3.connect(folder/"daily.sqlite3")) as db, db:
            db.execute("UPDATE runs SET source='alpaca-iey' WHERE source='alpaca-iex'")
        self.assertEqual(backup.inspect(folder/"daily.sqlite3"), 2)
        with self.assertRaisesRegex(ValueError, "has changed"):
            backup.verify(folder)

    def test_damaged_live_record_stops_the_backup_and_leaves_nothing_behind(self):
        with contextlib.closing(sqlite3.connect(self.root/"daily.sqlite3")) as db, db:
            db.execute("UPDATE runs SET payload=x'7b7d' WHERE id=1")
        with self.assertRaisesRegex(ValueError, "checksum"):
            self.make()
        self.assertEqual(list(self.out.iterdir()), [])
        self.assertFalse((self.root/backup.RECEIPT).exists())

    def test_unsafe_places_are_refused(self):
        git, cloud = self.base/"repo"/"inside", self.base/"Dropbox"
        git.mkdir(parents=True)
        (self.base/"repo"/".git").mkdir()
        cloud.mkdir()
        for place in (self.root, self.root/"pairs-v1", git, cloud, self.base/"missing"):
            with self.subTest(place=place.name), self.assertRaises(ValueError):
                backup.create(place, self.root, NOW)
        folder = self.make()
        with self.assertRaisesRegex(ValueError, "already exists"):
            backup.restore(folder, self.root)
        with self.assertRaisesRegex(ValueError, "Git"):
            backup.restore(folder, git/"new")
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.make()

    def test_links_in_the_data_folder_are_refused(self):
        os.symlink(self.out, self.root/"elsewhere")
        with self.assertRaisesRegex(ValueError, "link"):
            self.make()

    def test_commands(self):
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(backup.main(["create", "--to", str(self.out)], self.root), 0)
            folder = next(self.out.iterdir())
            self.assertEqual(backup.main(["verify", str(folder)]), 0)
            self.assertEqual(backup.main(["restore", str(folder), "--into", str(self.base/"b")]), 0)
            self.assertEqual(backup.main(["create", "--to", str(self.base/"missing")], self.root), 1)
        self.assertIn("same disk", out.getvalue())
        self.assertIn("must already exist", err.getvalue())


class Status(Folder):
    def row(self, label, now=NOW):
        doc = status.report(self.root, now)
        return next(r for r in (*doc["data"], *doc["studies"]) if r["label"] == label)

    def test_prices_age_by_completed_us_session(self):
        # Saved Monday evening in New York, after that session finished.
        self.assertEqual(self.row("Daily prices")["state"], "current")
        # Tuesday's session counts as complete an hour after the close.
        for hour, state in ((21, "current"), (22, "OLD")):
            r = self.row("Daily prices", datetime(2026, 12, 22, hour, 0, tzinfo=UTC))
            self.assertEqual(r["state"], state, hour)
        # Christmas Day and the weekend add no sessions.
        r = self.row("Daily prices", datetime(2026, 12, 27, 12, 0, tzinfo=UTC))
        self.assertIn("3 US sessions behind", r["detail"])

    def test_missing_pinned_damaged_and_future_records(self):
        self.assertEqual(self.row("Company filings")["state"], "none saved")
        self.assertEqual(self.row("News")["state"], "none saved")
        self.assertEqual(self.row("Pairs study", NOW+timedelta(days=700))["state"], "pinned")
        daily(self.root, started="2027-01-01T00:00:00+00:00")
        self.assertEqual(self.row("Daily prices")["state"], "CHECK")
        with contextlib.closing(sqlite3.connect(self.root/"daily.sqlite3")) as db, db:
            db.execute("UPDATE runs SET payload=x'7b7d' WHERE source='alpaca-iex'")
        self.assertEqual(self.row("Daily prices, IEX")["state"], "CHECK")
        self.assertEqual(status.report(self.root, NOW)["damaged"], 2)

    def test_news_uses_its_own_store_and_the_period_it_covers(self):
        with patch("status.news.load", return_value=dict(end="2026-11-24T04:59:59+00:00", captured="2026-12-22T00:00:00+00:00")):
            with snapshots.database(self.root, True, news=True) as db, db:
                db.execute("INSERT INTO runs(source,payload,digest) VALUES ('alpaca-news', x'00', 'x')")
            r = self.row("News")
        self.assertEqual(r["state"], "OLD")
        self.assertTrue(r["updated"].startswith("2026-11-24"))
        self.assertEqual(self.row("News")["state"], "CHECK")

    def test_filings_age_by_days(self):
        snapshots.save(dict(schema=1, source="sec-edgar", captured="2026-12-15T14:00:00+00:00"), self.root)
        self.assertEqual(self.row("Company filings")["state"], "current")
        self.assertEqual(self.row("Company filings", NOW+timedelta(minutes=1))["state"], "OLD")

    def test_backup_state(self):
        self.assertEqual(status.report(self.root, NOW)["backup"]["state"], "NEVER")
        real = datetime.now(UTC)
        self.make(real+timedelta(seconds=5))                    # After the files were written.
        self.assertEqual(status.backups(self.root, real)["state"], "CHECK")   # Not made yet at that time.
        real += timedelta(seconds=5)
        self.assertEqual(status.backups(self.root, real)["state"], "current")
        self.assertEqual(status.backups(self.root, real+timedelta(days=8))["state"], "OLD")
        later = real.timestamp()+60
        moved = self.out.rename(self.base/"unplugged")
        away = status.backups(self.root, real)
        self.assertEqual((away["state"], away["detail"]), ("CHECK", "Not looked at. Its drive is not connected, or the folder was moved"))
        moved.rename(self.out)
        os.utime(self.root/"daily.sqlite3", (later, later))
        changed = status.backups(self.root, real)
        self.assertEqual((changed["state"], changed["detail"]), ("OLD", "1 database changed since"))
        (self.root/backup.RECEIPT).write_text("{}")
        self.assertEqual(status.backups(self.root, real)["state"], "CHECK")

    def test_paper_deadlines_in_new_zealand_time(self):
        p = status.paper(NOW)
        self.assertEqual((p["month_end"], p["state"]), ("2026-12-31", "ahead"))
        self.assertEqual(status._nz(p["ready"]), "Fri 01 Jan 2027 19:00")                # Not at 11:00. The volume of the day can still grow until midnight in New York.
        self.assertEqual(status._nz(p["deadline"]), "Tue 05 Jan 2027 03:30")
        self.assertEqual(status.paper(datetime(2027, 1, 2, tzinfo=UTC))["state"], "open now")
        deadline = datetime(2027, 1, 4, 14, 30, tzinfo=UTC)
        self.assertEqual(status.paper(deadline-timedelta(seconds=1))["month_end"], "2026-12-31")
        self.assertEqual(status.paper(deadline)["month_end"], "2027-01-29")
        self.assertEqual(status.paper(datetime(2027, 4, 20, tzinfo=UTC))["state"], "BLOCKED")
        self.assertIsNone(status.paper(datetime(2028, 12, 29, 23, tzinfo=UTC)))

    def test_offline_and_read_only(self):
        files = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        with patch("socket.socket", side_effect=AssertionError("network")):
            for form in ("text", "json"):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(status.main(["--format", form], self.root), 0)
        self.assertEqual({p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}, files)
        self.assertEqual(json.loads(out.getvalue())["schema"], "aegis.status.v1")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(status.main([], self.base/"nothing"), 0)


if __name__ == "__main__":
    unittest.main()
