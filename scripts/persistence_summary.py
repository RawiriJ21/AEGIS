"""Tables for PERSISTENCE.md from the saved results of the registered run. It calculates nothing new.

Run from the repo root: python3.13 -B scripts/persistence_summary.py
"""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import persistence_assessment as pa

RESULTS = Path(__file__).resolve().parents[1]/"results"


def load():
    found = {}
    for part in range(1, 7):
        doc = json.loads((RESULTS/f"persistence-{part}.json").read_text())
        if (doc["seed"], doc["runs"]) != (pa.SEED, pa.RUNS):
            raise ValueError("Not the registered run")
        found.update(doc["results"])
    if set(found) != {name for name, _ in pa.cases()}:
        raise ValueError("Cases are missing")
    return found


def main_case(c):
    return c["hold"] == 1 and c["counts"] == pa.UNEVEN and not c["regimes"]


def cell(rows, method, kind):
    """(worst false alarm rate, lowest coverage, verdicts) over all ways a condition can end and last."""
    shown = [r[method] for r in rows if r[method]["shown"] >= 500]
    names = ("kept ", "benefit ") if kind == "money" else ("",)
    verdicts = [r[method]["verdict"] for r in rows]
    if not shown:
        return None, None, verdicts
    return max(r[n+"false"] for r in shown for n in names), min(r[n+"cover"] for r in shown for n in names), verdicts


def validated(found, kind, sessions, method):
    """The longest condition up to which every case passes. A withheld case is not a pass."""
    best = 0
    for length in pa.LENGTHS:
        rows = [found[n] for n, c in pa.cases() if (c["kind"], c["sessions"], c["length"]) == (kind, sessions, length) and main_case(c)]
        if not rows or any(r[method]["verdict"] != "PASS" for r in rows):
            break
        best = length
    return best


def main():
    found = load()
    for kind, tests in (("money", (160, 400, 800, 2016, 4032)), ("brier", (160, 400, 800)), ("ranking", (800,))):
        for sessions in tests:
            print(f"\n{kind} · {sessions} sessions · worst false alarms % / lowest coverage %")
            for length in pa.LENGTHS:
                rows = [found[n] for n, c in pa.cases() if (c["kind"], c["sessions"], c["length"]) == (kind, sessions, length) and main_case(c)]
                if rows:
                    cells = [cell(rows, m, kind) for m in pa.METHODS]
                    print(f"  lasts {length:3} · "+" · ".join(f"{m} "+("withheld" if a is None else f"{100*a:.1f}/{100*b:.1f} {'PASS' if set(v) == {'PASS'} else 'not all'}") for m, (a, b, v) in zip(pa.METHODS, cells)))
            if sessions <= 800:
                print("  validated up to · "+" · ".join(f"{m} {validated(found, kind, sessions, m)}" for m in pa.METHODS))


if __name__ == "__main__":
    main()
