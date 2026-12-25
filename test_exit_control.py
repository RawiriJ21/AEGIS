"""The fairer exit control. Hand examples, and invented journals in temporary folders."""
from datetime import date, timedelta
from fractions import Fraction as F
import json
import random
import sys
from pathlib import Path
from unittest.mock import patch

import exit_control as ec
import shadow_audit
import shadow_journal as sj
from test_shadow_journal import Case, D, bar, plan

sys.path.insert(0, str(Path(__file__).parent/"scripts"))
import exit_control_assessment as study


class Control(Case):
    def test_each_trade_is_closed_at_the_moments_of_the_others(self):
        path = lambda o, c: ec.moments(o, c, lambda i, at: at)
        self.assertEqual(path([100, 104], [102, 90]), {(1, "open"): 100, (1, "during"): 101, (1, "close"): 102, (2, "open"): 104, (2, "during"): 97, (2, "close"): 90})
        made = [((1, "during"), path([100, 104], [102, 90])), ((2, "close"), path([100, 98], [96, 95])), ((2, "open"), path([100, 110], [108, 120]))]
        self.assertEqual(ec.matched(made), [(90+104)/2, (98+98)/2, (104+120)/2])
        self.assertEqual(ec.matched(made[:1]), [None])
        same = [((2, "close"), path([100, 104], [102, 90]))]*3                  # Always the same time: no choice was made, so no benefit.
        self.assertEqual(ec.matched(same), [90, 90, 90])

    def test_the_generator_keeps_its_promises(self):
        for case in study.cases():
            rng = random.Random("only a test")
            for _ in range(20):
                result, (day, phase), opens, closes = study.trade(rng, case)
                stop, target = study.LEVELS[case["levels"]]
                self.assertEqual((len(opens), len(closes), opens[0]), (case["hold"], case["hold"], 0))
                self.assertLessEqual(result, target)
                if phase == "during":
                    self.assertIn(result, (-stop, target))                       # Never past a level.
                elif phase == "close":
                    self.assertEqual((day, result), (case["hold"], closes[-1]))
                else:
                    self.assertTrue(case.get("night"))
        self.assertEqual((len(study.cases()), sum(c["kind"] == "gaps" for c in study.cases())), (37, 3))

    def many(self, enough=2):
        """Three longs over two dates: a target on day 1, a stop on day 1, a time exit on day 2."""
        self.begin()
        self.decide(0, [plan(D[0], "SIM-A"), plan(D[0], "SIM-B")])
        self.decide(1, [plan(D[1], "SIM-A")])
        self.settle(0, [bar("SIM-A", D[1], 100, 111, 99, 106), bar("SIM-A", D[2], 107, 108, 100, 101), bar("SIM-B", D[1], 100, 101, 94, 96), bar("SIM-B", D[2], 97, 99, 96, 98)])
        self.settle(1, [bar("SIM-A", D[2], 100, 103, 99, 102), bar("SIM-A", D[3], 103, 105, 101, 104)])
        with patch.object(ec, "ENOUGH", enough):
            return ec.report(self.j)["groups"]

    def test_a_journal_by_hand(self):
        part = self.many()["taken"]
        net = lambda at: F(10000*(at-100), 100)-F(5*(100+at), 100)
        during = lambda c: (net(100)+net(c))/2
        plans = [net(110), net(95), net(104)]
        control = [(during(106)+net(101))/2, (during(96)+net(98))/2, during(102)]
        gaps = [a-b for a, b in zip(plans, control)]
        c = part["cases"]["baseline"]
        self.assertEqual((part["status"], part["fills"], c["dates"]), ("matched", 3, 2))
        self.assertAlmostEqual(c["benefit"], float(((gaps[0]+gaps[1])/2+gaps[2])/2), 5)
        self.assertAlmostEqual(c["per_fill"], float(sum(gaps)/3), 5)
        self.assertAlmostEqual(c["planned"], shadow_audit.audit(self.j)["exits"]["taken"]["cases"]["baseline"]["planned_net"], 5)

    def test_gaps_carry_sides_and_costs_by_a_separate_calculation(self):
        self.begin()
        self.decide(0, [plan(D[0], "SIM-A"), plan(D[0], "SIM-B"), plan(D[0], "SIM-C", side="short"), plan(D[0], "SIM-D", side="short")])
        days = {"SIM-A": [(100, 103, 98, 102, "0.01"), (90, 97, 89, 96, "0.02")], "SIM-B": [(100, 103, 98, 101, "0"), (102, 104, 100, 103, "0.03")],
                "SIM-C": [(100, 106, 99, 104, "0.04"), (103, 104, 101, 102, "0.05")], "SIM-D": [(100, 102, 97, 98, "0"), (88, 93, 87, 92, "0.06")]}
        self.settle(0, [bar(k, D[n+1], *b[:4], carry=b[4]) for k, v in days.items() for n, b in enumerate(v)])
        with patch.object(ec, "ENOUGH", 2):
            part = ec.report(self.j)["groups"]["taken"]
        def net(key, at, n, times, floor):                                      # n = sessions of carry
            side, carry = 1 if key in ("SIM-A", "SIM-B") else -1, sum(F(b[4]) for b in days[key][:n])
            fee = sum((max(p*F(4, 10000), F(1, 100)) if floor else p*F(4, 10000))/2+p*F(3, 10000) for p in (F(100), F(at)))
            return 100*(side*(at-100)-times*(fee+carry))
        for case, (times, floor) in {"baseline": (1, False), "doubled": (2, False), "one_cent": (1, True), "one_cent_doubled": (2, True)}.items():
            n = lambda *x: net(*x, times, floor)
            # A gaps through its stop on day 2. B leaves at the end. C is stopped on day 1. D gaps to its target on day 2.
            gaps = [n("SIM-A", 90, 2)-n("SIM-A", 96, 2), n("SIM-B", 103, 2)-n("SIM-B", 102, 2), n("SIM-C", 105, 1)-n("SIM-C", 103, 2), n("SIM-D", 90, 2)-(n("SIM-D", 100, 1)+n("SIM-D", 98, 1))/2]
            self.assertAlmostEqual(part["cases"][case]["benefit"], float(sum(gaps)/4), 5)

    def test_a_missing_control_day_withholds_the_group(self):
        self.begin()
        self.decide(0, [plan(D[0], k) for k in ("SIM-A", "SIM-B", "SIM-C")])
        self.settle(0, [bar("SIM-A", D[1], 100, 111, 99, 106)]+[bar(k, d, 100, 103, 99, 102) for k in ("SIM-B", "SIM-C") for d in (D[1], D[2])])
        with patch.object(ec, "ENOUGH", 2):
            self.assertEqual(ec.report(self.j)["groups"]["taken"], dict(status="incomplete", too_few=[], fills=2, cases={}))

    def test_too_few_or_unresolved_is_never_a_result(self):
        self.assertEqual({k: (v["status"], v["cases"]) for k, v in self.many(20).items()}, {"taken": ("too few trades", {}), "shadow": ("no fills", {})})
        for n in (2, 3):
            self.now = max(self.now, sj.next_open(date.fromisoformat(D[n])))
            self.j.miss("Not needed here")
        self.decide(4, [plan(D[4], "SIM-A"), plan(D[4], "SIM-B", "abstain")])
        self.settle(4, [bar("SIM-B", D[5], 100, 111, 99, 106), bar("SIM-B", D[6], 107, 108, 100, 101)])
        with patch.object(ec, "ENOUGH", 2):                                    # One trade has no others to be compared with.
            groups = ec.report(self.j)["groups"]
        self.assertEqual((groups["taken"]["status"], groups["taken"]["cases"], groups["shadow"]["status"]), ("incomplete", {}, "too few trades"))

    def test_the_registered_result_is_complete_and_stands(self):
        doc = json.loads(study.OUT.read_text())
        self.assertEqual((doc["seed"], doc["trades"], [{k: r[k] for k in c} for r, c in zip(doc["rows"], study.cases(), strict=True)]), (20261228, 60_000, study.cases()))
        for r in doc["rows"]:
            mean, limit = r["matched"]["mean"], 10 if abs(r["drift"]) == 100 else 5
            self.assertEqual(r["passed"], {"no skill": abs(mean) <= limit, "skill": mean >= 10, "harm": mean <= -10, "gaps": None}[r["kind"]])
        self.assertEqual(sum(r["passed"] is True for r in doc["rows"]), 34)
        with patch.object(sys, "argv", ["x", "--run"]), self.assertRaisesRegex(SystemExit, "never repeated"):
            study.main()


