"""A fairer test of an exit rule: the same trades, closed after the same usual time but without looking at the price.

Holding to the last day keeps the control in the market longer, so leaving a falling market early looks like skill. Here every trade is
compared with itself, closed at each moment at which the OTHER trades of the same rule were closed. That is an average over every such
moment, so nothing is drawn at random. Invented data only.
"""
from collections import Counter, defaultdict
from fractions import Fraction

import payoffs
import shadow_audit
import shadow_setup as setup
from trade_ledger import price

ENOUGH = 20  # Trades of one side and horizon. Fewer say too little about how long the rule usually holds.
PHASE = {"gap stop": "open", "gap target": "open", "stop": "during", "target": "during", "time exit": "close"}


def moments(opens, closes, value):
    """{(session, phase): result}. Nobody knows when a price was touched during a day, so that counts half at its open and half at its close."""
    out = {}
    for i, (o, c) in enumerate(zip(opens, closes, strict=True), 1):
        first, last = value(i, o), value(i, c)
        out.update({(i, "open"): first, (i, "during"): (first+last)/2, (i, "close"): last})
    return out


def matched(trades):
    """The control of each (moment, results by moment) in one pool: its own mean result over the moments of all the others."""
    counts, others = Counter(m for m, _ in trades), len(trades)-1
    return [(sum(n*own[m] for m, n in counts.items())-own[moment])/others for moment, own in trades] if others > 0 else [None]*len(trades)


def _values(p, bars, case):
    entry, (times, floor) = price(bars[0].opening, "entry"), payoffs.CASES[case]
    def value(i, at):
        gross, cost = payoffs.split(p.side, entry, at, sum(price(b.carry, "carry", zero=True) for b in bars[:i]), payoffs.COSTS, floor)
        return gross-times*cost
    return moments([price(b.opening, "open") for b in bars], [price(b.close, "close") for b in bars], value)


def _pools(book):
    """Every filled trade with its complete path, by group, side and horizon. None for a group with anything unresolved."""
    history, inputs = {e["session"]: e for e in (r["event"] for r in book.records()) if e["kind"] == "session"}, shadow_audit.latest(book)
    pools, broken = defaultdict(list), set()
    for doc in shadow_audit.exits(book):
        day = doc["session"]
        paths = defaultdict(list)
        for b in inputs[day]["bars"]:
            paths[b["security_id"]].append(setup.Bar(**b))
        plans = {p["security_id"]: setup.Plan(**p) for p in history[day]["plans"]}
        for row in doc["rows"]:
            group = {"enter": "taken", "abstain": "shadow"}.get(row["action"])
            if group is None or row["status"] == "no_entry":
                continue
            if row["status"] != "traded" or row["missing_control_days"] or row["control_doubt"]:
                broken.add(group)
                continue
            p = plans[row["security_id"]]
            pools[group, p.side, p.hold].append((day, p, (row["sessions_held"], PHASE[row["exit_reason"]]), sorted(paths[p.security_id], key=lambda b: b.day)))
    return pools, broken


def report(book):
    """For taken and for skipped trades apart: the plan against leaving after its own usual time. One vote per date, and one per fill beside it."""
    pools, broken = _pools(book)
    out = {}
    for group in ("taken", "shadow"):
        mine = {k: v for k, v in pools.items() if k[0] == group}
        small = [f"{side}, {hold} sessions: {len(v)} of {ENOUGH} trades" for (_, side, hold), v in sorted(mine.items()) if len(v) < ENOUGH]
        status = "incomplete" if group in broken else "no fills" if not mine else "too few trades" if small else "matched"
        out[group] = part = dict(status=status, too_few=small, fills=sum(map(len, mine.values())), cases={})
        if status != "matched":
            continue
        for case in payoffs.CASES:
            dates, gaps = defaultdict(list), []
            for trades in mine.values():
                own = [(moment, _values(p, bars, case)) for _, p, moment, bars in trades]
                for (day, p, moment, bars), values, control in zip(trades, own, matched(own), strict=True):
                    plan = _planned(p, bars, moment, case)
                    dates[day].append((plan, control))
                    gaps.append(plan-control)
            mean = lambda which: sum(sum(x[which] for x in v)/Fraction(len(v)) for v in dates.values())/len(dates)
            benefit, per_fill = mean(0)-mean(1), sum(gaps)/len(gaps)
            part["cases"][case] = dict(planned=mean(0), control=mean(1), benefit=benefit, per_fill=per_fill, sign_depends_on_weight=benefit*per_fill < 0, dates=len(dates))
    return payoffs.plain(dict(schema="aegis.exit-control.v1", stage="generated", unit="net bp of entry value", groups=out, probability="No calibrated probability", promotion=False))


def _planned(p, bars, moment, case):
    """The plan's own net result, again from the unchanged replay."""
    _, o = setup._result(p, {(b.security_id, b.day): b for b in bars}, "2000-01-01T00:00:00+00:00")
    gross, cost = payoffs.split(p.side, price(o["entry"], "entry"), price(o["exit"], "exit"), price(o["carry"], "carry", zero=True), payoffs.COSTS, payoffs.CASES[case][1])
    return gross-payoffs.CASES[case][0]*cost
