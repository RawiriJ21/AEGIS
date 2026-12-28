"""Independent account checks. Invented balances and regular US sessions only."""
from dataclasses import replace
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import account_join as aj

A, B, C, D = (date(2025, 3, n) for n in range(3, 7))
SAT = date(2025, 3, 8)


def close(day):
    return aj.Evening(day, day, {}, (), 0, 0, 0, 0, 10000, 0, 0, 10000)


class Coverage(unittest.TestCase):
    def test_missing_on_both_sides_at_either_end(self):
        for days in ((B, C), (A, B), (B,), ()):
            rows = aj.compare(map(close, days), map(close, days), start=A, through=C)
            self.assertEqual([r["session"] for r in rows], [A, B, C])
            self.assertEqual([r["session"] for r in rows if r["state"] == "not compared"],
                             [d for d in (A, B, C) if d not in days])
            self.assertEqual(aj.verdict(rows)[0], "not compared")

    def test_one_pass_and_duplicate(self):
        self.assertEqual(aj.verdict(aj.compare(map(close, (A, B)), map(close, (A, B))))[0], "agrees")
        with self.assertRaises(ValueError):
            aj.compare(map(close, (A, A)), [close(A)])

    def test_unknown_status_never_confirms(self):
        with self.assertRaises(ValueError):
            aj.verdict([dict(state="unknown")])

    def test_bad_dates_and_out_of_window_rows_are_refused(self):
        for kwargs in (dict(start=A), dict(through=B), dict(start=B, through=A),
                       dict(start=A, through=SAT), dict(start=A, through=B)):
            with self.subTest(kwargs), self.assertRaises(ValueError):
                aj.compare([close(C)], [close(C)], **kwargs)
        with self.assertRaises(ValueError):
            aj.compare([close(SAT)], [close(SAT)])

    def test_non_sessions_are_never_expected(self):
        # Friday to Tuesday across Memorial Day.
        days = [date(2025, 5, 23), date(2025, 5, 27)]
        rows = aj.compare([], [], start=days[0], through=days[-1])
        self.assertEqual([r["session"] for r in rows], days)

    def test_no_partial_write_on_invalid_tail(self):
        with TemporaryDirectory() as root:
            path = Path(root)/"join"
            file = aj.Joint(path, "synthetic")
            file.keep([close(A)])
            before = (path/"account.jsonl").read_bytes()
            for bad in ([close(A), close(B), close(D)], [close(A), close(B), close(B)]):
                with self.assertRaisesRegex(ValueError, "in order"):
                    file.keep(bad)
                self.assertEqual((path/"account.jsonl").read_bytes(), before)
                self.assertEqual(aj.Joint(path, "synthetic").evenings, [close(A)])
            file.keep(map(close, (A, B, C)))
            self.assertEqual(len(aj.Joint(path, "synthetic").evenings), 3)

    def test_first_date_and_calendar_end(self):
        with TemporaryDirectory() as root:
            file = aj.Joint(Path(root)/"join", "synthetic")
            with self.assertRaises(ValueError):
                file.keep([close(SAT)])
            last = close(aj.sessions.DAYS[-1])
            file.keep([last])
            with self.assertRaises(ValueError):
                file.keep([last, last])


    def test_a_record_from_a_closed_day_inside_the_span_is_refused(self):
        """Without this the Saturday between two sessions would be dropped in silence, on both sides."""
        friday, monday = date(2025, 3, 7), date(2025, 3, 10)
        rows = [close(friday), close(SAT), close(monday)]
        for bounds in ({}, dict(start=friday, through=monday)):
            with self.subTest(bounds), self.assertRaisesRegex(ValueError, "regular US sessions"):
                aj.compare(rows, rows, **bounds)

    def test_an_evening_that_would_come_back_changed_is_not_saved(self):
        with TemporaryDirectory() as root:
            file = aj.Joint(Path(root)/"join", "synthetic")
            with self.assertRaisesRegex(ValueError, "stored exactly"):
                file.keep([close(A), replace(close(B), questions=["a list, not a tuple"])])
            self.assertEqual(aj.Joint(Path(root)/"join", "synthetic").evenings, [])


