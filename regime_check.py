"""Predeclared synthetic coverage check for the M3 difference between two states."""
from math import sqrt
from random import Random

from regime_contrast import contrast

SEED, REPEATS = 20261225, 6000
SIZES = (8, 24, 60)
CASES = ("independent", "shared", "opposed", "uneven", "disjoint", "partial")
LOW, HIGH = 0.93, 0.97


def trial(rng, case, size):
    # Two state means per 20-session block. Each tuple is (scored dates, total net bp).
    # Independent blocks, potentially dependent dates within a block.
    first, second = [], []
    truth = 0 if case == "independent" else 12
    extra = {"disjoint": size, "partial": size//2}.get(case, 0)
    for i in range(size+extra):
        a = rng.randint(1, 10) if case == "uneven" else 5
        b = rng.randint(1, 10) if case == "uneven" else 5
        common = rng.gauss(0, 25) if case != "independent" else 0
        x = truth + common + rng.gauss(0, 70/sqrt(a))
        y = (-common if case == "opposed" else common) + rng.gauss(0, 70/sqrt(b))
        first.append((a, x*a) if i < size else (0, 0))
        second.append((b, y*b) if i >= extra else (0, 0))
    interval = contrast(first, second)
    return interval["low"] is not None and interval["low"] <= truth <= interval["high"]


def main():
    failed = 0
    print(f"M3 generated contrasts · seed {SEED} · {REPEATS} repetitions · required 93–97%")
    for case in CASES:
        for size in SIZES:
            rng = Random(f"{SEED}/{case}/{size}")
            coverage = sum(trial(rng, case, size) for _ in range(REPEATS))/REPEATS
            ok = LOW <= coverage <= HIGH
            failed += not ok
            print(f"{case:12} {size:2} blocks per state  {coverage:.2%}  {'pass' if ok else 'FAIL'}")
    print(f"{failed} failed of {len(CASES)*len(SIZES)}. Independent blocks only.")
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
