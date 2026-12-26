"""T76. Freeze the information given to a simulated allocation method."""
from dataclasses import replace
import unittest

import adaptive_risk as risk
import allocation
import capital_use as use


class Cutoff(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tape = allocation.crowd(5, "alone", count=10)
        cls.policy = risk.revised("balanced", carry_close=True)

    def test_only_closed_sessions_are_available(self):
        seen = []
        def check(room, turn):
            self.assertEqual(len(room["bars"]), room["i"] + 1)
            seen.append(room["i"])
            return allocation.priority(room, turn)
        use.account(self.tape, self.policy, allocate=check)
        self.assertTrue(seen)

    def test_preserving_keys_cannot_change_setup_or_volume(self):
        for change in ("volume", "target"):
            def edit(room, turn):
                return [(s, v*2, None) if change == "volume" else
                        (replace(s, target=s.target*2), v, None) for s, v in turn]
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "setup"):
                use.account(self.tape, self.policy, allocate=edit)

    def test_allocator_cannot_turn_off_the_account_limits(self):
        def edit(room, turn):
            room["off"].add("trade")
            room["assets"].clear()
            room["bars"][0].clear()
            return allocation.priority(room, turn)
        self.assertEqual(use.account(self.tape, self.policy, allocate=edit),
                         use.account(self.tape, self.policy))

    def test_share_ceiling_is_whole_and_nonnegative(self):
        for cap in (False, -1, 0.5, float("nan")):
            def edit(room, turn):
                return [(s, v, cap) for s, v in turn]
            with self.subTest(cap=cap), self.assertRaisesRegex(ValueError, "ceiling"):
                use.account(self.tape, self.policy, allocate=edit)
