"""Generated SEC responses and isolated private archives. No network or real identity."""
from contextlib import redirect_stdout, redirect_stderr
from datetime import datetime
import io
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch, call

import feeds
import market
import sec
import sec_context
import snapshots
from test_market import NOW
from test_research import gap_run
from test_news import page, story


CONTACT = "tester@example.org"
REFRESH = "sec-refresh --symbols NVDA"
SCAN = "scan --run 1 --as-of 2026-11-30 --symbols NVDA"
Q = "0000000001-26-000001"
EVENT = "0000000001-26-000002"
AMEND = "0000000001-26-000003"


def recent(symbol="NVDA"):
    rows = [
        ["10-Q/A", AMEND, "2026-11-27", "2026-09-30", "2026-11-27T18:00:01Z", ""],
        ["8-K", EVENT, "2026-11-23", "2026-11-20", "2026-11-23T14:30:00Z", "5.02,9.01"],
        ["10-Q", Q, "2026-10-29", "2026-09-30", "2026-10-29T20:01:00Z", ""],
        ["4", "0000000001-26-000004", "2026-03-01", "", "2026-03-01T12:00:00Z", ""],
    ]
    cols = {k: list(v) for k, v in zip(sec.COLUMNS, zip(*rows))}
    return dict(cik=f"{sec.CIKS[symbol]:010d}", tickers=[symbol], filings=dict(recent=cols))


def fact(value, **extra):
    row = dict(start="2026-07-01", end="2026-09-30", val=value, accn=Q,
               form="10-Q", filed="2026-10-29", fp="Q3", fy=2026)
    return dict(row, **extra)


def prior(value):
    return fact(value, start="2025-07-01", end="2025-09-30")


def facts(symbol="NVDA"):
    sales = [fact(120), prior(100), fact(300, start="2026-01-01"),
             fact(130, accn=AMEND, form="10-Q/A", filed="2026-11-27")]
    tags = dict(Revenues=dict(units=dict(USD=sales, CAD=[fact(9000)])),
                OperatingIncomeLoss=dict(units=dict(USD=[fact(36), prior(20)])),
                NetIncomeLoss=dict(units=dict(USD=[fact(18), prior(-10)])))
    return dict(cik=sec.CIKS[symbol], facts={"us-gaap": tags})


def raw(obj):
    return json.dumps(obj).encode()


def collect(sub=None, financial=None):
    with patch("feeds.download", side_effect=[raw(sub or recent()), raw(financial or facts())]):
        return dict(sec.collect(["NVDA"], CONTACT, now=NOW, pause=lambda _: None), run=1)


def at(saved, cutoff="2026-11-23T14:30:00+00:00"):
    return sec_context.lookup(saved, "NVDA", datetime.fromisoformat(cutoff))


