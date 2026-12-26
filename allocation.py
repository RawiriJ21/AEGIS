"""How to share the money when several setups compete on one evening. Three ways, the same limits, invented prices only.

Every way starts from the same setups and keeps every limit of the account. None of them knows an expected profit, because none is proven.
See ALLOCATION.md. PYTHONPATH=. python3.13 -B allocation.py --seeds 12
"""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from datetime import date, timedelta
from fractions import Fraction as F
from hashlib import sha256
from math import sqrt
import random
from statistics import fmean, stdev
import sys

import adaptive_risk as risk
import capital_use as use
import risk_rehearsal as rr
import sessions

LOOK = 60                                                    # Completed daily moves behind every correlation.
KINDS = {"alone": (0.004, 0.003, 0.016), "sectors": (0.005, 0.014, 0.008), "one market": (0.014, 0.004, 0.008)}       # Daily moves of the market, the sector and the share itself.
EDGES = {"no edge": 0.0, "edge": 0.0015}                     # Extra drift while a setup lasts. It is put in by hand and no method may use it.


def _tie(x):
    return sha256(f"aegis.tie/{x[0].key}".encode()).hexdigest()


def _loss(policy, s):
    return s.high-s.stop+policy.fee(s.high, 2)+policy.fee(s.stop, 2)


def _fits(room, chosen):
    """The same setups with the size that each really gets, one after another, within every limit."""
    policy, book, out = room["policy"], room["lots"], []
    for s, volume, most in chosen:
        who, q = room["assets"][s.security], 0
        if not any(x.issuer == who.issuer or x.mark <= x.stop for x in book):
            q, _ = use.largest(policy, room["equity"], room["cash"], book, s, who.issuer, who.sector, volume, s.high, s.low, room["off"], most)
        out.append((s, volume, q))
        if q:
            book += (risk.Lot(who.issuer, who.sector, q, s.high, s.stop, True),)
    return out


def priority(room, turn):
    """The frozen order: time, then the letters of the name. Whoever comes first takes what the limits allow."""
    return [(s, v, None) for s, v in turn]


def by_lot(room, turn):
    """The same, in an order fixed by a checksum and not by the spelling. It shows how much the order alone matters."""
    return [(s, v, None) for s, v in sorted(turn, key=_tie)]


