"""Generated bars and temporary pinned inputs only."""
from contextlib import redirect_stdout, redirect_stderr
from datetime import date
from io import StringIO
import json
from math import exp
import unittest
from unittest.mock import patch

from aegis import Bar
import pairs
import pair_study as ps
import regimes as r
import sessions
import test_pairs

DAYS = [d for d in sessions.DAYS if d >= date(2022, 1, 3)][:40]


def bar(i, close, opening=None):
    o = close if opening is None else opening
    return Bar(DAYS[i], o, max(o, close), min(o, close), close, 1000)


class Channel(unittest.TestCase):
    def setUp(self):
        self.spy = [bar(i, 2000-i*5) for i in range(34)]
        self.regimes = {d: "falling" for d in DAYS[20:34]}
        self.stock = [bar(i, 1000 if i < 20 else 990-(i-20)*10) for i in range(34)]

    def run_sample(self):
        return r.channel({"SPY": self.spy, "S": self.stock}, self.regimes)

    def test_entry_exit_and_benchmark_are_identical_dates(self):
        events, missing = self.run_sample()
        self.assertFalse(missing)
        self.assertEqual([e["signal"] for e in events], [str(DAYS[i]) for i in (20, 26, 32)])
        t = events[0]
        self.assertEqual(t["side"], "short")
        self.assertEqual(t["entry"], str(DAYS[21]))
        self.assertEqual(t["exit"], str(DAYS[26]))
        self.assertAlmostEqual(t["stock"]["gross_bp"], 10000*50/980)
        self.assertAlmostEqual(t["spy"]["gross_bp"], 10000*25/1895)
        self.assertEqual(t["stock"]["carry_bp"], 300*(DAYS[26]-DAYS[21]).days/365)
        self.assertEqual(events[-1]["unknown"], "archive end")
        self.assertEqual(r.stats(events)["unknown"], 1)

    def test_no_same_close_fill_and_no_future_filter(self):
        original = self.run_sample()[0][0]
        self.stock[21] = bar(21, 980, 700)
        self.stock[26] = bar(26, 930, 1050)
        trade = self.run_sample()[0][0]
        self.assertEqual(original["signal"], trade["signal"])
        self.assertAlmostEqual(trade["stock"]["gross_bp"], -5000)
        self.assertEqual(trade["spy"], original["spy"])
        self.stock[27] = bar(27, 500)
        self.assertEqual(trade, self.run_sample()[0][0])

    def test_long_strict_high_and_lookback(self):
        self.stock = [bar(i, 1000) for i in range(34)]
        self.stock[0] = bar(0, 1000, 1300)
        self.stock[1] = bar(1, 1000, 1150)
        self.stock[20] = bar(20, 1100)
        self.stock[21] = bar(21, 1150)
        self.stock[22] = bar(22, 1151)
        t = self.run_sample()[0][0]
        self.assertEqual((t["signal"], t["side"], t["high"]), (str(DAYS[22]), "long", 1150))

    def test_missing_signal_history_and_missing_holding_day(self):
        del self.stock[23]
        events, missing = self.run_sample()
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["unknown"], "missing stock bar")
        self.assertEqual(missing["S"], 8)
        self.assertIsNone(r.stats(events)["delta"])
        del self.stock[19]
        self.assertFalse(self.run_sample()[0])

    def test_costs_doubled_on_execution_and_calendar_carry(self):
        s = r.single("long", 100, 120, 7)
        cost = 11+500*7/365
        self.assertAlmostEqual(s["net_bp"], 2000-cost)
        self.assertAlmostEqual(s["stressed_bp"], 2000-2*cost)
        self.assertAlmostEqual(r.single("short", 100, 80, 7)["net_bp"], 2000-9-300*7/365)

    def test_drawdown_uses_running_peak_including_warmup_and_equality(self):
        spy = [bar(i, v) for i, v in enumerate((100, 81, 80, 79, 150, 120))]
        trends = {d: "mixed" for d in DAYS[1:6]}
        groups = r.groups(spy, trends)
        self.assertEqual(groups["DD20"], {str(DAYS[i]) for i in (2, 3, 5)})
        self.assertTrue(groups["DD20"] <= groups["mixed"])

    def test_date_weights_and_omissions(self):
        def event(i, symbol, bp):
            return dict(symbol=symbol, signal=str(DAYS[i]), stock=dict(net_bp=bp, gross_bp=bp+5,
                        stressed_bp=bp-5), spy=dict(net_bp=10, stressed_bp=6))
        events = [event(0, "A", 60), event(0, "B", 20), event(1, "A", -20)]
        s = r.stats(events)
        self.assertEqual((s["dates"], s["net"], s["delta"], s["stressed_delta"]), (2, 10, 0, -1))
        o = r.omissions(events)
        self.assertEqual(o["symbol"]["B"]["net"], 20)
        self.assertEqual(o["signal"][str(DAYS[0])]["net"], -20)
        self.assertIsNone(o["year"]["2022"]["net"])


