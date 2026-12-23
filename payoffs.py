"""Payoff measures from a trade ledger. Net basis points of entry value, each US date weighted equally."""
import argparse
from collections import Counter, defaultdict
from datetime import date
from fractions import Fraction
import json
import sys

import sessions
from study_output import aligned
from trade_ledger import Ledger, STATES, price

SCHEMA = "aegis.payoffs.v1"
# Assumed full spread and slippage per side in bp. The stress uses at least one cent of spread per leg.
COSTS = dict(spread_bps=4, slippage_bps=3)
CENT = Fraction(1, 100)
CASES = {"baseline": (1, False), "doubled": (2, False), "one_cent": (1, True), "one_cent_doubled": (2, True)}
LABELS = {"baseline": "Baseline", "doubled": "Doubled", "one_cent": "1c spread", "one_cent_doubled": "1c doubled"}


def check_costs(costs):
    if set(costs) != set(COSTS) or any(type(v) is not int or not 0 <= v <= 100 for v in costs.values()):
        raise ValueError("Costs need whole basis points from 0 to 100")


def split(side, entry, exit_price, carry, costs, floor):
    """Gross and cost in bp of entry value. Spread and slippage are charged on each leg's own price."""
    gross = (exit_price-entry) * (1 if side == "long" else -1)
    cost = carry
    for leg in (entry, exit_price):
        spread = leg*costs["spread_bps"]/10000
        cost += (max(spread, CENT) if floor else spread)/2 + leg*costs["slippage_bps"]/10000
    return 10000*gross/entry, 10000*cost/entry


def _ratio(top, bottom):
    return top/bottom if bottom else None


def summary(values):
    """Payoffs of weighted results. `values` holds (weight, net) with weights adding to one."""
    if not values:
        return None
    if sum(w for w, _ in values) != 1:
        raise ValueError("Weights must add to one")
    wins, losses = [(w, x) for w, x in values if x > 0], [(w, -x) for w, x in values if x < 0]
    won, lost = sum(w for w, _ in wins), sum(w for w, _ in losses)
    gain, loss = sum(w*x for w, x in wins), sum(w*x for w, x in losses)
    win, down = _ratio(gain, won), _ratio(loss, lost)
    return dict(expectancy=gain-loss, wins=len(wins), losses=len(losses), flats=len(values)-len(wins)-len(losses),
                average_win=win, average_loss=down, win_rate=_ratio(won, won+lost),
                break_even=down/(win+down) if wins and losses else None, profit_factor=_ratio(gain, loss))


def by_date(trades):
    """Equal weight per scored date, then equal weight within it."""
    dates = defaultdict(list)
    for day, net in trades:
        dates[day].append(net)
    return [(Fraction(1, len(dates)*len(group)), net) for group in dates.values() for net in group]


def by_trade(trades):
    return [(Fraction(1, len(trades)), net) for _, net in trades]


def daily(trades):
    """Each scored date's average net, and the gains and losses inside it. net = gain - loss."""
    dates = defaultdict(list)
    for day, net in trades:
        dates[day].append(net)
    result = {}
    for day, group in sorted(dates.items()):
        share = Fraction(1, len(group))  # Keeps an empty side an exact zero, not a float.
        result[day] = dict(net=share*sum(group), gain=share*sum(x for x in group if x > 0),
                           loss=-share*sum(x for x in group if x < 0))
    return result


def _worst(known, sure, maybe):
    """Smallest date-weighted mean. `sure` trades happened. `maybe` trades may never have entered.

    Within a date, and then across dates that may hold no trade, add an optional value only while it
    lowers the average. Starting from the smallest makes that exact.
    """
    dates = defaultdict(lambda: ([], []))
    for day, net in [*known, *sure]:
        dates[day][0].append(net)
    for day, net in maybe:
        dates[day][1].append(net)
    fixed, optional = [], []
    for certain, possible in dates.values():
        if not certain:
            optional.append(min(possible))
            continue
        fixed.append(_pull(certain, possible))
    if not fixed:
        return min(optional) if optional else None
    return _pull(fixed, optional)


def _pull(certain, possible):
    total, count = sum(certain), len(certain)
    for value in sorted(possible):
        if value*count >= total:
            break
        total, count = total+value, count+1
    return total/count


