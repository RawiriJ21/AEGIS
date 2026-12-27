"""How often the proposed rule reaches each verdict when the truth is set by hand. T98, invented numbers only.

PYTHONPATH=. python3.13 -B parts_odds.py --make odds.json          # about five minutes on open practice seeds
PYTHONPATH=. python3.13 -B parts_odds.py --use odds.json
The spreads come from the 32 open practice markets. Each draw takes whole markets, so both costs and both comparisons stay together. No registered seed is touched.
"""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import random
from statistics import fmean
import sys

import momentum_parts as mp

W = tuple(mp.al.WORLDS)
TRUTHS = {                                                   # Points against the real 76% account, and against the lent schedule, in the order of W.
    "nothing at all": ([0]*5, [0]*5),
    "holds more, no timing": ([6]*5, [0]*5),
    "+3 in the long fall": ([0, 3, 0, 0, 0], [0, 6, 0, 0, 0]),
    "+3 there, -2 elsewhere": ([-2, 3, -2, -2, -2], [0, 6, 0, 0, 0]),
    "+3 there, -3 elsewhere": ([-3, 3, -3, -3, -3], [0, 6, 0, 0, 0]),
    "+3 there, -6 when rising": ([-6, 3, 0, 0, 0], [0, 6, 0, 0, 0]),
}


def gaps(job):
    world, seed = job
    out = []
    for costs in mp.COSTS:
        _, got = mp.one((world, seed, mp.SESSIONS, costs))
        end = {k: 100*m["months"][-1]/m["months"][0] for k, m in got.items()}
        out.append([end[mp.MOVING]-end["76%"], end[mp.MOVING]-end[mp.LENT]])
    return world, seed, out


def spreads(rows):
    """{world: [[(policy, timing) at each cost] for each market]} around zero, a little wider because 32 markets look calmer than they are."""
    base = {}
    for w in W:
        x = [r[2] for r in rows if r[0] == w]
        mean = [[fmean(m[c][j] for m in x) for j in (0, 1)] for c in range(len(mp.COSTS))]
        more = (len(x)/(len(x)-1))**0.5
        base[w] = [[[(m[c][j]-mean[c][j])*more for j in (0, 1)] for c in range(len(mp.COSTS))] for m in x]
    return base


def odds(base, truth, markets, runs, shock=None, seed=1):
    """Verdicts of `runs` studies. `shock` = (chance, points): a rare large loss for Dynamic alone, already part of the truth."""
    draw, said, right = random.Random(seed), Counter(), 0
    for _ in range(runs):
        found = ({}, {})
        for w, *true in zip(W, *truth):
            each = draw.choices(base[w], k=markets)
            hit = [(shock[1] if draw.random() < shock[0] else 0)-shock[0]*shock[1] for _ in each] if shock else [0]*markets
            for j in (0, 1):
                for i, c in enumerate(mp.COSTS):
                    found[j][w, c] = [m[i][j]+true[j]+h for m, h in zip(each, hit)]
        first, second = (mp._illustrate(f) for f in found)
        said[mp._both(*first, second[1])[0]] += 1
        right += all(low <= truth[j][W.index(w)] <= high for j, (_, rows) in enumerate((first, second)) for (w, _), (low, high) in rows.items())
    return {k: said[k]/runs for k in ("USEFUL", "UNCLEAR", "NOT WORTH IT EVERYWHERE")}, right/runs


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--make", type=Path)
    group.add_argument("--use", type=Path)
    args = parser.parse_args(argv)
    if args.make:
        with ProcessPoolExecutor(8) as pool:
            args.make.write_text(json.dumps(list(pool.map(gaps, [(w, s) for w in W for s in mp.PRACTICE]))))
        return 0
    rows = json.loads(args.use.read_text())
    base = spreads(rows)
    seen = [[fmean(m[2][0][j] for m in rows if m[0] == w) for w in W] for j in (0, 1)]
    print(f"{'':38}{'useful':>9}{'unclear':>9}{'not worth':>11}{'all twenty intervals right':>28}")
    for n in (512, 1024):
        for name, truth in {**TRUTHS, "as the practice looked": seen}.items():
            said, right = odds(base, truth, n, 300)
            print(f"{n:5}  {name:31}"+"".join(f"{100*v:{k}.1f}%" for v, k in zip(said.values(), (8, 8, 10)))+f"{100*right:27.1f}%")
    for shock in ((0.01, -60), (0.002, -100)):
        said, right = odds(base, TRUTHS["nothing at all"], 512, 300, shock)
        print(f"  512  nothing, {shock[1]} once in {1/shock[0]:<12.0f}"+"".join(f"{100*v:{k}.1f}%" for v, k in zip(said.values(), (8, 8, 10)))+f"{100*right:27.1f}%")
    return 0


if __name__ == "__main__":
    sys.exit(main())