class Late(Case):
    def begin_with_a_hole(self):
        self.begin()
        self.decide(0, [plan(D[0], "SIM-A")])
        self.first = [bar("SIM-A", D[1], 100, 111, 99, 109)]
        self.settle(0, self.first)

    def add(self, bars, actions=()):
        self.now += timedelta(minutes=5)
        return self.j.late(D[0], bars, actions=actions, evidence=dict(source="A later download", available=self.now.isoformat()))

    def test_a_late_price_completes_the_comparison_and_changes_no_result(self):
        self.begin_with_a_hole()
        before, ledger = shadow_audit.audit(self.j), self.j.ledger()[0].events()
        self.assertEqual(before["exits"]["taken"]["status"], "incomplete")
        self.add([*self.first, bar("SIM-A", D[2], 109, 110, 100, 101)])
        after = shadow_audit.audit(self.j)
        self.assertEqual((after["exits"]["taken"]["status"], after["downside"], self.j.ledger()[0].events()), ("paired", before["downside"], ledger))
        self.assertEqual(self.j.records()[-1]["event"]["added"], [["SIM-A", D[2]]])
        self.j.verify()

    def test_it_may_only_add(self):
        self.begin()
        self.decide(0, [plan(D[0], "SIM-A"), plan(D[0], "SIM-B")])
        with self.assertRaisesRegex(ValueError, "no results yet"):
            self.add([bar("SIM-A", D[1], 100, 111, 99, 109)])
        self.first = [bar("SIM-A", D[1], 100, 111, 99, 109)]
        self.settle(0, self.first, actions=[("SIM-B", D[2])])
        last, b = bar("SIM-A", D[2], 109, 110, 100, 101), bar("SIM-B", D[1], 100, 111, 99, 109)
        keep = [("SIM-B", D[2])]
        for bars, actions, words in ((self.first, keep, "only add"), ([last], keep, "only add"), ([bar("SIM-A", D[1], 100, 112, 99, 109), last], keep, "only add"), ([*self.first, last], [], "only add"),
                                     ([*self.first, b], keep, "would change a result"), ([*self.first, last], [*keep, ("SIM-A", D[1])], "would change a result")):
            with self.subTest(words=words, n=len(bars)), self.assertRaisesRegex(ValueError, words):
                self.add(bars, actions)
        self.assertEqual(len(self.j.records()), 3)
        self.add([*self.first, last], keep)
        self.now += timedelta(minutes=5)
        with self.assertRaisesRegex(ValueError, "once they are final"):
            self.j.late(D[0], [*self.first, last], actions=keep, evidence=dict(source="x", available=(self.now+timedelta(minutes=1)).isoformat()))
