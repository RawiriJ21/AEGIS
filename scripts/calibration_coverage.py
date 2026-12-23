"""Does M2's 95% range hold for a difference in Brier score? Behind CONFIDENCE_DESIGN.md. Generated forecasts only.

Nothing is trained and no price is read. The cases, seed and pass mark were committed before the first run.
Run from the repo root: python3.13 -B scripts/calibration_coverage.py
"""
from math import ceil, sqrt
from multiprocessing import Pool
from pathlib import Path
import random
from statistics import NormalDist, fmean
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import confidence as m2

NORMAL, SEED, RUNS, PASS = NormalDist(), 20261224, 4000, (0.93, 0.97)
PLAIN = dict(sessions=160, hold=1, per=1, common=0.0, together=False, base=0.5, gap=0.10, busy=1.0, skill=True, shock=1)
CASES = {
    "8 blocks, one a day": {},
    "8 blocks, the last one partly filled, five a day": dict(sessions=157, per=5, common=0.3),
    "8 blocks, the last one partly filled, five a day leaning one way": dict(sessions=157, per=5, common=0.3, together=True),
    "8 blocks, no skill": dict(skill=False),
    "20 blocks, one a day": dict(sessions=400),
    "20 blocks, base rate 30%": dict(sessions=400, base=0.3),
    "20 blocks, one to five on 40% of days": dict(sessions=400, per=0, common=0.3, together=True, busy=0.4),
    "40 blocks, five a day leaning one way": dict(sessions=800, per=5, common=0.3, together=True),
    "8 blocks, held five sessions": dict(sessions=320, hold=5, per=3, common=0.3, together=True),
    "20 blocks, held five sessions": dict(sessions=800, hold=5, per=3, common=0.3, together=True),
    "20 blocks, year-long shocks": dict(sessions=400, per=3, common=0.3, together=True, shock=252),   # Expected to fail, as in M2.
}


def held(job):
    """(the range holds the truth, the range is above zero) for one generated test."""
    seed, name = job
    c, rng = {**PLAIN, **CASES[name]}, random.Random(seed)
    size, days, long = max(m2.BLOCK, m2.PER_HOLD*c["hold"]), [], c["shock"] > 1
    daily = [rng.gauss(0, 1) for _ in range(c["sessions"]+c["hold"])]
    for i in range(c["sessions"]):
        if i % c["shock"] == 0:
            slow, lean = rng.gauss(0, 1), rng.choice((-1, 1))
        if rng.random() >= c["busy"]:
            continue
        market = slow if long else sum(daily[i:i+c["hold"]])/sqrt(c["hold"])          # Holds that overlap share their days.
        side, gains = lean if long else rng.choice((-1, 1)), []
        for _ in range(c["per"] or rng.randint(1, 5)):
            p = c["base"]+c["gap"]*(side if c["together"] else rng.choice((-1, 1)))
            won = NORMAL.cdf(sqrt(c["common"])*market+sqrt(1-c["common"])*rng.gauss(0, 1)) < (p if c["skill"] else c["base"])
            gains.append((c["base"]-won)**2-(p-won)**2)
        days.append((i, fmean(gains), 0.0))
    found = m2.expectancy(m2.grouped(days, size, ceil(c["sessions"]/size)))
    truth = c["gap"]**2*(1 if c["skill"] else -1)
    return (None, None) if found["low"] is None else (found["low"] <= truth <= found["high"], found["low"] > 0)


def main():
    print(f"How often the 95% range holds the true Brier difference · {RUNS} runs each · pass is {PASS[0]:.0%} to {PASS[1]:.0%}")
    with Pool(8) as pool:
        for n, name in enumerate(CASES):
            got = pool.map(held, [(SEED+10**6*n+i, name) for i in range(RUNS)], 50)
            shown = [g for g in got if g[0] is not None]
            rate = fmean(g[0] for g in shown)
            print(f"  {name} · {rate:.1%} · {'pass' if PASS[0] <= rate <= PASS[1] else 'FAIL'} · above zero {fmean(g[1] for g in shown):.1%}"
                  f"{f' · withheld {RUNS-len(shown)}' if len(shown) < RUNS else ''}", flush=True)


if __name__ == "__main__":
    main()