class Diagnostic(unittest.TestCase):
    def test_a_control_that_finds_nothing_fails_the_whole_diagnostic(self):
        """A diagnostic that cannot fail says nothing. Each guard is broken in turn."""
        import account_diagnostics as diagnostic
        from unittest.mock import patch
        real, probe = diagnostic.review, diagnostic.probe

        def blind(saved, rebuilt, **more):
            """Every comparison is read as a clean one."""
            return dict(real(saved, rebuilt, **more), verdict="agrees", account_check="passed", issues=[])

        def open_door(policy, report):
            """The guard lets every purchase through."""
            return probe(policy, dict(report, account_check="passed"))
        for name, broken in (("review", blind), ("probe", open_door)):
            with self.subTest(name), patch.object(diagnostic, name, broken):
                result = diagnostic.diagnose()
                self.assertFalse(result["passed"])
                self.assertEqual([k for k, x in result["controls"].items() if x["detected"]], [])

    def test_clean_replay_and_all_injected_faults(self):
        import account_diagnostics as diagnostic
        result = diagnostic.diagnose()
        self.assertTrue(result["passed"])
        self.assertFalse(result["orders_enabled"])
        self.assertEqual(result["comparison"]["counts"], {"agrees": 68})
        self.assertEqual(result["strategies"], ["core", "swing"])
        self.assertEqual(len(result["controls"]), 6)
        self.assertTrue(all(x["detected"] for x in result["controls"].values()))

    def test_matching_totals_and_an_earlier_open_question(self):
        import account_diagnostics as diagnostic
        saved = [replace(close(A), complete=False), replace(close(B), cash=9999, owed=1)]
        result = diagnostic.review(saved, map(close, (A, B)), start=A, through=B, pending=None)
        self.assertEqual((result["account_check"], result["worst_day"]), ("failed", str(B)))
        self.assertEqual([i["state"] for i in result["issues"]], ["open", "differs"])
        self.assertTrue(all(i["totals_agree"] for i in result["issues"]))
        self.assertEqual(result["issues"][1]["fields"], ["cash", "owed"])

    def test_probe_does_not_bypass_an_incomplete_comparison(self):
        import account_diagnostics as diagnostic
        import adaptive_risk as risk
        report = diagnostic.review([], [], start=A, through=A, pending=None)
        plan = diagnostic.probe(risk.revised("balanced"), report)
        self.assertEqual((plan["blocked"], plan["shares"], plan["unchanged"]), (True, 0, True))

    def test_diagnostic_requires_a_declared_span(self):
        import account_diagnostics as diagnostic
        with self.assertRaises(ValueError):
            diagnostic.review([close(A)], [close(A)], start=None, through=None, pending=None)

    def test_missing_receipt_blocks_until_the_saved_file_is_confirmed(self):
        import account_diagnostics as diagnostic
        from unittest.mock import patch
        with TemporaryDirectory() as root:
            path = Path(root)/"record"
            joint = aj.Joint(path, "fixture")
            with patch.object(joint.store, "_keep", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
                joint.keep([close(A)])
            reopened = aj.Joint(path, "fixture")
            report = diagnostic.review(reopened.evenings, [close(A)], start=A, through=A,
                                       pending=reopened.store.pending)
            self.assertEqual((report["verdict"], report["account_check"]), ("agrees", "unavailable"))
            self.assertEqual(report["pending_receipt"], 2)

    def test_command_status_and_json(self):
        import account_diagnostics as diagnostic
        from contextlib import redirect_stdout
        from io import StringIO
        import json
        from unittest.mock import patch
        for passed in (True, False):
            stream = StringIO()
            with patch.object(diagnostic, "diagnose", return_value={"passed": passed}), redirect_stdout(stream):
                self.assertEqual(diagnostic.main(["--demo", "--json"]), int(not passed))
            self.assertEqual(json.loads(stream.getvalue()), {"passed": passed})
