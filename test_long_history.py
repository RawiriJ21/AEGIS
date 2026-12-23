"""Made-up return files only. No network and no real returns."""
from contextlib import redirect_stderr, redirect_stdout
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import io
from pathlib import Path
import random
from statistics import fmean
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest
from unittest.mock import patch
import zipfile

import feeds
import long_history as lh
import regimes

NOW = datetime(2026, 12, 22, tzinfo=timezone.utc)
ALL, STUDY = lh.months(lh.FACTOR_START, lh.END), lh.months(lh.START, lh.END)


def packed(text, *more):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for i, body in enumerate((text, *more)):
            z.writestr(f"file{i}.csv", body)
    return out.getvalue()


def momentum(value, last=(2026, 10)):
    def rows(shift):
        return "".join(f"{y}{m:02d}," + ",".join([" 0.10"]*9 + [f" {value((y, m))+shift:.2f}"]) + "\n"
                       for y, m in lh.months(lh.START, last))
    head = "," + ",".join(lh.GROUPS) + "\n"
    return (f"Made-up notes\nMissing data are indicated by -99.99 or -999.\n\n  {lh.TITLE}\n{head}{rows(0)}\n"
            f"  Average Equal Weighted Returns -- Monthly\n{head}{rows(50)}\n")


def factors(value, last=(2026, 10)):
    rows = "".join(f"{y}{m:02d}, {value((y, m)):.2f}, 9.00, 9.00, 0.20\n" for y, m in lh.months(lh.FACTOR_START, last))
    return f"Made-up notes\n\n,Mkt-RF,SMB,HML,RF\n{rows}\n Annual Factors: January-December\n,Mkt-RF,SMB,HML,RF\n  1927, 99.00, 9, 9, 9\n"


