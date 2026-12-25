"""Do our ranges survive long market conditions? The registered assessment behind PERSISTENCE.md. Generated numbers only, nothing is trained.

Cases, seed, methods and marks were committed before the only recorded run. Failures stay.
Run one part from the repo root: python3.13 -B scripts/persistence_assessment.py --part 1
"""
import argparse
from functools import lru_cache
from itertools import accumulate
import json
from math import ceil, sqrt
from multiprocessing import Pool
from pathlib import Path
import random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import confidence as m2

SEED, RUNS, FALSE, COVER = 20261227, 10_000, 0.035, (0.93, 0.97)
m2.quantile = lru_cache(None)(m2.quantile)                    # The same numbers, looked up once.
LENGTHS, ENDS, LASTS = (1, 5, 20, 60, 126, 252), ("fixed", "random", "fading"), ("shock", "lean", "both")
UNEVEN = (0, 0, 1, 2, 3, 5, 9)
SHARED, NOISE, EDGE = 0.3, 100.0, 10.0                       # Share of a trade's variance from the market, its size in bp, and the true edge where there is one.
METHODS = ("M2", "1x", "2x", "4x", "conditions", "widest")
PLAIN = dict(kind="money", length=1, ends="random", lasts="both", sessions=400, hold=1, counts=UNEVEN, regimes=False)


def cases():
    """[(name, case)] in a fixed order. Each one's place in the list gives its random numbers."""
    out = [dict(PLAIN, length=n, ends=e, lasts=w, sessions=s) for s in (160, 400, 800) for n in LENGTHS for e in ENDS for w in LASTS]
    out += [dict(PLAIN, length=n, ends=e, sessions=s) for s in (2016, 4032) for n in (60, 126, 252) for e in ENDS]
    out += [dict(PLAIN, length=n, sessions=800, **more) for n in (20, 60) for more in (dict(hold=5), dict(hold=10), dict(counts=(1,)), dict(counts=(5,)), dict(regimes=True))]
    out += [dict(PLAIN, kind="brier", length=n, sessions=s) for s in (160, 400, 800) for n in LENGTHS]
    out += [dict(PLAIN, kind="ranking", length=n, sessions=800) for n in LENGTHS]
    return [(f"{n:03} {c['kind']} · {c['sessions']} sessions · {c['ends']} {c['length']} · {c['lasts']}"+"".join(f" · {k} {c[k]}" for k in ("hold", "counts", "regimes") if c[k] != PLAIN[k]), c) for n, c in enumerate(out)]


def conditions(rng, n, length, ends):
    """(one value per session, the number of the condition it belongs to). A slowly fading condition has no numbers."""
    if ends == "fading":
        keep = 0.5**(1/length)
        x, out = rng.gauss(0, 1), []
        for _ in range(n):
            out.append(x)
            x = keep*x+sqrt(1-keep*keep)*rng.gauss(0, 1)
        return out, None
    x, number, out, names, left = rng.gauss(0, 1), 0, [], [], rng.randint(1, length)      # The test starts somewhere inside a condition.
    for _ in range(n):
        out.append(x)
        names.append(number)
        left -= 1
        if left == 0 if ends == "fixed" else rng.random() < 1/length:
            x, number, left = rng.gauss(0, 1), number+1, length
    return out, names


