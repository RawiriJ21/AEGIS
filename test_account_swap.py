"""Review of #118: accounts exchanged at the worst moment, and receipts that the power cut short. Invented data only."""
from dataclasses import replace
from datetime import timedelta
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import paper_account as pa


def news(n):
    """The same roster, learned n seconds later. It changes nothing and is a new record."""
    return [replace(f, available=f.available+timedelta(seconds=n)) for f in pa.roster()]


class Swap(unittest.TestCase):
    def setUp(self):
        room = TemporaryDirectory()
        self.addCleanup(room.cleanup)
        self.room = Path(room.name)
        self.book, self.other = pa.PaperAccount(self.room/"mine", capital=7000), pa.PaperAccount(self.room/"other", capital=5000)

    def during(self, act):
        """The first save calculates, and `act` happens before it is written."""
        normal, left = self.book._facts, [act]

        def make(facts):
            out = normal(facts)
            if left:
                left.pop()()
            return out
        with patch.object(self.book, "_facts", make), self.assertRaisesRegex(ValueError, "changed since"):
            self.book.learn(news(1))

    def exchange(self):
        for name in ("account.jsonl", "receipts/000001.txt"):
            shutil.copy(self.other.store.folder/name, self.book.store.folder/name)

    def test_a_refused_save_does_not_move_into_the_other_account(self):
        self.during(self.exchange)
        for use in (lambda: self.book.learn(news(2)), self.book.report):
            with self.assertRaisesRegex(ValueError, "lost its history"):
                use()
        self.assertEqual(self.book.settings["capital"], 7000)
        self.assertEqual(self.book.store.file.read_bytes(), self.other.store.file.read_bytes())

    def test_a_deleted_history_is_not_replaced_by_a_new_account(self):
        def remove():
            self.book.store.file.unlink()
            (self.book.store.receipts/"000001.txt").unlink()
        self.during(remove)
        self.assertFalse(self.book.store.file.exists())

    def test_the_same_history_with_one_more_record_is_read_again(self):
        self.during(lambda: pa.PaperAccount(self.book.store.folder).learn(news(3)))
        self.assertEqual(self.book.count, 2)
        self.book.learn(news(4))
        self.assertEqual(pa.PaperAccount(self.book.store.folder).count, 3)

    def test_a_folder_exchanged_under_the_lock_leaves_the_other_account_alone(self):
        mine, other = self.book.store.folder, self.other.store.folder
        before, normal = self.other.store.file.read_bytes(), pa.Store._catch_up

        def act(store, *args):
            normal(store, *args)
            os.rename(mine, self.room/"moved")
            os.rename(other, mine)
        with patch.object(pa.Store, "_catch_up", act):
            self.book.learn(news(5))
        self.assertEqual((mine/"account.jsonl").read_bytes(), before)
        self.assertEqual(os.listdir(mine/"receipts"), ["000001.txt"])
        self.assertEqual((pa.PaperAccount(mine).count, pa.PaperAccount(self.room/"moved").count), (1, 2))
        with self.assertRaisesRegex(ValueError, "changed since"):
            self.book.learn(news(6))


class Receipts(unittest.TestCase):
    def setUp(self):
        room = TemporaryDirectory()
        self.addCleanup(room.cleanup)
        self.book = pa.PaperAccount(Path(room.name)/"book")
        self.book.learn(news(7))
        self.store = self.book.store
        self.last = self.store.receipts/"000002.txt"
        self.full = self.last.read_text()

    def test_a_receipt_cut_anywhere_is_set_aside_and_then_late(self):
        records = self.store.file.read_bytes()
        for whole in (self.full, "late "+self.full):
            for cut in (0, 1, 5, 20, len(whole)-1):
                with self.subTest(late=whole != self.full, cut=cut):
                    self.last.write_text(whole[:cut])
                    with self.assertRaisesRegex(pa.Interrupted, "receipt is cut short"):
                        pa.PaperAccount(self.store.folder)
                    self.assertEqual(self.store.recover().read_text(), whole[:cut])
                    self.assertEqual(self.store.file.read_bytes(), records)
                    self.store.read()
                    self.assertEqual((self.store.pending, self.store.late), (2, []))
        book = pa.PaperAccount(self.store.folder)
        book.learn(news(8))
        self.assertEqual(book.store.read()[-1]["number"], 3)
        self.assertEqual((book.store.pending, book.store.late), (None, [2]))

    def test_only_the_last_receipt_and_only_a_cut_one(self):
        first = self.store.receipts/"000001.txt"
        for path, text in ((self.last, "f"+self.full[:9]), (self.last, self.full+"x"), (first, first.read_text()[:9])):
            old = path.read_text()
            path.write_text(text)
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, "disagree"):
                self.store.read()
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, "Nothing to recover"):
                self.store.recover()
            self.assertEqual(path.read_text(), text)
            path.write_text(old)

    def test_a_power_cut_while_a_receipt_is_written_leaves_no_half_receipt(self):
        for step in ("fsync", "link"):
            book, normal, seen = pa.PaperAccount(self.store.folder.parent/step), getattr(os, step), []

            def fail(*args, **kwargs):
                seen.append(args)
                if len(seen) == (2 if step == "fsync" else 1):                       # The first fsync is that of the record itself.
                    raise OSError("power")
                return normal(*args, **kwargs)
            with self.subTest(step=step), patch.object(os, step, fail), self.assertRaisesRegex(OSError, "power"):
                book.learn(news(1))
            again = pa.PaperAccount(book.store.folder)
            self.assertEqual((again.count, again.store.pending), (2, 2))
            self.assertEqual(book.count, 2)                  # The open object also knows the record that was saved.

    def test_a_failure_is_named_and_not_hidden_by_the_next_one(self):
        def cut(store, inside, name, data):
            (store.receipts/name).write_bytes(data[:7])
            raise OSError("power")
        with patch.object(pa.Store, "_keep", cut), self.assertRaisesRegex(OSError, "power"):
            self.book.learn(news(10))
        with self.assertRaisesRegex(ValueError, "lost its history"):
            self.book.report()
        self.store.recover()
        self.assertEqual(json.loads(self.store.file.read_text().splitlines()[-1])["number"], 3)
        self.assertEqual(pa.PaperAccount(self.store.folder).count, 3)


if __name__ == "__main__":
    unittest.main()