class LongHistory(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())) / "aegis"

    def run_cli(self, *args, files=None, code=0):
        out, err = io.StringIO(), io.StringIO()
        def serve(host, path):
            self.assertEqual(host, lh.HOST)
            return files[path.rsplit("/", 1)[1]]
        with patch("feeds.download", side_effect=serve) as get, redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(lh.main(list(args), root=self.root, now=NOW), code, err.getvalue())
        self.calls = get.call_count
        return out.getvalue(), err.getvalue()

    def files(self, top=lambda m: 1.20, market=lambda m: 0.80, **changes):
        return {lh.FILES["momentum"]: packed(momentum(top)), lh.FILES["factors"]: packed(factors(market))} | changes

    def test_known_answer_from_file_to_report(self):
        # Top 1.20%, market 0.80 + 0.20 = 1.00%. A gap of 0.20% in even years and 0.10% in odd years.
        top = lambda m: 1.20 if m[0] % 2 == 0 else 1.10
        text, _ = self.run_cli("--refresh", files=self.files(top))
        self.assertNotIn("%", text)
        self.assertEqual(self.calls, 2)
        text, _ = self.run_cli()
        self.assertEqual(self.calls, 0)
        _, high, market = lh.load(self.root)
        r = lh.analyse(high, market)
        self.assertAlmostEqual(r["full"]["mean"], (49*.0020+50*.0010)/99)
        self.assertEqual((r["full"]["blocks"], r["recent"]["blocks"], r["modern"]["blocks"]), (99, 32, 26))
        self.assertIn("Step A · PASS", text)
        self.assertIn("+1.79% a year", text)
        self.assertIn("Yearly cost that removes the full-period average · 1.79%", text)

    def test_2026_rows_are_never_stored_or_used(self):
        wild = lambda m: 90.0 if m[0] == 2026 else 1.20
        self.run_cli("--refresh", files=self.files(wild, wild))
        record, top, market = lh.load(self.root)
        self.assertEqual((max(top), max(market), record["rows"][-1][:2]), ((2025, 12), (2025, 12), [2025, 12]))
        self.assertNotIn("90.00", str(record["rows"]))
        # A broken 2026 row is not even parsed.
        broken = momentum(lambda m: 1.0).replace("202601,", "202601,bad,")
        self.assertEqual(max(lh.table(broken, lh.GROUPS, lh.START, lh.TITLE)), (2025, 12))

    def test_only_the_value_weighted_top_group_is_read(self):
        rows = lh.table(momentum(lambda m: 1.23), lh.GROUPS, lh.START, lh.TITLE)
        self.assertEqual({r["Hi PRIOR"] for r in rows.values()}, {"1.23"})
        self.assertEqual(lh.table(factors(lambda m: 0.5), lh.FACTORS, lh.FACTOR_START)[1927, 1]["Mkt-RF"], "0.50")

    def test_data_is_pinned_once_and_checksums_are_kept(self):
        files = self.files()
        self.run_cli("--refresh", files=files)
        first = lh.load(self.root)[0]
        text, _ = self.run_cli("--refresh", files=self.files(lambda m: 5.0))
        self.assertIn("Nothing was replaced", text)
        self.assertEqual((self.calls, lh.load(self.root)[0]), (0, first))
        for key, name in lh.FILES.items():
            self.assertEqual(first["files"][key]["sha256"], lh.hashlib.sha256(files[name]).hexdigest())
        folder = self.root / "long-history-v1"
        self.assertEqual((folder.stat().st_mode & 0o777, next(folder.iterdir()).stat().st_mode & 0o777), (0o700, 0o600))
        with lh.snapshots.database(folder, True) as db, db:
            db.execute("UPDATE runs SET payload=replace(payload, '1.20', '1.30')")
        self.assertIn("integrity", self.run_cli(code=1)[1])

    def test_damaged_files_save_nothing(self):
        good = momentum(lambda m: 1.0)
        bad = (good.replace("195005,", "195105,"), good.replace(lh.TITLE, "Other"), good.replace("Hi PRIOR", "High"),
               good.replace("195005, 0.10", "195005, x"), good.split("202511,")[0], good.replace("195005,", "195004,"))
        cases = [packed(b) for b in bad] + [packed(good, "second"), b"not a zip"]
        for i, raw in enumerate(cases):
            with self.subTest(case=i):
                self.run_cli("--refresh", files=self.files(**{lh.FILES["momentum"]: raw}), code=1)
                self.run_cli(code=1)
        with patch("feeds.download", side_effect=feeds.FeedError("HTTP 503")), redirect_stderr(io.StringIO()):
            self.assertEqual(lh.main(["--refresh"], root=self.root, now=NOW), 1)

    def test_missing_month_stops_the_result(self):
        gap = lambda m: -99.99 if m == (1950, 5) else 1.0
        no_rate = factors(lambda m: 0.8).replace("195005, 0.80, 9.00, 9.00, 0.20", "195005, 0.80, 9.00, 9.00, -99.99")
        for bad in (self.files(gap), self.files(market=gap), self.files(**{lh.FILES["factors"]: packed(no_rate)})):
            self.assertIn("required month is missing", self.run_cli("--refresh", files=bad, code=1)[1])
            self.assertIn("Run long_history.py --refresh first", self.run_cli(code=1)[1])
        # Corrected files can then be saved, and that first usable copy stays.
        self.assertIn("Data saved", self.run_cli("--refresh", files=self.files())[0])
        first = lh.load(self.root)[0]
        self.assertIn("Nothing was replaced", self.run_cli("--refresh", files=self.files(lambda m: 5.0))[0])
        self.assertEqual(lh.load(self.root)[0], first)
        self.run_cli()

    def test_two_refreshes_at_once_save_one_copy(self):
        files, gate = self.files(), Barrier(2)
        def serve(host, path):
            # Both writers pass the first check before either can save.
            gate.wait(timeout=10)
            return files[path.rsplit("/", 1)[1]]
        lh.snapshots.unique_id(lh.SOURCE, lh.private(self.root, True), initialize=True)
        with patch("feeds.download", side_effect=serve), ThreadPoolExecutor(2) as pool:
            saved = list(pool.map(lambda _: lh.refresh(self.root, NOW), range(2)))
        self.assertEqual(sorted(saved), [False, True])
        self.assertEqual(max(lh.load(self.root)[1]), (2025, 12))

    def test_other_sources_can_still_save_several_copies(self):
        folder = lh.private(self.root, True)
        record = dict(schema=1, source="example")
        self.assertEqual([lh.snapshots.save(record, folder) for _ in range(2)], [1, 2])
        self.assertIsNone(lh.snapshots.save_once(record, folder))
        self.assertEqual(lh.snapshots.save_once(record | dict(source="other"), folder), 3)

    def test_zero_width_range_keeps_the_decision(self):
        for top, word in ((1.00, "FAIL"), (1.20, "PASS")):
            out = io.StringIO()
            r = lh.analyse({m: top/100 for m in STUDY}, {m: 0.01 for m in ALL})
            with redirect_stdout(out):
                lh.report(dict(fetched="2026-12-22", files={}), r)
            self.assertIsNone(r["smallest"])
            self.assertIn("unavailable, the range has zero width", out.getvalue())
            self.assertIn(f"Step A · {word}", out.getvalue())

    def test_range_matches_the_shared_method_and_covers(self):
        rng = random.Random(3)
        values = {m: rng.gauss(0.002, 0.03) for m in STUDY}
        ours = lh.block_range(values)
        shared = regimes.estimate(values, {m: (m[0]-1927)*regimes.BLOCK for m in STUDY})
        for key in ("mean", "low", "high", "blocks"):
            self.assertAlmostEqual(ours[key], shared[key], places=12)
        hits = 0
        for _ in range(1000):
            # Months inside a year share a shock, so single months are not independent.
            shocks = [rng.gauss(0, 0.01) for _ in range(30)]
            r = lh.block_range({(y, m): shocks[y]+rng.gauss(0, 0.03) for y in range(30) for m in range(1, 13)})
            hits += r["low"] <= 0 <= r["high"]
        self.assertAlmostEqual(hits/1000, 0.95, delta=0.025)
        with self.assertRaises(ValueError):
            lh.block_range({m: 1 for m in STUDY[:-1]})

    def test_pass_mark_needs_both_conditions(self):
        market = {m: 0.01 for m in ALL}
        def passed(early, late, noise=0.0):
            top = {m: 0.01 + (late if m[0] >= 1994 else early) + noise*(-1)**m[0] for m in STUDY}
            return lh.analyse(top, market)["passed"]
        self.assertTrue(passed(.002, .001, .0001))
        self.assertFalse(passed(.01, -.0001, .0001))
        self.assertFalse(passed(-.002, .001, .0001))
        self.assertFalse(passed(.001, .001, .05))
        # 1994 itself is included, 1993 is not.
        top = {m: 0.012 for m in STUDY} | {(1993, m): -0.9 for m in range(1, 13)}
        self.assertAlmostEqual(lh.analyse(top, market)["recent"]["mean"], 0.002)

    def test_states_use_only_the_prior_month_end(self):
        market = {m: 0.01 for m in ALL}
        label = lh.states(market)
        self.assertEqual((min(label), set(label.values())), ((1927, 5), {"rising"}))
        crash = market | {(1950, 6): -0.5}
        after = lh.states(crash)
        self.assertEqual([after[1950, m] for m in (5, 6, 7)], ["rising", "rising", "falling"])
        for m in ALL:
            if m in label and m <= (1950, 6):
                self.assertEqual(after[m], label[m])
        self.assertEqual(set(lh.states({m: -0.01 for m in ALL}).values()), {"falling"})
        self.assertEqual(set(lh.states({m: 0.0 for m in ALL}).values()), {"mixed"})
        # Independent slow calculation on random data.
        rng = random.Random(8)
        market = {m: rng.gauss(0.002, 0.05) for m in ALL}
        got = lh.states(market)
        for i in range(10, len(ALL)):
            level = [1.0]
            for k in ALL[:i]:
                level.append(level[-1]*(1+market[k]))
            now, before = sum(level[-10:])/10, sum(level[-11:-1])/10
            want = "falling" if level[-1] < now and now < before else "rising" if level[-1] > now and now > before else "mixed"
            self.assertEqual(got[ALL[i]], want)

    def test_worst_fall_and_worst_year(self):
        k = lh.months((2000, 1), (2000, 5))
        fall = lh.worst_fall(dict(zip(k, (0.1, -0.5, 0.2, -0.5, 3.0))))
        self.assertAlmostEqual(fall["fall"], 0.5*1.2*0.5-1)
        self.assertEqual((fall["peak"], fall["low"]), ((2000, 1), (2000, 4)))
        self.assertIsNone(lh.worst_fall({k[0]: -0.2})["peak"])
        market = {m: 0.0 for m in ALL}
        top = {m: 0.001 for m in STUDY} | {(1999, m): -0.05 for m in range(1, 13)}
        year, high, base = lh.analyse(top, market)["worst_year"]
        self.assertEqual((year, base), (1999, 0.0))
        self.assertAlmostEqual(high, 0.95**12-1)

    def test_failure_wording_decades_and_costs(self):
        self.run_cli("--refresh", files=self.files(lambda m: 0.5 if m[0] % 2 else 0.6))
        text, _ = self.run_cli()
        self.assertIn("Step A · FAIL", text)
        self.assertIn("not positive before any cost", text)
        self.assertNotIn("pass mark is missed", text)
        self.assertIn("1927-1929", text)
        self.assertIn("2020-2025", text)
        market = {m: 0.0 for m in ALL}
        top = {m: 0.002+0.001*(-1)**m[0] for m in STUDY}
        r = lh.analyse(top, market)
        def after(cost):
            return lh.analyse({m: v-cost for m, v in top.items()}, market)
        self.assertAlmostEqual(after(r["removes"])["full"]["mean"], 0)
        self.assertTrue(after(r["fails_at"]*0.999)["passed"])
        self.assertFalse(after(r["fails_at"]*1.001)["passed"])
        self.assertEqual(sum(v["months"] for v in r["decades"].values()), 1188)
        self.assertEqual(sum(v["months"] for v in r["states"].values())+r["unlabelled"], 1188)
        self.assertAlmostEqual(fmean(v["edge"] for d, v in r["decades"].items() if d in range(1930, 2020, 10)), 0.002)


if __name__ == "__main__":
    unittest.main()