def equal_risk(room, turn):
    """Every setup of the evening plans the same loss in dollars, as large as all of them together allow. What one cannot use is not given to the others."""
    policy, free = room["policy"], [x for x in turn if _fits(room, [(*x, None)])[0][2]]                # Whoever could not get in alone takes nothing from the others.
    firsts, seen = [], set()
    for s, v in sorted(free, key=_tie):                      # One company gets one place, and the spelling does not choose it.
        issuer = room["assets"][s.security].issuer
        if issuer not in seen:
            seen.add(issuer)
            firsts.append((s, v))
    low, high, best = F(0), policy.caps[0]*risk.BP*room["equity"], []
    for _ in range(12):
        budget = high if not best else (low+high)/2
        want = [(s, v, int(budget//_loss(policy, s))) for s, v in firsts]
        alone = [min(n, _fits(room, [(s, v, None)])[0][2]) for s, v, n in want]
        if [q for _, _, q in _fits(room, want)] == alone:
            low, done = budget, want
            if budget == high:
                best = done
                break
            best = done
        else:
            high, best = budget, best or [(s, v, 0) for s, v in firsts]
    given = {s.key: n for s, _, n in best}
    return [(s, v, given.get(s.key, 0)) for s, v in turn]


def moves(room, name):
    rows = room["bars"][room["i"]-LOOK:room["i"]+1]
    return [float(b[name].close/a[name].close-1) for a, b in zip(rows, rows[1:])]


def _cov(x, y):
    a, b = fmean(x), fmean(y)
    return sum((p-a)*(q-b) for p, q in zip(x, y))/(len(x)-1)


def aware(room, turn):
    """The setup that adds the least risk to what is already there goes first, and the closer it moves with that, the smaller it gets.

    Added risk = what one more dollar does to the daily spread of the whole portfolio, over 60 closed sessions. The size is cut by half of the correlation with it.
    """
    policy, assets = room["policy"], room["assets"]
    names = {s.security for s, _ in turn} | set(room["held"])
    past = {k: moves(room, k) for k in sorted(names)}
    held = [(k, float(x.mark*x.quantity)) for k, x in zip(room["held"], room["lots"], strict=True)]
    left, out, book = list(turn), [], room["lots"]
    while left:
        whole = [sum(v*past[k][t] for k, v in held) for t in range(LOOK)] if held else None
        spread = sqrt(_cov(whole, whole)) if held else 0.0

        def added(x):
            mine = past[x[0].security]
            return _cov(mine, whole)/spread if spread else sqrt(_cov(mine, mine))
        s, v = min(left, key=lambda x: (added(x), _tie(x)))
        own = sqrt(_cov(past[s.security], past[s.security]))
        near = added((s, v))/own if spread and own else 0.0 if own else 1.0
        most = _fits(dict(room, lots=book), [(s, v, None)])[0][2]
        most = int(most*(1-max(0.0, min(1.0, near))/2))
        out.append((s, v, most))
        q = _fits(dict(room, lots=book), [(s, v, most)])[0][2]
        if q:
            who = assets[s.security]
            book += (risk.Lot(who.issuer, who.sector, q, s.high, s.stop, True),)
            held.append((s.security, float(q*s.high)))
        left.remove((s, v))
    return out


WAYS = {"existing order": priority, "order by lot": by_lot, "equal risk": equal_risk, "portfolio-aware": aware}


def crowd(seed, kind="sectors", edge="no edge", count=60, shares=12, rate=0.3):
    """Many setups at once. Four sectors, and the first two shares are one company. A setup knows nothing that the prices do not show."""
    (whole, group, own), r = KINDS[kind], random.Random(f"allocation/{seed}/{kind}/{edge}")
    first = sessions.DAYS.index(date(2024, 1, 3))
    calendar, names = sessions.DAYS[first:first+60+count+6], [f"S{k:02}" for k in range(shares)]
    r.shuffle(names)                                         # The letters say nothing about company or sector.
    issuer = {s: max(k, 1) for k, s in enumerate(names)}
    assets = tuple(rr.Asset(s, f"I{issuer[s]:02}", f"G{issuer[s] % 4}", calendar[0], sessions.close(calendar[0]), "invented") for s in sorted(names))
    cents, last, live, days = lambda x: F(max(1, round(x*100)), 100), {s: r.uniform(20, 150) for s in sorted(names)}, {}, []
    for i, day in enumerate(calendar):
        market, sector, bars, found = r.gauss(0, whole), [r.gauss(0, group) for _ in range(4)], [], []
        for s in sorted(names):
            opening = last[s]*(1+r.gauss(0, 0.004))
            close = opening*(1+market+sector[issuer[s] % 4]+r.gauss(0, own)+(EDGES[edge] if live.get(s, -1) >= i else 0))
            o, h, l, c = map(cents, (opening, max(opening, close)*(1+abs(r.gauss(0, 0.004))), min(opening, close)*(1-abs(r.gauss(0, 0.004))), close))
            bars.append(rr.Bar(s, o, max(o, h, c), min(o, l, c), c, 3_000_000))
            last[s] = float(c)
            if 60 <= i < 60+count and live.get(s, -1) < i and r.random() < rate:
                low, high = cents(last[s]*0.99), cents(last[s]*1.01)
                stop, target = cents(float(low)*(1-r.uniform(0.02, 0.05))), cents(float(high)*(1+r.uniform(0.03, 0.08)))
                found.append(rr.Signal(f"{i}-{s}", s, sessions.close(day)+timedelta(minutes=10), low, high, stop, target, 5, r.randrange(60, 101), "mixed"))
                live[s] = i+5
        days.append(rr.Day(day, tuple(bars), tuple(found)))
    return rr.Tape("crowd", assets, tuple(days))


def alone(tape, policy, costs=1):
    """What each setup would have earned with the size it gets in an empty account of USD 10,000. {setup: net}, only where it could have been bought."""
    assets, bars = rr.validate(tape)
    out = {}
    for i, d in enumerate(tape.days):
        for s in d.signals:
            who, volume = assets[s.security], rr.trailing(bars, i, assets[s.security], s, ()).volume
            q, _ = use.largest(policy, F(10000), F(10000), (), s, who.issuer, who.sector, volume, s.high, s.low, frozenset())
            entry = bars[i+1][s.security].opening
            if q and s.low <= entry <= s.high:
                for n in range(1, s.hold+1):
                    if end := rr.exit_at(s, bars[i+n][s.security], n, policy.ambiguity):
                        out[s.key] = q*(end[0]-entry)-policy.fee(q*entry, costs)-policy.fee(q*end[0], costs)
                        break
    return out


def measured(got, one):
    """The account in numbers. `one` = what every setup would have earned alone, for the ones that found no room."""
    navs = list(map(float, got["navs"]))
    peak, fall, daily = navs[0], 0.0, [b/a-1 for a, b in zip(navs, navs[1:])]
    for x in navs:
        peak = max(peak, x)
        fall = max(fall, 1-x/peak)
    lost = [float(one[k]) for k in got["refused"] if k in one]
    return dict(net=float(got["net"]), use=float(got["use"]), trades=len(got["trades"]), fall=fall*10000, spread=stdev(daily)*10000, no_room=len(got["refused"]), left_won=sum(x for x in lost if x > 0), left_lost=-sum(x for x in lost if x <= 0))


def one(job):
    seed, kind, edge, profile, costs = job
    tape, policy = crowd(seed, kind, edge), risk.revised(profile, "fixed", carry_close=True)
    single, out, base = alone(tape, policy, costs), {}, None
    for name, way in WAYS.items():
        got = use.account(tape, policy, costs=costs, allocate=way)
        base = base or got
        out[name] = measured(got, single) | {k: float(v) for k, v in use.compare(base, got).items()}
    small = min((use.account(tape, replace(policy, scale=F(k, 10)), costs=costs) for k in range(2, 11)), key=lambda x: abs(float(x["use"])-out["portfolio-aware"]["use"]))
    out["existing order, smaller"] = measured(small, single) | {k: float(v) for k, v in use.compare(base, small).items()}
    for name in out:                                         # The same money in shares as the portfolio-aware way, without any choice.
        out[name]["beyond"] = out[name]["net"]-out["existing order, smaller"]["net"]
    crowded = [len(d.signals) for d in tape.days if d.signals]
    return seed, kind, edge, out, Counter(min(x, 4) for x in crowded), base["bound"]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--seeds", type=int, choices=range(2, 41), default=12, metavar="2-40")
    parser.add_argument("--profile", choices=("balanced", "aggressive"), default="balanced")
    parser.add_argument("--costs", type=int, choices=(1, 2), default=1)
    a, found, several, bound = parser.parse_args(argv), {}, Counter(), Counter()
    with ProcessPoolExecutor(8) as pool:
        for seed, kind, edge, out, crowded, limits in pool.map(one, [(s, k, e, a.profile, a.costs) for s in range(a.seeds) for k in KINDS for e in EDGES]):
            several, bound = several+crowded, bound+limits
            for name, row in out.items():
                found.setdefault((edge, kind), {}).setdefault(name, []).append(row)
    print(f"AEGIS · invented prices with many setups at once · {a.seeds} seeds · {a.profile} · costs {a.costs}× · practice, no evidence of an edge\n")
    print("Setups on one evening: "+", ".join(f"{k}{'+' if k == 4 else ''}: {v}" for k, v in sorted(several.items()))+"\nWhat stopped one more share, existing order: "+", ".join(f"{k} {v}" for k, v in bound.most_common()))
    for (edge, kind), ways in found.items():
        print(f"\n{kind}, {edge}\n  {'way':24} {'net':>8} {'in shares':>9} {'daily spread':>12} {'largest fall':>12} {'avoided':>8} {'missed':>8} {'other':>8} {'against existing':>17} {'no room':>8} {'left out, won/lost':>19}")
        for name, rows in ways.items():
            m, gain = {k: fmean(r[k] for r in rows) for k in rows[0]}, [r["effect"] for r in rows]
            print(f"  {name:24} {m['net']:+8.2f} {m['use']:9.2%} {m['spread']:9.2f} bp {m['fall']:9.1f} bp {m['avoided']:8.2f} {m['missed']:8.2f} {m['added']:+8.2f} {fmean(gain):+8.2f} ± {stdev(gain)/len(gain)**0.5:5.2f} {m['no_room']:8.1f} {m['left_won']:12.0f}/{m['left_lost']:<6.0f}")
        beyond = [r["beyond"] for r in ways["portfolio-aware"]]
        print(f"  Portfolio-aware against simply trading smaller: {fmean(beyond):+.2f} ± {stdev(beyond)/len(beyond)**0.5:.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
