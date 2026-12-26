"""Design of the sizing study: its invented markets, seeds and pass marks. NOT RUN. There is deliberately no way to run it from here.

A reviewer can check the markets and the decision rule without seeing any result. See SIZING_STUDY.md.
"""
import argparse
from datetime import date, timedelta
from fractions import Fraction as F
from math import sqrt
import random
from statistics import NormalDist, fmean, stdev
import sys

import risk_rehearsal as rr
import sessions

VERSION, STATUS = "aegis.sizing-study.v1", "DESIGN, NOT RUN. Waits for an independent review"
WARMUP, LENGTH, SHARES, SECTORS = 60, 252, 12, 4
METHODS = ("volatility", "drawdown", "evidence", "adaptive")     # Each against Fixed and against its controls.
EDGES = {"none": 0.0, "real": 0.0015}                            # Extra drift a session while a setup lasts.
COSTS = ("normal", "doubled", "stressed")
ENDS = ("stop first", "target first")                            # A day that touches both levels is run both ways, and never left out.
CONTROLS = ("one smaller size", "same brakes at other times", "random skips")
PATHS, DRAWS = 400, 2                                            # Years for each market and edge, and draws of each random control.
SEEDS = {"calibration": 20270101, "study": 20270102, "reserve": 20270103}
CAPITAL = 10_000
HARM, HELP = 50, 50                                              # Basis points of starting capital in 252 sessions. Proposals.
LEVEL = 0.025                                                    # One-sided.

WORLDS = {
    "rising": "The market drifts up 10 bp a session",
    "falling": "The market drifts down 10 bp a session",
    "sideways": "The market is pulled back to where it began",
    "wilder": "Daily market moves go from 0.6% to 2.4% on a random day in the middle third",
    "calmer": "The same, the other way round",
    "reversal": "20 bp a session one way, then 40 bp the other way, from a random day. Up first in half of the paths",
    "together": "Shares go from mostly alone to mostly with the market at the same total wildness, or back in half of the paths",
    "gaps": "A share opens 12% away on 2% of its days, and the whole market 5% away on 1% of days",
    "shocks": "Three shocks of -3%. After each one moves are 2.5 times as large with a drift of -30 bp, fading by half every 15 sessions",
    "streaks": "Setups gain or lose 60 bp a session extra for about 40 sessions in a row, and even out",
}


def _rng(part, world, edge, number):
    return random.Random(f"{VERSION}/{SEEDS[part]}/{world}/{edge}/{number}")


