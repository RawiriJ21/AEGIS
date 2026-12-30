"""The integrations read the engine. The engine does not read them, so none of them can change a decision, a size or a record. Offline."""
import ast
from contextlib import redirect_stdout
import importlib
from io import StringIO
from pathlib import Path
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
BUILT = {"market_facts", "second_source", "account_join", "cost_parts", "account_diagnostics", "decision_record", "fair_comparison", "company_evidence"}


def imports(path):
    """Every module that a file imports, also inside its functions."""
    out = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            out |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            out.add(node.module.split(".")[0])
    return out


class Boundaries(unittest.TestCase):
    def test_no_engine_program_imports_an_integration(self):
        engine = [p for p in [*HERE.glob("*.py"), *HERE.glob("swing/*.py")] if p.stem not in BUILT and not p.stem.startswith("test_")]
        self.assertGreater(len(engine), 100)
        self.assertEqual({p.stem: sorted(imports(p) & BUILT) for p in engine if imports(p) & BUILT}, {})

    def test_every_integration_runs_without_a_network(self):
        with patch("socket.socket", side_effect=AssertionError("a network was used")):
            for name in ("market_facts", "account_join", "decision_record", "fair_comparison", "company_evidence", "account_diagnostics"):
                with self.subTest(name), redirect_stdout(StringIO()) as out:
                    self.assertFalse(importlib.import_module(name).main(["--demo"]))
                    self.assertIn("INVENTED", out.getvalue().upper())


if __name__ == "__main__":
    unittest.main()
