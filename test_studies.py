from pathlib import Path
import re
import unittest

STATUS = {"passed", "failed", "parked", "exploratory", "paused", "audit"}
TEXT = (Path(__file__).parent/"STUDIES.md").read_text()
ROWS = [[c.strip() for c in line.strip("|\n").split("|")] for line in TEXT.splitlines() if re.match(r"\| S\d", line)]


class Register(unittest.TestCase):
    def test_every_study_has_an_id_a_status_and_a_linked_record(self):
        self.assertGreaterEqual(len(ROWS), 16)
        self.assertEqual([r[0] for r in ROWS], [f"S{i:02}" for i in range(1, len(ROWS)+1)])
        for r in ROWS:
            with self.subTest(study=r[0]):
                self.assertEqual(len(r), 6)
                self.assertTrue(all(r))
                self.assertIn(r[4], STATUS)
                number, link = re.search(r"\[#(\d+)\]\(https://github\.com/RawiriJ21/AEGIS/pull/(\d+)\)$", r[5]).groups()
                self.assertEqual(number, link)

    def test_summary_matches_the_table(self):
        self.assertEqual(sum(r[4] == "passed" for r in ROWS), 2)
        self.assertIn(f"Two studies in {len(ROWS)} passed", TEXT)


if __name__ == "__main__":
    unittest.main()
