"""Do the 95% ranges in confidence.py hold the truth 93% to 97% of the time? Generated results only."""
import argparse
from collections import defaultdict
from math import sqrt
from multiprocessing import Pool
import os
import random
from statistics import NormalDist, fmean
import sys

import confidence
from study_output import aligned

NORMAL = NormalDist()
# Fixed before the recorded run. Changing any of these makes a new check.
# Check 1 used seed 20261223 and the usual block error. It failed one of 40 cells: uneven dates with 8
# blocks covered 92.6%. Check 2 uses the leave-one-block-out error and a new seed. Cases are the same.
CHECK, SEED, REPEATS, DRAWN_REPEATS = 2, 20261224, 8000, 3000
SIZES, DRAWN_SIZES = (8, 24, 60), (24, 60)
LOW, HIGH = 0.93, 0.97
EDGE, SPREAD = 5.0, 100.0
WIN, LOSS, WIN_SHARE = 190.0, 95.0, 0.35
# trades per date · share of variance common to a date · hold in sessions · chance a session has a signal
CASES = {
    "independent": dict(trades=1, common=0.0, hold=1, active=0.5),
    "no edge": dict(trades=3, common=0.3, hold=1, active=0.5, edge=0.0),
    "same day": dict(trades=5, common=0.3, hold=1, active=0.5),
    "overlap 5": dict(trades=5, common=0.3, hold=5, active=0.9),
    "overlap 10": dict(trades=5, common=0.3, hold=10, active=0.9),
    "changing risk": dict(trades=3, common=0.3, hold=1, active=0.5, risk=True),
    "uneven dates": dict(trades=3, common=0.3, hold=1, active=0.5, bursts=True),
    "small losses, big wins": dict(trades=2, common=0.2, hold=1, active=0.4, skew=True),
}
# Shocks that last about a year are longer than any block. Shown as a known limit, not as a pass mark.
OUTSIDE = {"year-long shocks": dict(trades=3, common=0.3, hold=1, active=0.5, slow=True)}


def truth(case):
    """Exact expectancy and profit factor of the generator."""
    if case.get("skew"):
        gain, loss = WIN_SHARE*WIN, (1-WIN_SHARE)*LOSS
        return gain-loss, gain/loss
    edge, gain, loss = case.get("edge", EDGE), 0, 0
    for size in (0.5, 1.5) if case.get("risk") else (1,):
        s = SPREAD*size
        gain += edge*NORMAL.cdf(edge/s)+s*NORMAL.pdf(edge/s)
        loss += -edge*NORMAL.cdf(-edge/s)+s*NORMAL.pdf(edge/s)
    return edge, gain/loss


def results(rng, case, count):
    """One (session, gain, loss) for each date with a signal. Holds overlap through shared daily shocks."""
    hold, common, edge = case["hold"], case["common"], case.get("edge", EDGE)
    shocks = [rng.gauss(0, 1) for _ in range(count+hold)]
    level = rng.gauss(0, 1)
    size, on, cut, rows = rng.choice((0.5, 1.5)), rng.random() < 0.5, NORMAL.inv_cdf(WIN_SHARE), []
    for day in range(count):
        if case.get("risk") and rng.random() < 0.03:
            size = 2-size
        if case.get("bursts") and rng.random() < 0.04:
            on = not on
        if case.get("slow"):
            level = 0.996*level+sqrt(1-0.996**2)*rng.gauss(0, 1)
        if rng.random() >= ((0.6 if on else 0.03) if case.get("bursts") else case["active"]):
            continue
        market = level if case.get("slow") else sum(shocks[day:day+hold])/sqrt(hold)
        gain = loss = 0
        for _ in range(case["trades"]):
            z = sqrt(common)*market+sqrt(1-common)*rng.gauss(0, 1)
            net = (WIN if z < cut else -LOSS) if case.get("skew") else edge+(size if case.get("risk") else 1)*SPREAD*z
            gain, loss = gain+max(net, 0), loss+max(-net, 0)
        rows.append((day, gain/case["trades"], loss/case["trades"]))
    return rows


def trial(job):
    name, blocks, seed, drawn = job
    case = {**CASES, **OUTSIDE}[name]
    size = max(confidence.BLOCK, confidence.PER_HOLD*case["hold"])
    rng = random.Random(seed)
    totals = confidence.grouped(results(rng, case, blocks*size), size, blocks)
    e = confidence.profit_factor(totals, rng.getrandbits(48)) if drawn else confidence.expectancy(totals)
    return (name, "Profit factor" if drawn else "Expectancy", blocks), e["low"], e["high"]


def run(repeats=REPEATS, drawn=DRAWN_REPEATS, seed=SEED, workers=None):
    jobs = [(name, size, f"{seed}/{name}/{size}/{d}/{i}", d) for name in (*CASES, *OUTSIDE)
            for d, sizes, n in ((False, SIZES, repeats), (True, DRAWN_SIZES, drawn)) for size in sizes for i in range(n)]
    cells = defaultdict(list)
    with Pool(workers or max(1, (os.cpu_count() or 2)-2)) as pool:
        for key, low, high in pool.imap_unordered(trial, jobs, chunksize=100):
            cells[key].append((low, high))
    rows = []
    for name, measure, size in sorted(cells, key=lambda k: ([*CASES, *OUTSIDE].index(k[0]), k[1], k[2])):
        found = cells[name, measure, size]
        target = truth({**CASES, **OUTSIDE}[name])[measure == "Profit factor"]
        shown = [(a, b) for a, b in found if a is not None]
        rows.append(dict(case=name, measure=measure, blocks=size, shown=len(shown)/len(found), ranges=len(shown),
                         covered=fmean(a <= target <= b for a, b in shown) if shown else None,
                         too_high=fmean(a > target for a, b in shown) if shown else None,
                         too_low=fmean(b < target for a, b in shown) if shown else None, required=name in CASES))
    return rows


def passed(rows):
    return all(r["covered"] is not None and LOW <= r["covered"] <= HIGH for r in rows if r["required"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.parse_args(argv)
    print(f"AEGIS · Coverage of 95% ranges · check {CHECK} · seed {SEED} · {REPEATS} repeats · {DRAWN_REPEATS} for profit factor")
    print(f"Blocks are the longer of {confidence.BLOCK} sessions and {confidence.PER_HOLD} holds. Pass mark {LOW:.0%} to {HIGH:.0%}")
    rows = run()
    table = [("Generated case", "Measure", "Blocks", "Shown", "Covered", "Too high", "Too low", "Result")]
    for r in rows:
        ok = r["covered"] is not None and LOW <= r["covered"] <= HIGH
        table.append((r["case"], r["measure"], r["blocks"], f"{r['shown']:.0%}",
                      *("—" if r[k] is None else f"{r[k]:.1%}" for k in ("covered", "too_high", "too_low")),
                      ("pass" if ok else "FAIL") if r["required"] else "outside the design"))
    aligned(table)
    good = passed(rows)
    print("Every required case passed." if good else "At least one required case FAILED. Do not use the ranges.")
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
