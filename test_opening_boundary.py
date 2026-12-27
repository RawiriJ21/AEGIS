"""T83. No network, no journal outside the generated fixture."""
from datetime import date
from unittest.mock import patch
import paper_inputs as inputs
import paper_run as run
from test_paper_run import Case, DEC, JAN

FIRST, SECOND = date(2027, 1, 4), date(2027, 2, 1)


class Boundary(Case):
    def test_one_shot_marks_are_retained(self):
        self.assertEqual(inputs.opening_plan(JAN, iter([FIRST])), inputs.opening_plan(JAN, [FIRST]))

    def test_one_shot_marks_cannot_hide_a_future_session(self):
        with self.assertRaises(ValueError):
            inputs.opening_plan(JAN, iter([SECOND]))

    def test_caller_cannot_move_the_floor_back(self):
        with self.assertRaises(ValueError):
            inputs.opening_plan(JAN, [DEC], first=DEC)

    def test_a_rebalance_cannot_precede_launch(self):
        with self.assertRaises(ValueError):
            inputs.opening_plan(DEC, [], first=SECOND)

    def test_bad_held_mark_is_caught_before_actions(self):
        self.j.start(DEC)
        self.decide(DEC)
        self.record(DEC)
        self.decide(JAN)
        held = run.ca.positions(self.j.history())
        next(iter(held.values()))["marked"] = str(DEC)
        with patch.object(run.ca, "positions", return_value=held), patch.object(
                run.ca, "read", side_effect=AssertionError("contacted actions feed")):
            with self.assertRaisesRegex(ValueError, "before the first portfolio"):
                self.record(JAN)

    def test_missed_month_does_not_create_an_opening_mark(self):
        with self.assertRaisesRegex(ValueError, "recorded rebalance"):
            inputs.held_plan(JAN, [], [FIRST])
        history = [{"kind": "rebalance", "session": str(FIRST)}]
        self.assertEqual(inputs.held_plan(JAN, history, iter([FIRST])), inputs.opening_plan(JAN, [FIRST]))
