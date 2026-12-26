"""Independent checks for stale reads, interrupted receipts and recovery on invented data."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import paper_account as pa


class Continuity(unittest.TestCase):
    def setUp(self):
        room = TemporaryDirectory()
        self.addCleanup(room.cleanup)
        self.folder = Path(room.name) / "book"
        self.book = pa.PaperAccount(self.folder)
        self.store = self.book.store
        self.first = self.store.receipts / "000001.txt"

    def test_stale_report_cannot_mix_two_evenings_with_one_valuation(self):
        old = pa.rehearse(self.folder, 1)
        other = pa.PaperAccount(self.folder)
        other.miss(pa.cr.after(pa.FIRST), "away")
        with self.assertRaisesRegex(ValueError, "changed since"):
            old.report()

    def test_replaced_history_of_the_same_length_cannot_receive_a_write(self):
        other = pa.PaperAccount(self.folder.parent / "other", capital=5000)
        self.store.file.write_bytes(other.store.file.read_bytes())
        self.first.write_text((other.store.receipts / self.first.name).read_text())
        with self.assertRaisesRegex(ValueError, "changed since"):
            self.book.learn(pa.roster())
        self.assertEqual(len(self.store.read()), 1)

    def test_first_record_needs_the_actual_simulated_policy_even_if_resealed(self):
        record = self.store.read()[0]
        del record["digest"]
        record["event"]["orders_enabled"] = True
        record["digest"] = pa.digest(record)
        self.store.file.write_text(pa.encode(record) + "\n")
        self.first.write_text(record["digest"])
        with self.assertRaisesRegex(ValueError, "start"):
            pa.PaperAccount(self.folder)

    def test_torn_first_line_with_a_receipt_is_preserved(self):
        original = self.store.file.read_bytes()[:-4]
        self.store.file.write_bytes(original)
        with self.assertRaisesRegex(ValueError, "already has a receipt"):
            self.store.recover()
        self.assertEqual(self.store.file.read_bytes(), original)

    def test_interruption_is_visible_before_any_further_write(self):
        book = pa.rehearse(self.folder, 1)
        with patch.object(book.store, "_keep", side_effect=OSError("power")):
            with self.assertRaises(OSError):
                book.miss(pa.cr.after(pa.FIRST), "away")
        reopened = pa.PaperAccount(self.folder)
        self.assertEqual(reopened.report().get("pending_receipt"), 4)
        self.assertEqual(reopened.report()["missed"], 1)
        reopened.miss(pa.cr.after(pa.FIRST, 2), "away")
        self.assertIsNone(reopened.report()["pending_receipt"])
        self.assertEqual(reopened.report()["late_receipts"], [4])

    def test_torn_copy_cannot_be_lost_if_the_aside_file_is_incomplete(self):
        original = self.store.file.read_bytes() + b"incomplete line"
        self.store.file.write_bytes(original)
        target = self.store.recover()
        target.write_bytes(b"incomplete")
        self.store.file.write_bytes(original)
        with self.assertRaises(ValueError):
            self.store.recover()
        self.assertEqual(self.store.file.read_bytes(), original)