def bounds(known, unknown, times, floor, costs):
    """Best and worst expectancy over every unknown. None unless each one has justified limits."""
    if not unknown:
        return None
    low, high = {"payoff": [], "participation": []}, {"payoff": [], "participation": []}
    for row in unknown:
        o = row["outcome"]
        if "basis" not in o:
            return None
        nets = []
        for name in ("exit_low", "exit_high"):
            gross, cost = split(row["decision"]["side"], price(o["entry"], "entry"), price(o[name], name),
                                price(o["carry"], "carry", zero=True), costs, floor)
            nets.append(gross-times*cost)
        day = row["decision"]["session"]
        low[o["doubt"]].append((day, min(nets)))
        high[o["doubt"]].append((day, -max(nets)))
    best = _worst([(d, -x) for d, x in known], high["payoff"], high["participation"])
    return dict(worst=_worst(known, low["payoff"], low["participation"]), best=-best)


def section(rows, days, costs):
    """Every measure for one group. Each cost case uses exactly the same trades."""
    states = Counter(r["state"] for r in rows)
    traded = [r for r in rows if r["state"] == "traded"]
    unknown = [r for r in rows if r["state"] == "unknown"]
    seen, scored = {r["decision"]["session"] for r in rows}, {r["decision"]["session"] for r in traded}
    result = dict(
        candidates=len(rows), states={s: states[s] for s in STATES},
        unknown={k: sum(r["outcome"]["doubt"] == k for r in unknown) for k in ("participation", "payoff")},
        unbounded=sum("basis" not in r["outcome"] for r in unknown),
        reasons={s: dict(sorted(Counter((r["outcome"] or r["decision"])["reason"] for r in rows
                                        if r["state"] == s).items())) for s in STATES if s != "traded" and states[s]},
        dates=dict(scheduled=len(days), scored=len(scored), unscored=len(seen-scored), empty=len(days)-len(seen)),
        cases={}, cost_multiple={})
    for name, (times, floor) in CASES.items():
        parts = [(r["decision"]["session"],
                  *split(r["decision"]["side"], price(r["outcome"]["entry"], "entry"), price(r["outcome"]["exit"], "exit"),
                         price(r["outcome"]["carry"], "carry", zero=True), costs, floor)) for r in traded]
        trades = [(day, gross-times*cost) for day, gross, cost in parts]
        result["cases"][name] = dict(by_date=summary(by_date(trades)), by_trade=summary(by_trade(trades)),
                                     daily=daily(trades), bounds=bounds(trades, unknown, times, floor, costs))
        if times == 1 and parts:
            gross = sum(w*x for w, x in by_date([(d, g) for d, g, _ in parts]))
            cost = sum(w*x for w, x in by_date([(d, c) for d, _, c in parts]))
            result["cost_multiple"][name] = _ratio(gross, cost)
    return result


def measure(ledger, start, end, costs=COSTS):
    """One block per experiment, rule and evidence stage. They are never pooled."""
    check_costs(costs)
    days = [str(d) for d in sessions.DAYS if start <= d <= end]
    if not days:
        raise ValueError("No scheduled US session in that range")
    groups = defaultdict(list)
    for row in ledger.rows():
        d = row["decision"]
        if not days[0] <= d["session"] <= days[-1]:
            raise ValueError("A decision falls outside the stated range")
        groups[d["experiment"], d["rule"], d["stage"]].append(row)
    blocks = []
    for (experiment, rule, stage), rows in sorted(groups.items()):
        sides = {s: section([r for r in rows if r["decision"]["side"] == s], days, costs) for s in ("long", "short")}
        blocks.append(dict(experiment=experiment, rule=rule, stage=stage, **sides, all=section(rows, days, costs)))
    return dict(schema=SCHEMA, unit="net bp of entry value", weight="equal by scored US date, then within date",
                start=days[0], end=days[-1], costs=dict(costs, stress_spread_floor_usd=float(CENT)), blocks=blocks,
                probability="No calibrated probability")


def plain(value):
    """Exact fractions become floats only here, for display and JSON."""
    if isinstance(value, Fraction):
        return round(float(value), 6)
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    return [plain(v) for v in value] if isinstance(value, list) else value


def _bp(x):
    return "—" if x is None else f"{x:+.2f}"


def _pct(x):
    return "—" if x is None else f"{x:.1%}"


