"""Made-up SEC files only. No network, keys or snapshot folder."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zipfile

import sessions
import universe_check as u
import wide_history as wide

HEADER = "Date,Security,Ticker,McapRank,TurnRank,VolatilityRank,PriceRank,LitVol('000),TradeVolForOddLots('000)"
DAYS = [d for d in sessions.DAYS if date(2023, 1, 3) <= d <= date(2023, 3, 31)]
REAL = {"SIVB": "78486Q101", "FRC": "33616C100", "ATVI": "00507V109"}


def cusip(n, stem="1234"):
    base = f"{stem}{n:02d}10"
    return next(base + d for d in "0123456789" if u.check_digit(base + d))


def midas(extra=(), last=None, days=DAYS):
    """Three real tickers and any extra (ticker, type, volume), each traded until its last day."""
    last = {"SIVB": wide.NAMES["SIVB"].final} | (last or {})
    rows = [f"{d:%Y%m%d},{kind},{t},1,1,1,1,7,{v}" for d in days
            for t, kind, v in [*((t, "Stock", 500) for t in REAL), *extra] if d <= last.get(t, DAYS[-1])]
    return "\n".join([HEADER, *rows]) + "\n"


def fails(rows=()):
    rows = [("20230303", REAL[t], t, 10, f"{t} INC", "20.5") for t in REAL] + list(rows)
    return "\n".join(["|".join(u.FAILS_HEADER), *("|".join(map(str, r)) for r in rows), f"Trailer record count {len(rows)}",
                      f"Trailer total quantity of shares {sum(r[3] for r in rows)}"]) + "\n"


def fail(ticker, number, name="EXAMPLE CO", price="10", day="20230303"):
    return (day, number, ticker, 5, name, price)


class Universe(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))

    def zipped(self, name, *members):
        path = self.folder / name
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("README.txt", "notes")
            for i, text in enumerate(members):
                z.writestr(f"{name}{i}.txt", text)
        return str(path)

    def run_check(self, midas_text, fails_text, code, size=2, extra=()):
        out, err = StringIO(), StringIO()
        args = ["--midas", self.zipped("m.zip", midas_text), "--fails", self.zipped("f.zip", fails_text), *extra]
        before = sorted(self.folder.iterdir())
        with patch.object(u, "SIZE", size), patch("feeds.download") as get, redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(u.main(args), code, out.getvalue()+err.getvalue())
        get.assert_not_called()
        self.assertEqual(sorted(self.folder.iterdir()), before)
        return out.getvalue(), err.getvalue()

    def study(self, midas_text, fails_text):
        return u.study(u.read_midas(midas_text)[0], u.read_fails(fails_text))

    def test_fully_identified_files_are_ready(self):
        text, _ = self.run_check(midas(), fails(), 0)
        self.assertEqual(text.count("PASS ·"), 3)
        self.assertIn("matched 3 (100.0%)", text)

    def test_missing_fail_record_is_unknown_and_blocks(self):
        text, _ = self.run_check(midas([("QUIET", "Stock", 1)]), fails(), 2)
        self.assertIn("unknown 1 (25.0%) · QUIET", text)
        self.assertIn("OPEN · No unresolved identity", text)
        self.assertIn("could still change it · 1 of 4", text)
        self.assertIn("never treated as absent or dropped", text)

    def test_ambiguous_identities_are_never_resolved(self):
        a, b, c, d = map(cusip, range(4))
        tickers = {"TWO", "SHARE", "BADC", "BRK.B", "NEWCO", "GOOD"}
        rows = u.read_fails(fails([fail("TWO", a), fail("TWO", b, day="20230306"), fail("SHARE", c), fail("OTHER", c),
                                   fail("BADC", "123456789"), fail("BRKB", d), fail("NEWCO", cusip(5)),
                                   fail("NEWCOXXXX", cusip(6)), fail("GOOD", cusip(7))]))
        self.assertEqual(u.identify(tickers, rows), {"TWO": "several CUSIPs", "SHARE": "shared CUSIP", "BADC": "bad CUSIP",
                                                     "BRK.B": "spelling", "NEWCO": "several CUSIPs", "GOOD": "matched"})

    def test_placeholder_marker_is_exactly_four_letters(self):
        # Real case: VXXXXXX belongs to VXX. Visa (V) must not inherit it.
        a, b, c = map(cusip, range(3))
        rows = u.read_fails(fails([fail("V", a), fail("VXX", b), fail("VXXXXXX", c)]))
        self.assertEqual(u.identify({"V", "VXX"}, rows), {"V": "matched", "VXX": "several CUSIPs"})

    def test_later_facts_cannot_change_an_earlier_cutoff(self):
        cutoff = date(2023, 3, 6)
        base = midas([("OLD", "Stock", 9)]), [fail("OLD", cusip(1))]
        later = (base[0].replace("20230307,Stock,OLD", "20230307,ETF,OLD").replace("20230310,Stock,OLD,1,1,1,1,7,9", "20230310,Stock,NEW,1,1,1,1,7,900"),
                 base[1] + [fail("OLD", cusip(2), day="20230308"), fail("NEW", cusip(3), day="20230308")])
        def result(pair, at):
            m, f = u.read_midas(pair[0])[0], u.read_fails(fails(pair[1]))
            return u.study(*(u.dated_by(m, f, at) if at else (m, f)))
        self.assertEqual(result(base, cutoff), result(later, cutoff))
        self.assertNotEqual(result(base, None), result(later, None))
        self.assertEqual(result(base, cutoff)["window"][-1], cutoff)
        self.assertEqual(result(base, date(2023, 3, 3))["fail_days"], [date(2023, 3, 3)])
        text, _ = self.run_check(base[0], fails(base[1]), 0, extra=("--cutoff", "2023-03-06"))
        self.assertIn("Only facts dated by 2023-03-06 are used", text)
        self.run_check(base[0], fails(base[1]), 1, extra=("--cutoff", "2023-03-01"))

    def test_check_digits_match_published_cusips(self):
        for number in (*REAL.values(), "037833100", "594918104", "78462F103", "G54950103"):
            self.assertTrue(u.check_digit(number), number)
            self.assertFalse(u.check_digit(number[:-1] + str((int(number[-1])+1) % 10)))
        for number in ("", "12345678", "0378331000", "03783310a"):
            self.assertFalse(u.check_digit(number))

    def test_only_a_proven_limit_below_the_cutoff_clears_a_name(self):
        values = dict(a=100, b=90, c=80)
        self.assertEqual(u.can_change(values, dict(x=None, y=89.9, z=90, w=500), size=2), ["w", "x", "z"])
        self.assertEqual(u.can_change(values, {}, size=2), [])
        self.assertEqual(u.can_change(values, dict(y=1), size=4), ["y"])
        for bad in (dict(a=1), ):
            with self.assertRaises(ValueError):
                u.can_change(values, bad, size=2)

    def test_matched_name_without_a_price_still_blocks(self):
        r = self.study(midas([("NOPX", "Stock", 9)]), fails([fail("NOPX", cusip(1), price=".")]))
        self.assertEqual((r["status"]["NOPX"], r["no_price"]), ("matched", 1))
        self.assertIn("NOPX", r["blockers"])

    def test_known_names_catch_late_rows_wrong_type_and_gaps(self):
        late = midas(last={"SIVB": date(2023, 3, 13)})
        text, _ = self.run_check(late, fails(), 2)
        self.assertIn("OPEN · SIVB, FRC and ATVI", text)
        k = self.study(late, fails())["known"]["SIVB"]
        self.assertEqual(k["after"], [date(2023, 3, 10), date(2023, 3, 13)])
        self.assertEqual(k["quiet"], [])
        self.run_check(midas().replace("20230215,Stock,FRC", "20230215,Stock,FRCX"), fails([fail("FRCX", cusip(9))]), 2)
        self.run_check(midas().replace("Stock,ATVI", "ETF,ATVI"), fails(), 2)
        self.assertEqual(self.study(midas(), fails())["known"]["SIVB"]["cusips"], ["78486Q101"])

    def test_zero_volume_rows_after_a_halt_are_shown_but_do_not_extend_trading(self):
        # The real file lists SIVB on 10 and 13 March 2023 with orders but no trades.
        extra = "20230310,Stock,SIVB,1,1,1,1,0.0,0.0\n20230313,Stock,SIVB,,,1,,0.0,0.0\n"
        text, _ = self.run_check(midas()+extra, fails(), 0)
        self.assertIn("listed without trades after the final date 2023-03-10, 2023-03-13", text)
        k = self.study(midas()+extra, fails())["known"]["SIVB"]
        self.assertEqual((k["traded"], k["listed"], k["after"]), (date(2023, 3, 9), date(2023, 3, 13), []))
        quiet = midas().replace("20230215,Stock,FRC,1,1,1,1,7,500", "20230215,Stock,FRC,1,1,1,1,7,0")
        self.assertEqual(self.study(quiet, fails())["known"]["FRC"]["missing"], [date(2023, 2, 15)])

    def test_listed_but_untraded_stock_is_not_active(self):
        r = self.study(midas([("SHELL", "Stock", 0)]), fails())
        self.assertNotIn("SHELL", r["active"])
        self.assertEqual(r["quiet_rows"], len(DAYS))

    def test_repeated_rows_are_reported_only_when_they_agree(self):
        text, _ = self.run_check(midas()+"20230103,Stock,FRC,,,2,,7,500\n", fails(), 0)
        self.assertIn("same type and volume 1 · FRC 2023-01-03", text)

    def test_stale_list_and_record_reach(self):
        text = midas([("OLD", "Stock", 900), ("NEW", "Stock", 0)], last={"OLD": date(2023, 2, 1)}).replace(
            "20230331,Stock,NEW,1,1,1,1,7,0", "20230331,Stock,NEW,1,1,1,1,7,900")
        s = u.staleness(u.read_midas(text)[0], DAYS, size=1)
        self.assertEqual(s, dict(start=4, gone=2, new=1, top_gone=["OLD"], top_new=["NEW"]))
        rows = u.read_fails(fails([fail("NEW", cusip(1), day="20230306"), fail("ETFX", cusip(2), day="20230306")]))
        self.assertEqual(u.reach({"NEW", "FRC"}, rows, [date(2023, 3, 3), date(2023, 3, 6)]), [1, 2])

    def test_late_starts_early_ends_and_skips_are_separate(self):
        text = midas([("OLD", "Stock", 1), ("GAP", "Stock", 1)], last={"OLD": date(2023, 2, 1)})
        text = text.replace("20230208,Stock,GAP", "20230208,Stock,NEW")
        r = self.study(text, fails())
        self.assertEqual((r["late"], r["early"], r["gaps"]), (["NEW"], ["NEW", "OLD", "SIVB"], ["GAP"]))
        self.assertEqual(r["missing_sessions"], [])
        r = self.study(midas(days=[d for d in DAYS if d != date(2023, 2, 8)]), fails())
        self.assertEqual(r["missing_sessions"], [date(2023, 2, 8)])

    def test_etfs_are_excluded_and_name_hints_do_not_decide(self):
        r = self.study(midas([("SPY", "ETF", 9), ("ADRX", "Stock", 9)]), fails([fail("ADRX", cusip(3), "FOREIGN CO SPONSORED ADR")]))
        self.assertNotIn("SPY", r["active"])
        self.assertIn("ADRX", r["active"])
        self.assertEqual(r["examples"]["depositary receipt"], ["ADRX"])

    def test_late_and_invalid_bars_are_kept_aside(self):
        final, halted = wide.NAMES["ATVI"].final, date(2023, 10, 13)
        bad = wide.Invalid(("94.42",)*4 + ("0", "0"), ("volume is zero",))
        rows = {date(2023, 10, 11): bad, final: "bar", halted: bad, date(2024, 1, 2): "reused"}
        usable, held = u.split_bars(rows, final)
        self.assertEqual(usable, {final: "bar"})
        self.assertEqual(held, {d: b for d, b in rows.items() if d != final})
        self.assertEqual(len(usable)+len(held), len(rows))

    def test_damaged_or_2026_files_fail_closed(self):
        good_m, good_f = midas(), fails()
        cases = ((good_m.replace("Ticker", "Symbol", 1), good_f), (HEADER + "\n", good_f),
                 (good_m + "20230103,Stock,FRC,1,1,1,1,5,9\n", good_f), (good_m + "20230103,Stock,FRC,1\n", good_f),
                 (good_m + "20230103,Stock,ABC,1,1,1,1,5,\n", good_f),
                 (good_m + "20260102,Stock,FRC,1,1,1,1,5,9\n", good_f), (good_m + "20230107,Stock,FRC,1,1,1,1,5,9\n", good_f),
                 (good_m + "20230103,Bond,ABC,1,1,1,1,5,9\n", good_f), (good_m, good_f.replace("count 3", "count 4")),
                 (good_m, good_f.replace("shares 30", "shares 31")), (good_m, "\n".join(good_f.splitlines()[:-1])),
                 (good_m, fails([fail("AAA", cusip(1)), fail("AAA", cusip(1))])),
                 (good_m, good_f.replace("20230303", "20230703")), (good_m, good_f.replace("20230303", "20260303")))
        for i, (m, f) in enumerate(cases):
            with self.subTest(case=i):
                out, err = self.run_check(m, f, 1)
                self.assertEqual(out, "")
                self.assertIn("Nothing was saved", err)

    def test_zip_rules_and_hostile_text(self):
        two = self.zipped("two.zip", "a", "b")
        plain = self.folder / "plain.zip"
        plain.write_text("not a zip")
        for path in (two, str(plain), str(self.folder / "absent.zip")):
            with self.assertRaises(u.FileProblem):
                u.read_member(path)
        with patch.object(u, "MAX_MEMBER", 3), self.assertRaises(u.FileProblem):
            u.read_member(self.zipped("big.zip", "four"))
        self.assertEqual(u.safe("\x1b[31mBAD"), "??31mBAD")
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as stop:
            u.main([])
        self.assertEqual(stop.exception.code, 1)


if __name__ == "__main__":
    unittest.main()
