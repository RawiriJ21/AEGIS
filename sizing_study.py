"""Design of the sizing study: its invented markets, seeds and pass marks. NOT RUN. There is deliberately no way to run it from here.

A reviewer can check the markets and the decision rule without seeing any result. See SIZING_STUDY.md.
"""
import argparse
from datetime import date, timedelta
from fractions import Fraction as F
from functools import lru_cache
from hashlib import sha256
import json
from math import isfinite, sqrt
import random
from statistics import NormalDist, fmean, median, stdev
import sys

import risk_rehearsal as rr
import sessions

VERSION, STATUS = "aegis.sizing-study.v2", "DESIGN, NOT RUN. Waits for an independent review"
WARMUP, LENGTH, SHARES, SECTORS = 60, 252, 12, 4
METHODS = ("volatility", "drawdown", "evidence", "adaptive")     # Each against Fixed and against its controls.
EDGES = {"none": 0.0, "weak": 0.0005, "favourable": 0.0015}      # Injected drift a session while a setup lasts. "none" is not a profit of zero: the market, stops and costs remain.
COSTS = ("normal", "doubled", "stressed")
ENDS = ("stop first", "target first")                            # A day that touches both levels is run both ways, and never left out.
CONTROLS = ("one smaller size", "a schedule from another year", "the same brakes at other times", "random skips")
PATHS, DRAWS = 400, 2                                            # Years for each market and edge, and schedules for each year. The draws stay inside their year.
SEEDS = {"calibration": 20270201, "study": 20270202, "reserve": 20270203}      # New with this version. Those of v1 are spent.
CAPITAL = 10_000
HARM, HELP, TIMING = 50, 50, 25                                  # Basis points in 252 sessions. Proposals.
ALPHA = 0.05                                                     # The chance of any wrong claim in the whole study, shared equally by three families.
FAMILY = ALPHA/3
SAME_USE = 0.05                                                  # The smaller size must use as much money as the method, within a twentieth.
ENGINE = {                                                       # R2 of #106 at 7ec0f25776d21180b766895ae0d6a7a340895080.
    "adaptive_risk.py": "9af41f7c8250ea3f520e64fa73665dd575bd9a35aa6ae6ab1c0a147d5e213ac5",
    "risk_rehearsal.py": "e4467d62385df0b68b3747c7671f9f983f99d4fbda491ea2acccec56be11813f",
}
UNSUPPORTED = ("a halt", "a delisting", "an unresolved corporate action", "a short position", "another currency")      # The engine has no way to run them. No verdict covers them.

WORLDS = {
    "rising": "The market drifts up 10 bp a session",
    "falling": "The market drifts down 10 bp a session",
    "sideways": "The market is pulled back to where it began",
    "wilder": "Daily market moves go from 0.6% to 2.4% on a random day in the middle third",
    "calmer": "The same, the other way round",
    "reversal": "20 bp a session one way, then 40 bp the other way, from a random day. Up first in half of the paths",
    "together": "Shares go from mostly alone to mostly with the market while each share stays as wild as before, or back in half of the paths",
    "gaps": "A share opens 12% away on 2% of its days, and the whole market 5% away on 1% of days",
    "shocks": "Three shocks of -3%. After each one moves are 2.5 times as large with a drift of -30 bp, fading by half every 15 sessions",
    "streaks": "Setups gain or lose 60 bp a session extra for about 40 sessions in a row, and even out",
    "adverse": "Every setup loses 10 bp a session after its signal, as if others knew more",
    "sector gaps": "All shares of one sector open 8% lower together on 1.5% of days",
    "drought": "Turnover dries up to a fiftieth for 60 sessions, from a random day",
}


def path_id(part, world, edge, number):
    """The name of one year. It covers version, seed and market, so a result cannot move to another year unseen."""
    return sha256(f"{VERSION}/{SEEDS[part]}/{world}/{edge}/{number}".encode()).hexdigest()[:20]


@lru_cache(maxsize=None)
def registered(part, world, edge, count):
    return tuple(path_id(part, world, edge, n) for n in range(count))