class SecFacts(unittest.TestCase):
    def test_usd_quarter_only_and_same_filing_prior(self):
        report = at(collect())["financial"]
        revenue = report["metrics"]["revenue"]
        self.assertEqual((revenue["value"], revenue["prior_value"], revenue["yoy_pct"]), (120, 100, 20))
        self.assertEqual(report["operating_margin"], dict(pct=30, prior_pct=20, change_pp=10))
        self.assertNotIn("yoy_pct", report["metrics"]["net_income"])
        self.assertEqual(report["url"], f"https://www.sec.gov/Archives/edgar/data/1045810/{Q.replace('-', '')}/{Q}-index.htm")

    def test_amendment_only_after_acceptance_and_no_mixing(self):
        saved = collect()
        original = at(saved, "2026-11-27T18:00:00+00:00")["financial"]
        amended = at(saved, "2026-11-27T18:00:01+00:00")["financial"]
        self.assertEqual((original["accession"], amended["accession"]), (Q, AMEND))
        self.assertEqual(amended["metrics"]["revenue"]["value"], 130)
        self.assertNotIn("operating_income", amended["metrics"])
        self.assertIsNone(amended["operating_margin"])
        self.assertEqual(at(saved)["financial"], original)

    def test_no_backdating_report_period_or_filing_date(self):
        self.assertIsNone(at(collect(), "2026-10-29T20:00:00+00:00")["financial"])

    def test_late_amendment_to_old_period(self):
        sub = recent()
        sub["filings"]["recent"]["reportDate"][0] = "2026-06-30"
        self.assertEqual(at(collect(sub), NOW.isoformat())["financial"]["accession"], Q)

    def test_no_false_growth_when_prior_is_other_accession(self):
        data = facts()
        sales = data["facts"]["us-gaap"]["Revenues"]["units"]["USD"]
        sales[1]["accn"] = AMEND
        self.assertNotIn("prior_value", at(collect(financial=data))["financial"]["metrics"]["revenue"])

    def test_mixed_periods_do_not_create_margin(self):
        data = facts()
        data["facts"]["us-gaap"]["OperatingIncomeLoss"]["units"]["USD"][0]["start"] = "2026-07-03"
        self.assertIsNone(at(collect(financial=data))["financial"]["operating_margin"])

    def test_duplicate_conflicts_and_wrong_units(self):
        data = facts()
        tags = data["facts"]["us-gaap"]
        tags["Revenues"]["units"]["USD"].append(fact(121))
        del tags["OperatingIncomeLoss"]["units"]["USD"]
        self.assertEqual(set(at(collect(financial=data))["financial"]["metrics"]), {"net_income"})

    def test_annual_period_not_final_quarter(self):
        sub, data = recent(), facts()
        sub["filings"]["recent"]["form"][2] = "10-K"
        rows = [fact(1000, form="10-K", start="2025-10-01"), fact(300, form="10-K")]
        data["facts"]["us-gaap"]["Revenues"]["units"]["USD"] = rows
        self.assertEqual(at(collect(sub, data))["financial"]["metrics"]["revenue"]["value"], 1000)

    def test_malformed_or_mismatched_metadata_fails_closed(self):
        for key, value in [("accessionNumber", "unsafe/path"), ("items", "5.02\x1b"),
                           ("acceptanceDateTime", "2026-11-23T12:00:00"), ("filingDate", "bad")]:
            sub = recent()
            sub["filings"]["recent"][key][1] = value
            with self.subTest(field=key), self.assertRaises(feeds.FeedError):
                collect(sub)
        bad = recent()
        bad["filings"]["recent"]["form"].pop()
        for sub, data in [(bad, facts()), (recent("AMD"), facts()), (recent(), facts("AMD")),
                          (dict(recent(), tickers=["AMD"]), facts())]:
            with self.assertRaises(feeds.FeedError):
                collect(sub, data)

    def test_capture_date_and_missing_coverage(self):
        saved = collect()
        self.assertEqual(at(saved, "2026-12-21T21:00:00+00:00")["coverage"], "snapshot_ends_early")
        self.assertEqual(sec_context.lookup(saved, "QQQ", NOW)["coverage"], "unsupported")
        self.assertEqual(sec_context.lookup(saved, "AMD", NOW)["coverage"], "outside_run")
        self.assertEqual(at(saved)["timing"], "retrospective")


