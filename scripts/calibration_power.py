"""How much evidence would a calibrated probability need? Behind CONFIDENCE_DESIGN.md. Generated forecasts only.

The forecasts are given, not fitted, so nothing is trained. No price, archive or key is read.
Run from the repo root: python3.13 -B scripts/calibration_power.py
"""
from math import ceil, sqrt
from multiprocessing import Pool
from pathlib import Path
import random
from statistics import NormalDist, fmean
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import confidence as m2
from regimes import BLOCK, MIN_BLOCKS, estimate

NORMAL, BASE = NormalDist(), 0.5
CHANCE = 0.8                      # Of finding skill that is really there. The convention in feasibility.py.
PER_HOLD, DRAW_BLOCKS = 8, 20     # Block length and the minimum for resampling, as in M2 (confidence.py).
SEED, RUNS, NOISE_RUNS = 20261223, 2000, 6000
CASES = [(0.05, 1, 0, False), (0.10, 1, 0, False), (0.15, 1, 0, False),
         (0.10, 5, 0.3, False), (0.10, 5, 0.3, True)]


def needed(gap):
    """Independent test forecasts. Each one gains gap² on average, with a spread close to gap."""
    return (NORMAL.inv_cdf(0.975)+NORMAL.inv_cdf(CHANCE))**2/gap**2


def day(rng, gap, per, common, together):
    """Mean Brier gain over the constant forecast on one date. The forecasts are perfectly calibrated."""
    market, side = rng.gauss(0, 1), rng.choice((-gap, gap))
    gains = []
    for _ in range(per):
        p = BASE+(side if together else rng.choice((-gap, gap)))
        won = NORMAL.cdf(sqrt(common)*market+sqrt(1-common)*rng.gauss(0, 1)) < p
        gains.append((BASE-won)**2-(p-won)**2)
    return fmean(gains)


def dates(case):
    return round(needed(case[0])/case[1])


def found(job):
    """One date per session, in M2's own blocks. The last block may be partly filled, and no date is left out."""
    seed, case = job
    rng, count, size = random.Random(seed), dates(case), max(BLOCK, PER_HOLD)
    days = [(i, day(rng, *case), 0.0) for i in range(count)]
    return m2.expectancy(m2.grouped(days, size, ceil(count/size)))["low"] > 0


def found_first(job):
    """The first version, kept to show what changed. It cut every test to 20 equal blocks, so it used fewer forecasts than it said."""
    seed, case = job
    rng, count = random.Random(seed), round(needed(case[0])/case[1])
    size = max(1, count//DRAW_BLOCKS)
    values = {i: day(rng, *case) for i in range(size*DRAW_BLOCKS)}
    return estimate(values, {i: i//size*BLOCK for i in values})["low"] > 0


def looks(seed):
    """No skill at all. Is it "found" when looking once at 40 blocks, or at any look from 8 blocks on?"""
    rng = random.Random(seed)
    values = {i: rng.gauss(0, 1) for i in range(40)}
    hits = [estimate({i: values[i] for i in range(n)}, {i: i*BLOCK for i in range(n)})["low"] > 0
            for n in range(MIN_BLOCKS, 41)]
    return hits[-1], any(hits)


def main():
    with Pool(6) as pool:
        print(f"Chance that a 95% range shows real skill · {RUNS} runs each")
        for n, case in enumerate(CASES):
            gap, per, common, together = case
            jobs = [(SEED+10**6*n+i, case) for i in range(RUNS)]
            rate, first = (fmean(pool.imap_unordered(f, jobs, 50)) for f in (found, found_first))
            count = dates(case)
            print(f"  forecasts {gap:.0%} from the base rate · {per} a day"
                  f"{f', related {common}' if common else ''}{', all leaning one way' if together else ''} · {count*per:,} forecasts on "
                  f"{count:,} dates, {ceil(count/max(BLOCK, PER_HOLD))} blocks · {rate:.2%} · first version {max(1, count//DRAW_BLOCKS)*DRAW_BLOCKS*per:,} forecasts, {first:.2%}")
        once, ever = zip(*pool.imap_unordered(looks, range(SEED, SEED+NOISE_RUNS), 100))
        print(f"No skill, but found anyway · one look {fmean(once):.1%} · a look after every block {fmean(ever):.1%}")
    print(f"20 versions without skill, at least one found · {1-0.975**20:.0%}")
    for hold in (1, 5, 22):
        size = max(BLOCK, PER_HOLD*hold)
        print(f"Held {hold} session(s) · {size}-session blocks · {MIN_BLOCKS} blocks {MIN_BLOCKS*size/252:.1f} years · "
              f"{DRAW_BLOCKS} blocks {DRAW_BLOCKS*size/252:.1f} years")


if __name__ == "__main__":
    main()
