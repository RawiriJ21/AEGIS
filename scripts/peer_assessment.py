"""Does the comparison with peers stay honest when markets, sectors and shares last? The registered assessment behind PEER_EVIDENCE.md.

Generated numbers only. Cases, seed and marks were committed before the only recorded run. Failures stay.
Run one part from the repo root: python3.13 -B scripts/peer_assessment.py --part 1 --save results/peer-1.json
"""
import argparse
from functools import lru_cache
import json
from math import sqrt
from multiprocessing import Pool
from pathlib import Path
import random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import confidence
import peer_evidence as peer
from scripts.persistence_assessment import conditions

SEED, RUNS, FALSE, COVER = 20261229, 5_000, 0.035, (0.93, 0.97)
peer.quantile = confidence.quantile = lru_cache(None)(confidence.quantile)
UNEVEN, LENGTHS = (0, 0, 1, 2, 3, 5, 9), (1, 5, 20, 60, 126, 252)
# Spread, in bp a session, of what lasts in the market, in a sector and in one share. What changes daily comes on top: 55, 32 and 77 bp.
PLAIN = dict(sessions=800, length=252, ends="random", market=55, sector=30, share=30, shares=60, sectors=6, counts=UNEVEN, hold=1, skill=0, wrong=0, habit=1, sides=False, tails=False, wild=False, part=0)


def cases():
    """[(name, case)] in a fixed order. The place in the list gives the random numbers."""
    out = [dict(PLAIN, sessions=s, length=n, ends=e, part=1+p) for p, s in enumerate((160, 400, 800)) for n in LENGTHS for e in ("fixed", "random", "fading")]
    hard = [dict(shares=50, counts=(20,)), dict(shares=60, sectors=3, counts=(9,)), dict(shares=100, sectors=11, counts=(20,)), dict(shares=200, sectors=11), dict(hold=5), dict(hold=10), dict(wrong=0.1), dict(wrong=0.3),
            dict(habit=3), dict(sides=True), dict(tails=True), dict(wild=True), dict(market=10, sector=10, share=10), dict(counts=(5,))]
    out += [dict(PLAIN, length=n, part=4 if i % 2 else 5, **more) for i, more in enumerate(hard) for n in (60, 252)]
    out += [dict(PLAIN, sessions=s, length=60, market=10, sector=10, share=10, shares=200, sectors=11, counts=c, skill=k, part=6) for s in (400, 800) for c in (UNEVEN, (20,)) for k in (10, 20, 30)]
    out += [dict(PLAIN, length=n, market=m, sector=0, share=0, part=7) for n in (60, 252) for m in (0, 5, 10, 20, 55)]
    names = ("market", "sector", "share", "shares", "sectors", "counts", "hold", "skill", "wrong", "habit", "sides", "tails", "wild")
    return [(f"{i:03} {c['sessions']} sessions · {c['ends']} {c['length']}"+"".join(f" · {k} {c[k]}" for k in names if c[k] != PLAIN[k]), c) for i, c in enumerate(out)]