class SecCommands(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "aegis"
        env = patch.dict(os.environ, SSLKEYLOGFILE="")
        env.start()
        self.addCleanup(env.stop)

    def cli(self, command, email=CONTACT, tty=True):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out), patch("market.sys.stdin.isatty", return_value=tty), patch(
                "market.getpass.getpass", return_value=email):
            code = market.main(command.split(), root=self.root, now=NOW)
        self.assertNotIn(CONTACT, out.getvalue())
        return code, out.getvalue()

    def cache(self):
        result = collect()
        del result["run"]
        snapshots.save(result, self.root)
        snapshots.save(gap_run(), self.root)

    @patch("feeds.http.client.HTTPSConnection")
    def test_fixed_https_and_no_identity_at_rest(self, https):
        conn = https.return_value
        resp = conn.getresponse.return_value
        resp.status, resp.length = 200, 0
        resp.getheader.return_value = "identity"
        resp.read.side_effect = [raw(recent()), raw(facts())]
        code, output = self.cli(REFRESH + " --format json")
        self.assertEqual(code, 0, output)
        self.assertEqual(json.loads(output)["counts"], {"NVDA": 3})
        self.assertEqual(https.call_count, 2)
        for request, endpoint in zip(conn.request.call_args_list, ("submissions", "api/xbrl/companyfacts")):
            self.assertEqual(request.args, ("GET", f"/{endpoint}/CIK0001045810.json"))
            headers = request.kwargs["headers"]
            self.assertIn(CONTACT, headers["User-Agent"])
            self.assertNotIn("APCA-API-KEY-ID", headers)
        self.assertTrue(all(c.args == ("data.sec.gov",) for c in https.call_args_list))
        cache = self.root / "sec.sqlite3"
        self.assertFalse(cache.stat().st_mode & 0o077)
        self.assertNotIn(CONTACT.encode(), cache.read_bytes())
        self.assertFalse((self.root / "daily.sqlite3").exists())

    @patch("feeds.http.client.HTTPSConnection")
    def test_contact_cannot_be_redirected_or_combined_with_paper(self, https):
        path = "/submissions/CIK0001045810.json"
        for host, target, paper in [(feeds.ALPACA_HOST, path, None), (feeds.SEC_HOST, "/other", None),
                                    (feeds.SEC_HOST, path, ("fake", "fake"))]:
            with self.assertRaises(feeds.ProviderUnavailable):
                feeds.download(host, target, sec_contact=CONTACT, paper=paper)
        https.assert_not_called()
        resp = https.return_value.getresponse.return_value
        resp.status = 302
        self.assertEqual(self.cli(REFRESH)[0], 1)
        self.assertEqual(https.call_count, 1)
        resp.read.assert_not_called()

    @patch("feeds.download")
    def test_offline_guards(self, download):
        for cmd in ("sec-refresh", "sec-refresh --symbols QQQ", "sec-refresh --symbols AMD,amd"):
            self.assertEqual(self.cli(cmd)[0], 1)
        for cmd in ("refresh --sec 1", REFRESH+" --run 1", "scan --sec 0", "filings", "filings --sec 1 --news 1"):
            with self.assertRaises(SystemExit):
                self.cli(cmd)
        for email in ("not-an-email", CONTACT+"\r\nOther: x"):
            self.assertEqual(self.cli(REFRESH, email)[0], 1)
        self.assertEqual(self.cli(REFRESH, tty=False)[0], 1)
        with patch.dict(os.environ, SSLKEYLOGFILE="unsafe"):
            self.assertEqual(self.cli(REFRESH)[0], 1)
        download.assert_not_called()

    def test_rate_limit_does_not_publish_partial_run(self):
        self.cache()
        with patch("feeds.download", side_effect=[raw(recent()), feeds.RateLimit("rate limited")]):
            code, output = self.cli(REFRESH)
        self.assertEqual(code, 1)
        self.assertIn("No run saved", output)
        self.assertEqual(sec.load(self.root, "latest", NOW)["run"], 1)

    def test_two_issuers_and_spacing(self):
        with patch("feeds.download", side_effect=[raw(recent()), raw(facts()), raw(recent("AMD")),
                                                  raw(facts("AMD"))]), patch("time.sleep") as pause:
            saved = sec.collect(["NVDA", "AMD"], CONTACT, now=NOW, pause=pause)
        self.assertEqual(pause.call_args_list, [call(0.25)] * 3)
        self.assertEqual(list(saved["issuers"]), ["NVDA", "AMD"])

    def test_standalone_no_after_close_data(self):
        self.cache()
        cmd = "filings --sec 1 --as-of 2026-11-27 --symbols NVDA --details"
        with patch("feeds.download", side_effect=AssertionError):
            code, output = self.cli(cmd)
        self.assertEqual(code, 0, output)
        self.assertNotIn(AMEND, output)
        self.assertIn("operating margin 30.00% (+10.00 pp YoY)", output)
        self.assertIn("https://www.sec.gov/Archives/", output)
        self.assertIn(EVENT, output)
        self.assertEqual(self.cli("filings --sec latest --as-of 2026-12-21")[0], 1)

    def test_gap_replay_news_and_financials_together(self):
        self.cache()
        with patch("market.paper_credentials", return_value=("fake", "fake")), patch(
                "feeds.download", return_value=page(story(headline="NVIDIA CEO reinstatement proposed"))):
            self.assertEqual(self.cli("news-refresh --symbols NVDA --start 2026-11-20 --end 2026-11-23")[0], 0)
        with patch("feeds.download", side_effect=AssertionError):
            code, output = self.cli(SCAN + " --sec latest --news 1 --speculate --format json")
            self.assertEqual(code, 2)
            doc = json.loads(output)
            gap, current = doc["sec"]["windows"]
            self.assertEqual([f["accession"] for f in gap["events"]], [EVENT])
            self.assertEqual(gap["financial"]["accession"], Q)
            self.assertEqual(current["financial"]["accession"], AMEND)
            self.assertIn("5.02", doc["scenarios"][0]["sec_check"])
            self.assertIn("leadership", doc["scenarios"][0]["evidence_check"])
            self.assertEqual(doc["rows"][0]["state"], "manual_review")

    def test_offline_report_equivalence(self):
        self.cache()
        with patch("feeds.download", side_effect=AssertionError):
            for action in ("scan", "swing", "backtest --direction short --compare-entries"):
                cmd = action + " --run 1 --symbols NVDA --format json"
                baseline = json.loads(self.cli(cmd)[1])
                enriched = json.loads(self.cli(cmd + " --sec 1")[1])
                windows = enriched.pop("sec")["windows"]
                self.assertEqual(baseline, enriched)
                self.assertEqual(sum(w["kind"] == "gap open" for w in windows), 1)
                self.assertFalse(any(f["accession"] == EVENT for w in windows if w["day"] <= "2026-11-20"
                                     for f in w["events"]))

    def test_no_untrusted_metric_tags_in_terminal(self):
        data = collect()
        data["issuers"]["NVDA"]["filings"][0]["metrics"]["revenue"]["tag"] = "Bad\x1b[2J"
        snapshots.save(data, self.root)
        status, output = self.cli("filings --sec 1 --details")
        self.assertEqual(status, 1)
        self.assertNotIn("Bad", output)

    def test_after_open_item_cannot_inform_gap(self):
        sub = recent()
        sub["filings"]["recent"]["acceptanceDateTime"][1] = "2026-11-23T14:30:00.001Z"
        snapshots.save(collect(sub), self.root)
        snapshots.save(gap_run(), self.root)
        cmd = SCAN.replace("2026-11-30", "2026-11-23") + " --sec 1 --speculate --format json"
        doc = json.loads(self.cli(cmd)[1])
        opening, closing = doc["sec"]["windows"]
        self.assertEqual(opening["events"], [])
        self.assertEqual(closing["events"][0]["accession"], EVENT)
        self.assertNotIn("5.02", doc["scenarios"][0]["sec_check"])

    def test_digest_mismatch(self):
        self.cache()
        with snapshots.database(self.root, True, sec=True) as db, db:
            db.execute("UPDATE runs SET digest='wrong'")
        self.assertEqual(self.cli("filings --sec latest")[0], 1)


