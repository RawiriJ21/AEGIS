"""M3. Measure decisions to stay out and compare frozen market states. Offline only."""
import argparse
from collections import Counter, defaultdict
from datetime import date
from fractions import Fraction
from itertools import combinations
import json

import confidence
import payoffs
from regime_contrast import contrast
from regimes import TRENDS
import sessions
from study_output import aligned
from trade_ledger import Ledger, SIDES, STATES, price

DEFINITION = "spy.sma200_slope.v1"
UNLABELLED = "unlabelled"
SCHEMA = "aegis.abstention.v1"


def _mean(values):
    return sum(values, Fraction())/len(values) if values else None


def _net(side, outcome, costs, case):
    multiplier, floor = payoffs.CASES[case]
    gross, cost = payoffs.split(side, price(outcome["entry"], "entry"), price(outcome["exit"], "exit"),
                                price(outcome["carry"], "carry", zero=True), costs, floor)
    return gross-multiplier*cost


def _skips(groups):
    """Exact expected value of randomly skipping k of n possible trades in each stratum.

    Keep date weights fixed across matched comparisons. A skipped trade without
    a known fill cannot silently become a zero or a random control.
    """
    skipped, paired = defaultdict(list), defaultdict(list)
    incomplete = unmatched = 0
    for (day, _), cell in groups.items():
        taken, passed = cell["taken"], cell["skipped"]
        if not passed:
            continue
        skipped[day].extend(passed)
        if cell["missing"]:
            incomplete += len(passed)
        elif not taken:
            unmatched += len(passed)
        else:
            random_value = -_mean(taken + passed)
            paired[day].extend((-x, random_value) for x in passed)
    outcomes = [v for group in skipped.values() for v in group]
    avoided = [-v for v in outcomes if v < 0]
    missed = [v for v in outcomes if v > 0]
    actual, random = (_mean([_mean([v[i] for v in group]) for group in paired.values()]) for i in (0, 1))
    return dict(known=len(outcomes), dates=len(skipped), avoided=len(avoided), missed=len(missed),
                flat=outcomes.count(0), avoided_sum=sum(avoided) if outcomes else None,
                missed_sum=sum(missed) if outcomes else None,
                stay_out=_mean([-_mean(v) for v in skipped.values()]),
                per_skip=-_mean(outcomes) if outcomes else None,
                matched=sum(map(len, paired.values())), matched_dates=len(paired),
                incomplete=incomplete, no_control=unmatched, actual=actual, random=random,
                advantage=actual-random if paired else None)


def _section(rows, index, size, count, costs):
    states = Counter(r["state"] for r in rows)
    statuses = Counter(r["shadow"]["result"] if r["shadow"] else "missing"
                       for r in rows if r["state"] == "abstained")
    denominator = states["traded"]+states["abstained"]
    result = dict(states={k: states[k] for k in STATES},
                  shadows={k: statuses[k] for k in ("traded", "missing", "unknown", "no_entry")},
                  coverage=Fraction(states["traded"], denominator) if denominator else None, cases={})
    labels = (*TRENDS, UNLABELLED)
    for case in payoffs.CASES:
        groups = defaultdict(lambda: dict(taken=[], skipped=[], missing=False))
        by_state = {label: [] for label in labels}
        unknown = Counter()
        for r in rows:
            d, shadow = r["decision"], r["shadow"]
            day, side, label = d["session"], d["side"], d.get("regime", UNLABELLED)
            cell = groups[day, side]
            if r["state"] == "traded":
                net = _net(side, r["outcome"], costs, case)
                cell["taken"].append(net)
                by_state[label].append((day, net))
            elif r["state"] == "unknown":
                unknown[label] += 1
                cell["missing"] = True
            elif r["state"] == "abstained":
                if not shadow or shadow["result"] == "unknown":
                    cell["missing"] = True
                elif shadow["result"] == "traded":
                    cell["skipped"].append(_net(side, shadow, costs, case))
        regimes, grids = {}, {}
        for label, trades in by_state.items():
            daily = payoffs.daily(trades)
            totals = confidence.grouped([(index[day], float(v["gain"]), float(v["loss"]))
                                         for day, v in daily.items()], size, count)
            grids[label] = [(n, g-l) for n, g, l in totals]
            regimes[label] = dict(trades=len(trades), dates=len(daily), unknown=unknown[label],
                                  **confidence.expectancy(totals))
        differences = {f"{a} minus {b}": contrast(grids[a], grids[b]) for a, b in combinations(TRENDS, 2)}
        result["cases"][case] = dict(skips=_skips(groups), regimes=regimes, differences=differences)
    return result


