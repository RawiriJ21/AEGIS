"""Run the whole test suite with every processor, one module at a time in its own process. The same tests as `python -m unittest`.

    python3.13 -B run_tests.py            all of them
    python3.13 -B run_tests.py paper      only modules with "paper" in their name

It fails if a test fails, if a module does not finish, or if the number of tests differs from what Python itself finds.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import os
from pathlib import Path
import re
import subprocess
import sys
from time import monotonic

HERE = Path(__file__).resolve().parent
FIRST = ("test_paper_year", "test_book_match", "test_one_account", "test_paper_run")   # The slowest ones start first, so that nothing waits for them at the end.
LIMIT = 1800                                                 # Seconds for one module.
COUNT = "import sys, unittest; s = unittest.defaultTestLoader.discover('.', pattern=sys.argv[1]); print(s.countTestCases())"


def modules(folder, part=""):
    """Test modules in the order they start."""
    found = sorted(p.stem for p in Path(folder).glob("test*.py") if part in p.stem)
    return sorted(found, key=lambda m: (FIRST.index(m) if m in FIRST else len(FIRST), m))


def one(folder, name):
    """(name, tests, skipped, seconds, what went wrong or "")"""
    start = monotonic()
    try:
        done = subprocess.run([sys.executable, "-B", "-m", "unittest", name], cwd=folder, capture_output=True, text=True, timeout=LIMIT)
    except subprocess.TimeoutExpired:
        return name, 0, 0, monotonic()-start, f"did not finish in {LIMIT} seconds"
    ran, skipped = (re.findall(pattern, done.stderr, re.MULTILINE) for pattern in (r"^Ran (\d+) tests? in", r"^OK \(.*?skipped=(\d+)"))
    last = (done.stderr.strip().splitlines() or [""])[-1]
    wrong = "" if not done.returncode and last.startswith("OK") else done.stderr.strip() or f"ended with code {done.returncode} and said nothing"
    return name, int(ran[-1]) if ran else 0, int(skipped[-1]) if skipped else 0, monotonic()-start, wrong


def expected(folder, part=""):
    """The number of tests that Python finds by itself. One that cannot be loaded counts as one test, and fails when it runs. None if they cannot be counted."""
    done = subprocess.run([sys.executable, "-B", "-c", COUNT, f"test*{part}*.py" if part else "test*.py"], cwd=folder, capture_output=True, text=True)
    return int(done.stdout.split()[-1]) if not done.returncode else None


def run(folder, part="", workers=None, out=print):
    """True if everything passed and nothing was left out."""
    start, names = monotonic(), modules(folder, part)
    if not names:
        out("No test module has that name")
        return False
    count = expected(folder, part)
    total = skipped = 0
    wrong, slow = [], []
    with ThreadPoolExecutor(workers or os.cpu_count() or 1) as pool:
        for job in as_completed([pool.submit(one, folder, n) for n in names]):
            name, tests, skips, seconds, text = job.result()
            total, skipped = total+tests, skipped+skips
            slow.append((seconds, name))
            if text:
                wrong.append(name)
                out(f"\nFAILED · {name}\n{text}\n")
    out(f"{total:,} of {'an unknown number of' if count is None else format(count, ',')} tests in {len(names)} modules · {skipped} skipped · {monotonic()-start:.0f} seconds")
    out("Slowest: "+", ".join(f"{n} {s:.0f}s" for s, n in sorted(slow, reverse=True)[:5]))
    if total != count:
        out("The numbers do not agree. Something was left out or could not be loaded")
    if wrong:
        out("Failed: "+", ".join(sorted(wrong)))
    return not wrong and total == count


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("part", nargs="?", default="", help="Only modules whose name contains this")
    parser.add_argument("--workers", type=int, choices=range(1, 65), metavar="1..64", help="Modules at the same time. Every processor if left out")
    args = parser.parse_args(argv)
    return 0 if run(HERE, args.part, args.workers, lambda text: print(text, flush=True)) else 1


if __name__ == "__main__":
    sys.exit(main())
