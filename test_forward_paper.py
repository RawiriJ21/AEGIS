"""Forward ledger invariants, using fictional listings only."""
from contextlib import redirect_stdout
from datetime import date, timedelta
from io import StringIO
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import forward_paper as fp

DAY = fp.FIRST
NEXT = date(2027, 1, 29)
WINDOW = fp.schedule(DAY)
READY, OPEN = WINDOW["ready"], WINDOW["opening"]


class Paper(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))/"test"
        self.db = self.enterContext(fp.journal(self.root))

    def freeze(self, rows=None, now=READY, captured=READY):
        return fp.freeze(self.db, DAY, fp.fixtures(DAY) if rows is None else rows,
                         source="fiction", captured=captured, now=now)

    def opens(self):
        return {k: 10_000_000 for k in fp.read(self.db, DAY, "decision")[0]["ranking"]}

    def execute(self, prices, when=OPEN):
        return fp.execute(self.db, DAY, prices, observed=when, source="fiction")

    def test_schedule_offsets_and_april(self):
        self.assertEqual((str(WINDOW["start"]), str(WINDOW["end"])), ("2025-12-30", "2026-12-01"))
        self.assertEqual(READY.astimezone(fp.NZ).isoformat(), "2027-01-01T11:00:00+13:00")
        self.assertEqual(OPEN.astimezone(fp.NZ).isoformat(), "2027-01-05T03:30:00+13:00")
        self.assertFalse(fp.protected(WINDOW))
        w = fp.schedule(date(2027, 4, 30))
        self.assertTrue(fp.protected(w))
        with self.assertRaisesRegex(ValueError, "Protected"):
            fp.freeze(self.db, w["decision"], None, source="fiction", captured=w["ready"], now=w["ready"])
        for d in (date(2026, 12, 30), date(2026, 11, 30), date(2028, 12, 29)):
            with self.assertRaises(ValueError):
                fp.schedule(d)

    def test_pre_open_only(self):
        tick = timedelta(microseconds=1)
        for captured, now in ((READY-tick, READY), (READY+tick, READY), (READY, OPEN),
                              (READY, READY.replace(tzinfo=None))):
            with self.assertRaises(ValueError):
                self.freeze(now=now, captured=captured)
        self.freeze(now=OPEN-tick)

    def test_exact_ranking_and_liquidity_first(self):
        rows = fp.fixtures(DAY)
        for row in rows:
            row["adjusted"][str(WINDOW["end"])] = 20_000_000
        rows[0]["adjusted"][str(WINDOW["end"])] = 90_000_000
        rows[-1]["raw"][str(DAY)] = [4_999_999, 9_000_000]
        rows[-2]["raw"][str(DAY)] = [5_000_000, 1_000_000]
        rows[-2]["adjusted"][str(WINDOW["end"])] += 1
        rows.reverse()
        self.freeze(rows)
        plan, _ = fp.read(self.db, DAY, "decision")
        self.assertEqual(plan["exclusions"]["ID0000"], "outside liquid 500")
        self.assertEqual(plan["exclusions"]["ID0504"], "close below $5")
        self.assertEqual(plan["ranking"][:3], ["ID0503", "ID0004", "ID0005"])
        self.assertEqual(plan["ranking"][:100], plan["targets"]["momentum"])
        self.assertEqual(plan["ranking"], plan["targets"]["benchmark"])
        self.assertEqual(len(plan["ranking"]), 500)

    def test_missing_unexpected_and_duplicate_data_stop(self):
        for change in (lambda r: r["raw"].pop(str(DAY)),
                       lambda r: r["raw"].update({str(DAY): [10, False]}),
                       lambda r: r["adjusted"].update({"2027-01-04": 99}),
                       lambda r: r.update(id="ID0001"),
                       lambda r: r.update(symbol="SIM0001")):
            rows = fp.fixtures(DAY)
            change(rows[0])
            with self.assertRaises(ValueError):
                self.freeze(rows)
        with self.assertRaisesRegex(ValueError, "500"):
            self.freeze(fp.fixtures(DAY)[:499])
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM journal").fetchone(), (0,))

    def test_pinned_across_connections_and_tampering_detected(self):
        digest = self.freeze()
        with fp.journal(self.root) as other:
            with self.assertRaises(sqlite3.IntegrityError):
                fp.freeze(other, DAY, fp.fixtures(DAY), source="other", captured=READY, now=READY)
            self.assertEqual(fp.read(other, DAY, "decision")[1], digest)
        self.assertEqual((self.root/"daily.sqlite3").stat().st_mode & 0o777, 0o600)
        self.db.execute("UPDATE journal SET payload='{}'")
        with self.assertRaisesRegex(ValueError, "integrity"):
            fp.read(self.db, DAY, "decision")

    def test_no_execution_without_decision_or_with_missing_open(self):
        with self.assertRaisesRegex(ValueError, "No frozen"):
            self.execute({})
        self.freeze()
        prices = self.opens()
        for when in (OPEN-timedelta(seconds=1), OPEN+timedelta(days=1)):
            with self.assertRaisesRegex(ValueError, "window"):
                self.execute(prices, when)
        bad = prices.copy()
        key, _ = bad.popitem()
        for p in (bad, {**bad, key: 0}, {**prices, "EXTRA": 5}):
            with self.assertRaisesRegex(ValueError, "Withhold"):
                self.execute(p)
        self.execute(prices)
        with self.assertRaises(sqlite3.IntegrityError):
            self.execute(prices)

    def test_first_trade_fees_both_books(self):
        digest = self.freeze()
        self.execute(self.opens())
        data, _ = fp.read(self.db, DAY, "execution")
        self.assertEqual(data["decision"], digest)
        for name, n in fp.BOOKS.items():
            for mult in (1, 2):
                b = data["books"][f"{name}.{mult}x"]
                self.assertAlmostEqual(b["nav"], 1/(1+mult*.0005))
                self.assertAlmostEqual(n*b["unit"] + b["fees"], 1)
                self.assertEqual(b["funding"], 0)

    def test_no_month_skipped_and_old_names_need_an_exit(self):
        w = fp.schedule(NEXT)
        rows = fp.fixtures(NEXT)
        rows[-1].update(id="NEW", symbol="NEW")
        def next_plan():
            return fp.freeze(self.db, NEXT, rows, source="fiction", captured=w["ready"], now=w["ready"])
        with self.assertRaisesRegex(ValueError, "No frozen"):
            next_plan()
        self.freeze()
        prices = self.opens()
        digest = self.execute(prices)
        next_plan()
        prices["NEW"] = prices.pop("ID0504")
        with self.assertRaisesRegex(ValueError, "Withhold"):
            fp.execute(self.db, NEXT, prices, observed=w["opening"], source="fixture")
        prices["ID0504"] = 20_000_000
        fp.execute(self.db, NEXT, prices, observed=w["opening"], source="fixture")
        record, _ = fp.read(self.db, NEXT, "execution")
        self.assertEqual(record["prior"], digest)
        book = record["books"]["benchmark.1x"]
        self.assertAlmostEqual(book["funding"], .05*28/365/1.0005)
        self.assertAlmostEqual(book["nav"]+book["fees"]+book["funding"], 1.002/1.0005)

    def test_only_actual_trades_cost_money(self):
        b = fp.rebalance({"A": .5, "B": .5}, ["A", "B"], 5, 0)
        self.assertAlmostEqual(b["fees"], 0)
        b = fp.rebalance({"A": 1}, ["B"], 5, 0)
        self.assertAlmostEqual(b["nav"], .9995/1.0005)
        self.assertAlmostEqual(b["traded"], 1+b["nav"])
        with self.assertRaises(ValueError):
            fp.rebalance({"A": .01}, ["A"], 5, .02)

    def test_cli_offline(self):
        for option in ("--demo", "--schedule"):
            out = StringIO()
            with patch("socket.socket", side_effect=AssertionError), redirect_stdout(out):
                fp.main([option, "--json"])
            result = json.loads(out.getvalue())
            if option == "--demo":
                self.assertTrue(result["synthetic"])
                self.assertFalse(result["saved"])
                self.assertEqual(len(result["results"]), 2)
            else:
                self.assertEqual(len(result["rows"]), 12)
                self.assertIn("BLOCKED", result["rows"][4][-1])
