"""Generated series only. Never contact a provider or use the user's snapshots."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, datetime, time, timezone
from io import StringIO
import json
from math import exp, log, sin, pi, sqrt
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import aegis
import archive
import feeds
import pair_study as ps
import pairs
import sessions
import snapshots
from test_archive import response


class Mathematics(unittest.TestCase):
    def test_known_orthogonal_spread(self):
        # 21 joint cycles. Linear projection leaves the sine term alone.
        values = [(exp(0.4+1.5*x+0.02*sin(i*pi/3)), exp(x))
                  for i in range(252) for x in (4+0.1*sin(i*pi/2),)]
        m = ps.fit(values)
        self.assertEqual(m["status"], "eligible")
        self.assertAlmostEqual(m["alpha"], 0.4)
        self.assertAlmostEqual(m["beta"], 1.5)
        self.assertAlmostEqual(m["sigma"], 0.02*sqrt(126/250))
        self.assertAlmostEqual(m["rho"], 63/125.25)
        self.assertAlmostEqual(m["half_life"], log(0.5)/log(63/125.25))
        self.assertAlmostEqual(m["tau"], (63/125.25-1)*sqrt(125.25*250/(126-63**2/125.25)))
        self.assertAlmostEqual(ps.CRITICAL, -3.36058133)

    def test_degenerate_and_incomplete(self):
        self.assertEqual(ps.fit([(1, 2)]*252)["status"], "flat hedge")
        rows = [(i, i) for i in range(1, 253)]
        self.assertEqual(ps.fit(rows)["status"], "degenerate")
        self.assertEqual(ps.fit(rows[:-1]+[None])["status"], "missing history")
        self.assertEqual(ps.fit(rows[1:])["status"], "missing history")

    def test_no_trade_for_slow_drift_or_negative_hedge(self):
        for sign, freq, expected in [(1, 2, "failed EG"), (-1, 84, "nonpositive hedge")]:
            values = [(exp(sign*x+0.01*sin(i*freq*pi/252)), exp(x))
                      for i in range(252) for x in (4+0.1*sin(i*pi/2),)]
            self.assertEqual(ps.fit(values)["status"], expected)

    def test_regime_requires_price_and_slope(self):
        self.assertEqual(ps.regime(list(range(220))), "rising")
        self.assertEqual(ps.regime(list(reversed(range(220)))), "falling")
        self.assertEqual(ps.regime([100]*220), "mixed")
        self.assertEqual(ps.regime([100]*219+[101]), "rising")
        self.assertEqual(ps.regime([110]*20+[100]*199+[101]), "mixed")

    def test_costs_use_exit_values_and_initial_hedge_weights(self):
        r = ps.returns(3, 1, (100, 100), (120, 90), 3)
        self.assertAlmostEqual(r["gross_bp"], 1250)
        self.assertAlmostEqual(r["execution_bp"], 5*(1+0.3+0.675))
        self.assertAlmostEqual(r["carry_bp"], 350*3/365)
        self.assertAlmostEqual(r["stressed_bp"], 2*r["net_bp"]-1250)
        other = ps.returns(3, -1, (100, 100), (120, 90), 3)
        self.assertAlmostEqual(other["gross_bp"], -1250)
        self.assertAlmostEqual(other["carry_bp"], 450*3/365)


class Decisions(unittest.TestCase):
    def play(self, scores, *, missing=None, prior=0, checks=None):
        model = dict(alpha=0, beta=1, sigma=0.01)
        def prices(z):
            return 100*exp(0.01*z), 100
        days = [d for d in sessions.DAYS if d >= date(2021, 1, 7)][:len(scores)]
        bars = {d: ((100+i, 100), prices(z)) for i, (d, z) in enumerate(zip(days, scores))
                if i != missing}
        regimes = {d: "falling" if i == 0 else "rising" for i, d in enumerate(days)}
        return ps.replay(model, prices(prior), days, bars, regimes, checks=checks)

    def test_both_directions_converge_through_zero_next_open(self):
        for z, sign in ((2.2, -1), (-2.2, 1)):
            trade, = self.play([z, -z, 0, 0])["trades"]
            self.assertEqual(trade["side"], sign)
            self.assertEqual(trade["regime"], "falling")
            self.assertEqual(trade["entry"], "2021-01-08")
            self.assertEqual(trade["exit"], "2021-01-11")
            self.assertEqual(trade["reason"], "convergence")
            self.assertAlmostEqual(trade["carry_bp"], 400*3/365)
            self.assertAlmostEqual(trade["gross_bp"], sign*5000/101)

    def test_no_repeated_or_extreme_entry(self):
        for seq in ([2.4, 2.6, 0], [0, 4, 2.3, 0, 0], [0, 0, 2.4, 0]):
            self.assertEqual(self.play(seq, prior=2.2)["signals"], 0)

    def test_stop_suspends_pair_and_preserves_loss(self):
        result = self.play([2.2, 3.8, 0, 2.3, 0, 0])
        self.assertEqual(result["halt"]["reason"], "stop")
        self.assertEqual(result["signals"], 1)
        self.assertLess(result["trades"][0]["net_bp"], 0)

    def test_missing_entry_or_exit_never_filled(self):
        for i in (1, 2, 3):
            result = self.play([2.5, 2.3, 0, 0, 0], missing=i)
            self.assertEqual(result["trades"], [])
            self.assertEqual(result["unresolved"]["signal"], "2021-01-07")
            self.assertEqual(result["halt"]["reason"], "missing leg")

    def test_flat_checks_exclude_holding_period_halt_and_year_end(self):
        for scores, expected in (([2.2, 3.8, 0, 0, 0], [True]),
                                 ([4, 2.3, 0, 2.5, 0, 0], [True, False, False, True]),
                                 ([2.5, 0, 0, 0, 0], [True, True])):
            checks = []
            observed = self.play(scores, checks=checks)
            self.assertEqual(observed, self.play(scores))
            self.assertEqual([ready for _, ready in checks], expected)

    def test_timeout_and_final_open(self):
        for size, reason, hold in [(25, "timeout", 20), (3, "year end", 1)]:
            t, = self.play([-2.2]*size)["trades"]
            self.assertEqual((t["reason"], t["held"]), (reason, hold))

    def test_later_missing_data_cannot_erase_or_change_exit(self):
        seq = [2.5, 0, 1, 2.4, 0, 0]
        self.assertEqual(self.play(seq, missing=3)["trades"], self.play(seq)["trades"][:1])


class Workflow(unittest.TestCase):
    now = datetime(2026, 2, 1, tzinfo=timezone.utc)

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)/"study"

    def cli(self, *args):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = pairs.main(args, root=self.root, now=self.now)
        return code, out.getvalue(), err.getvalue()

    def pages(self):
        days = [d for d in sessions.DAYS if pairs.START <= d <= pairs.END]
        for i, symbol in enumerate(pairs.SYMBOLS):
            rows = []
            for j, d in enumerate(days):
                price = 100+j/10
                if i % 2:
                    price *= exp(0.02*sin(j*pi/3))
                    if d == date(2021, 1, 4):
                        price *= 1.016
                price = round(price, 2)
                rows.append(dict(t=datetime.combine(d, time(), aegis.NY).isoformat(),
                                 o=price, h=price, l=price, c=price, v=1000))
            yield response({symbol: rows[:1000]}, f"part{i}")
            yield response({symbol: rows[1000:]}, str(i) if i+1 < len(pairs.SYMBOLS) else None)

    def test_pin_annual_boundaries_and_offline_reproducibility(self):
        with patch("market.paper_credentials", return_value=("mock", "secret-example")) as keys, \
                patch("feeds.download", side_effect=self.pages()) as get:
            code, out, err = self.cli("--refresh", "--format", "json")
            self.assertEqual(code, 0, err)
            doc = json.loads(out)
            self.assertNotIn("secret-example", out+err)
            self.assertEqual(len(doc["folds"]), 30)
            self.assertEqual(doc["sessions"], 1508)
            first = doc["folds"][0]
            self.assertEqual(first["train_start"], "2020-01-03")
            self.assertEqual(first["train_end"], "2020-12-31")
            self.assertEqual(first["test_start"], "2021-01-04")
            self.assertEqual(first["trades"][0]["signal"], first["test_start"])
            self.assertEqual(doc["folds"][-1]["test_end"], "2025-12-31")
            self.assertEqual(doc["groups"]["All"]["trades"], 6)
            self.assertIsNone(doc["groups"]["falling"]["net"])
            self.assertEqual(doc["without_best"]["trades"], 5)
            self.assertEqual(doc["regime_sessions"], {"rising": 1255})
            for call in get.call_args_list:
                host, path = call.args
                self.assertEqual(host, feeds.ALPACA_HOST)
                query = parse_qs(urlsplit(path).query)
                self.assertEqual(query["adjustment"], ["all"])
                self.assertEqual(query["asof"], ["-"])
                self.assertEqual(query["feed"], ["sip"])
                self.assertTrue(query["end"][0].startswith("2025-12-31"))
            self.assertEqual(self.cli("--format", "json"), (0, out, ""))
            self.assertIn("Pairs discovery", self.cli("--refresh")[1])
            keys.assert_called_once()
            self.assertEqual(get.call_count, 26)
        folder = self.root/"pairs-v1"
        _, data = snapshots.load(pairs.SOURCE, 1, folder)
        with self.assertRaises(ValueError):
            archive.History(data)
        with self.assertRaises(ValueError):
            archive.AdjustedHistory(dict(data, adjustment="raw"))
        with snapshots.database(folder, True, history=True) as db, db:
            db.execute("UPDATE runs SET digest='bad'")
        self.assertEqual(self.cli()[0], 1)

    def test_future_changes_do_not_alter_the_fit_or_prior_trade(self):
        with patch("market.paper_credentials", return_value=True), patch("feeds.download", side_effect=self.pages()):
            with redirect_stderr(StringIO()):
                _, data = pairs.history(self.root, True, self.now)
        def run():
            folds, regimes = ps.study(data.series, pairs.PAIRS[:1], (2021,))
            return folds[0], regimes
        original, _ = run()
        for name in ("SPY", "XOM"):
            data.series[name] = [b if b.session < date(2021, 3, 1) else
                                 aegis.Bar(b.session, 500, 500, 500, 500, 100)
                                 for b in data.series[name]]
        changed, _ = run()
        self.assertEqual(original["model"], changed["model"])
        self.assertEqual(original["trades"][0], changed["trades"][0])
        self.assertNotEqual(original["trades"][0]["regime"], "falling")

    def test_plan_and_missing_offline_never_connect(self):
        with patch("market.paper_credentials") as keys, patch("feeds.download") as get:
            self.assertEqual(self.cli("--plan")[0], 0)
            self.assertEqual(self.cli()[0], 1)
            self.assertFalse(self.root.exists())
            keys.assert_not_called()
            get.assert_not_called()

    def test_failed_page_never_pinned(self):
        with patch("market.paper_credentials", return_value=True), patch("feeds.download", return_value=b"{}"):
            self.assertEqual(self.cli("--refresh")[0], 1)
        self.assertIsNone(snapshots.unique_id(pairs.SOURCE, self.root/"pairs-v1"))

    def test_zero_trades_with_constant_hedge_leg(self):
        with patch("market.paper_credentials", return_value=True), patch("feeds.download", side_effect=self.pages()):
            with redirect_stderr(StringIO()):
                n, data = pairs.history(self.root, True, self.now)
        for _, name in pairs.PAIRS:
            data.series[name] = [aegis.Bar(b.session, 500, 500, 500, 500, 100)
                                 for b in data.series[name]]
        doc = pairs.report(n, data)
        self.assertIsNone(doc["best_pair_by_sum"])
        with redirect_stdout(StringIO()) as out:
            pairs.terminal(doc)
        self.assertIn("flat hedge 30", out.getvalue())
        self.assertIn("Exits · none", out.getvalue())

    def test_no_qualified_pairs_is_a_valid_result(self):
        self.assertEqual(pairs.summary([])["trades"], 0)
        self.assertEqual(pairs.fmt(pairs.summary([])["net"]), "—")

    def test_audit_replays_unchanged_and_counts_shared_dates_once(self):
        with patch("market.paper_credentials", return_value=True), patch("feeds.download", side_effect=self.pages()):
            baseline = json.loads(self.cli("--refresh", "--format", "json")[1])
        with patch("market.paper_credentials") as key, patch("feeds.download") as get:
            doc = json.loads(self.cli("--audit", "--format", "json")[1])
            audit = doc.pop("audit")
            self.assertEqual(doc, baseline)
            self.assertEqual(audit["annual"]["2021"]["signals"], 6)
            self.assertEqual(audit["annual"]["2022"]["signals"], 0)
            rising = audit["opportunity"]["rising"]
            self.assertEqual(rising["ready_pair_days"], 6*rising["ready_dates"])
            self.assertEqual(audit["opportunity"]["falling"]["ready_dates"], 0)
            self.assertEqual(audit["exits"]["convergence"], doc["groups"]["All"])
            self.assertIsNone(audit["omissions"]["signal"]["remaining"]["net"])
            self.assertEqual(audit["omissions"]["year"]["remaining"]["trades"], 0)
            self.assertIn("Pairs audit", self.cli("--audit")[1])
            with self.assertRaises(SystemExit):
                self.cli("--audit", "--refresh")
            key.assert_not_called()
            get.assert_not_called()

    def test_unknown_signal_and_failed_fit_are_distinct(self):
        folds = [dict(year=2022, model=dict(status="eligible"), signals=1, halt={"reason": "missing leg"},
                      unresolved={"regime": "falling"}),
                 dict(year=2022, model=dict(status="failed EG"), signals=0, halt=None, unresolved=None)]
        audit = pairs.diagnostics(folds, {1: "falling", 2: "mixed"}, [(1, True)], [])
        self.assertEqual(audit["annual"][2022]["statuses"]["failed EG"], 1)
        self.assertEqual(audit["annual"][2022]["unresolved"], 1)
        self.assertEqual(audit["opportunity"]["falling"]["signals"], 1)
        self.assertIsNone(audit["omissions"]["year"]["best"])
