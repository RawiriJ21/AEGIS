"""The exploratory comparison must respect the original horizon and keep ambiguous trades unknown."""
import unittest

import breadth_audit
import intraday_study
import setup_study
from test_intraday import bar
from test_intraday_study import COSTS
from test_open_comparison import path


def score(bars, side="long", **kwargs):
    row = dict(symbol="SIM", status="order_unknown", side=side, trigger=53, invalidation=51,
               target=55, high=55, low=51, open=52)
    row.update(kwargs)
    row = intraday_study.compare(row, bars, 390, COSTS, compare_opens=True)
    row["setups"] = setup_study.evaluate(row, bars, COSTS)
    day = dict(session="2024-05-01", rows=[row], coverage={"SIM": "watch"})
    breadth_audit.attach(day, {"bars": {"SIM": bars}}, COSTS)
    return breadth_audit.audit({"Original": [day], "Pooled": [day]})


class Audit(unittest.TestCase):
    def test_recheck_uses_30_minute_horizon(self):
        bars = path()
        bars[1], bars[2] = bar(1), bar(2)
        bars[31], bars[32] = bar(31, 5500), bar(32, low=5100)
        result = score(bars)
        self.assertEqual(result["unknown"][0]["exploratory"]["exit_reason"], "hold_limit")
        self.assertLess(result["rechecked"]["sum_r"], 0)
        self.assertIsNone(result["pooled"]["sum_r"])
        self.assertIsNone(result["exploratory"]["without_best_r"])

    def test_short_and_ambiguous_exit(self):
        bars = [[i, 10000-o, 10000-l, 10000-h, 10000-c, v] for i, o, h, l, c, v in path()]
        fields = dict(side="short", trigger=47, invalidation=49, target=45, high=49, low=45, open=48)
        result = score(bars, **fields)
        self.assertEqual(result["rechecked"]["wins"], 1)
        bars[1][2] = 4900
        result = score(bars, **fields)
        self.assertEqual(result["rechecked"]["unknown"], 1)
        self.assertIsNone(result["exploratory"]["sum_r"])

    def test_rechecked_can_skip_and_matched_open_conflicts_stay_unknown(self):
        bars = path()
        bars[0] = bar(0, 5400, opening=5351)
        self.assertEqual(score(bars, open=53.50)["rechecked"]["no_entry"], 1)
        a = score(bars, open=53.51, high=54.99)
        self.assertEqual(a["reasons"], {"Minute range outside daily range": 1})
        self.assertEqual(a["exploratory"]["unknown"], 1)
        self.assertEqual(score(path(389))["rechecked"]["candidates"], 0)

    def test_duplicate_or_inconsistent_candidate_stops_comparison(self):
        d = dict(session="2024-05-01", rows=[dict(symbol="SIM")])
        for panels in ([], [d, d], [dict(d, rows=[dict(symbol="SIM", different=True)])]):
            with self.assertRaises(ValueError):
                breadth_audit.audit({"Original": panels, "Pooled": [d]})

    def test_tech_comparison_rejects_mutations(self):
        day = dict(session="2025-01-01", partial=False, rows=[dict(symbol="BAC")])
        for other in (dict(day, rows=[]), dict(day, rows=[dict(symbol="BAC", side="short")]),
                      dict(day, session="2025-01-02"), dict(day, rows=[dict(symbol="AMD")])):
            with self.assertRaises(ValueError):
                breadth_audit.tech_comparison(dict(Pooled=[day], Reranked=[other]))

    def test_concentration_removes_all_trades_of_each_leader(self):
        index = {}
        for i, (s, r) in enumerate((("A", 3), ("B", 2), ("A", -2), ("C", -1))):
            trade = dict(status="modelled", net_r=r, risk_usd=1, net_usd=r, costs_usd=0.1, gross_usd=r+0.1)
            index[i, s] = dict(setups=dict(exit_30=trade))
        index[9, "C"] = dict(setups=dict(exit_30=dict(status="unresolved")))
        one, two = breadth_audit.concentration(index)
        self.assertEqual(one["removed"], ["B"])
        self.assertEqual(one["remaining"]["sum_r"], 0)
        self.assertEqual(two["removed"], ["B", "A"])
        self.assertEqual(two["remaining"]["sum_r"], -1)
        self.assertEqual(two["remaining"]["unknown"], 1)
        self.assertAlmostEqual(two["remaining"]["double_mean_r"], -1.1)

    def test_fixed_omissions_rematch_dates_and_sides(self):
        def row(symbol, net, side="long"):
            trade = dict(status="modelled", net_r=net, net_usd=net, gross_usd=net+0.1, risk_usd=1, costs_usd=0.1)
            return dict(symbol=symbol, side=side, setups=dict(exit_30=trade))

        days = [dict(session="1", partial=False, rows=[row("PLTR", 4), row("BAC", 1)]),
                dict(session="2", partial=True, rows=[row("AAPL", 2), row("CLF", 1)]),
                dict(session="3", partial=False, rows=[row("MSFT", -1), row("JPM", 0)]),
                dict(session="4", partial=False, rows=[row("MSFT", 5), row("CLF", 2, "short")])]
        result = breadth_audit.tech_evidence({"Pooled": days})
        self.assertEqual(result["strict"], result["exploratory"])
        matched = result["strict"]["matched"]
        self.assertEqual(matched["Tech"]["dates"], ["1", "2", "3"])
        self.assertEqual(matched["Tech"]["delta"], 1)
        self.assertEqual(matched["Ex PLTR"]["delta"], 0)
        self.assertEqual(matched["Ex both"]["dates"], ["3"])
        self.assertEqual(matched["Ex both"]["delta"], -1)
        self.assertEqual(matched["Ex both"]["left_2x"], -1.1)
