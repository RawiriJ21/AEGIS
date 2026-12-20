"""Synthetic corporate actions, private temporary archives and independent R checks."""
from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
from datetime import timedelta
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import archive
from backtest import audit
from backtest.report import backtest
import feeds
import market
import snapshots
import splits
from test_archive import record
from test_short import bearish_snapshot
from test_swing import sample, NOW


def example(new=10, old=1):
    raw = record(sample(count=100))
    for row in raw["bars"]["AAPL"][50:]:
        row[1:5] = [5000*old//new]*4
    ex = raw["bars"]["AAPL"][50][0]
    event = dict(symbol="AAPL", id="00000000-0000-0000-0000-000000000001",
                 new_rate=new, old_rate=old, ex_date=ex, process_date=raw["bars"]["AAPL"][51][0])
    return archive.History(raw), event


def page(items, token=None, group="forward_splits"):
    return json.dumps(dict(corporate_actions={group: items}, next_page_token=token)).encode()


def collect(history, *pages):
    with patch("feeds.download", side_effect=pages):
        return dict(splits.collect(1, history, NOW, ("PKfake", "unused")), run=1)


class CorporateActions(unittest.TestCase):
    def setUp(self):
        self.h, self.e = example()

    def test_forward_split_compares_on_ex_date_not_process_date(self):
        saved = collect(self.h, page([self.e]))
        doc = backtest(1, self.h, NOW)
        before = deepcopy(doc)
        audit.attach(doc, self.h, saved)
        result = doc.pop("audit")
        self.assertEqual(before, doc)
        self.assertEqual((result["gaps"], result["review_symbol_days"]), (1, 20))
        row, = result["comparisons"]
        self.assertEqual(row["day"], self.e["ex_date"])
        self.assertEqual((row["raw_pct"], row["split_basis_close"], row["residual_pct"]), (-90, 5, 0))
        self.assertEqual(row["status"], "below_review_threshold")
        self.assertEqual(doc["status"], "PARTIAL")

    def test_reverse_split_and_residual_at_boundary(self):
        h, e = example(1, 4)
        saved = collect(h, page([e], group="reverse_splits"))
        h["bars"]["AAPL"][50][1:5] = [25000]*4
        h = archive.History(h)
        result = splits.reconcile(h, "AAPL", e["ex_date"], saved["events"])
        self.assertEqual(result["status"], "large_residual")
        self.assertEqual((result["split_basis_close"], result["residual_pct"]), (200, 25))

    def test_empty_query_differs_from_not_queried(self):
        doc = backtest(1, self.h, NOW)
        audit.attach(doc, self.h)
        self.assertEqual(doc["audit"]["comparisons"][0]["status"], "splits_not_queried")
        audit.attach(doc, self.h, collect(self.h, b'{"corporate_actions":{}}'))
        self.assertEqual(doc["audit"]["comparisons"][0]["status"], "no_split_match")

    def test_no_lookahead_or_nearest_date_inference(self):
        data = collect(self.h, page([self.e]))
        before = self.h.dates["SPY"][50]
        doc = backtest(1, self.h, NOW, as_of=before)
        audit.attach(doc, self.h, data)
        self.assertNotIn(self.e["id"], json.dumps(doc))
        later = dict(self.e, ex_date=self.e["process_date"])
        doc = backtest(1, self.h, NOW)
        audit.attach(doc, self.h, collect(self.h, page([later])))
        rows = doc["audit"]["comparisons"]
        self.assertEqual(rows[0]["status"], "no_split_match")
        self.assertEqual(rows[1]["reviews"], 0)

    def test_multiple_ids_same_date_not_automatically_combined(self):
        other = dict(self.e, id=self.e["id"][:-1]+"2")
        saved = collect(self.h, page([self.e, other]))
        row = splits.reconcile(self.h, "AAPL", self.e["ex_date"], saved["events"])
        self.assertEqual(row["status"], "multiple_records")
        self.assertNotIn("residual_pct", row)

    def test_missing_prior_session(self):
        del self.h["bars"]["AAPL"][49]
        h = archive.History(self.h)
        row = splits.reconcile(h, "AAPL", self.e["ex_date"], [self.e])
        self.assertEqual(row["status"], "missing_adjacent_bars")

    def test_small_split_shown_without_gap(self):
        h, e = example(5, 4)
        doc = backtest(1, h, NOW)
        audit.attach(doc, h, collect(h, page([e])))
        self.assertEqual(doc["audit"]["gaps"], 0)
        self.assertEqual(doc["audit"]["comparisons"][0]["raw_pct"], -20)

    def test_small_split_crossing_warns_without_repricing(self):
        h = archive.History(record())
        day = h["bars"]["AAPL"][-3][0]
        event = dict(self.e, new_rate=5, old_rate=4, ex_date=day, process_date=day)
        saved = collect(h, page([event]))
        doc = backtest(1, h, NOW)
        before = deepcopy(doc["stats"])
        audit.attach(doc, h, saved)
        crossing, = doc["audit"]["ledgers"][0]["split_crossings"]
        self.assertEqual(crossing["reason"], "execution")
        self.assertEqual(before, doc["stats"])

    def test_spy_split_can_affect_other_signals(self):
        h = archive.History(record())
        day = h["bars"]["SPY"][-8][0]
        event = dict(self.e, symbol="SPY", new_rate=5, old_rate=4, ex_date=day, process_date=day)
        doc = backtest(1, h, NOW, "AAPL")
        audit.attach(doc, h, collect(h, page([event])))
        crossing, = doc["audit"]["ledgers"][0]["split_crossings"]
        self.assertEqual((crossing["reason"], crossing["split_symbol"]), ("indicator_window", "SPY"))

    def test_malformed_record_rejected(self):
        for fields in (dict(symbol="XYZ"), dict(old_rate=0), dict(new_rate=-1), dict(old_rate=100),
                       dict(new_rate=1), dict(id="invalid"), dict(process_date="2001-01-01"),
                       dict(ex_date=None), dict(ex_date="broken")):
            with self.subTest(fields=fields), self.assertRaises(feeds.FeedError):
                collect(self.h, page([dict(self.e, **fields)]))

    def test_duplicate_conflict_and_paging_loop(self):
        p = page([self.e], "next")
        for response in (p, page([dict(self.e, new_rate=11)]), b'{"corporate_actions":[]}', b'{}'):
            with self.assertRaises(feeds.FeedError):
                collect(self.h, p, response)

    def test_query_boundaries_and_deduplication(self):
        token = "secret+page&symbols=X"
        with patch("feeds.download", side_effect=[page([self.e], token), page([self.e])]) as fetch:
            data = splits.collect(1, self.h, NOW, ("PKfake", "test-credential"))
        self.assertEqual(len(data["events"]), 1)
        self.assertNotIn("test-credential", json.dumps(data))
        self.assertNotIn(token, json.dumps(data))
        host, path = fetch.call_args.args
        self.assertEqual(host, feeds.ALPACA_HOST)
        self.assertEqual(urlsplit(path).path, "/v1/corporate-actions")
        query = parse_qs(urlsplit(path).query)
        self.assertEqual(query["symbols"], ["SPY,AAPL"])
        self.assertEqual(query["types"], ["forward_split,reverse_split"])
        self.assertEqual(query["page_token"], [token])

    def test_binding_and_future_guard(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            saved = collect(self.h, page([self.e]))
            snapshots.save(saved, root)
            self.assertEqual(splits.load(root, "latest", 1, self.h, NOW)["run"], 1)
            with self.assertRaises(ValueError):
                splits.load(root, "latest", 2, self.h, NOW)
            with self.assertRaises(ValueError):
                splits.load(root, "1", 1, self.h, NOW-timedelta(seconds=1))
            self.h["feed"] = "iex"
            with self.assertRaises(ValueError):
                splits.load(root, "1", 1, self.h, NOW)


class Ledger(unittest.TestCase):
    def test_gap_stop_loses_more_than_one_before_costs(self):
        raw = record()
        bars = raw["bars"]["AAPL"]
        bars[-3][2] = 5050
        bars[-2][1:5] = [4700, 4850, 4650, 4800]
        h = archive.History(raw)
        doc = backtest(1, h, NOW)
        audit.attach(doc, h)
        ledger, = doc["audit"]["ledgers"]
        worst = ledger["worst"]
        self.assertEqual(worst["outcome"], "stop_gap")
        self.assertEqual((worst["gross_r"], worst["beyond_stop_r"], worst["costs_r"]), (-1.5, .5, .02425))
        self.assertEqual(ledger["gross_below_minus_one"], 1)

    def test_ordinary_stop_can_be_below_minus_one_after_costs(self):
        raw = record()
        raw["bars"]["AAPL"][-3][3] = 4800
        h = archive.History(raw)
        doc = backtest(1, h, NOW)
        audit.attach(doc, h)
        ledger, = doc["audit"]["ledgers"]
        self.assertEqual((ledger["gross_below_minus_one"], ledger["net_below_minus_one"]), (0, 1))
        self.assertEqual(ledger["worst"]["beyond_stop_r"], 0)

    def test_short_and_comparison_models(self):
        h = archive.History(record(bearish_snapshot()))
        doc = backtest(1, h, NOW, direction="short", compare=True, valid_days=3)
        audit.attach(doc, h)
        self.assertEqual(len(doc["audit"]["ledgers"]), 3)
        self.assertGreater(doc["audit"]["ledgers"][-1]["checked"], 0)

    def test_counts_prices_and_returns_rechecked(self):
        h = archive.History(record())
        doc = backtest(1, h, NOW)
        for where, key in [(doc["rows"][0], "net_r"), (doc["rows"][0], "entry"),
                           (doc["validation"], "costs_r"), (doc["stats"], "closed"),
                           (doc["stats"], "max_closed_drawdown_r"),
                           (doc["screening"], "filtered"), (doc["outcomes"], "pending")]:
            old = where[key]
            where[key] += 1
            with self.assertRaisesRegex(ValueError, "audit failed"):
                audit.attach(doc, h)
            where[key] = old

    def test_blocked_execution_reported(self):
        raw = record()
        raw["bars"]["AAPL"][-3][1:5] = [8000]*4
        h = archive.History(raw)
        doc = backtest(1, h, NOW)
        audit.attach(doc, h)
        ledger, = doc["audit"]["ledgers"]
        self.assertEqual(ledger["blocked"][0]["reason"], "gap_review")
        self.assertIsNone(ledger["worst"])


class ArchiveCommands(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.h, self.e = example()
        snapshots.save(self.h, self.root)
        self.db = self.root / "history.sqlite3"
        self.before = self.db.read_bytes()
        prompt = patch("market.paper_credentials", return_value=("PKfake", "hidden-credential"))
        self.prompt = prompt.start()
        self.addCleanup(prompt.stop)
        fetch = patch("feeds.download", return_value=page([self.e]))
        self.fetch = fetch.start()
        self.addCleanup(fetch.stop)

    def invoke(self, command, code=0):
        out = StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            result = market.main(command.split(), root=self.root, now=NOW)
        self.assertEqual(result, code, out.getvalue())
        self.assertNotIn("hidden-credential", out.getvalue())
        self.assertEqual(self.before, self.db.read_bytes())
        return out.getvalue()

    def test_only_explicit_refresh_connects(self):
        self.assertIn("split run 1", self.invoke("splits-refresh --archive 1"))
        self.assertIn("residual +0.00%", self.invoke("backtest --archive 1 --splits latest", 2))
        cmd = "backtest --archive 1 --holdout " + str(self.h.dates["SPY"][45]) + " --format json"
        baseline = json.loads(self.invoke(cmd, 2))
        checked = json.loads(self.invoke(cmd + " --splits 1", 2))
        train = checked["periods"]["in_sample"].pop("audit")
        self.assertEqual(train["comparisons"], [])
        test = checked["periods"]["holdout"].pop("audit")
        self.assertEqual(test["review_symbol_days"], 20)
        self.assertEqual(baseline, checked)
        self.prompt.assert_called_once()
        self.fetch.assert_called_once()
        self.assertTrue((self.root / "splits.sqlite3").exists())

    def test_audit_without_split_run(self):
        self.assertIn("splits_not_queried", self.invoke("backtest --archive 1 --audit", 2))
        self.prompt.assert_not_called()
        self.fetch.assert_not_called()

    def test_refresh_guards(self):
        for command in ("splits-refresh", "splits-refresh --archive 1 --holdout 2025-01-02",
                        "splits-refresh --archive 1 --source alpaca-iex", "splits-refresh --archive 0",
                        "backtest --archive 1 --splits 0", "backtest --run 1 --audit", "refresh --audit"):
            with self.assertRaises(SystemExit):
                self.invoke(command)
        self.invoke("splits-refresh --archive 2", 1)
        self.fetch.assert_not_called()
        self.prompt.assert_not_called()

    def test_failure_does_not_save_partial_run(self):
        self.fetch.side_effect = [page([self.e], "next"), feeds.RateLimit("rate limited")]
        self.assertIn("rate limited", self.invoke("splits-refresh --archive 1", 1))
        self.assertFalse((self.root / "splits.sqlite3").exists())