def weather(world, r):
    """[(market drift, market move, own move, chance of a share gap, market gap today, extra for setups)] for every session."""
    n = WARMUP+LENGTH
    turn, up = WARMUP+r.randrange(LENGTH//3, 2*LENGTH//3), r.random() < 0.5
    shocks, shock, good, out = set(r.sample(range(WARMUP, n), 3)), 0.0, up, []
    for i in range(n):
        drift, wild, own, share, whole, extra = 0.0, 0.009, 0.013, 0.0, 0.0, 0.0
        if world in ("rising", "falling"):
            drift = 0.001 if world == "rising" else -0.001
        elif world in ("wilder", "calmer"):
            wild = 0.006 if (i < turn) == (world == "wilder") else 0.024
        elif world == "reversal":
            drift = (0.002 if i < turn else -0.004)*(1 if up else -1)
        elif world == "together":
            wild, own = (0.004, 0.0152) if (i < turn) == up else (0.0152, 0.004)
        elif world == "gaps":
            share, whole = 0.02, r.choice((-0.05, 0.05)) if r.random() < 0.01 else 0.0
        elif world == "shocks":
            if i in shocks:
                shock, whole = 1.0, -0.03
            drift, wild = -0.003*shock, 0.009*(1+1.5*shock)
            shock *= 0.5**(1/15)
        elif world == "streaks":
            good = good if r.random() < 39/40 else not good
            extra = 0.006 if good else -0.006
        out.append((drift, wild, own, share, whole, extra))
    return out


def tape(world, edge, number, part="calibration"):
    """One invented year. The trend label comes from past closes only, and the score knows nothing. Same input, same year."""
    if world not in WORLDS or edge not in EDGES or part not in SEEDS or type(number) is not int or number < 0:
        raise ValueError("Unknown market, edge, part or number")
    r, first = _rng(part, world, edge, number), sessions.DAYS.index(date(2024, 1, 3))
    calendar, sky = sessions.DAYS[first:first+WARMUP+LENGTH], weather(world, r)
    names = [f"S{k:02}" for k in range(SHARES)]
    assets = tuple(rr.Asset(s, f"I{max(k, 1):02}", f"G{max(k, 1) % SECTORS}", calendar[0], sessions.close(calendar[0]), VERSION) for k, s in enumerate(names))     # The first two share one company.
    react, size = {s: r.uniform(0.6, 1.5) for s in names}, {s: r.choice((300_000, 1_000_000, 5_000_000)) for s in names}
    cents = lambda x: F(max(1, round(x*100)), 100)
    last, index, live, days = {s: r.uniform(15, 150) for s in names}, [1.0], {}, []
    for i, day in enumerate(calendar):
        drift, wild, own, share, whole, extra = sky[i]
        pull = -0.05*(index[-1]-1) if world == "sideways" else 0.0
        night, common, groups = whole+r.gauss(0, wild*0.4), drift+pull+r.gauss(0, wild*0.9), [r.gauss(0, 0.004) for _ in range(SECTORS)]
        bars = []
        for k, s in enumerate(names):
            jump = r.choice((-0.12, 0.12)) if r.random() < share else 0.0
            lift = EDGES[edge]+extra if live.get(s, -1) >= i else 0.0
            opening = last[s]*max(0.05, 1+react[s]*night+jump+r.gauss(0, own*0.3))
            close = opening*max(0.05, 1+react[s]*common+groups[max(k, 1) % SECTORS]+lift+r.gauss(0, own*0.95))
            reach = 0.4*sqrt(wild*wild+own*own)
            o, h, l, c = map(cents, (opening, max(opening, close)*(1+abs(r.gauss(0, reach))), min(opening, close)*max(0.05, 1-abs(r.gauss(0, reach))), close))
            bars.append(rr.Bar(s, o, max(o, h, c), min(o, l, c), c, size[s]))
            last[s] = float(c)
        index.append(index[-1]*(1+night)*(1+common))
        found = []
        if WARMUP <= i < len(calendar)-6:
            mean = lambda n: fmean(index[-n:])
            trend = "rising" if index[-1] > mean(20) and index[-1] > mean(50) else "falling" if index[-1] < mean(20) and index[-1] < mean(50) else "mixed"
            for s in names:
                past = [b for d in days[-13:] for b in d.bars if b.security == s]+[b for b in bars if b.security == s]
                if live.get(s, -1) >= i or r.random() > 0.12:
                    continue
                c, reach = last[s], fmean(float(b.high-b.low) for b in past)
                low, high = cents(c-0.3*reach), cents(c+0.3*reach)
                risk = reach*r.uniform(0.4, 2)
                stop, target = cents(float(low)-risk), cents(float(high)+risk*r.uniform(1.5, 2.5))
                if 0 < stop < low <= high < target:
                    found.append(rr.Signal(f"{i}-{s}", s, sessions.close(day)+timedelta(minutes=10), low, high, stop, target, 5, r.randrange(60, 101), trend))
                    live[s] = i+5
        days.append(rr.Day(day, tuple(bars), tuple(found)))
    return rr.Tape(VERSION, assets, tuple(days))


def _bound(x):
    """(mean, standard error). One year is one observation, however many trades it has."""
    if len(x) < 2 or any(type(v) not in (int, float) or v != v or abs(v) == float("inf") for v in x):
        raise ValueError("Every path needs a result. A missing one is not a zero")
    return fmean(x), stdev(x)/sqrt(len(x))


def _chance(x, above=0.0):
    """How easily luck alone gives a mean this far above `above`."""
    m, e = _bound(x)
    return 1-NormalDist().cdf((m-above)/e) if e else float(m <= above)


def judge(results):
    """{method: verdict} by the registered rule, from {(method, world, edge, cost, end): {"money", "fall", "timing", "taken", "given"}}.

    All lists hold one number for each path, in bp of starting capital, and higher is better for the method:
    money   final account, method minus one smaller size with the same average exposure
    fall    largest fall, that smaller size minus the method
    timing  largest fall, the same brakes at other times minus the method
    taken   losses avoided, against Fixed      given   gains given up, against Fixed. Both are shown, and neither may be missing
    """
    wanted = {(m, w, e, c, x) for m in METHODS for w in WORLDS for e in EDGES for c in COSTS for x in ENDS}
    if set(results) != wanted or any(set(r) != {"money", "fall", "timing", "taken", "given"} or {len(v) for v in r.values()} != {PATHS} for r in results.values()):
        raise ValueError("The registered study is complete or it has no verdict")
    z, found, out = NormalDist().inv_cdf(1-LEVEL), {}, {}
    cells = lambda m, w, e: [results[m, w, e, c, x] for c in COSTS for x in ENDS]
    for r in results.values():
        for v in r.values():
            _bound(v)
    for m in METHODS:
        for w in WORLDS:
            for e in EDGES:                                      # Must hold at every cost and at both ends, so the weakest one counts.
                every = cells(m, w, e)
                big = all(fmean(r["fall"]) >= HELP for r in every)
                found[m, w, e] = max(max(_chance(r["fall"]), _chance(r["timing"])) for r in every) if big else 1.0
    helps, left = set(), len(found)
    for key, p in sorted(found.items(), key=lambda x: x[1]):     # Holm: the more questions, the stricter each one.
        if p > LEVEL/left:
            break
        helps.add(key)
        left -= 1
    for m in METHODS:
        bounds = {(w, e): [_bound(r["money"]) for r in cells(m, w, e)] for w in WORLDS for e in EDGES}
        safe = all(a-z*s > -HARM for b in bounds.values() for a, s in b)
        harm = sorted(k for k, b in bounds.items() if any(a+z*s < -HARM for a, s in b))
        where = sorted((w, e) for n, w, e in helps if n == m)
        out[m] = dict(verdict="HARMFUL" if harm else "USEFUL" if safe and where else "ONLY SMALLER" if safe else "UNCLEAR", helps=where, harms=harm)
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--describe", action="store_true", required=True, help="Show the design. Nothing is calculated")
    parser.parse_args(argv)
    print(f"AEGIS · Sizing study · {STATUS}\n")
    for name, text in WORLDS.items():
        print(f"{name:9} {text}")
    print(f"\n{len(WORLDS)} markets x {len(EDGES)} edges x {PATHS} years · methods: fixed, {', '.join(METHODS)}\nCosts: {', '.join(COSTS)} · controls: {', '.join(CONTROLS)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
