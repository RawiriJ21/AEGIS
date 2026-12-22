"""Long-horizon regressions using only generated data and temporary owner-only files."""
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from datetime import date, datetime, time, timezone
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import aegis
import archive
import feeds
import market
import sessions
import snapshots
from backtest.report import backtest
from backtest.validation import conditions, exposure
from screening import saved_bars
from test_backtest import fixture
from test_swing import sample, DAY, NOW


def record(source=None, feed="sip"):
    raw = deepcopy(source or fixture())
    raw.update(source=archive.SOURCE, feed=feed, pages=1,
               start=raw["bars"]["SPY"][0][0], end=raw["bars"]["SPY"][-1][0])
    return raw


def response(groups, token=None):
    return json.dumps(dict(bars=groups, next_page_token=token)).encode()


def api_rows(raw):
    def row(day, opening, high, low, closing, volume):
        stamp = datetime.combine(date.fromisoformat(day), time(), aegis.NY)
        return dict(t=stamp.astimezone(timezone.utc).isoformat(), o=opening/100,
                    h=high/100, l=low/100, c=closing/100, v=volume)
    return {s: [row(*r) for r in rows] for s, rows in raw["bars"].items()}


class Calendar(unittest.TestCase):
    def test_historical_counts(self):
        self.assertEqual(Counter(d.year for d in sessions.DAYS if d.year < 2026),
                         {2016: 252, 2017: 251, 2018: 251, 2019: 252,
                          2020: 253, 2021: 252, 2022: 251, 2023: 250, 2024: 252, 2025: 250})
        self.assertIn(date(2021, 12, 31), sessions.DAYS)
        self.assertNotIn(date(2022, 6, 20), sessions.DAYS)
        self.assertNotIn(date(2025, 1, 9), sessions.DAYS)
        self.assertNotIn(date(2018, 12, 5), sessions.DAYS)
        self.assertIn(date(2016, 12, 23), sessions.DAYS)

    def test_early_closes_and_cross_year_warmup(self):
        self.assertEqual(sessions.close(date(2020, 12, 24)).hour, 18)
        self.assertEqual(sessions.close(date(2023, 7, 3)).hour, 17)
        self.assertEqual(sessions.window(date(2026, 1, 5))[-3], date(2025, 12, 31))