class FilingUpdateTests(unittest.TestCase):
    """A results announcement may precede the full report by several sessions."""

    def timeline(self, notice="NT 10-Q", next_form="10-Q"):
        data = recent()
        columns = data["filings"]["recent"]
        for number, (form, when, period, items) in enumerate([
                ("8-K", "2026-11-17T21:20:51Z", "2026-11-17", "2.02,9.01"),
                (notice, "2026-12-04T21:45:13Z", "", ""),
                (next_form, "2026-12-09T21:41:29Z", "2026-10-25", "")], 5):
            values = (form, f"0000000001-26-{number:06d}", when[:10], period, when, items)
            for key, value in zip(sec.COLUMNS, values, strict=True):
                columns[key].append(value)
        return collect(data)

    def test_after_close_release_visible_only_at_acceptance(self):
        saved = self.timeline()
        self.assertFalse(at(saved, "2026-11-17T21:00:00Z")["updates"])
        update, = at(saved, "2026-11-17T21:20:51Z")["updates"]
        self.assertIn("2.02", update["items"])

    def test_gap_window_preserves_old_results_note_without_counting_it_twice(self):
        saved = self.timeline()
        gap = sec_context.lookup(saved, "NVDA", datetime.fromisoformat("2026-11-23T14:30:00Z"),
                                 datetime.fromisoformat("2026-11-20T21:00:00Z"))
        self.assertEqual([f["accession"] for f in gap["events"]], [EVENT])
        self.assertEqual(gap["financial"]["accession"], Q)
        release, = gap["updates"]
        self.assertEqual(release["form"], "8-K")
        self.assertEqual(release["metrics"], {})
        self.assertEqual(gap["financial"]["metrics"]["revenue"]["value"], 120)

    def test_amendment_does_not_hide_release_or_advance_notice(self):
        before = at(self.timeline(), "2026-12-04T21:00:00Z")
        self.assertEqual(before["financial"]["accession"], AMEND)
        self.assertEqual([f["form"] for f in before["updates"]], ["8-K"])
        self.assertNotIn("NT 10-Q", json.dumps(before))

    def test_late_notice_and_periodic_filing_obey_separate_cutoffs(self):
        saved = self.timeline()
        old = at(saved, "2026-12-09T21:00:00Z")
        self.assertEqual([f["form"] for f in old["updates"]], ["8-K", "NT 10-Q"])
        self.assertEqual(old["financial"]["period"], "2026-09-30")
        new = at(saved, "2026-12-09T21:41:29Z")
        self.assertFalse(new["updates"])
        self.assertEqual(new["financial"]["period"], "2026-10-25")
        self.assertIn("NT 10-Q", [f["form"] for f in new["events"]])

    def test_quarterly_form_cannot_clear_annual_notice(self):
        saved = self.timeline(notice="NT 10-K")
        self.assertEqual([f["form"] for f in at(saved, NOW.isoformat())["updates"]], ["NT 10-K"])

    def test_older_archive_still_flags_results_and_reports_limited_coverage(self):
        saved = self.timeline()
        del saved["includes_late_notices"]
        saved["issuers"]["NVDA"]["filings"] = [
            f for f in saved["issuers"]["NVDA"]["filings"] if not f["form"].startswith("NT ")]
        doc = sec_context.standalone(saved, None, datetime.fromisoformat("2026-11-30").date(), NOW)
        out = io.StringIO()
        with redirect_stdout(out):
            sec_context.render(doc, False)
        self.assertIn("predates NT", out.getvalue())
        self.assertIn("item 2.02 results disclosure", out.getvalue())

    def test_no_margin_prompt_when_more_recent_results_need_review(self):
        window = dict(at(self.timeline()), symbol="NVDA", day="2026-11-23", kind="close", events=[])
        doc = dict(session=window["day"], sec=dict(windows=[window]))
        note = sec_context.check(dict(symbol="NVDA", gaps=[]), doc)
        self.assertIn("newer SEC disclosure", note)
        self.assertNotIn("Operating margin", note)
