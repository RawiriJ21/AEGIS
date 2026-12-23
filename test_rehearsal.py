"""The full rehearsal, and proof that it stops when any step is damaged. Invented data only."""
from contextlib import redirect_stdout
import copy
from io import StringIO
import unittest
from unittest.mock import patch

import book_match
import rehearsal

try:
    import paper_fakes
    import paper_journal
except ImportError:
    paper_journal = None


@unittest.skipIf(paper_journal is None, "The paper branches are not in this checkout")
class Full(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """Run once for real, and keep the slow parts so that each damaged run is quick."""
        cls.kept, cls.matched, real, match = {}, {}, paper_journal.rehearse, book_match.match

        def rehearse(market):
            cls.kept.update(market=market, result=real(market))
            return cls.kept["result"]

        def matched(history, names=None, *rest):
            cls.matched[str(names)] = match(history, names, *rest)
            return cls.matched[str(names)]

        with patch.object(paper_journal, "rehearse", rehearse), patch.object(book_match, "match", matched), patch("socket.socket", side_effect=AssertionError("network")):
            cls.lines = dict(rehearsal.run())

    def damaged(self, step, damage, quick=True):
        change = lambda name, value: damage(copy.deepcopy(value)) if name == step else value
        fast = patch.object(book_match, "match", lambda h, names=None, *_: copy.deepcopy(self.matched[str(names)]))
        with patch.object(paper_journal, "rehearse", lambda m: self.kept["result"]), patch.object(paper_fakes, "Market", lambda day: self.kept["market"]):
            if not quick:
                return list(rehearsal.run(change))
            with fast:
                return list(rehearsal.run(change))

    def test_every_step_agrees(self):
        self.assertEqual(list(self.lines), ["Paper test", "Worked out twice", "Company event dates", "With daily closes", "Own trades", "One ledger", "Momentum", "Benchmark", "Own", "Momentum less benchmark",
                                            "Account in NZD", "Largest stress loss"])
        self.assertRegex(self.lines["Paper test"], r"^(\d+) of \1 checks passed$")
        self.assertIn("3 closed trades agree", self.lines["Own trades"])
        self.assertIn("2 other entries left out", self.lines["Own trades"])
        self.assertIn("days left out 2", self.lines["Momentum"])             # The halted share, and the first day back.
        self.assertIn("1 joined", self.lines["Momentum less benchmark"])
        self.assertEqual(self.damaged("none", None), list(self.lines.items()))

    def test_a_rebalance_day_ends_at_its_closing_price(self):
        log = self.matched["['momentum.unborrowed']"]["log"]
        bought = next(e for e in log if e["kind"] == "order")
        prices = [e["price"] for e in log if e["kind"] == "price" and (e["security"], e["day"]) == (bought["security"], bought["day"])]
        self.assertEqual(len(prices), 2)                                     # The open, then the close, which is always 1% higher.
        self.assertAlmostEqual(prices[-1]/bought["price"], 1.01, 6)

    def test_each_damaged_step_stops(self):
        def fail_one(checks):
            checks[3] = (checks[3][0], False)
            return checks

        def cheaper(log):
            next(e for e in log if e["kind"] == "order")["price"] -= 10_000
            return log

        def poorer(log):
            next(e for e in log if e["kind"] == "deposit")["amount"] //= 100
            return log

        for step, damage, text in (("paper", fail_one, "Paper rehearsal"), ("own", cheaper, "the ledger has USD"), ("own", poorer, "deposit may be missing"),
                                   ("nzd", lambda got: dict(got, currency=got["currency"]+1), "do not add up")):
            with self.subTest(step=step, text=text), self.assertRaisesRegex(ValueError, text):
                self.damaged(step, damage)

    def test_a_damaged_paper_result_stops(self):
        def richer(history):
            history[1]["books"]["momentum.original"]["value"] *= 1+1e-8
            return history
        with self.assertRaisesRegex(ValueError, "report is stopped"):
            self.damaged("history", richer, quick=False)

    def test_command(self):
        for result, code, text in ((iter([("Step", "fine")]), 0, "Every step agrees"), (self.raises(ValueError("broken")), 2, "STOPPED · broken"),
                                   (self.raises(ImportError()), 1, "both the paper and the ledger")):
            with self.subTest(code=code), patch.object(rehearsal, "run", lambda: result), redirect_stdout(StringIO()) as out:
                self.assertEqual(rehearsal.main([]), code)
            self.assertIn(text, out.getvalue())

    @staticmethod
    def raises(exc):
        yield "Step", "fine"
        raise exc


if __name__ == "__main__":
    unittest.main()