class ArchiveImport(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.raw = record()
        self.data = api_rows(self.raw)
        self.cmd = f"history-refresh --symbols SPY,AAPL --start {self.raw['start']} --end {DAY}"
        self.paper = ("PKplaceholder", "credential-placeholder")
        prompt = patch("market.paper_credentials", return_value=self.paper)
        self.prompt = prompt.start()
        self.addCleanup(prompt.stop)
        fetch = patch("feeds.download", return_value=response(self.data))
        self.fetch = fetch.start()
        self.addCleanup(fetch.stop)

    def invoke(self, cmd, code=0):
        out = StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            ret = market.main(cmd.split(), root=self.root, now=NOW)
        self.assertEqual(ret, code, out.getvalue())
        self.assertNotIn(self.paper[1], out.getvalue())
        return out.getvalue()

    def test_paginated_import_does_not_touch_daily(self):
        token = "page+2&feed=iex"
        self.fetch.side_effect = [response({"AAPL": self.data["AAPL"][:2]}, token),
                                  response({"AAPL": self.data["AAPL"][2:], "SPY": self.data["SPY"]})]
        info = json.loads(self.invoke(self.cmd + " --format json"))
        self.assertEqual((info["archive"], info["feed"], info["pages"]), (1, "sip", 2))
        self.assertEqual(self.fetch.call_count, 2)
        host, path = self.fetch.call_args.args
        self.assertEqual(host, feeds.ALPACA_HOST)
        self.assertEqual(urlsplit(path).path, "/v2/stocks/bars")
        query = parse_qs(urlsplit(path).query)
        self.assertEqual([query[k][0] for k in ("feed", "asof", "timeframe", "adjustment", "page_token")],
                         ["sip", "-", "1Day", "raw", token])
        self.assertEqual(self.fetch.call_args.kwargs["paper"], self.paper)
        self.assertFalse((self.root / "daily.sqlite3").exists())
        data = (self.root / "history.sqlite3").read_bytes()
        self.assertNotIn(self.paper[1].encode(), data)
        self.assertNotIn(token.encode(), data)
        self.assertEqual(snapshots.load(archive.SOURCE, 1, self.root)[1]["bars"], self.raw["bars"])

    def test_iex_replay_offline_and_isolated(self):
        self.invoke(self.cmd + " --feed iex")
        self.assertIn("IEX only", self.invoke("backtest --archive 1"))
        self.assertEqual(self.fetch.call_count, 1)
        self.prompt.assert_called_once()
        self.invoke("backtest --run 1", 1)
        self.invoke("backtest --archive 1 --symbols AMD", 1)

    def test_no_archive_saved_after_page_failure(self):
        self.invoke(self.cmd)
        self.fetch.side_effect = [response(self.data, "more"), feeds.RateLimit("rate limited")]
        self.assertIn("rate limited", self.invoke(self.cmd, 1))
        self.assertEqual(snapshots.load(archive.SOURCE, None, self.root)[0], 1)

    def test_invalid_page_shapes_and_timestamps(self):
        for payload in (b'{}', b'{"bars":{},"bars":{}}', response({"X": []}),
                        response({"SPY": [dict(self.data["SPY"][0], t="2026-10-01")]}),
                        response({"SPY": [dict(self.data["SPY"][0], t="2026-10-01T12:00:00Z")]}),
                        response({"SPY": [dict(self.data["SPY"][0], v=-1)]})):
            self.fetch.return_value = payload
            self.invoke(self.cmd, 1)
        self.assertFalse(list(self.root.iterdir()))

    def test_repeated_token_and_duplicate_bar_block_import(self):
        self.fetch.return_value = response(self.data, "again")
        self.invoke(self.cmd, 1)
        self.assertEqual(self.fetch.call_count, 2)
        self.fetch.side_effect = [response({"SPY": self.data["SPY"][:1]}, "next"), response(self.data)]
        self.invoke(self.cmd, 1)
        self.assertFalse(list(self.root.iterdir()))

    def test_missing_session_is_visible_and_never_filled(self):
        del self.data["AAPL"][39]
        self.fetch.return_value = response(self.data)
        info = json.loads(self.invoke(self.cmd + " --format json", 2))
        self.assertEqual(info["coverage"]["AAPL"]["missing"], 1)
        doc = json.loads(self.invoke("backtest --archive 1 --format json", 2))
        self.assertGreater(doc["partial_sessions"], 0)
        self.assertEqual(doc["stats"]["closed"], 0)

    def test_required_coverage(self):
        for sym, idx in [("SPY", 10), ("AAPL", -1)]:
            data = deepcopy(self.data)
            del data[sym][idx]
            self.fetch.return_value = response(data)
            self.invoke(self.cmd, 1)
        self.fetch.return_value = response({"SPY": self.data["SPY"]})
        self.invoke(self.cmd, 1)
        self.assertFalse(list(self.root.iterdir()))

    def test_argument_guards_before_prompt(self):
        for cmd in ("backtest --run 4 --archive 1", "scan --archive 1", "refresh --holdout 2025-01-02",
                    "refresh --feed sip", "backtest --archive 0", "backtest --archive 1 --source alpaca-iex",
                    "backtest --archive 1 --compare-gaps latest", self.cmd+" --news latest"):
            with self.assertRaises(SystemExit):
                self.invoke(cmd)
        for names in ("AAPL", "XYZ,SPY", "SPY,SPY"):
            self.invoke(self.cmd.replace("SPY,AAPL", names), 1)
        for end in ("2026-12-21", self.raw["start"], "2019-10-01"):
            self.invoke(self.cmd.replace(str(DAY), end), 1)
        self.fetch.assert_not_called()
        self.prompt.assert_not_called()

    def test_holdout_cli_text_and_json(self):
        self.invoke(self.cmd)
        split = self.raw["bars"]["SPY"][-5][0]
        cmd = f"backtest --archive 1 --holdout {split} --compare-entries"
        text = self.invoke(cmd, 2)
        self.assertIn("IN_SAMPLE", text)
        self.assertIn("HOLDOUT", text)
        self.assertIn("Daily overlap", text)
        doc = json.loads(self.invoke(cmd + " --format json", 2))
        self.assertEqual(doc["status"], "NO_MATCH")
        self.assertEqual(len(doc["periods"]["holdout"]["reports"]), 3)
        self.assertEqual(doc["periods"]["holdout"]["reports"][0]["stats"]["closed"], 1)


class Validation(unittest.TestCase):
    def test_full_calendar_spans_years_with_bounded_indicators(self):
        raw = record(sample(count=530))
        h = archive.History(raw)
        report = backtest(1, h, NOW, "AAPL", holdout=date(2026, 1, 2))
        train, test = report["periods"].values()
        self.assertEqual(train["sessions"] + test["sessions"], 530-33)
        self.assertEqual(train["through"], "2025-12-31")
        self.assertEqual(test["first_signal_date"], "2026-01-02")
        self.assertEqual(test["rows"][-1]["outcome"], "pending")
        self.assertEqual(set(test["validation"]["groups"]["year"]), {"2026"})
        with self.assertRaises(ValueError):
            saved_bars(raw, "SPY", DAY)

    def test_holdout_changes_cannot_rewrite_training_or_resolve_pending(self):
        raw = record()
        split = date.fromisoformat(raw["bars"]["SPY"][-3][0])
        def run():
            return backtest(1, archive.History(raw), NOW, holdout=split)["periods"]
        before = run()
        self.assertEqual(before["in_sample"]["outcomes"], {"pending": 1})
        self.assertEqual(before["holdout"]["outcomes"], {"pending": 1})
        for rows in raw["bars"].values():
            for bar in rows[-3:]:
                bar[1:5] = [2*x for x in bar[1:5]]
        after = run()
        self.assertEqual(before["in_sample"], after["in_sample"])
        self.assertNotEqual(before["holdout"], after["holdout"])

    def test_reset_busy_slot_and_warm_indicators(self):
        raw = record()
        rows = raw["bars"]["AAPL"]
        rows[-3][2] = 5050
        rows[-3][3] = 4950
        rows[-2][-1] *= 3
        split = date.fromisoformat(rows[-2][0])
        result = backtest(1, archive.History(raw), NOW, holdout=split)
        train, test = result["periods"].values()
        self.assertEqual(train["rows"][0]["entry_day"], rows[-3][0])
        self.assertEqual(train["rows"][0]["outcome"], "pending")
        self.assertIsNone(train["validation"]["net_r"])
        self.assertEqual(test["rows"][0]["signal_day"], str(split))
        self.assertEqual(test["rows"][0]["outcome"], "target")

    def test_split_and_end_bounds(self):
        raw = record()
        for day in [date(2026, 12, 20), date(2026, 12, 21), date.fromisoformat(raw["bars"]["SPY"][33][0])]:
            with self.assertRaises(ValueError):
                backtest(1, archive.History(raw), NOW, holdout=day)
        with self.assertRaises(ValueError):
            backtest(1, archive.History(raw), NOW, holdout=DAY, as_of=date(2026, 12, 17))
        for rows in raw["bars"].values():
            rows.pop()
        raw["end"] = raw["bars"]["SPY"][-1][0]
        h = archive.History(raw)
        self.assertEqual(backtest(1, h, NOW)["through"], raw["end"])
        with self.assertRaises(ValueError):
            backtest(1, h, NOW, as_of=DAY)

    def test_cost_drag_and_daily_equivalence(self):
        h = archive.History(record())
        doc = backtest(1, h, NOW)
        normal = backtest(1, fixture(), NOW)
        self.assertEqual(normal["rows"], doc["rows"])
        self.assertEqual(normal["stats"], doc["stats"])
        result = doc["validation"]
        self.assertEqual((result["gross_r"], result["costs_r"], result["net_r"]), (.5, .02525, .47475))
        self.assertEqual(backtest(1, h, NOW, cost_bps=0)["validation"]["net_r"], .5)
        for group in result["groups"].values():
            self.assertEqual(sum(r["sessions"] for r in group.values()), doc["sessions"])
            self.assertEqual(sum(r["closed"] for r in group.values()), 1)

    def test_gap_and_volatility_are_as_of_signal(self):
        raw = record()
        rows = raw["bars"]["SPY"]
        for i, row in enumerate(rows[-21:]):
            row[4] = 5100 if i % 2 else 4900
        spike = date.fromisoformat(rows[-1][0])
        early = date.fromisoformat(rows[-22][0])
        def labels():
            return conditions(archive.History(raw).series["SPY"], {early: "mixed", spike: "bearish"})
        self.assertEqual(labels()[str(early)]["volatility"], "low")
        self.assertEqual(labels()[str(spike)]["volatility"], "high")
        self.assertEqual(labels()[str(spike)]["trend"], "sideways")
        rows[-1][1:5] = [8000]*4
        self.assertEqual(labels()[str(spike)]["volatility"], "unknown")
        self.assertEqual(labels()[str(early)]["volatility"], "low")

    def test_overlapping_pairs_count_once_and_use_only_pre_entry_prices(self):
        raw = record()
        for bars in raw["bars"].values():
            for i, row in enumerate(bars):
                row[4] = 5000 + i % 2 * 50
        def check():
            series = archive.History(raw).series
            history = {s: {b.session: b for b in bars} for s, bars in series.items()}
            days = [b.session for b in series["SPY"][-4:]]
            rows = [dict(symbol="SPY", entry_day=str(days[0]), exit_day=str(days[-1])),
                    dict(symbol="AAPL", entry_day=str(days[1]), exit_day=None),
                    dict(symbol="AAPL", entry_day=None, exit_day=None)]
            return exposure(rows, history, days)
        result = check()
        self.assertEqual((result["peak_positions"], result["concurrent_sessions"], result["pairs"]), (2, 3, 1))
        self.assertEqual(result["highly_correlated"], 1)
        self.assertEqual(result["highest"]["rho"], 1)
        raw["bars"]["AAPL"][-3][1:5] = [9000]*4
        self.assertEqual(result, check())
        for bar in raw["bars"]["SPY"]:
            bar[4] = 5000
        self.assertEqual(check()["unknown"], 1)

    def test_large_archive_round_trip_and_corruption_guard(self):
        raw = record(sample(tuple(feeds.UNIVERSE), count=800))
        self.assertGreater(len(json.dumps(raw)), snapshots.LIMIT)
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            num = snapshots.save(raw, root)
            self.assertEqual(snapshots.load(archive.SOURCE, num, root)[1], raw)
            with snapshots.database(root, True, history=True) as db, db:
                db.execute("UPDATE runs SET digest='bad'")
            with self.assertRaisesRegex(ValueError, "integrity"):
                snapshots.load(archive.SOURCE, num, root)

    def test_short_comparison_matches_daily_run_across_split(self):
        from test_short import bearish_snapshot
        raw = bearish_snapshot()
        split = date.fromisoformat(raw["bars"]["SPY"][-5][0])
        options = dict(direction="short", holdout=split, compare=True, valid_days=3)
        normal = backtest(1, raw, NOW, **options)
        archived = backtest(1, archive.History(record(raw)), NOW, **options)
        self.assertGreater(archived["periods"]["holdout"]["reports"][-1]["stats"]["closed"], 0)
        for key in ("in_sample", "holdout"):
            for a, b in zip(normal["periods"][key]["reports"], archived["periods"][key]["reports"]):
                for field in ("stats", "validation", "rows", "diagnostics"):
                    self.assertEqual(a[field], b[field])

    def test_later_listing_and_gap_stay_visible(self):
        raw = record()
        rows = raw["bars"]["AAPL"]
        del rows[:34]
        result = backtest(1, archive.History(raw), NOW)
        self.assertEqual(result["status"], "PARTIAL")
        self.assertEqual(result["screening"]["excluded"], result["sessions"])
        raw = record()
        raw["bars"]["AAPL"][-3][1:5] = [7000]*4
        result = backtest(1, archive.History(raw), NOW)
        self.assertEqual(result["outcomes"]["unavailable"], 1)
        self.assertEqual(result["rows"][0]["reason"], "gap_review")
        self.assertIsNone(result["validation"]["net_r"])

    def test_as_of_limits_validation_and_warmup(self):
        raw = record(sample(count=150))
        end = date.fromisoformat(raw["bars"]["SPY"][-50][0])
        raw["bars"]["AAPL"][-52][-1] *= 2
        h = archive.History(raw)
        doc = backtest(1, h, NOW, as_of=end)
        self.assertEqual(doc["through"], str(end))
        self.assertEqual(doc["stats"]["closed"], 1)
        self.assertEqual(doc["sessions"], 101 - 33)
        self.assertEqual(len(h.through("SPY", end)), 101)
        self.assertTrue(all(row["signal_day"] <= str(end) for row in doc["rows"]))
