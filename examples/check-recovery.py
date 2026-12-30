"""What each way of recovering costs and saves, on made-up prices with made-up faults. A practice run and no evidence of an edge.

PYTHONPATH=. python3.13 -B examples/check-recovery.py --seeds 6
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from datetime import timedelta
import random
from statistics import fmean, stdev

import adaptive_risk as risk
import capital_recovery as cr
from capital_scan import FIRST, GROUPS, NAMES, generated
from capital_second import split
import sessions

START, COUNT = sessions.DAYS.index(FIRST), 60
DAYS = sessions.DAYS[START:START+COUNT]
WAITS = {"next evening": 0, "after three evenings": 3, "never": None}


def broken(seed, market, kind, wait):
    """(facts with faults, what arrives later, the coin that says which exit was first)."""
    r = random.Random(f"faults/{seed}/{market}/{kind}")
    out, late = [], []
    for f in cr.bars_of(generated(COUNT, seed, market=market)):
        o, h, l, c, v = f.value
        if f.session < FIRST or r.random() >= (0.02 if kind == "bad prices" else 0.15):
            out.append(f)
        elif kind == "bad prices":
            if r.random() < 0.5:
                out.append(replace(f, value=(o, h, 1, c, v)))
            if wait is not None and DAYS.index(f.session)+wait < COUNT-1:
                late.append(replace(f, source="second source", available=cr.decided_at(DAYS[DAYS.index(f.session)+wait])+timedelta(hours=1)))
        else:                                                # A day so wide that it can touch both exits.
            out.append(replace(f, value=(o, max(h, o*112//100), min(l, o*88//100), c, v)))
    return out, late


def run(facts, late, mode, seed, wait):
    a = cr.Account(policy=risk.revised("balanced", carry_close=True), mode=mode)
    who = [cr.Fact("identity", k, sessions.DAYS[START-219], ("fixture-"+k, g), "roster", sessions.close(sessions.DAYS[START-219])) for k, g in zip(NAMES, GROUPS)]
    by_day, asked, stopped, bought = {}, {}, 0, 0
    for f in [*facts, *late]:
        i = 0 if f.session <= FIRST and f.available <= cr.decided_at(FIRST) else next(n for n, d in enumerate(DAYS) if f.available <= cr.decided_at(d))
        by_day.setdefault(i, []).append(f)
    for n, day in enumerate(DAYS):
        for key, (i, f) in list(asked.items()):
            if wait is not None and n > i+wait:
                by_day.setdefault(n, []).append(replace(f, available=cr.decided_at(DAYS[n-1])+timedelta(hours=2)))
                del asked[key]
        a.learn([*(who if not n else ()), *by_day.get(n, ())])
        e = a.evening(day)
        stopped += bool(e["doubts"])
        bought += sum(x["instruction"] == "reserve" for x in e["rows"])
        for w in e["worlds"]:
            for key, _ in w.choices:
                o = next(o for o in w.outcomes if o["key"] == key)
                asked.setdefault(key, (n, cr.Fact("first", o["security"], o["day"], (key, random.Random(f"{seed}/{key}").choice(("stop", "target"))), "minute prices", cr.decided_at(day))))
    view, trades = cr.View(a.evidence, a.moment, a.last), []
    for w in e["worlds"]:
        rows = {o["key"]: (o["shares"], o["net"]) for o in w.outcomes}
        rows.update({s.key: (q, q*(view.close_before(s.security, a.last)-entry)-paid) for s, q, entry, paid, _ in w.held})
        trades.append(rows)
    return trades, stopped, bought, len(e["worlds"])


def one(job):
    seed, market, kind = job
    reference = run(*broken(seed, market, kind, 0)[:2], "agree", seed, 0) if kind == "unclear exits" else run(cr.bars_of(generated(COUNT, seed, market=market)), [], "hold", seed, 0)
    out = {}
    for name, wait in WAITS.items():
        facts, late = broken(seed, market, kind, wait)
        for mode in cr.MODES:
            trades, stopped, bought, n = run(facts, late, mode, seed, wait)
            parts = [split_any(reference[0][0], t) for t in trades]      # With more than one history left, the worst of them.
            worst = min(parts, key=lambda p: p["net"])
            out[name, mode] = dict({k: float(v) for k, v in worst.items()}, stopped=stopped, bought=bought, before=reference[2], histories=n)
    return seed, kind, out


def split_any(before, after):
    """Losses avoided and profits missed against an account that knew every price at once. A trade whose own exit is told otherwise counts under `told`."""
    told = sum(after[k][1]-before[k][1] for k in before.keys() & after.keys() if before[k][0] == after[k][0])
    parts = split({k: v for k, v in before.items() if k not in after or after[k][0] != v[0]}, {k: v for k, v in after.items() if k not in before or before[k][0] != v[0]})
    return dict(parts, told=told, net=parts["avoided"]-parts["missed"]+parts["added"]+told)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--seeds", type=int, choices=range(2, 25), default=6, metavar="2-24")
    a, found = parser.parse_args(), {}
    with ProcessPoolExecutor(8) as pool:
        for seed, kind, out in pool.map(one, [(s, m, k) for s in range(3, 3+a.seeds) for m in ("down", "neutral", "up") for k in ("bad prices", "unclear exits")]):
            for (name, mode), row in out.items():
                found.setdefault((kind, name, mode), {}).setdefault(seed, []).append(row)
    print(f"AEGIS · made-up prices and faults · {a.seeds} seeds in three markets · {COUNT} evenings · USD per 10,000, against an account that knew everything at once")
    print(f"{'fault':14} {'answer':21} {'mode':6} evenings stopped · reservations (of) · avoided · missed · other · retold · net ± s.e.")
    for (kind, name, mode), seeds in found.items():
        rows, net = [r for x in seeds.values() for r in x], [fmean(r["net"] for r in x) for x in seeds.values()]
        m = {k: fmean(r[k] for r in rows) for k in rows[0]}
        print(f"{kind:14} {name:21} {mode:6} {m['stopped']/COUNT:7.0%} · {m['bought']:5.1f} ({m['before']:.1f}) · {m['avoided']:6.2f} · {m['missed']:6.2f} · {m['added']:+6.2f} · {m['told']:+6.2f} · {fmean(net):+6.2f} ± {stdev(net)/len(net)**0.5:.2f}")


if __name__ == "__main__":
    main()
