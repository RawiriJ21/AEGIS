"""Does the fairer exit control stay at zero for exits without skill? Registered in EXIT_CONTROL.md before its only run. Generated prices."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from math import sqrt
from pathlib import Path
import random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import exit_control

SEED, TRADES, STEPS = 20261228, 60_000, 64
TICK = 20                                    # One step is 20 bp of the entry. 64 steps a day move about 1.6%.
LEVELS = {"even": (15, 15), "1.5R": (16, 24), "tight stop": (8, 40)}   # Ticks from the entry to stop and target.
OUT = Path(__file__).resolve().parents[1]/"results"/"exit-control.json"


def cases():
    out = [dict(kind="no skill", drift=d, levels=l, hold=h) for d in (-100, -50, 0, 50, 100) for l in LEVELS for h in (5, 10)]
    out += [dict(kind="skill", drift=0, levels="tight stop", hold=h, hidden=100) for h in (5, 10)]
    out += [dict(kind="harm", drift=0, levels="tight stop", hold=h, pull=.4) for h in (5, 10)]
    out += [dict(kind="gaps", drift=d, levels="1.5R", hold=5, night=4) for d in (-50, 0, 50)]
    return [dict(c, number=n) for n, c in enumerate(out)]


def trade(rng, case):
    """One long trade in ticks from its entry: (plan result, moment of its exit, opens, closes). Levels lie on the grid, so nothing jumps past one."""
    stop, target = LEVELS[case["levels"]]
    drift = case["drift"]+(case.get("hidden", 0)*rng.choice((-1, 1)))
    at, opens, closes, done, draw = 0, [], [], None, rng.random
    base, pull = (1+drift/STEPS/TICK)/2, case.get("pull", 0)/STEPS/2
    for day in range(1, case["hold"]+1):
        if day > 1 and case.get("night"):
            at += round(rng.gauss(0, case["night"]))
            if done is None and at <= -stop:
                done = at, (day, "open")
            elif done is None and at >= target:
                done = target, (day, "open")
        opens.append(at)
        for _ in range(STEPS):
            at += 1 if draw() < base-pull*at else -1
            if done is None and (at == -stop or at == target):
                done = at, (day, "during")
        closes.append(at)
    return (*(done or (at, (case["hold"], "close"))), opens, closes)


def run(case):
    rng = random.Random(f"{SEED}/{case['number']}")
    made = [trade(rng, case) for _ in range(TRADES)]
    control = exit_control.matched([(m, exit_control.moments(o, c, lambda i, at: at)) for _, m, o, c in made])
    def summary(gaps):
        mean = sum(gaps)/len(gaps)
        return dict(mean=TICK*mean, error=TICK*sqrt(sum((g-mean)**2 for g in gaps))/len(gaps))
    new, old = summary([p-c for (p, *_), c in zip(made, control)]), summary([p-c[-1] for p, _, _, c in made])
    # An intraday or time exit without skill may differ by at most 5 bp, or 10 bp when the market moves 1% a day.
    limit = 10 if abs(case["drift"]) == 100 else 5
    passed = {"no skill": abs(new["mean"]) <= limit, "skill": new["mean"] >= 10, "harm": new["mean"] <= -10, "gaps": None}[case["kind"]]
    return dict(case, matched=new, to_the_end=old, limit=limit, passed=passed, held=sum(m[0] for _, m, *_ in made)/TRADES)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", required=True, help="The registered run. It refuses to replace its result")
    parser.parse_args()
    if OUT.exists():
        raise SystemExit("The registered run has been done. It is never repeated")
    with ProcessPoolExecutor(8) as pool:
        rows = list(pool.map(run, cases()))
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(dict(seed=SEED, trades=TRADES, rows=rows), indent=1)+"\n")
    show(rows)


def show(rows):
    print("Case                                   Matched control      Held to the end   Mark")
    for r in rows:
        name = f"{r['kind']:8} {r['drift']/100:+.1f}% a day · {r['levels']:10} · {r['hold']:2}"
        print(f"{name:38} {r['matched']['mean']:+7.1f} (±{r['matched']['error']:.1f}) {r['to_the_end']['mean']:+9.1f} (±{r['to_the_end']['error']:.1f})   {'shown only' if r['passed'] is None else 'pass' if r['passed'] else 'FAIL'}")
    marked = [r for r in rows if r["passed"] is not None]
    print(f"{sum(r['passed'] for r in marked)} of {len(marked)} passed")


if __name__ == "__main__":
    main()
