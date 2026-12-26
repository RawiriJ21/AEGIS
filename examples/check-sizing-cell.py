"""Calibration years through the pinned engine, and every number of the result calculated again from the bought shares alone. No verdict and no comparison of methods is printed.

Needs R2 of #106 beside this branch (risk_rehearsal with both exit orders): a combined scratch copy. PYTHONPATH=. python3.13 -B examples/check-sizing-cell.py
"""
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from fractions import Fraction as F
from hashlib import sha256
from pathlib import Path

import adaptive_risk as risk
import risk_rehearsal as rr
import sizing_second as ss
import sizing_study as st


def one(job):
    world, number, end = job
    tape, checked, both = st.tape(world, "none", number), 0, 0
    rows = [{b.security: b for b in d.bars} for d in tape.days]
    for method, costs, case in (("fixed", 1, "normal"), ("adaptive", 2, "doubled")):
        policy = replace(risk.revised("dynamic", method), ambiguity=end.split()[0])
        book = rr.replay(tape, policy, costs=costs)
        a = ss.account(tape, {k: d["quantity"] for k, d in book["decisions"].items() if d["quantity"]}, case, end)
        navs = [F(10_000), *(d["nav"] for d in book["days"])]
        want = dict(net=navs[-1]-10_000, fees=sum(d["fees"] for d in book["days"]), used=sum(d["exposure"] for d in book["days"])/len(book["days"]), fall=max(1-v/max(navs[:i+1]) for i, v in enumerate(navs))*10_000,
                    each={k: (o["shares"], o["net"]) for k, o in book["outcomes"].items()})
        if wrong := [k for k, v in want.items() if a[k] != v]:
            raise SystemExit(f"{job} {method}: {wrong}")
        checked += a["trades"]
        both += sum(rows[i+n][s.security].low <= s.stop and rows[i+n][s.security].high >= s.target for i, d in enumerate(tape.days) for s in d.signals if s.key in a["each"] for n in range(1, s.hold+1))
    return checked, both


if __name__ == "__main__":
    pinned = {k: sha256(Path(k).read_bytes()).hexdigest() == v for k, v in st.ENGINE.items()}
    with ProcessPoolExecutor(9) as pool:
        found = list(pool.map(one, [(w, n, e) for w in st.WORLDS for n in range(1) for e in st.ENDS]))
    print(f"{2*len(found)} accounts in {len(st.WORLDS)} markets, both exit orders: {sum(a for a, _ in found):,} trades and {sum(b for _, b in found)} days that touched both levels. Money, fees, use, falls and every trade are equal.")
    print("Engine files as registered: "+", ".join(f"{k} {'yes' if v else 'NO'}" for k, v in pinned.items()))
