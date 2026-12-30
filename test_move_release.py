"""A real move of 25% after an exit may join the comparison, once two sources agree. Invented data in temporary folders."""
from copy import deepcopy
from datetime import timedelta
import unittest
from unittest.mock import patch

import exit_control
import shadow_audit
import shadow_journal
from test_shadow_journal import Case, D, bar, plan


class Release(Case):
    def begin_with_a_move(self, opening=140, actions=(), first=None):
        self.begin()
        self.decide(0, [plan(D[0], "SIM-A")])
        self.bars = [first or bar("SIM-A", D[1], 100, 111, 99, 109), bar("SIM-A", D[2], opening, opening+1, opening-1, opening)]
        self.settle(0, self.bars, actions=actions)

    def facts(self, **more):
        seen = self.now.isoformat()
        out = dict(session=D[0], security_id="SIM-A", day=D[2], second=dict(source="Another exchange feed", previous_close="109.20", open="139.50", seen=seen), actions=dict(source="Company notices", covers=D[2], found="none", seen=seen), by="Rawiri")
        for k, v in more.items():
            out[k] = dict(out[k], **v) if isinstance(v, dict) else v
        return out

    def test_two_sources_release_it_and_no_result_changes(self):
        self.begin_with_a_move()
        before, ledger = shadow_audit.audit(self.j), self.j.ledger()[0].events()
        self.assertEqual(before["exits"]["taken"]["status"], "incomplete")
        self.j.release(self.facts())
        event = self.j.records()[-1]["event"]
        after = shadow_audit.audit(self.j)
        self.assertEqual((after["exits"]["taken"]["status"], after["downside"], after["opportunity"], self.j.ledger()[0].events()), ("paired", before["downside"], before["opportunity"], ledger))
        # Sold at the target of 110, while holding on would have ended at 140: +1000 bp against +4000, before costs of about 10 each.
        self.assertAlmostEqual(float(after["exits"]["taken"]["cases"]["baseline"]["benefit"]), -3000+1.5, places=6)
        self.assertEqual((event["saved"], event["by"]), (dict(previous_close="109", open="140"), "Rawiri"))
        self.assertEqual(exit_control.report(self.j)["groups"]["taken"]["status"], "too few trades")
        self.j.verify()
        with self.assertRaisesRegex(ValueError, "Already released"):
            self.j.release(self.facts())

    def test_what_is_not_proven_stays_withheld(self):
        self.begin_with_a_move()
        early, late = (self.now-timedelta(days=1)).isoformat(), (self.now+timedelta(minutes=1)).isoformat()
        wrong = [(dict(second=dict(open="138.50")), "more than 1%"), (dict(second=dict(previous_close="105")), "more than 1%"), (dict(second=dict(source="invented DAILY bars.")), "another source"), (dict(second=dict(source="Bars")), "another source"),
                 (dict(actions=dict(found="split")), "corporate action"), (dict(actions=dict(covers=D[1])), "that very day"), (dict(second=dict(seen=early)), "after that session"), (dict(actions=dict(seen=late)), "after that session"),
                 (dict(by=" "), "name"), (dict(security_id="SIM-B"), "no result"), (dict(session=D[1]), "no result"), (dict(day=D[1]), "after a known exit"), (dict(day=D[3]), "do not show"), (dict(second=dict(open="nan")), "")]
        for change, words in wrong:
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, words):
                self.j.release(self.facts(**change))
        short = deepcopy(self.facts())
        del short["actions"]
        with self.assertRaisesRegex(ValueError, "needs the trade"):
            self.j.release(short)
        self.assertEqual((len(self.j.records()), shadow_audit.audit(self.j)["exits"]["taken"]["status"]), (3, "incomplete"))

    def test_nobody_is_no_second_source(self):
        self.begin_with_a_move()
        for change in (dict(second=dict(source="unknown")), dict(second=dict(source="not available")), dict(second=dict(source="Not known")), dict(actions=dict(source="N/A")), dict(by="TBD")):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "Name both sources"):
                self.j.release(self.facts(**change))

    def test_other_letters_are_no_other_source(self):
        self.begin_with_a_move()
        for name in ("\uff29nvented \uff24aily \uff22ars", "Invénted Daily Bars", "\U0001d408nvented Daily Bars", "INVENTED-DAILY-BARS", "daily bars"):
            with self.subTest(ascii(name)), self.assertRaisesRegex(ValueError, "another source"):
                self.j.release(self.facts(second=dict(source=name)))
        self.assertEqual(len(self.j.records()), 3)
        self.j.release(self.facts(second=dict(source="Börse Zweitquelle")))                  # A real second source with an accent stays welcome.
        self.assertEqual(shadow_audit.audit(self.j)["exits"]["taken"]["status"], "paired")

    def test_mixed_letters_are_refused_and_a_whole_foreign_name_is_not(self):
        self.begin_with_a_move()
        for name in ("\u0391nother feed", "\u0410nother feed"):                                   # A Greek and a Cyrillic A.
            with self.subTest(ascii(name)), self.assertRaisesRegex(ValueError, "mixes alphabets"):
                self.j.release(self.facts(second=dict(source=name)))
        with self.assertRaisesRegex(ValueError, "mixes alphabets"):
            self.j.release(self.facts(actions=dict(source="Comp\u0430ny notices")))
        self.assertRegex(shadow_journal.unproven([], self.facts()), "Name both sources")            # Nothing saved, so nothing to compare with.
        self.j.release(self.facts(second=dict(source="\u041c\u043e\u0441\u043a\u043e\u0432\u0441\u043a\u0430\u044f \u0431\u0438\u0440\u0436\u0430")))      # Moscow Exchange, in its own letters.
        self.assertEqual(shadow_audit.audit(self.j)["exits"]["taken"]["status"], "paired")

    def test_a_whole_name_in_look_alike_letters_is_the_same_source(self):
        """CBOE on a Russian or Greek keyboard, or with a zero, is still CBOE. Names that only share some letters stay apart."""
        for saved, typed in (("CBOE", "CB0E"), ("Alpaca", "A1paca"), ("Tiger", "T1ger"), ("XETA", "\u03a7\u0395\u03a4\u0391"), ("\u0421\u0412\u041e\u0415", "CBOE")):
            with self.subTest(typed=ascii(typed)):
                self.assertRegex(shadow_journal.unproven([dict(kind="results", session=D[0], evidence=dict(source=saved))], self.facts(second=dict(source=typed))), "another source")
        for saved, typed in (("CBOE", "NYSE"), ("Alpaca", "Tiger"), ("Feed 1", "Feed 2"), ("CBOE", "\u041c\u043e\u0441\u043a\u043e\u0432\u0441\u043a\u0430\u044f")):
            with self.subTest(typed=ascii(typed)):
                self.assertIsNone(shadow_journal.unproven([dict(kind="results", session=D[0], evidence=dict(source=saved))], self.facts(second=dict(source=typed))))

    def test_an_old_weak_release_stays_in_the_journal_and_counts_for_nothing(self):
        """Accepted by an earlier version. The journal still verifies, no record changes, and the comparison leaves it out."""
        for change in (dict(second=dict(source="\uff29nvented Daily Bars")), dict(second=dict(source="unknown")), dict(actions=dict(source="..."))):
            with self.subTest(change=ascii(change)):
                self.setUp()
                self.begin_with_a_move()
                with patch.object(shadow_journal, "unproven", lambda *a: None):
                    self.j.release(self.facts(**change))
                    self.assertEqual(shadow_audit.audit(self.j)["exits"]["taken"]["status"], "paired")
                before = self.j.records()
                self.assertEqual((shadow_audit.audit(self.j)["exits"]["taken"]["status"], self.j.verify()["set_aside"], self.j.records()), ("incomplete", 1, before))
                self.j.release(self.facts())                                                # Real proof may still come.
                self.assertEqual((shadow_audit.audit(self.j)["exits"]["taken"]["status"], self.j.verify()["set_aside"]), ("paired", 1))

    def test_a_known_corporate_action_wins(self):
        self.begin_with_a_move(54, actions=[("SIM-A", D[2])])
        with self.assertRaisesRegex(ValueError, "corporate action"):
            self.j.release(self.facts(second=dict(open="54")))

    def test_an_action_found_later_withdraws_a_release(self):
        self.begin(hold=3)
        self.decide(0, [plan(D[0], "SIM-A", hold=3)])
        self.bars = [bar("SIM-A", D[1], 100, 111, 99, 109), bar("SIM-A", D[2], 54, 55, 53, 54)]
        self.settle(0, self.bars, when=self.now+timedelta(days=4))
        self.j.release(self.facts(second=dict(open="54")))
        self.now += timedelta(minutes=5)
        self.j.late(D[0], [*self.bars, bar("SIM-A", D[3], 54, 55, 53, 54)], actions=[("SIM-A", D[2])], evidence=dict(source="A later list", available=self.now.isoformat()))
        self.assertEqual(shadow_audit.audit(self.j)["exits"]["taken"]["status"], "incomplete")
        self.j.verify()

    def test_a_move_that_decides_the_result_or_is_small_is_refused(self):
        self.begin_with_a_move(first=bar("SIM-A", D[1], 100, 105, 99, 104))         # Still open when it jumps, so the result itself is unknown.
        with self.assertRaisesRegex(ValueError, "after a known exit"):
            self.j.release(self.facts())

    def test_one_release_does_not_free_another_share(self):
        self.begin()
        self.decide(0, [plan(D[0], "SIM-A"), plan(D[0], "SIM-B")])
        self.settle(0, [b for k in ("SIM-A", "SIM-B") for b in (bar(k, D[1], 100, 111, 99, 109), bar(k, D[2], 140, 141, 139, 140))])
        self.j.release(self.facts())
        self.assertEqual(shadow_audit.audit(self.j)["exits"]["taken"]["status"], "incomplete")
        self.j.release(self.facts(security_id="SIM-B"))
        self.assertEqual(shadow_audit.audit(self.j)["exits"]["taken"]["status"], "paired")

    def test_a_forged_release_is_found(self):
        self.begin_with_a_move()
        real = shadow_journal._release
        with patch.object(shadow_journal, "_release", lambda *a: dict(real(*a), saved=dict(previous_close="138", open="140"))):
            self.j.release(self.facts())
        with self.assertRaisesRegex(ValueError, "does not follow from its inputs"):
            self.j.verify()

    def test_a_small_move_needs_nothing(self):
        self.begin_with_a_move(136)
        self.assertEqual(shadow_audit.audit(self.j)["exits"]["taken"]["status"], "paired")
        with self.assertRaisesRegex(ValueError, "below 25%"):
            self.j.release(self.facts(second=dict(open="136")))


if __name__ == "__main__":
    unittest.main()
