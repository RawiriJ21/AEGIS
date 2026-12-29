"""The runner must fail whenever a normal run would, and whenever it left something out."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import run_tests as rt

GOOD = "import unittest\nclass A(unittest.TestCase):\n    def test_a(self): pass\n    def test_b(self): pass\n"


class Runner(unittest.TestCase):
    def go(self, part="", **files):
        lines = []
        with TemporaryDirectory() as folder:
            for name, text in files.items():
                (Path(folder)/f"{name}.py").write_text(text)
            return rt.run(folder, part, 2, lines.append), "\n".join(lines)

    def test_everything_passes_and_is_counted(self):
        good, text = self.go(test_one=GOOD, test_two=GOOD, helper="raise SystemExit")
        self.assertTrue(good)
        self.assertIn("4 of 4 tests in 2 modules · 0 skipped", text)

    def test_every_way_to_go_wrong(self):
        for name, bad in (("failure", GOOD.replace("test_b(self): pass", "test_b(self): self.fail('here it is')")), ("error", GOOD.replace("test_b(self): pass", "test_b(self): 1/0")),
                          ("import", "import nothing_like_this"), ("syntax", "def"), ("leaves early", GOOD.replace("test_b(self): pass", "test_b(self): __import__('os')._exit(0)")),
                          ("a crash after the last test", "import atexit, os\n"+GOOD+"atexit.register(os._exit, 3)\n"),
                          ("unexpected success", GOOD.replace("    def test_b", "    @unittest.expectedFailure\n    def test_b"))):
            with self.subTest(name):
                good, text = self.go(test_one=GOOD, test_two=bad)
                self.assertFalse(good)
                self.assertIn("FAILED · test_two", text)     # Named by itself, not only through the count.
                self.assertNotIn("FAILED · test_one", text)
        self.assertIn("here it is", self.go(test_two=GOOD.replace("test_b(self): pass", "test_b(self): self.fail('here it is')"))[1])

    def test_a_skipped_test_is_shown(self):
        good, text = self.go(test_one=GOOD.replace("    def test_b", "    @unittest.skip('later')\n    def test_b"))
        self.assertTrue(good)
        self.assertIn("2 of 2 tests in 1 modules · 1 skipped", text)

    def test_a_module_that_is_left_out_is_noticed(self):
        with patch.object(rt, "modules", lambda folder, part="": ["test_one"]):
            good, text = self.go(test_one=GOOD, test_two=GOOD)
        self.assertFalse(good)
        self.assertIn("2 of 4", text)
        self.assertIn("left out", text)

    def test_one_that_never_ends(self):
        with patch.object(rt, "LIMIT", 1):
            good, text = self.go(test_one=GOOD.replace("test_b(self): pass", "test_b(self): __import__('time').sleep(30)"))
        self.assertFalse(good)
        self.assertIn("did not finish", text)

    def test_only_some_modules(self):
        good, text = self.go("two", test_one="raise ValueError", test_two=GOOD)
        self.assertTrue(good)
        self.assertIn("2 of 2 tests in 1 modules", text)
        self.assertFalse(self.go("nothing", test_one=GOOD)[0])

    def test_the_slow_ones_start_first_and_exist(self):
        names = rt.modules(rt.HERE)
        self.assertEqual(tuple(names[:len(rt.FIRST)]), rt.FIRST)
        self.assertEqual(set(names), {p.stem for p in rt.HERE.glob("test*.py")})


if __name__ == "__main__":
    unittest.main()
