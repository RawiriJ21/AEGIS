"""The second calculation of one result, by hand and against the engine of this branch."""
from dataclasses import replace
from fractions import Fraction as F
from math import ceil
import unittest

import adaptive_risk as risk
import risk_rehearsal as rr
import risk_second as second
import sizing_second as ss
import sizing_study as st
from test_risk_rehearsal import simple


def bought(book):
    return {k: d["quantity"] for k, d in book["decisions"].items() if d["quantity"]}


class Hand(unittest.TestCase):
    """One share, bought at 100 on day 61 with a stop at 95 and a target at 105 that is reached on day 62."""
    def day(self, i, **edit):
        t = simple()
        days = list(t.days)
        days[i] = replace(days[i], bars=(replace(days[i].bars[0], **edit),))
        return replace(t, days=tuple(days))

    def test_a_profit_with_each_cost(self):
        for case, costs in (("normal", F(900+945, 2000)), ("doubled", F(900+945, 1000)), ("stressed", F(2))):         # Two tickets of at least one dollar.
            a = ss.account(simple(), {"a1": 9}, case, "stop first")
            self.assertEqual((a["net"], a["fees"], a["trades"], a["each"]), (45-costs, costs, 1, {"a1": (9, 45-costs)}))
        a = ss.account(simple(), {"a1": 9}, "normal", "stop first")
        self.assertEqual(a["used"], (F(900, 10_000)+900/(10_000-F(45, 100)))/8)                       # Two of eight openings.
        self.assertEqual((a["days_under"], a["fall"], a["fall_start"]), (1, F(45, 100), F(45, 100)))
        self.assertEqual(a["tail"], -F(45, 100))

    def test_a_day_that_touches_both(self):
        t = self.day(62, low=F(94), high=F(106))
        self.assertEqual([ss.account(t, {"a1": 9}, "normal", e)["each"]["a1"][1] for e in ("stop first", "target first")], [-45-F(900+855, 2000), 45-F(900+945, 2000)])

    def test_stress_pays_five_times_for_a_stop_and_for_a_rough_opening(self):
        big = 99                                             # 9,900 dollars, so that no ticket minimum hides the rate.
        stop = ss.account(self.day(62, low=F(94), high=F(101)), {"a1": big}, "stressed", "stop first")
        self.assertEqual(stop["fees"], 9900*F(10, 10_000)+big*95*F(25, 10_000))
        gap = ss.account(self.day(62, opening=F(90), low=F(89), high=F(101)), {"a1": big}, "stressed", "stop first")
        self.assertEqual(gap["each"]["a1"][1], -big*10-9900*F(10, 10_000)-big*90*F(25, 10_000))
        up = ss.account(self.day(62, opening=F(106), low=F(100), high=F(107)), {"a1": big}, "stressed", "stop first")
        self.assertEqual(up["fees"], 9900*F(10, 10_000)+big*105*F(10, 10_000))               # Sold at the target and not at the opening price.

    def two(self, i, a, b, issuer="other"):
        """A second share beside the first, with other openings on session i."""
        t = simple()
        days = [replace(d, bars=(*d.bars, replace(d.bars[0], security="b", low=F(90), high=F(120)))) for d in t.days]
        x, y = days[i].bars
        days[i] = replace(days[i], bars=(replace(x, opening=F(a), high=max(x.high, F(a))), replace(y, opening=F(b))))
        s = t.days[60].signals[0]
        days[60] = replace(days[60], signals=(s, replace(s, key="b1", security="b", target=F(130), stop=F(80))))
        return replace(t, assets=(*t.assets, replace(t.assets[0], security="b", issuer=issuer)), days=tuple(days))

    def test_the_average_share_makes_an_opening_rough(self):
        fee = lambda t: ss.account(t, {"a1": 99}, "stressed", "stop first")["fees"]
        buy, sell = 9900*F(10, 10_000), 99*105*F(10, 10_000)
        self.assertEqual(fee(self.two(61, 100, 100)), buy+sell)
        self.assertEqual(fee(self.two(61, 100, 110)), buy*F(5, 2)+sell)                      # 5% on average.
        self.assertEqual(fee(self.two(62, 105, 110)), buy+sell*F(5, 2))                      # Sold at the opening itself, which is the target.
        self.assertEqual(fee(self.two(62, 105, 96)), buy+sell)                               # +5% and -4% are half a percent.
        self.assertEqual(fee(self.two(62, 104, 112)), buy+sell)                              # Sold later that day.

    def test_two_shares_of_one_company(self):
        self.assertEqual(ss.account(self.two(61, 100, 100), {"a1": 1, "b1": 1}, "normal", "stop first")["trades"], 2)
        with self.assertRaisesRegex(ValueError, "One company twice"):
            ss.account(self.two(61, 100, 100, issuer="id"), {"a1": 1, "b1": 1}, "normal", "stop first")

    def test_what_no_account_could_do(self):
        for edit, words in (({"a1": 101}, "More money"), ({"a1": 1.5}, "whole"), ({"a1": 0}, "whole"), ({"zz": 1}, "Unknown")):
            with self.assertRaisesRegex(ValueError, words):
                ss.account(simple(), edit, "normal", "stop first")
        with self.assertRaisesRegex(ValueError, "zone"):
            ss.account(self.day(61, opening=F(101)), {"a1": 1}, "normal", "stop first")
        with self.assertRaisesRegex(ValueError, "Unknown exit"):
            ss.account(simple(), {"a1": 1}, "normal", "best")
        with self.assertRaisesRegex(ValueError, "Unknown cost"):
            ss.account(simple(), {"a1": 1}, "free", "stop first")
        with self.assertRaisesRegex(ValueError, "Five"):
            ss.cell(simple(), {"method": {}}, "normal", "stop first")

    def test_a_broken_limit_is_counted_at_each_opening(self):
        for q, want in ((9, 0), (10, 1), (11, 2)):           # Ten shares are exactly a tenth, and more than that once the fee is paid.
            self.assertEqual(ss.account(simple(), {"a1": q}, "normal", "stop first")["breaches"], want)
        self.assertEqual(ss.account(simple(), {"a1": 26}, "normal", "stop first", caps=(10_000, 2500))["breaches"], 2)
        self.assertEqual(ss.account(simple(), {"a1": 24}, "normal", "stop first", caps=(10_000, 2500))["breaches"], 0)

    def test_avoided_missed_and_added(self):
        for q, want in ((0, (0, 5, 0)), (1, (0, 0, 0)), (2, (0, 0, 5))):
            row = ss.cell(simple(), {**dict.fromkeys(ss.NAMES, {}), "fixed": {"a1": 1}, "method": {"a1": q} if q else {}}, "normal", "stop first")
            self.assertEqual([round(row[k]) for k in ("avoided", "missed", "added")], list(want))
            self.assertEqual(row["avoided"]-row["missed"]+row["added"], row["method"]-row["fixed"])
        half = ss.cell(simple(), {**dict.fromkeys(ss.NAMES, {}), "fixed": {"a1": 2}, "method": {"a1": 1}}, "normal", "stop first")
        self.assertEqual([round(half[k]) for k in ("avoided", "missed", "added")], [0, 5, 0])
        lost = ss.cell(self.day(62, low=F(94), high=F(101)), {**dict.fromkeys(ss.NAMES, {}), "fixed": {"a1": 1}}, "normal", "stop first")
        self.assertEqual((round(lost["avoided"]), lost["missed"]), (5, 0))