def world(rng, c):
    """[(session, kept mean or None, benefit, share skipped)] and the condition numbers. True kept result and true benefit are exactly zero.

    A day's trades share the market. Their own noise is added as the mean of so many independent draws, which is exact.
    """
    n, h = c["sessions"], c["hold"]
    slow, names = conditions(rng, n+h, c["length"], c["ends"])
    lean, other = conditions(rng, n+h, c["length"], c["ends"])
    lasting = c["lasts"] != "lean"
    shock = slow if lasting else [rng.gauss(0, 1) for _ in range(n+h)]
    calm, _ = conditions(rng, n, 60, "random") if c["regimes"] else (None, None)
    root, rows, gauss, uniform = sqrt(1-SHARED)*NOISE, [], rng.gauss, rng.random
    for i in range(n):
        wild = calm is not None and calm[i] > 0
        size = rng.choice(c["counts"])*(2 if wild else 1)
        if not size:
            continue
        chance = 0.5 if c["lasts"] == "shock" else 0.8 if lean[i] > 0 else 0.2
        skipped = sum(uniform() < chance for _ in range(size))
        # Holds that overlap share their days. Lasting shocks are averaged, daily ones add up like a random walk.
        market = shock[i] if h == 1 else sum(shock[i:i+h])/(h if lasting else sqrt(h))
        market *= sqrt(SHARED)*NOISE*(2.5 if wild else 1)
        kept = market+root/sqrt(size-skipped)*gauss(0, 1) if skipped < size else None
        benefit = -skipped*(market+root/sqrt(skipped)*gauss(0, 1))/size if skipped else 0.0
        rows.append((i, kept, benefit, skipped/size))
    return rows, (names if lasting else other)


def guesses(rng, c):
    """[(session, Brier improvement, same-day ranking or None)]. Forecasts are 40% or 60%.

    brier     every outcome is half as far from 50% as its forecast says, which makes the true improvement exactly zero (Thena's boundary)
    ranking   outcomes ignore the forecast, so there is nothing to rank
    """
    slow, names = conditions(rng, c["sessions"], c["length"], c["ends"])
    lean, _ = conditions(rng, c["sessions"], c["length"], c["ends"])
    a, b, rows = sqrt(SHARED), sqrt(1-SHARED), []
    level = {g: m2_cut(0.5+(g/2 if c["kind"] == "brier" else 0)) for g in (0.1, -0.1)}
    for i in range(c["sessions"]):
        size = rng.choice(c["counts"])
        if not size:
            continue
        chance, pairs = 0.8 if lean[i] > 0 else 0.2, []
        for _ in range(size):
            g = 0.1 if rng.random() < chance else -0.1
            pairs.append((g, a*slow[i]+b*rng.gauss(0, 1) < level[g]))
        gain = sum(0.25-(0.5+g-won)**2 for g, won in pairs)/size
        mg, mw = sum(g for g, _ in pairs)/size, sum(w for _, w in pairs)/size
        rows.append((i, gain, 2*sum((g-mg)*(w-mw) for g, w in pairs)/size if len({g for g, _ in pairs}) > 1 else None))
    return rows, names


@lru_cache(None)
def m2_cut(p):
    from statistics import NormalDist
    return NormalDist().inv_cdf(p)


def edges(c, names):
    """{method: block borders}. A last block that is only partly filled stays, as in M2."""
    n, block = c["sessions"], max(m2.BLOCK, m2.PER_HOLD*c["hold"])
    every = lambda size: [*range(0, n, size), n]
    out = {"M2": every(block), **{f"{k}x": every(max(block, k*c["length"])) for k in (1, 2, 4)}, "conditions": None}
    if names:                                                # Whole conditions, joined until they are at least as long as an M2 block.
        out["conditions"] = [0]
        for i in range(1, n):
            if names[i] != names[i-1] and i-out["conditions"][-1] >= block:
                out["conditions"].append(i)
        out["conditions"].append(n)
    return out


def ranges(values, borders, n):
    """{method: (low, high) or None}. `values` holds (session, value), one per date."""
    count, total = [0]*n, [0.0]*n
    for i, x in values:
        count[i], total[i] = 1, x
    count, total = [0, *accumulate(count)], [0.0, *accumulate(total)]
    out = {}
    for name, cut in borders.items():
        found = m2.expectancy([[count[b]-count[a], total[b]-total[a], 0.0] for a, b in zip(cut, cut[1:])]) if cut else dict(low=None)
        out[name] = None if found["low"] is None else (found["low"], found["high"])
    three = [out[k] for k in ("M2", "1x", "conditions")]
    out["widest"] = None if None in three else (min(x[0] for x in three), max(x[1] for x in three))
    return out