def world(rng, c):
    """Candidates with a score, whether they were taken, and a result in bp. Without skill the true difference between taken and skipped is zero.

    The filter has habits that last as well: it can like one sector or one share for a year.
    """
    n, h, gauss = c["sessions"], c["hold"], rng.gauss
    lasting = lambda: conditions(rng, n+h, c["length"], c["ends"])[0]
    noise = (lambda: gauss(0, 1)/sqrt(rng.gammavariate(2, 0.5))/sqrt(2)) if c["tails"] else (lambda: gauss(0, 1))    # Student t with four degrees of freedom, spread one.
    calm = conditions(rng, n+h, 60, "random")[0] if c["wild"] else None
    move = lambda size, daily: [size*x+daily*gauss(0, 1) for x in lasting()]
    market, sectors = move(c["market"], sqrt(3000)), [move(c["sector"], sqrt(1000)) for _ in range(c["sectors"])]
    likes, own, prefers = [lasting() for _ in range(c["sectors"])], [lasting() for _ in range(c["shares"])], [lasting() for _ in range(c["shares"])]
    days = [[c["share"]*x+sqrt(6000)*noise() for x in o] for o in own] if h > 1 else None
    rows = []
    for t in range(n):
        size = rng.choice(c["counts"])*(2 if calm and calm[t] > 0 else 1)
        for j in rng.sample(range(c["shares"]), min(size, c["shares"])):
            k, side = j % c["sectors"], 1 if not c["sides"] or rng.random() < 0.5 else -1
            result = sum(market[t:t+h])+sum(sectors[k][t:t+h])+(sum(days[j][t:t+h]) if h > 1 else c["share"]*own[j][t]+sqrt(6000)*noise())
            score = likes[k][t]+c["habit"]*prefers[j][t]+gauss(0, 1)
            rows.append(dict(day=t, side="long" if side > 0 else "short", sector=rng.randrange(c["sectors"]) if rng.random() < c["wrong"] else k, share=j, score=score, taken=score > 0,
                             result=side*result*(2.5 if calm and calm[t] > 0 else 1)+(c["skill"] if score > 0 else 0)))
    return rows


def one(job):
    seed, c = job
    rng = random.Random(seed)
    rows, size = world(rng, c), max(confidence.BLOCK, confidence.PER_HOLD*c["hold"])
    if c["part"] == 7:                                       # The plain question, with the range of M2: did the trades taken make money?
        days = {}
        for r in rows:
            if r["taken"]:
                days.setdefault(r["day"], []).append(r["result"])
        found = [confidence.expectancy(confidence.grouped([(d, sum(x)/len(x), 0.0) for d, x in days.items()], size, -(-c["sessions"]//size)))]
        truths = [0]
    else:
        found, truths = [peer.estimate(peer.rate(rows), size), peer.estimate(peer.gain(rows), size)], [0.5, 0]
    return [None if f["low"] is None else (f["low"] > t, f["low"] <= t <= f["high"]) for f, t in zip(found, truths)]


def verdict(c, row):
    """PASS needs both marks. SAFE has few false alarms but a range wider than it promises. SHOWN has no mark."""
    if c["skill"] or c["part"] == 7:
        return "SHOWN"
    if row["shown"] < 500:
        return "WITHHELD"
    if row["false"] > FALSE or row["cover"] < COVER[0]:
        return "FAIL"
    return "PASS" if row["cover"] <= COVER[1] else "SAFE"


def assess(number, c, pool, runs, seed=SEED):
    got = pool.map(one, [(seed+10**6*(number+1)+i, c) for i in range(runs)], max(1, runs//64))
    out = {}
    for j, name in enumerate(("money",) if c["part"] == 7 else ("rate", "gain")):
        shown = [g[j] for g in got if g[j]]
        row = dict(shown=len(shown), withheld=runs-len(shown), false=sum(g[0] for g in shown)/len(shown) if shown else None, cover=sum(g[1] for g in shown)/len(shown) if shown else None)
        out[name] = dict(row, verdict=verdict(c, row))
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--part", type=int, required=True, choices=range(1, 8))
    parser.add_argument("--save", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=9)
    args = parser.parse_args(argv)
    if args.save.exists():
        raise SystemExit("This part was run already. A recorded result is never replaced")
    results = {}
    with Pool(args.workers) as pool:
        for n, (name, c) in enumerate(cases()):
            if c["part"] == args.part:
                results[name] = assess(n, c, pool, RUNS)
                print(name, "·", " · ".join(f"{k} {v['verdict']} {v['false']:.1%} {v['cover']:.1%}" if v["shown"] else f"{k} WITHHELD" for k, v in results[name].items()), flush=True)
    args.save.write_text(json.dumps(dict(seed=SEED, runs=RUNS, part=args.part, results=results), indent=1)+"\n")


if __name__ == "__main__":
    main()