def report(ledger, plan, costs=payoffs.COSTS):
    """One named primary definition. Use only the label frozen on each decision."""
    confidence.check_plan(plan)
    payoffs.check_costs(costs)
    days = [str(d) for d in sessions.DAYS if plan["anchor"] <= str(d) <= plan["end"]]
    index = {day: i for i, day in enumerate(days)}
    count = -(-len(days)//plan["block"])
    groups, labels = defaultdict(list), {}
    shadows = ledger.shadows()
    for row in ledger.rows():
        d = row["decision"]
        if d["session"] not in index:
            raise ValueError("Decision outside the plan")
        key = d["experiment"], d["rule"], d["stage"]
        if "regime" in d:
            if d["regime_definition"] != DEFINITION or d["regime"] not in TRENDS:
                raise ValueError("Unexpected regime definition or state")
            if labels.setdefault((key, d["session"]), d["regime"]) != d["regime"]:
                raise ValueError("Conflicting SPY states on the same decision date")
        row["shadow"] = shadows.get(row["id"])
        for outcome in (row["outcome"], row["shadow"]):
            if outcome and outcome["result"] == "traded" and confidence._span(outcome) > plan["hold"]:
                raise ValueError("Trade or shadow held longer than the plan allows")
        groups[key].append(row)
    blocks = []
    for (experiment, rule, stage), rows in sorted(groups.items()):
        sides = {s: _section([r for r in rows if r["decision"]["side"] == s], index, plan["block"], count, costs)
                 for s in SIDES}
        blocks.append(dict(experiment=experiment, rule=rule, stage=stage, **sides,
                           all=_section(rows, index, plan["block"], count, costs)))
    return payoffs.plain(dict(schema=SCHEMA, definition=DEFINITION, plan=plan, costs=costs, blocks=blocks,
                              unit="net bp of entry value", weight="equal date, then equal within date",
                              warning="Pointwise ranges assume independent blocks. Persistent shocks can break them.",
                              probability="No calibrated probability"))


def example():
    """Fictional same-session fills across 12 blocks. No data provider or file access."""
    ledger = Ledger()
    start = date(2024, 1, 2)
    offset = sessions.DAYS.index(start)
    days = sessions.DAYS[offset:offset+240]
    for block in range(12):
        for j, label in enumerate(TRENDS):
            day = str(days[block*20+j])
            for side, sign in (("long", 1), ("short", -1)):
                for action, gross in (("enter", (17*block+11*j)%61-20), ("abstain", (13*block+7*j)%53-14)):
                    key = ledger.decide(experiment="DEMO", rule="fictional.v1", stage="generated",
                                        security_id=f"SIM-{action}", side=side, session=day,
                                        decided=f"{day}T15:00:00+00:00", action=action, reason="Fictional example",
                                        regime_definition=DEFINITION, regime=label)
                    if block == 0 and side == "short" and j == 0 and action == "abstain":
                        continue
                    record = ledger.resolve if action == "enter" else ledger.shadow
                    record(key, result="traded", entered=f"{day}T15:01:00+00:00", exited=f"{day}T15:31:00+00:00",
                           recorded=f"{day}T16:00:00+00:00", entry="10", exit=f"{10+sign*gross/1000:.3f}", carry="0")
    return report(ledger, confidence.plan(start, days[-1], 1, 11))


def _bp(x):
    return "—" if x is None else f"{x:+.2f}"


def _span(row):
    return "withheld" if row["low"] is None else f"{_bp(row['low'])} to {_bp(row['high'])}"


def terminal(doc):
    print(f"AEGIS · M3 · {doc['definition']} · net bp · {doc['plan']['block']}-session blocks")
    print("Avoided and missed show counts and positive sums. Stay out is the negative mean shadow return.")
    print("Actual and random use matched skips only, within date and side. Means give each date equal weight.")
    for group in doc["blocks"]:
        print(f"\n{group['experiment']} · {group['rule']} · {group['stage']}")
        rows = [("Side", "Traded", "Skipped", "Coverage", "Capacity", "No entry", "Unknown",
                 "Shadow filled/missing/unknown/no entry")]
        for side in (*SIDES, "all"):
            section = group[side]
            s, coverage = section["states"], section["coverage"]
            rows.append((side, s["traded"], s["abstained"], "—" if coverage is None else f"{coverage:.1%}",
                         s["capacity"], s["no_entry"], s["unknown"], "/".join(map(str, section["shadows"].values()))))
        aligned(rows)
        rows = [("Side", "Costs", "Avoided", "Missed", "Flat", "Stay out", "Matched", "Actual", "Random", "Advantage")]
        for side in (*SIDES, "all"):
            for case, cell in group[side]["cases"].items():
                s = cell["skips"]
                rows.append((side, payoffs.LABELS[case], f"{s['avoided']}/{_bp(s['avoided_sum'])}",
                             f"{s['missed']}/{_bp(s['missed_sum'])}", s["flat"], _bp(s["stay_out"]), s["matched"],
                             _bp(s["actual"]), _bp(s["random"]), _bp(s["advantage"])))
        aligned(rows)
        s = group["all"]["cases"]["baseline"]["skips"]
        print(f"Known skips outside the match · incomplete group {s['incomplete']} · no control {s['no_control']}")
        rows = [("Side", "State / difference", "Trades", "Unknown", "Dates", "Blocks*", "Net", "95%", "2× net", "2× 95%")]
        for side in (*SIDES, "all"):
            cases = group[side]["cases"]
            for kind in ("regimes", "differences"):
                for label, a in cases["baseline"][kind].items():
                    b = cases["doubled"][kind][label]
                    if kind == "regimes":
                        counts = (a["trades"], a["unknown"], a["dates"], a["occupied"])
                    else:
                        counts = ("", "", "", f"{a['first_blocks']}/{a['second_blocks']}")
                    rows.append((side, label, *counts, _bp(a["value"]), _span(a), _bp(b["value"]), _span(b)))
        aligned(rows)
    print("* Occupied blocks per state. Ranges need eight per state. Unknown results excluded.")
    print(doc["warning"], "No adjustment for multiple comparisons.")
    print("Generated decisions only. No orders or market performance.", doc["probability"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--demo", action="store_true", required=True, help="Use generated fixtures only")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args(argv)
    doc = example()
    if args.format == "json":
        print(json.dumps(doc, allow_nan=False, separators=(",", ":")))
    else:
        terminal(doc)


if __name__ == "__main__":
    main()