def terminal(doc):
    c = doc["costs"]
    print("AEGIS · Payoff measures · net bp of entry value · equal weight per scored US date")
    print(f"{doc['start']} to {doc['end']} · {c['spread_bps']} bp full spread · {c['slippage_bps']} bp slippage per side"
          " · recorded carry · stress uses at least 1c of spread per leg")
    for block in doc["blocks"]:
        print(f"\n{block['experiment']} · {block['rule']} · evidence: {block['stage']}")
        rows = [("Side", "Cands", *(s.replace("_", " ").capitalize() for s in STATES), "Scored dates", "Unscored", "Empty")]
        for side in ("long", "short", "all"):
            v = block[side]
            rows.append((side.capitalize(), v["candidates"], *v["states"].values(),
                         *(v["dates"][k] for k in ("scored", "unscored", "empty"))))
        aligned(rows)
        print()
        rows = [("Side", "Costs", "Expectancy", "Per trade", "Avg win", "Avg loss", "Win %", "Break-even", "PF", "W/L/F",
                 "Unknowns, worst to best")]
        for side in ("long", "short", "all"):
            v = block[side]
            for name, case in v["cases"].items():
                s, t = case["by_date"], case["by_trade"]
                if case["bounds"]:
                    span = f"{_bp(case['bounds']['worst'])} to {_bp(case['bounds']['best'])}"
                else:
                    span = "not available" if v["states"]["unknown"] else "none"
                if s is None:
                    rows.append((side.capitalize(), LABELS[name], *("—",)*8, span))
                    continue
                rows.append((side.capitalize(), LABELS[name], _bp(s["expectancy"]), _bp(t["expectancy"]),
                             _bp(s["average_win"]), _bp(-s["average_loss"] if s["average_loss"] is not None else None),
                             _pct(s["win_rate"]), _pct(s["break_even"]),
                             "—" if s["profit_factor"] is None else f"{s['profit_factor']:.2f}",
                             f"{s['wins']}/{s['losses']}/{s['flats']}", span))
        aligned(rows)
        for name, x in block["all"]["cost_multiple"].items():
            if x is None:
                continue
            print(f"{LABELS[name]} costs · " + (f"expectancy reaches zero at {x:.2f}x these costs" if x > 0
                                               else "expectancy is not positive before any cost"))
    print("\nUnscored dates had candidates but no scored trade. Unknown results are never counted as zero.")
    print("Win rate leaves out flat trades. It is not a target. PF is undefined without losses.")
    print(doc["probability"] + ". Assumed fills. Research only.")


def example():
    """The six dates and ten trades in PERFORMANCE_ENGINE.md. All costs are entered as 10 bp of carry."""
    ledger = Ledger()
    days = ("2025-03-03", "2025-03-04", "2025-03-05", "2025-03-06", "2025-03-07", "2025-03-10")
    results = ((60, -40), (30,), (-50, -20, 40), (80,), (-45,), (-15, 25))
    def decide(day, n, side, action="enter", reason="Made-up signal"):
        return ledger.decide(experiment="EXAMPLE", rule="worked-example.v1", stage="generated", security_id=f"SIM-{n}",
                             side=side, decided=f"{day}T10:00:00-05:00", session=day, action=action, reason=reason)
    n = 0
    for day, nets in zip(days, results, strict=True):
        for net in nets:
            n += 1
            side = "short" if n % 2 == 0 else "long"
            move = Fraction(net+10, 100)*(1 if side == "long" else -1)
            stamps = {k: f"{day}T{v}:00-05:00" for k, v in (("entered", "10:01"), ("exited", "10:31"), ("recorded", "16:30"))}
            ledger.resolve(decide(day, n, side), result="traded", entry="100", exit=f"{float(100+move):.2f}",
                           carry="0.10", **stamps)
    decide("2025-03-11", 11, "long", "abstain", "Made-up filter")
    decide("2025-03-12", 12, "short", "capacity", "Book full")
    key = decide("2025-03-12", 13, "long")
    ledger.resolve(key, result="no_entry", reason="Cancelled before entry", recorded="2025-03-12T16:30:00-05:00")
    return ledger


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--demo", action="store_true", required=True, help="Show the worked example. Made-up trades only")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args(argv)
    # The example states its whole cost as carry, so its normal and doubled cases match the proposal exactly.
    doc = plain(measure(example(), date(2025, 3, 3), date(2025, 3, 14), dict(spread_bps=0, slippage_bps=0)))
    if args.format == "json":
        print(json.dumps(doc, allow_nan=False, separators=(",", ":")))
    else:
        terminal(doc)
    return 0


if __name__ == "__main__":
    sys.exit(main())
