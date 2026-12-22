"""Concentration is a read-only diagnostic on paired signal dates."""
from copy import deepcopy
import unittest

import strength_concentration as sc
from test_regime_reconciliation import calendar


def event(day, names, top, baseline):
    def allocation(cost):
        return dict(top=top-cost, baseline=baseline-cost, delta=top-baseline)
    return dict(signal=day, side="long", status="scored", names=list(names), selected=[names[0]],
                net_bp=allocation(0), stressed_bp=allocation(10))


class Audit(unittest.TestCase):
    def setUp(self):
        self.days = list(map(str, calendar("2021-12-27", "2022-02-01")))
        d = self.days
        self.rows = [event(d[13], "AD", 40, 70), event(d[0], "AB", 90, 10),
                     event(d[8], "BE", -10, 20), event(d[4], "ABC", 20, 0)]
        self.position = {day: i for i, day in enumerate(d)}

    def test_remove_whole_year_and_weight_dates_equally(self):
        audit = sc.omissions(self.rows, self.position, 5)
        self.assertEqual(audit["full"]["net_bp"]["delta"], 10)
        left = audit["year"]["2021"]["remaining"]
        self.assertEqual(left["dates"], 2)
        self.assertEqual(left["net_bp"], dict(top=15, baseline=45, delta=-30))
        self.assertEqual(left["stressed_bp"], dict(top=5, baseline=35, delta=-30))
        self.assertEqual(sc.span(audit["year"]), "-30.00 to +50.00")

    def test_symbol_includes_unselected_peers_and_no_replacement(self):
        audit = sc.omissions(self.rows, self.position, 5)
        b = audit["symbol"]["B"]
        self.assertEqual(b["removed"], [self.days[i] for i in (0, 4, 8)])
        self.assertEqual(b["remaining"]["dates"], 1)
        self.assertEqual(b["remaining"]["net_bp"]["top"], 40)

    def test_transitive_overlap_crosses_year_but_shared_exit_open_is_separate(self):
        runs = sc.omissions(self.rows, self.position, 5)["run"]
        self.assertEqual(list(runs), [self.days[0], self.days[13]])
        self.assertEqual(runs[self.days[0]]["removed"], [self.days[i] for i in (0, 4, 8)])
        self.assertEqual(runs[self.days[13]]["remaining"]["dates"], 3)

    def test_single_group_and_no_dates_have_no_omission_estimate(self):
        for rows in [[], self.rows[:1]]:
            audit = sc.omissions(rows, self.position, 5)
            for key in ("run", "year", "symbol"):
                self.assertEqual(sc.span(audit[key]), "—")
                for item in audit[key].values():
                    self.assertIsNone(item["remaining"]["net_bp"]["delta"])

    def test_calendar_preserves_other_regimes_and_unknowns_cannot_bridge_runs(self):
        d = self.days
        doc = dict(dates=dict(falling=[d[0], d[8]], rising=d[1:8], DD20=[d[0]]),
                   groups={k: {"long": {}, "short": {}} for k in ("falling", "rising", "DD20")},
                   comparisons=[self.rows[1], self.rows[2], dict(self.rows[3], status="unknown"),
                                dict(self.rows[1], side="short")], rules=dict(hold=5))
        saved = deepcopy(doc)
        audit = sc.audit(doc)
        self.assertEqual(doc, saved)
        self.assertEqual(len(audit["falling"]["long"]["run"]), 2)
        self.assertEqual(audit["rising"]["long"]["full"]["dates"], 0)
        self.assertEqual(audit["DD20"]["long"]["full"]["dates"], 1)
        self.assertEqual(audit["falling"]["short"]["full"]["dates"], 1)
