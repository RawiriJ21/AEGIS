"""Every trade of the single account priced again from the bars, and each protective rule against simply trading smaller. For checking only.

Generated prices, no study and no evidence of an edge. PYTHONPATH=. python3.13 -B capital_second.py --seeds 3
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from fractions import Fraction as F
from statistics import fmean, stdev

import adaptive_risk as risk
from capital_scan import generated, scan
import risk_second as second

STEPS = 20                                                  # The smaller account is looked for in steps of 5% of the normal size.


def plain(p):
    return dict({k: getattr(p, k) for k in ("caps", "method", "spread", "slippage", "commission", "minimum", "scale")}, v2=True, end=p.ambiguity, carry=p.carry_close)


def bar(tape, i, security):
    return next(b for b in tape.days[i].bars if b.security == security)


def exit_of(tape, i, s, end):
    """The day and price at which a share bought at opening i leaves."""
    for i in range(i, i+s.hold):
        b = bar(tape, i, s.security)
        low, high = b.low <= s.stop, b.high >= s.target
        if b.opening <= s.stop:
            return i, b.opening
        if b.opening >= s.target or high and not (low and end == "stop"):
            return i, s.target
        if low:
            return i, s.stop
    return i, b.close


def trades(tape, p, costs=1):
    """(shares and net dollars of every trade, net of the account, average share of the equity in stocks at the open)."""
    days, sizes = second.account(tape, plain(p), 10000, costs)
    out, found = {}, {s.key: (i+1, s) for i, d in enumerate(tape.days) for s in d.signals}
    worth, moved = [F(0)]*len(tape.days), [F(0)]*len(tape.days)
    for key, (_, q) in sizes.items():
        if not q:
            continue
        i, s = found[key]
        entry, (last, price) = bar(tape, i, s.security).opening, exit_of(tape, i, s, p.ambiguity)
        out[key] = q, q*(price-entry)-costs*q*(price+entry)*F(p.spread+2*p.slippage+2*p.commission, 20000)
        for k in range(i, last+1):
            worth[k] += q*bar(tape, k, s.security).opening
            moved[k] += q*(bar(tape, k, s.security).opening-bar(tape, k-1, s.security).close) if k > i else 0
    values = [F(10000), *(days[d.day][0] for d in tape.days[60:])]
    used = [w/(v+m) for w, m, v in zip(worth[60:], moved[60:], values)]
    return out, values[-1]-10000, sum(used)/len(used)


def split(before, after):
    """Losses avoided and profits missed where a trade got smaller. The rest came from trades that are new or larger."""
    out = dict(avoided=F(0), missed=F(0), added=F(0))
    for key in before.keys() | after.keys():
        (q, x), (w, y) = before.get(key, (0, F(0))), after.get(key, (0, F(0)))
        if w > q:
            out["added"] += y-x
        elif w < q:
            out["avoided" if y > x else "missed"] += abs(y-x)
    return out


def smaller(tape, p, used, costs=1):
    """The account without the rule, traded smaller until it uses about as much money as the account with the rule."""
    return min((abs(t[2]-used), n, t[1]) for n in range(STEPS+1) for t in [trades(tape, replace(p, scale=F(n, STEPS)), costs)])[2]


def one(job):
    seed, market, costs, count = job
    prices = generated(count, seed, settle=True, market=market)
    tape, wide = (scan(prices, count, settle=True, relax_volume=x).tape for x in (False, True))
    calm = replace(tape, days=tuple(replace(d, signals=tuple(s for s in d.signals if s.regime != "falling")) for d in tape.days))
    p, d = (risk.revised(x, carry_close=True) for x in ("balanced", "dynamic"))
    off, fixed = replace(p, carry_close=False), replace(d, method="fixed")
    out = {}
    for name, (t0, p0), (t1, p1) in (("volume filter", (wide, p), (tape, p)), ("no entries in a falling market", (tape, p), (calm, p)), ("pause after a bad close", (tape, off), (tape, p)), ("size cuts of the dynamic profile", (tape, fixed), (tape, d))):
        a, b = trades(t0, p0, costs), trades(t1, p1, costs)
        out[name] = dict({k: float(v) for k, v in split(a[0], b[0]).items()}, rule=float(b[1]-a[1]), smaller=float(smaller(t0, p0, b[2], costs)-a[1]), before=float(a[2]), after=float(b[2]))
    return seed, out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--seeds", type=int, choices=range(2, 25), default=3, metavar="2-24")
    parser.add_argument("--days", type=int, choices=range(20, 91), default=60, metavar="20-90")
    parser.add_argument("--costs", type=int, choices=(1, 2), default=1)
    a = parser.parse_args(argv)
    found = {}
    with ProcessPoolExecutor(6) as pool:
        for seed, out in pool.map(one, [(s, m, a.costs, a.days) for s in range(3, 3+a.seeds) for m in ("down", "neutral", "up")]):
            for name, row in out.items():
                found.setdefault(name, {}).setdefault(seed, []).append(row)
    print(f"AEGIS · generated prices · {a.seeds} seeds, each with a falling, neutral and rising market · {a.days} closes · costs {a.costs}×")
    print("USD per 10,000 account, average of the seeds, ± one standard error. No evidence of an edge\n")
    for name, seeds in found.items():
        mean = lambda f: (lambda x: (fmean(x), stdev(x)/len(x)**0.5))([fmean(map(f, rows)) for rows in seeds.values()])
        m = {k: mean(lambda r: r[k])[0] for k in ("avoided", "missed", "added", "rule", "smaller", "before", "after")}
        gain, error = mean(lambda r: r["rule"]-r["smaller"])
        print(f"{name}\n  losses avoided {m['avoided']:.2f} · profits missed {m['missed']:.2f} · other trades {m['added']:+.2f} · in all {m['rule']:+.2f}\n"
              f"  money in shares {m['before']:.2%} to {m['after']:.2%} · trading smaller instead {m['smaller']:+.2f} · the rule beats that by {gain:+.2f} ± {error:.2f}")


if __name__ == "__main__":
    main()