def one(job):
    """For each method: (shown, false alarm, covered) for each measure, then the filter decision in four worlds."""
    seed, c = job
    rng, n = random.Random(seed), c["sessions"]
    if c["kind"] != "money":
        rows, names = guesses(rng, c)
        borders = edges(c, names)
        got = ranges([(i, g if c["kind"] == "brier" else r) for i, g, r in rows if c["kind"] == "brier" or r is not None], borders, n)
        return {k: None if v is None else (v[0] > 0, v[0] <= 0 <= v[1]) for k, v in got.items()}
    rows, names = world(rng, c)
    borders = edges(c, names)
    kept = ranges([(i, k) for i, k, *_ in rows if k is not None], borders, n)
    benefit = ranges([(i, b) for i, _, b, _ in rows], borders, n)
    better = ranges([(i, b+EDGE*s) for i, _, b, s in rows], borders, n)              # The skipped trades lose 10 bp on average.
    out = {}
    for k in METHODS:
        if kept[k] is None or benefit[k] is None:
            out[k] = None
            continue
        a, b, more = kept[k][0], benefit[k][0], better[k][0]
        # A constant edge moves the whole range of the kept trades by exactly that edge.
        out[k] = (a > 0, kept[k][0] <= 0 <= kept[k][1], b > 0, benefit[k][0] <= 0 <= benefit[k][1], a > 0 and b > 0, a+EDGE > 0 and b > 0, a > 0 and more > 0, a+EDGE > 0 and more > 0)
    return out


NAMES = dict(money=("kept false", "kept cover", "benefit false", "benefit cover", "adopt: both zero", "adopt: useless filter", "adopt: worthless trades", "adopt: both real"), brier=("false", "cover"), ranking=("false", "cover"))


def verdict(case, row):
    """PASS needs both marks. SAFE has few false alarms but a range wider than promised. Below 500 shown tests nothing can be said."""
    if row["shown"] < 500:
        return "WITHHELD"
    false, cover = ([row[f"{k} {what}"] for k in ("kept", "benefit")] if case["kind"] == "money" else [row[what]] for what in ("false", "cover"))
    if max(false) > FALSE or min(cover) < COVER[0]:
        return "FAIL"
    return "PASS" if max(cover) <= COVER[1] else "SAFE"


def assess(number, case, pool, runs, seed=SEED):
    got = pool.map(one, [(seed+10**6*number+i, case) for i in range(runs)], max(1, runs//64))
    out = {}
    for k in METHODS:
        shown = [g[k] for g in got if g[k] is not None]
        row = dict(shown=len(shown), withheld=runs-len(shown), **{name: sum(g[j] for g in shown)/len(shown) if shown else None for j, name in enumerate(NAMES[case["kind"]])})
        out[k] = dict(row, verdict=verdict(case, row))
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--part", type=int, required=True, choices=range(1, 7))
    parser.add_argument("--save", type=Path)
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args(argv)
    every = cases()
    long = {n for n, (_, c) in enumerate(every) if c["sessions"] > 800}
    parts = {1: [n for n, (_, c) in enumerate(every) if c["sessions"] == 160 and c["kind"] == "money"], 2: [n for n, (_, c) in enumerate(every) if c["sessions"] == 400 and c["kind"] == "money"],
             3: [n for n, (_, c) in enumerate(every) if c["sessions"] == 800 and c["kind"] == "money"], 4: sorted(n for n in long if every[n][1]["sessions"] == 2016), 5: sorted(n for n in long if every[n][1]["sessions"] == 4032),
             6: [n for n, (_, c) in enumerate(every) if c["kind"] != "money"]}
    results = {}
    with Pool(args.workers) as pool:
        for n in parts[args.part]:
            name, case = every[n]
            results[name] = assess(n, case, pool, RUNS)
            print(name, "·", " ".join(f"{k} {results[name][k]['verdict']}" for k in METHODS), flush=True)
    if args.save:
        args.save.write_text(json.dumps(dict(seed=SEED, runs=RUNS, results=results), indent=1)+"\n")


if __name__ == "__main__":
    main()