def donor(world, edge, number, draw):
    """The calibration year that lends its schedule, fixed before the study year exists. It comes from any market, since nobody knows in advance which one they are in."""
    r = random.Random(f"{VERSION}/donor/{SEEDS['study']}/{world}/{edge}/{number}/{draw}")
    return r.choice(sorted(WORLDS)), r.choice(sorted(EDGES)), r.randrange(PATHS)


def schedule(found, length=LENGTH):
    """One factor for each session, from the factors that the setups of the lending year were given: {session: [factor]}.

    A session without setups keeps the last factor. Sessions before the first setup take the first one.
    The receiving account multiplies its own budget by it and checks every limit again with its own holdings.
    """
    if not found or any(type(i) is not int or not 0 <= i < length or not v or any(not 0 <= x <= 1 for x in v) for i, v in found.items()):
        raise ValueError("A schedule needs factors from 0 to 1 on sessions of the year")
    out, last = [], median(found[min(found)])
    for i in range(length):
        last = median(found[i]) if i in found else last
        out.append(last)
    return out


TOTAL = 0.0157                                                   # Daily move of one share in "together".


def weather(world, r):
    """[(market drift, market move, own move, chance of a share gap, market gap today, extra for setups, sector gap today, turnover)] for every session."""
    n = WARMUP+LENGTH
    turn, up = WARMUP+r.randrange(LENGTH//3, 2*LENGTH//3), r.random() < 0.5
    shocks, shock, good, out = set(r.sample(range(WARMUP, n), 3)), 0.0, up, []
    for i in range(n):
        drift, wild, own, share, whole, extra, group, turnover = 0.0, 0.009, 0.013, 0.0, 0.0, 0.0, None, 1.0
        if world in ("rising", "falling"):
            drift = 0.001 if world == "rising" else -0.001
        elif world in ("wilder", "calmer"):
            wild = 0.006 if (i < turn) == (world == "wilder") else 0.024
        elif world == "reversal":
            drift = (0.002 if i < turn else -0.004)*(1 if up else -1)
        elif world == "together":
            wild, own = 0.003 if (i < turn) == up else 0.01, None      # None: whatever keeps this share as wild as TOTAL.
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
        elif world == "adverse":
            extra = -0.001
        elif world == "sector gaps":
            group = r.randrange(SECTORS) if r.random() < 0.015 else None
        elif world == "drought":
            turnover = 0.02 if turn <= i < turn+60 else 1.0
        out.append((drift, wild, own, share, whole, extra, group, turnover))
    return out


def tape(world, edge, number, part="calibration"):
    """One invented year. The trend label comes from past closes only, and the score knows nothing. Same input, same year."""
    if world not in WORLDS or edge not in EDGES or part not in SEEDS or type(number) is not int or number < 0:
        raise ValueError("Unknown market, edge, part or number")
    if part != "calibration":
        raise ValueError("The study and reserve years stay closed until the study is registered")
    r, first = random.Random(path_id(part, world, edge, number)), sessions.DAYS.index(date(2024, 1, 3))
    calendar, sky = sessions.DAYS[first:first+WARMUP+LENGTH], weather(world, r)
    names = [f"S{k:02}" for k in range(SHARES)]
    assets = tuple(rr.Asset(s, f"I{max(k, 1):02}", f"G{max(k, 1) % SECTORS}", calendar[0], sessions.close(calendar[0]), VERSION) for k, s in enumerate(names))     # The first two share one company.
    react, size = {s: r.uniform(0.6, 1.5) for s in names}, {s: r.choice((300_000, 1_000_000, 5_000_000)) for s in names}
    cents = lambda x: F(max(1, round(x*100)), 100)
    last, index, live, days = {s: r.uniform(15, 150) for s in names}, [1.0], {}, []
    for i, day in enumerate(calendar):
        drift, wild, own, share, whole, extra, group, turnover = sky[i]
        pull = -0.05*(index[-1]-1) if world == "sideways" else 0.0
        night, common, groups = whole+r.gauss(0, wild*0.4), drift+pull+r.gauss(0, wild*0.9), [r.gauss(0, 0.004) for _ in range(SECTORS)]
        bars = []
        for k, s in enumerate(names):
            jump = r.choice((-0.12, 0.12)) if r.random() < share else 0.0
            lift = EDGES[edge]+extra if live.get(s, -1) >= i else 0.0
            alone = sqrt(TOTAL**2-(react[s]*wild)**2) if own is None else own
            jump -= 0.08 if group is not None and max(k, 1) % SECTORS == group else 0.0
            opening = last[s]*max(0.05, 1+react[s]*night+jump+r.gauss(0, alone*0.3))
            close = opening*max(0.05, 1+react[s]*common+groups[max(k, 1) % SECTORS]+lift+r.gauss(0, alone*0.95))
            reach = 0.4*sqrt(wild*wild+alone*alone)
            o, h, l, c = map(cents, (opening, max(opening, close)*(1+abs(r.gauss(0, reach))), min(opening, close)*max(0.05, 1-abs(r.gauss(0, reach))), close))
            bars.append(rr.Bar(s, o, max(o, h, c), min(o, l, c), c, round(size[s]*turnover)))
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


NUMBERS = ("method", "fixed", "smaller", "avoided", "missed", "added", "fall", "fall_smaller", "used", "used_smaller")
PAIRS = ("timing", "fall_start", "tail", "days_under", "breaches", "fees", "trades")      # The first is two draws. The others are shown: (method, smaller size).


def seal(cell, key):
    """Bind every value to its method, world, edge, cost and exit order. The runner makes it, and the rule checks it."""
    return sha256(json.dumps(["sizing-cell.2", VERSION, key, cell["paths"], *(cell[k] for k in NUMBERS+PAIRS)]).encode()).hexdigest()


def _checked(results, sources, part):
    """Refuse anything that is not the registered study, complete and adding up."""
    if part not in ("study", "reserve") or sources != ENGINE:
        raise ValueError("Not the registered engine or years")
    if set(results) != {(m, w, e, c, x) for m in METHODS for w in WORLDS for e in EDGES for c in COSTS for x in ENDS}:
        raise ValueError("The registered study is complete or it has no verdict")
    number = lambda x: type(x) in (int, float) and isfinite(x)
    for (m, w, e, c, x), r in results.items():
        if set(r) != {"paths", "seal", *NUMBERS, *PAIRS} or tuple(r["paths"]) != registered(part, w, e, PATHS):
            raise ValueError("Other years, another order or other columns than registered")
        if any(len(r[k]) != PATHS or not all(map(number, r[k])) for k in NUMBERS) or any(len(r[k]) != PATHS or any(len(v) != 2 or not all(map(number, v)) for v in r[k]) for k in PAIRS):
            raise ValueError("Every year needs a result. A missing one is not a zero")
        if r["seal"] != seal(r, (m,w,e,c,x)):
            raise ValueError("The numbers are not in the order in which they were sealed")
        if any(min(r[k]) < 0 for k in ("avoided", "missed", "fall", "fall_smaller", "used", "used_smaller")) or any(min(map(min, r[k])) < 0 for k in ("timing", "fall_start", "days_under", "breaches", "fees", "trades")):
            raise ValueError("A loss avoided, a profit missed, a fall, a cost and a count are never below zero")
        if any(type(v) is not int for col in ("days_under","breaches","trades") for pair in r[col] for v in pair):
            raise ValueError("Counts require whole numbers")
        if any(max(pair)>LENGTH for pair in r["days_under"]):
            raise ValueError("More days underwater than sessions")
        if max(map(max, (r["fall"], r["fall_smaller"], *r["timing"]))) > 10_000 or max(map(max, (r["used"], r["used_smaller"]))) > 1:
            raise ValueError("A fall over 100% of the peak, or more money used than there is")
        if any(fall+net < -1e-6 for pair in (("fall", "method"), ("fall_smaller", "smaller")) for fall, net in zip(r[pair[0]], r[pair[1]])):
            raise ValueError("A year that ends with a loss has fallen at least as far from its peak")
        if any(not n[0] and (y or u or f[0]) for n, y, u, f in zip(r["trades"], r["method"], r["used"], r["fees"])) or any(not n[1] and (y or u or f[1]) for n, y, u, f in zip(r["trades"], r["smaller"], r["used_smaller"], r["fees"])):
            raise ValueError("Without a trade there is no result, no fee and no money in use")
        if any(abs(a-b+d-(y-z)) > 1e-6 for a, b, d, y, z in zip(r["avoided"], r["missed"], r["added"], r["method"], r["fixed"])):
            raise ValueError("Avoided, missed and added do not explain the difference from Fixed")
        if r["fixed"] != results[METHODS[0], w, e, c, x]["fixed"]:
            raise ValueError("The methods were not compared with the same Fixed account")


def chance(x, above=0.0):
    """How easily luck alone gives a mean this far above `above`. One year is one observation.

    The larger of two answers: the usual one, and Hall's, which allows for a lopsided spread such as a few very bad years.
    """
    n, m = len(x), fmean(x)
    spread = sqrt(fmean((v-m)**2 for v in x))
    if spread <= 1e-9*max(1.0, abs(m)):
        return float(m <= above)
    s, g = (m-above)/spread, fmean((v-m)**3 for v in x)/spread**3
    return 1-NormalDist().cdf(sqrt(n)*min(s, s+g*s*s/3+g*g*s**3/27+g/(6*n)))


def holm(chances, level):
    """The claims that stand together: the more questions, the stricter each one."""
    stands = set()
    for left, (key, p) in zip(range(len(chances), 0, -1), sorted(chances.items(), key=lambda x: x[1])):
        if p > level/left:
            break
        stands.add(key)
    return stands


def judge(results, sources, part="study"):
    """{method: verdict} by the registered rule. `results` holds a cell for each (method, market, edge, cost, end), with one number for each year in registered order.

    method, fixed, smaller     net result in bp of the starting money: the method, the full size, and one smaller size with the same average use of money
    avoided, missed, added     what explains method minus fixed: losses avoided, profits missed (both never negative), and trades that are new or larger
    fall, fall_smaller         largest fall from a peak, in bp of that peak. This is the primary unit
    timing                     the same fall under two schedules lent by other years
    used, used_smaller         average share of the money in stocks
    """
    _checked(results, sources, part)
    minus = lambda r, a, b: [x-y for x, y in zip(r[a], r[b])]
    money = {k: minus(r, "method", "smaller") for k, r in results.items()}
    falls = {k: minus(r, "fall_smaller", "fall") for k, r in results.items()}
    times = {k: [fmean(t)-f for t, f in zip(r["timing"], r["fall"])] for k, r in results.items()}
    lower = lambda x: [-v for v in x]
    harms = holm({(*k, what): chance(lower(x), HARM) for what, all_ in (("money", money), ("fall", falls)) for k, x in all_.items()}, FAMILY)
    cells = lambda *start: [k for k in results if k[:len(start)] == start]
    helps = holm({(m, w, e): max(max(chance(falls[k], HELP), chance(times[k], TIMING)) for k in cells(m, w, e)) for m in METHODS for w in WORLDS for e in EDGES}, FAMILY)
    out, each = {}, FAMILY/len(METHODS)                          # Within one method every market must pass, which needs no further correction.
    for m in METHODS:
        mine = cells(m)
        use, small = (fmean(fmean(results[k][c]) for k in mine) for c in ("used", "used_smaller"))
        fair = use > 0 and small > 0 and abs(use-small) <= SAME_USE*use
        # The size is chosen globally. Show how far the individual comparisons diverge.
        unmatched = []
        for k in sorted(mine):
            target, reference = (fmean(results[k][name]) for name in ("used","used_smaller"))
            if min(target, reference) <= 0 or abs(target-reference) > SAME_USE*target:
                unmatched.append(k[1:])
        safe = all(chance(x[k], -HARM) <= each for k in mine for x in (money, falls))
        same = safe and all(chance(lower(x[k]), -HARM) <= each for k in mine for x in (money, falls))
        harm, where = sorted({(w, e) for n, w, e, *_ in harms if n == m}), sorted((w, e) for n, w, e in helps if n == m)
        verdict = "UNCLEAR" if not fair else "HARMFUL" if harm else "USEFUL" if safe and where else "ONLY SMALLER" if same else "UNCLEAR"
        out[m] = dict(verdict=verdict, helps=where if fair else [], harms=harm if fair else [], apparent_harms=[] if fair else harm,      # Without a fair control this proves nothing, and it must not vanish.
                      same_use=fair, unmatched_cells=unmatched, mean_use=(use, small), shown={k: fmean(fmean(results[c][k]) for c in mine) for k in ("avoided", "missed", "added")})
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
