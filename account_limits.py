"""What would limits for the whole account avoid, and what would they cost? Invented prices only. Nothing here is approved or switched on. See ACCOUNT_LIMITS.md.

PYTHONPATH=. python3.13 -B account_limits.py --compare 12
"""
import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from fractions import Fraction as F
from math import sqrt
from statistics import fmean, stdev
import sys

import adaptive_risk as risk
import one_account as oa
import risk_rehearsal as rr
from steady_brake import votes

VERSION = "generated.account-limits.v1"
GAPS = {"opens 20% lower": 0.20, "opens 35% lower": 0.35}    # One morning, everything together, no way out in between. It does not come back by itself.
WORLDS = {**oa.WORLDS, **{k: "A rising market. One morning in the middle everything "+k for k in GAPS}}
CORE = 70
PLANS = {
    "no budget": oa.Plan(CORE),
    "8%": oa.Plan(CORE, budget=oa.Budget()),
    "8%, never smaller": oa.Plan(CORE, budget=oa.Budget(breach="hold")),
    "8% and stop at -10%": oa.Plan(CORE, budget=oa.Budget(fall=1000)),
    "stop at -10% alone": oa.Plan(CORE, budget=oa.Budget(stress=10000, fall=1000)),
    "12%": oa.Plan(CORE, budget=oa.Budget(stress=1200)),
    "8%, core of 35%": oa.Plan(35, budget=oa.Budget()),
    "8% with brake": oa.Plan(CORE, budget=oa.Budget(), brake=votes),
    "brake, no budget": oa.Plan(CORE, brake=votes),
}
SAME = "always the same part"                                # Holds as much as "8%" did on average, chosen on other markets.


def prepare(name, seed, count):
    """One invented market. After a gap the scan would call every price unexplained, so there are no new swing plans from that morning on."""
    if name not in GAPS:
        return oa.prepare(name, seed, count)
    tape, core, market, dates = oa.prepare("rising", seed, count)
    morning, lower = dates[oa.WARM+count//2], lambda cents: max(1, round(cents*(1-GAPS[name])))
    core, market = ({k: [[r[0], *map(lower, r[1:5]), r[5]] if r[0] >= str(morning) else r for r in rows] for k, rows in part.items()} for part in (core, {"": market}))
    price = lambda x: F(lower(x*100), 100)
    days = tuple(d if d.day < morning else replace(d, signals=(), bars=tuple(replace(b, opening=price(b.opening), high=price(b.high), low=price(b.low), close=price(b.close)) for b in d.bars)) for d in tape.days)
    return replace(tape, days=days), core, market[""], dates


def figures(x):
    navs, s = [float(v) for v in x["navs"]], oa.summary(x)
    peak, under, longest, run = navs[0], 0, 0, 0
    for v in navs[1:]:
        run = 0 if v >= peak else run+1
        peak, under, longest = max(peak, v), under+(v < peak), max(longest, run)
    return dict(end=s["end"], year=s["year"], worst=s["worst"], use=s["use"], fees=s["fees"], trades=s["trades"], swing=s["swing"], under=under/(len(navs)-1), longest=longest,
                day=min(b/a-1 for a, b in zip(navs, navs[1:])), strain=max(map(float, x["strain"])), blocked=fmean(x["blocked"]))


def one(job):
    name, seed, count, plans = job
    data, policy = prepare(name, seed, count), risk.revised("balanced", carry_close=True)
    return name, {(k, c): figures(oa.run(*data, policy, replace(p, costs=c))) for k, p in plans.items() for c in (1, 2)}


def match(pool, count, seeds):
    """The whole percent of core that uses as much money as the 8% budget, from markets that are not used again."""
    done = [x["8%", 1]["use"] for _, x in pool.map(one, [(w, s, count, {"8%": PLANS["8%"]}) for w in WORLDS for s in seeds])]
    return round(fmean(done)*100)


def sides(rows, a, b, cost):
    """(improvements, deteriorations, difference, its range) of b against a, in points of the starting money, one number for each market."""
    gap = [100*(x[b, cost]["end"]-x[a, cost]["end"]) for x in rows]
    return fmean(max(0, g) for g in gap), fmean(max(0, -g) for g in gap), fmean(gap), 1.96*stdev(gap)/sqrt(len(gap)) if len(gap) > 1 else float("nan")


def attribution(rows, a, b, cost):
    """Per-market change in losses and gains, in points of starting capital."""
    losses, gains = [], []
    for row in rows:
        old, new = (100*row[k, cost]["end"] for k in (a, b))
        losses.append(min(new, 0)-min(old, 0))
        gains.append(max(new, 0)-max(old, 0))
    return dict(avoided=fmean(max(0, v) for v in losses), missed=fmean(max(0, -v) for v in gains),
                extra_profit=fmean(max(0, v) for v in gains), extra_loss=fmean(max(0, -v) for v in losses))


def compare(seeds, count, first=100):
    found = defaultdict(list)
    with ProcessPoolExecutor(8) as pool:
        part = match(pool, count, range(2))
        plans = {**PLANS, SAME: oa.Plan(part)}
        for name, x in pool.map(one, [(w, s, count, plans) for w in WORLDS for s in range(first, first+seeds)]):
            found[name].append(x)
    print(f"AEGIS · limits for the whole account · {VERSION} · {seeds} invented markets of {count} sessions for each world, seeds from {first}\nMomentum was given something to earn, so only the differences between rows mean something. '{SAME}' = {part}% momentum, no budget.")
    for name, rows in found.items():
        print(f"\n{name} · {WORLDS[name]}\n{'':24}{'a year':>8}{'2x costs':>10}{'worst fall':>12}{'worst day':>11}{'below peak':>12}{'in shares':>11}{'if -20%':>9}{'swing':>7}{'halted':>8}")
        for k in plans:
            m = lambda f, c=1: fmean(x[k, c][f] for x in rows)
            print(f"{k:24}{m('year')*100:+7.1f}%{m('year', 2)*100:+9.1f}%{m('worst')*100:11.1f}%{min(x[k, 1]['day'] for x in rows)*100:10.1f}%{m('under')*100:11.0f}%{m('use')*100:10.1f}%{max(x[k, 1]['strain'] for x in rows)*100:8.1f}%{m('trades'):7.1f}{m('blocked')*100:7.1f}%")
        for a, b in (("no budget", "8%"), (SAME, "8%"), ("8%", "8%, never smaller"), ("8%", "8% and stop at -10%"), ("no budget", "stop at -10% alone"), ("no budget", "12%"), ("8%", "8% with brake")):
            for c in (1, 2):
                _, _, gap, luck = sides(rows, a, b, c)
                r = attribution(rows, a, b, c)
                print(f"  {b+' against '+a:52} {c}x costs · losses avoided {r['avoided']:.2f}, profits missed {r['missed']:.2f}, "
                      f"extra profit {r['extra_profit']:.2f}, extra loss {r['extra_loss']:.2f}, together {gap:+.2f} ± {luck:.2f}")
    return found, part


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--compare", type=int, required=True, choices=range(2, 65), metavar="2-64", help="Invented markets for each world")
    parser.add_argument("--sessions", type=int, default=504, choices=range(63, 901), metavar="63-900")
    parser.add_argument("--first", type=int, default=100, help="First seed. 0 and 1 choose the constant part")
    args = parser.parse_args(argv)
    rr.require(args.first >= 2, "Seeds 0 and 1 are used to choose the constant part")
    compare(args.compare, args.sessions, args.first)
    return 0


if __name__ == "__main__":
    sys.exit(main())
