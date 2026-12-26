"""A steadier brake for the monthly momentum core. Study S21, designed and not run, see STEADY_BRAKE.md.

S20 is finished and stays failed. This brake was chosen on invented markets, never on that history. Its only test is on markets that AEGIS has not seen.
PYTHONPATH=. python3.13 -B steady_brake.py --practice 200
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from math import exp, sqrt
from random import Random
from statistics import fmean, median
import sys

import core_brakes as cb

OPEN = False                                                 # Needs Rawiri's approval of the files, and then runs once.
VERSION = "aegis.steady-brake.S21.v1-design"
SPEEDS = (4, 6, 8, 10, 12)                                   # Months of the five averages. Each has one vote.
FLOOR = 1/3                                                  # Never less than this in shares.
REGIONS = ("Europe", "Japan", "Asia Pacific without Japan")
YEARS = 34                                                   # 1992 to 2025.
COSTS = 2


def votes(market):
    """[share in stocks] for each month. Every average that the market stands at or above adds a fifth of the upper two thirds. Known at the end of the month before."""
    level, index, out = 1.0, [1.0], []
    for r in market:
        yes = fmean(len(index) <= n or index[-1] >= fmean(index[-n:]) for n in SPEEDS)
        out.append(FLOOR+(1-FLOOR)*yes)
        level *= 1+r
        index.append(level)
    return out


def region(core, cash, market, costs, rule=votes):
    """Yearly growth and worst fall of the three accounts in one region. The first twelve months only prepare the averages."""
    if not len(core) == len(cash) <= len(market) or (len(core)-cb.WARM) % 12 or len(core) < cb.WARM+24:
        raise ValueError("Use whole years, with one more to begin with")
    share = rule(market)[-len(core):][cb.WARM:]
    core, cash = core[cb.WARM:], cash[cb.WARM:]
    held = fmean(share)
    runs = {k: cb.account(core, cash, s, cb.FEE*costs) for k, s in (("full", [1.0]*len(core)), ("mine", share), ("less", [held]*len(core)))}
    return dict(held=held, years={k: cb.years(v) for k, v in dict(runs, cash=cash).items()}, worst={k: cb.worst(v) for k, v in runs.items()})


def judge(regions, costs=COSTS, rule=votes):
    """One verdict over all regions. They fall together, so each calendar year counts once, with the average of the regions."""
    found = [region(*r, costs, rule) for r in regions]
    count = len(found[0]["years"]["cash"])
    if any(len(x["years"]["cash"]) != count for x in found):
        raise ValueError("Every region needs the same years")
    each = lambda f: [fmean(f(x["years"], i) for x in found) for i in range(count)]
    saved = each(lambda y, i: cb.beyond(y["less"][i])-cb.beyond(y["mine"][i]))
    given = each(lambda y, i: y["mine"][i]-y["less"][i])
    both = [a+b for a, b in zip(saved, given)]
    profit = {k: fmean(each(lambda y, i: y[k][i]-y["cash"][i])) for k in ("full", "mine", "less")}
    worst = {k: fmean(x["worst"][k] for x in found) for k in profit}
    big = {k: sum(cb.beyond(v) > 0 for x in found for v in x["years"][k]) for k in profit}
    kept = profit["mine"]/profit["full"] if profit["full"] > 0 else None
    score = cb.bounds(both)
    marks = dict(better=score[1] > 0, saves=fmean(saved) > 0, keeps=kept is not None and kept >= cb.KEEP, falls=worst["mine"] <= cb.FALL*worst["full"], rarer=big["mine"] <= big["full"])
    return dict(held=fmean(x["held"] for x in found), score=score, saved=fmean(saved), given=fmean(given), kept=kept, profit=profit, worst=worst, big=big, marks=marks, passed=all(marks.values()))


def invented(world, seed, years=YEARS, count=len(REGIONS)):
    """[(portfolio, cash, market)] for regions that share half of their movement and half of their bad times. Round numbers of my own."""
    r, usual = Random(f"steady/{world}/{seed}"), 0.0085
    core, market = [[] for _ in range(count)], [[] for _ in range(count)]
    tail = lambda: r.gauss(0, 1)/sqrt(r.gammavariate(2.5, 0.4))*0.775
    down, loud, back = [False]*(count+1), [0.0]*(count+1), [0]*(count+1)      # The first belongs to all regions.
    for _ in range(12*(years+1)):
        down = [r.random() < (11/12 if d else 1/120) for d in down]
        loud = [0.92*x+r.gauss(0, 0.2) for x in loud]
        crash = [not b and r.random() < 1/160 for b in back]
        world_shock = tail()
        for j in range(count):
            size, mean, shock = 0.045, usual, (world_shock+tail())/sqrt(2)
            if world in ("storms", "paid storms"):
                size *= exp((loud[0]+loud[j+1])/sqrt(2)-0.13)
                mean = usual*(size/0.045 if world == "paid storms" else 1)
            if world in ("long falls", "mild falls"):
                bad = -0.03 if world == "long falls" else -0.015
                mean, size = (bad, 0.06) if down[0] or down[j+1] else ((usual*6-bad)/5, 0.04)
            if world == "snap back":
                mean = -0.20 if crash[0] or crash[j+1] else 0.06 if back[0] or back[j+1] else usual
            m = max(-0.6, mean+size*shock)
            market[j].append(m)
            core[j].append(max(-0.7, 0.002+1.1*m+r.gauss(0, 0.025)))
        back = [4 if c else max(0, b-1) for b, c in zip(back, crash)]
    return [(c, [0.0027]*len(c), m) for c, m in zip(core, market)]


def one(job):
    world, seed = job
    data = invented(world, seed)
    return world, judge(data), judge(data, rule=cb.trend)


def practice(markets, first=0):
    found = {}
    with ProcessPoolExecutor(8) as pool:
        for world, *x in pool.map(one, [(w, s) for w in cb.WORLDS for s in range(first, first+markets)], chunksize=4):
            found.setdefault(world, []).append(x)
    print(f"AEGIS · a steadier brake · {VERSION} · practice · {markets} invented sets of {len(REGIONS)} regions and {YEARS} years for each world · costs {COSTS}×\nNo real price. Nothing here says that a brake works.\n")
    print(f"{'world':16}{'brake':8}{'in shares':>10}{'better by':>11}{'big losses saved':>18}{'profit kept':>13}{'worst fall':>12}{'big years':>11}{'better':>8}{'saves':>8}{'keeps':>8}{'falls':>8}{'rarer':>8}{'ALL':>8}")
    for world, pairs in found.items():
        for name, k in (("steady", 0), ("S20", 1)):
            rows = [p[k] for p in pairs]
            mean = lambda f: fmean(map(f, rows))
            rate = lambda m: f"{100*mean(lambda x: x['marks'][m]):.1f}%"
            print(f"{world:16}{name:8}{mean(lambda x: x['held'])*100:9.0f}%{mean(lambda x: x['score'][0])*100:+8.2f} pt{mean(lambda x: x['saved'])*100:+15.2f} pt{median(x['kept'] for x in rows if x['kept'] is not None)*100:12.0f}%"
                  f"{mean(lambda x: x['worst']['mine']/x['worst']['full'])*100:11.0f}%{mean(lambda x: x['big']['mine'])/mean(lambda x: x['big']['full'])*100:10.0f}%{rate('better'):>8}{rate('saves'):>8}{rate('keeps'):>8}{rate('falls'):>8}{rate('rarer'):>8}{100*mean(lambda x: x['passed']):7.1f}%")
    print("\nPoints a year. Better by and saved are against holding the same average amount all the time. The other columns are against the portfolio without a brake.")
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--practice", type=int, choices=range(10, 2001), metavar="10-2000", help="Invented sets for each world")
    parser.add_argument("--first", type=int, default=0, help="First seed")
    parser.add_argument("--run", action="store_true", help="The recorded study. Locked")
    args = parser.parse_args(argv)
    if args.run or not OPEN and not args.practice:
        print("Locked. Study S21 has no data yet and needs Rawiri's approval of three regions of files. Nothing was opened or loaded.", file=sys.stderr)
        return 1
    practice(args.practice, args.first)
    return 0


if __name__ == "__main__":
    sys.exit(main())
