"""The joined audit of a shadow journal. Hand examples on invented bars in temporary folders."""
import contextlib
from datetime import timedelta
import io
import unittest
from unittest.mock import patch

import payoff_downside
import payoffs
import shadow_audit as sa
from test_shadow_journal import Case, D, bar, plan


class Audit(Case):
    def three_trades(self, last=108, actions=()):
        """Two targets on the first date, one stop on the second. Entries at 100, no carry."""
        self.begin()
        self.decide(0, [plan(D[0], "SIM-A"), plan(D[0], "SIM-B"), plan(D[0], "SIM-C", "abstain")])
        self.decide(1, [plan(D[1], "SIM-A", side="short")])
        up = lambda key, close: [bar(key, D[1], 100, 111, 99, 109), bar(key, D[2], 109, 112, 100, close)]
        self.settle(0, [*up("SIM-A", 112), *up("SIM-B", 104), bar("SIM-C", D[1], 100, 101, 94, 96), bar("SIM-C", D[2], 96, 97, 90, 91)], actions=actions)
        self.settle(1, [bar("SIM-A", D[2], 100, 106, 99, 104), bar("SIM-A", D[3], 104, 109, 103, last)])
        return sa.audit(self.j)

    def test_all_four_reports_describe_the_same_trades(self):
        doc = self.three_trades()
        # 5 bp on each leg at its own price. Targets 1000-10.5. The short stop -500-10.25.
        taken = doc["exits"]["taken"]["cases"]["baseline"]
        self.assertEqual(taken["planned_net"], (989.5-510.25)/2)
        self.assertAlmostEqual(taken["control_net"], ((1189.4+389.8)/2-810.4)/2)
        self.assertAlmostEqual(taken["benefit"], (199.9+300.15)/2)
        self.assertEqual(taken["benefit_per_fill"], round((2*199.9+300.15)/3, 6))
        self.assertEqual((taken["gains_given_up"], taken["gains_added"], taken["losses_avoided"], taken["losses_added"], taken["largest_gain_given_up"]), (199.9, 599.7, 300.15, 0, 199.9))
        self.assertEqual(doc["downside"]["sections"]["all"]["cases"]["baseline"]["distribution"]["mean"], taken["planned_net"])
        self.assertEqual(doc["opportunity"]["sections"]["all"]["cases"]["baseline"]["known_kept"]["expectancy"], taken["planned_net"])
        self.assertEqual((doc["agreement"], doc["candidates"], doc["exits"]["taken"]["sessions_held"], doc["exits"]["taken"]["control_sessions"]), (12, 4, 1, 2))
        self.assertEqual((doc["opportunity"]["roster"], doc["downside"]["roster"], doc["promotion"]), ("complete", "complete", False))
        shadow = doc["exits"]["shadow"]["cases"]["baseline"]            # Skipped trades never mix with the ones that were taken.
        self.assertEqual((doc["exits"]["shadow"]["fills"], shadow["planned_net"], shadow["control_net"]), (1, -509.75, -909.55))

    def test_the_journal_keeps_its_corporate_actions_in_the_exit_comparison(self):
        doc = self.three_trades(actions=[("SIM-A", D[2])])               # After both targets. Only the control crosses it.
        taken = doc["exits"]["taken"]
        self.assertEqual((taken["status"], taken["incomplete_sessions"], taken["cases"]), ("incomplete", [D[0]], {}))
        self.assertEqual((doc["exits"]["taken/short"]["status"], doc["exits"]["taken/short"]["overall"]), ("paired", "incomplete"))
        self.assertEqual(doc["downside"]["sections"]["all"]["status"], "known fills")
        self.assertEqual(doc["agreement"], 12)

    def test_an_unknown_in_the_journal_is_unknown_everywhere(self):
        self.begin()
        self.decide(0, [plan(D[0], "SIM-A", side="short"), plan(D[0], "SIM-B")])
        self.settle(0, [bar("SIM-A", D[1], 100, 102, 98, 100), bar("SIM-A", D[2], 80, 81, 79, 80), bar("SIM-B", D[1], 100, 111, 99, 109), bar("SIM-B", D[2], 109, 110, 108, 109)], actions=[("SIM-A", D[2])])
        doc = sa.audit(self.j)
        self.assertEqual((doc["exits"]["taken"]["status"], doc["downside"]["sections"]["all"]["status"], doc["opportunity"]["sections"]["all"]["status"]), ("incomplete",)*3)
        for part in (doc["exits"]["taken/long"], doc["downside"]["sections"]["long"], doc["opportunity"]["sections"]["long"]):
            self.assertEqual(part["overall"], "incomplete")

    def test_a_missing_bar_after_the_exit_withholds_only_the_comparison(self):
        self.begin()
        self.decide(0, [plan(D[0], "SIM-A")])
        self.settle(0, [bar("SIM-A", D[1], 100, 111, 99, 109)])
        doc = sa.audit(self.j)
        self.assertEqual((doc["exits"]["taken"]["status"], doc["downside"]["sections"]["all"]["status"]), ("incomplete", "known fills"))

    def test_later_results_are_used_and_early_ones_must_repeat(self):
        self.begin()
        self.decide(0, [plan(D[0], "SIM-A"), plan(D[0], "SIM-B")])
        a, b = ([bar(k, D[1], 100, 111, 99, 109), bar(k, D[2], 109, 110, 108, 109)] for k in ("SIM-A", "SIM-B"))
        self.settle(0, a)
        self.assertEqual(sa.audit(self.j)["exits"]["taken"]["status"], "incomplete")
        self.settle(0, a+b, when=self.now+timedelta(minutes=1))
        self.assertEqual((sa.audit(self.j)["exits"]["taken"]["status"], sa.audit(self.j)["exits"]["taken"]["fills"]), ("paired", 2))
        with patch.object(sa, "_same", side_effect=lambda o, seen=[]: seen.append(1) or {"n": len(seen)}), self.assertRaisesRegex(ValueError, "own results"):
            sa.exits(self.j)

    def test_sessions_that_still_wait_are_left_out_together(self):
        self.begin()
        self.decide(0, [plan(D[0], "SIM-A")])
        self.decide(1, [plan(D[1], "SIM-B")])
        self.assertEqual(sa.audit(self.j)["candidates"], 0)
        self.settle(1, [bar("SIM-B", D[2], 100, 111, 99, 109), bar("SIM-B", D[3], 109, 110, 108, 109)])   # The later one first.
        doc = sa.audit(self.j)
        self.assertEqual((doc["candidates"], doc["exits"], doc["downside"]), (0, {}, None))

    def test_a_session_after_a_waiting_one_gets_no_head_start(self):
        self.begin()
        for n in range(3):
            self.decide(n, [plan(D[n], "SIM-A")])
        for n in (0, 2):                                                   # The session between them still waits.
            self.settle(n, [bar("SIM-A", D[n+1], 100, 111, 99, 109), bar("SIM-A", D[n+2], 109, 110, 108, 109)])
        doc = sa.audit(self.j)
        self.assertEqual((doc["through"], doc["candidates"], doc["exits"]["taken"]["fills"], len(sa.exits(self.j))), (D[0], 1, 1, 1))

    def test_a_journal_that_does_not_repeat_is_not_audited(self):
        self.three_trades()
        with patch.object(self.j, "verify", side_effect=ValueError("does not follow from its inputs")), self.assertRaisesRegex(ValueError, "does not follow"):
            sa.audit(self.j)

    def test_a_disagreement_or_other_costs_stop_the_audit(self):
        self.three_trades()
        real = payoff_downside.report
        def shifted(*args, **more):
            doc = real(*args, **more)
            doc["sections"]["all"]["cases"]["doubled"]["distribution"]["mean"] += 0.001
            return doc
        with patch.object(payoff_downside, "report", shifted), self.assertRaisesRegex(ArithmeticError, r"all, doubled"):
            sa.audit(self.j)
        with patch.object(self.j, "verify"), patch.object(payoffs, "COSTS", dict(spread_bps=1, slippage_bps=1)), self.assertRaisesRegex(ValueError, "another experiment"):
            sa.audit(self.j)

    def test_crowded_sessions_and_the_weight(self):
        docs = [dict(session=s, groups=dict(taken=dict(status="paired", counts=dict(traded=n), sessions_held=1, control_sessions=2, cases={k: dict(planned_net=0, control_net=-x, mean_benefit=x, avoided_loss_sum=0, sacrificed_gain_sum=0,
                added_loss_sum=0, added_gain_sum=0, largest_forgone_gain=None) for k in payoffs.CASES}))) for s, n, x in (("a", 10, -30), ("b", 1, 50))]
        c = sa.pooled(docs, "taken")["cases"]["baseline"]
        self.assertEqual((c["benefit"], c["benefit_per_fill"], c["sign_depends_on_weight"]), (10, sa.Fraction(-250, 11), True))

    def test_the_demo_runs_and_promises_nothing(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(sa.main(["--demo"]), 0)
        self.assertIn("8 shared averages agree", out.getvalue())
        self.assertIn("INVENTED DATA", out.getvalue())
        self.assertIn("No calibrated probability", out.getvalue())


if __name__ == "__main__":
    unittest.main()