class Quarterly(unittest.TestCase):
    model = dict(status="eligible", alpha=0, beta=1, sigma=0.01)
    rejected = dict(status="failed EG")

    def play(self, scores, changes, first=None, missing=None):
        days = DAYS[:len(scores)]
        bars = {d: ((100+i, 100), (100*exp(z*0.01), 100)) for i, (d, z) in enumerate(zip(days, scores))
                if i != missing}
        checks = []
        result = ps.replay(first or self.model, (100, 100), days, bars, {d: "falling" for d in days},
                           checks=checks, refits={days[i]: m for i, m in changes.items()})
        return result, checks

    def test_rejected_refit_cannot_cancel_pending_entry_or_exit(self):
        for boundary in (1, 2, 3):
            result, checks = self.play([2.5, 1.5, 0, 0, 2.5, 0, 0], {boundary: self.rejected})
            trade, = result["trades"]
            self.assertEqual(trade["exit"], str(DAYS[3]))
            self.assertEqual(checks, [(DAYS[0], True)])

    def test_new_hedge_cannot_reprice_active_trade(self):
        scores = [2.5, 1.5, 0, 0, 0]
        baseline = self.play(scores, {})[0]
        for i in (1, 2, 3):
            result, _ = self.play(scores, {i: dict(self.model, beta=2)})
            self.assertEqual(result, baseline)

    def test_refit_alone_cannot_manufacture_crossing(self):
        result, checks = self.play([0]*6, {1: dict(self.model, alpha=-0.025)})
        self.assertEqual(result["signals"], 0)
        self.assertEqual(checks[1], (DAYS[1], False))

    def test_new_eligible_pair_needs_prior_and_fresh_cross(self):
        result, checks = self.play([0, 2.2, 0, 0], {1: self.model}, self.rejected)
        self.assertEqual(result["signals"], 1)
        self.assertEqual(checks, [(DAYS[1], True)])
        result, _ = self.play([0, 2.2, 0, 0], {1: self.model}, self.rejected, missing=0)
        self.assertEqual(result["signals"], 0)

    def test_stop_halt_survives_refit_and_missing_leg_stays_unknown(self):
        result, _ = self.play([2.4, 4, 0, 2.3, 0, 0], {3: self.model})
        self.assertEqual(result["halt"]["reason"], "stop")
        self.assertEqual(result["signals"], 1)
        result, checks = self.play([2.4, 1, 0, 0], {1: self.rejected}, missing=1)
        self.assertEqual(result["unresolved"]["signal"], str(DAYS[0]))
        s = r.pair_results([dict(result, pair="A/B", model=self.model)], checks,
                           {"falling": {str(DAYS[0])}})["groups"]["falling"]
        self.assertEqual((s["unknown"], s["trades"], s["ready"]), (1, 0, 1))


class Offline(unittest.TestCase):
    def setUp(self):
        self.t = test_pairs.Workflow()
        self.addCleanup(self.t.doCleanups)
        self.t.setUp()

    def cli(self, *args):
        with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
            code = r.main(args, root=self.t.root, now=self.t.now)
        return code, out.getvalue(), err.getvalue()

    def test_missing_archive_is_read_only(self):
        with patch("market.paper_credentials") as keys, patch("feeds.download") as get:
            self.assertEqual(self.cli()[0], 1)
            self.assertFalse(self.t.root.exists())
            keys.assert_not_called()
            get.assert_not_called()

    def test_replay_schedule_and_annual_parity(self):
        with patch("market.paper_credentials", return_value=True), patch("feeds.download", side_effect=self.t.pages()):
            baseline = json.loads(self.t.cli("--refresh", "--format", "json")[1])
        with patch("market.paper_credentials") as keys, patch("feeds.download") as get:
            code, text, err = self.cli("--format", "json")
            self.assertEqual(code, 0, err)
            doc = json.loads(text)
            self.assertEqual(doc["pairs"]["annual"]["folds"], baseline["folds"])
            q = doc["pairs"]["quarterly"]
            self.assertEqual(sum(q["fits"].values()), 120)
            first = q["folds"][0]["fits"]
            self.assertEqual([x["start"] for x in first],
                             ["2021-01-04", "2021-04-01", "2021-07-01", "2021-10-01"])
            self.assertEqual(first[1]["train_end"], "2021-03-31")
            self.assertEqual(doc["channel"]["groups"]["falling"]["short"]["dates"], 0)
            self.assertIn("Falling SPY", self.cli()[1])
            keys.assert_not_called()
            get.assert_not_called()

    def test_future_bars_do_not_change_first_refit(self):
        with patch("market.paper_credentials", return_value=True), patch("feeds.download", side_effect=self.t.pages()):
            with redirect_stderr(StringIO()):
                _, data = pairs.history(self.t.root, True, self.t.now)
        def fits():
            folds, _ = ps.study(data.series, pairs.PAIRS[:1], (2021,), quarterly=True)
            return folds[0]["fits"]
        old = fits()
        data.series["XOM"] = [b if b.session < date(2021, 4, 1) else
                              Bar(b.session, 500, 500, 500, 500, 100) for b in data.series["XOM"]]
        new = fits()
        self.assertEqual(old[:2], new[:2])
        self.assertNotEqual(old[2], new[2])
