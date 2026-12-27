from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
import hashlib
import importlib.util
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zipfile

import core_brakes as cb
import long_history as lh
import snapshots
import steady_brake as sb
import steady_study as st

NOW = datetime(2026, 12, 27, tzinfo=timezone.utc)
spec = importlib.util.spec_from_file_location("check", Path(__file__).parent/"examples/check-steady-brake.py")
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)


def invented(seed=1, world="mild falls"):
    """{region: rows as text} from invented markets, July 1990 to December 2025."""
    out = {}
    for name, (core, cash, market) in zip(sb.REGIONS, sb.invented(world, seed, years=35), strict=True):
        months = lh.months(st.FIRST, lh.END)
        core, cash, market = (v[-len(months):] for v in (core, cash, market))
        out[name] = [[*m, f"{c*100:.2f}" if m >= st.CORE_FIRST else None, f"{(x-b)*100:.2f}", f"{b*100:.2f}"] for m, c, b, x in zip(months, core, cash, market)]
    return out


def files(folder, regions, later="77.77", change=lambda name, text: text):
    """The six files in the form of the source, with ten months of 2026 at the end. Returns their fingerprints."""
    prints = {}
    for region, (stem, *_) in st.FILES.items():
        wide, slim = [], []
        for y, m, core, market, bill in regions[region]:
            if core is not None:
                wide.append(f"{y}{m:02},"+",".join(["  55.55"]*24+[core]))
            slim.append(f"{y}{m:02}, {market},1.00,1.00, {bill}")
        for m in range(1, 11):
            wide.append(f"2026{m:02},"+",".join([later]*25))
            slim.append(f"2026{m:02},"+",".join([later]*4))
        head = ","+",".join(st.NAMES)
        a = "\r\n".join(["Invented", "", "Average Value Weighted Returns -- Monthly", head, *wide, "", "Average Equal Weighted Returns -- Monthly", head, *[",".join([w.split(",")[0]]+["22.22"]*25) for w in wide], ""])
        b = "\r\n".join(["Invented", "", ",Mkt-RF,SMB,HML,RF", *slim, "", "Annual Factors: January-December", ",Mkt-RF,SMB,HML,RF", "1991,1,1,1,1", ""])
        found = []
        for ending, text in (("25_Portfolios_ME_Prior_12_2", a), ("3_Factors", b)):
            path = Path(folder)/f"{stem}_{ending}_CSV.zip"
            with zipfile.ZipFile(path, "w") as z:
                z.writestr(f"{stem}_{ending}.csv", change(path.name, text))
            found.append(hashlib.sha256(path.read_bytes()).hexdigest())
        prints[region] = (stem, *found)
    return prints


class Reader(unittest.TestCase):
    def setUp(self):
        room = TemporaryDirectory()
        self.addCleanup(room.cleanup)
        self.room = Path(room.name)
        self.raw = self.room/"raw"
        self.raw.mkdir()

    def test_it_takes_the_right_columns_and_months(self):
        want = invented()
        with patch.object(st, "FILES", files(self.raw, want)):
            got = st.collect(self.raw, NOW)
        self.assertEqual(got["regions"], want)
        self.assertEqual(len(got["files"]), 6)
        self.assertNotIn("55.55", str(got))

    def test_a_month_of_2026_is_neither_kept_nor_read(self):
        with patch.object(st, "FILES", files(self.raw, invented(), later="not a number")):
            got = st.collect(self.raw, NOW)
        self.assertEqual({r[-1][0] for r in got["regions"].values()}, {2025})
        self.assertNotIn("2026", str(got["regions"]))

    def test_only_the_approved_files(self):
        files(self.raw, invented())
        with self.assertRaisesRegex(ValueError, "not the approved file"):
            st.collect(self.raw, NOW)

    def test_wrong_columns_a_missing_month_and_a_missing_value_are_refused(self):
        cases = (("BIG HiPRIOR", "ME5 PRIOR5", "columns"), ("199503,", "199504,", "row|Months"))
        for old, new, words in cases:
            with patch.object(st, "FILES", files(self.raw, invented(), change=lambda n, t: t.replace(old, new) if n.startswith("Japan_25") else t)):
                with self.assertRaisesRegex(ValueError, words):
                    st.collect(self.raw, NOW)
        rows = invented()
        rows["Japan"][100][2] = "-99.99"
        with self.assertRaisesRegex(ValueError, "missing"):
            st.history(dict(regions=rows))
        rows = invented()
        del rows["Europe"][50]
        with self.assertRaisesRegex(ValueError, "months"):
            st.history(dict(regions=rows))
        with self.assertRaisesRegex(ValueError, "regions"):
            st.history(dict(regions=dict(reversed(invented().items()))))

    def test_history_is_35_years_and_the_market_starts_six_months_earlier(self):
        data = invented()
        for name, (core, cash, market) in zip(sb.REGIONS, st.history(dict(regions=data))):
            self.assertEqual((len(core), len(cash), len(market)), (420, 420, 426))
            rows = {tuple(r[:2]): r for r in data[name]}
            self.assertAlmostEqual(core[0], float(rows[1991, 1][2])/100)
            self.assertAlmostEqual(cash[-1], float(rows[2025, 12][4])/100)
            self.assertAlmostEqual(market[0], (float(rows[1990, 7][3])+float(rows[1990, 7][4]))/100)

    def test_the_whole_command_on_invented_files(self):
        root = self.room/"home"
        want = invented()
        with patch.object(st, "FILES", files(self.raw, want)), patch.object(st, "OPEN", True):
            for text in ("Saved up to", "Already saved"):
                with redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(st.main(["--save", str(self.raw)], root, NOW), 0)
                self.assertIn(text, out.getvalue())
                self.assertNotRegex(out.getvalue(), r"\d\.\d")
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(st.main(["--run"], root), 0)
        with redirect_stdout(io.StringIO()) as direct:
            x = st.study(dict(regions=want))
        self.assertEqual(out.getvalue(), direct.getvalue())
        self.assertIn(f"The steadier brake · {'PASS' if x['passed'] else 'FAIL'}", out.getvalue())
        self.assertEqual(len(x["score"]), 3)

    def test_the_lock(self):
        self.assertFalse(st.OPEN)
        with patch.object(st, "OPEN", False), patch.object(snapshots, "load", side_effect=AssertionError("opened")), patch.object(st, "collect", side_effect=AssertionError("read")):
            for args in (["--run"], ["--save", str(self.raw)]):
                with redirect_stderr(io.StringIO()) as said:
                    self.assertEqual(st.main(args, self.room), 1)
                self.assertIn("Locked", said.getvalue())


class Study(unittest.TestCase):
    def test_a_calculation_written_apart_agrees(self):
        for world in cb.WORLDS:
            regions = st.history(dict(regions=invented(3, world)))
            for costs in (1, 2, 10):
                self.assertEqual(check.compare(regions, costs), [])
        with patch.object(cb, "TURN", 0.6):
            self.assertTrue(check.compare(regions))

    def test_the_verdict_is_that_of_the_doubled_costs(self):
        rows = invented(4)
        with redirect_stdout(io.StringIO()):
            x = st.study(dict(regions=rows))
        self.assertEqual(x, sb.judge(st.history(dict(regions=rows)), 2))

    def test_both_sides_explain_the_difference(self):
        regions = st.history(dict(regions=invented(5)))
        avoided, missed = st.sides(regions)
        x = sb.judge(regions)
        self.assertAlmostEqual(avoided-missed, x["profit"]["mine"]-x["profit"]["full"], 12)
        self.assertTrue(avoided > 0 and missed > 0)


if __name__ == "__main__":
    unittest.main()