class Engine(unittest.TestCase):
    def test_money_fees_and_use_equal_the_engine(self):
        trades = 0
        for seed in range(6):
            tape = second.market(seed, gap=0.05)
            for method, costs, case in (("fixed", 1, "normal"), ("adaptive", 2, "doubled")):
                book = rr.replay(tape, risk.preset("dynamic", method), costs=costs)
                a, navs = ss.account(tape, bought(book), case, "stop first"), [F(10_000), *(d["nav"] for d in book["days"])]
                self.assertEqual(a["net"], navs[-1]-10_000)
                self.assertEqual(a["fees"], sum(d["fees"] for d in book["days"]))
                self.assertEqual(a["used"], sum(d["exposure"] for d in book["days"])/len(book["days"]))
                self.assertEqual({k: (o["shares"], o["net"]) for k, o in book["outcomes"].items()}, a["each"])
                self.assertEqual(a["fall"], max(1-v/max(navs[:i+1]) for i, v in enumerate(navs))*10_000)
                self.assertEqual(a["days_under"], sum(v < max(navs[:i+1]) for i, v in enumerate(navs)))
                self.assertGreaterEqual(a["fall"], -a["net"])
                worst = sorted(y/x-1 for x, y in zip(navs, navs[1:]))[:ceil(0.05*(len(navs)-1))]
                self.assertGreater(len(worst), 2)
                self.assertEqual(a["tail"], sum(worst)/len(worst)*10_000)
                trades += a["trades"]
        self.assertGreater(trades, 100)

    def test_every_wrong_number_is_named(self):
        tape = second.market(3, gap=0.05)
        shares = {n: bought(rr.replay(tape, p)) for n, p in zip(ss.NAMES, (risk.preset("dynamic"), risk.preset("dynamic", "fixed"), risk.preset("dynamic", "fixed", scale=F(1, 4)), risk.preset("dynamic", "drawdown"), risk.preset("dynamic", "evidence")))}
        row = {k: tuple(map(float, v)) if type(v) is tuple else float(v) for k, v in ss.cell(tape, shares, "stressed", "stop first").items()}
        self.assertEqual(set(row), set(st.NUMBERS+st.PAIRS))
        self.assertEqual(ss.differences(row, tape, shares, "stressed", "stop first"), {})
        for name, v in row.items():
            for wrong in ([(v[0]+1e-3, v[1]), (v[0], v[1]-1e-3)] if type(v) is tuple else [v+1e-3]):
                self.assertEqual(set(ss.differences({**row, name: wrong}, tape, shares, "stressed", "stop first")), {name})
        self.assertIn("fees", ss.differences(row, tape, shares, "doubled", "stop first"))

    def test_a_calibration_year_runs_with_both_exit_orders(self):
        tape, found = st.tape("wilder", "none", 1), []
        rows = [{b.security: b for b in d.bars} for d in tape.days]
        free, plan = {}, {}
        for i, d in enumerate(tape.days):
            for s in d.signals:
                company = next(a.issuer for a in tape.assets if a.security == s.security)
                if s.low <= rows[i+1][s.security].opening <= s.high and free.get(company, 0) <= i:
                    plan[s.key], free[company] = 1, i+s.hold
        for end in st.ENDS:
            found.append(ss.account(tape, plan, "stressed", end))
        self.assertGreater(found[0]["trades"], 40)
        self.assertGreaterEqual(found[1]["net"], found[0]["net"])


if __name__ == "__main__":
    unittest.main()
