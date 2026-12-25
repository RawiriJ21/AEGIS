"""Fixed allocation skip audit on generated M1 events. No selection, fitting or orders."""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
import json

import abstention
import payoffs
from trade_ledger import Ledger

ZERO = Fraction()


def _mean(xs):
    return sum(xs, ZERO) / len(xs) if xs else None


def _case(fills, case, costs, complete):
    # The unfiltered book includes the simulated outcomes of all executable skips.
    # Neither book redistributes their slots. First average within decision date.
    dates, cells = defaultdict(list), defaultdict(list)
    losses, gains, flat = [], [], 0
    for d, outcome in fills:
        value = abstention._net(d["side"], outcome, costs, case)
        skip = d["action"] == "abstain"
        dates[d["session"]].append((value, skip))
        cells[d["session"], d["side"]].append((value, skip))
        if skip:
            if value < 0:
                losses.append(-value)
            elif value > 0:
                gains.append(value)
            else:
                flat += 1

    # Descriptive trade measures, conditional on known fills. These means do
    # not have a common denominator and must never be subtracted for benefit.
    all_trades = [(day, x) for day, group in dates.items() for x, _ in group]
    kept = [(day, x) for day, group in dates.items() for x, skip in group if not skip]
    result = dict(avoided=len(losses), missed=len(gains), skipped_flat=flat,
                  avoided_sum=sum(losses, ZERO), missed_sum=sum(gains, ZERO),
                  largest_missed=max(gains, default=None),
                  known_baseline=payoffs.summary(payoffs.by_date(all_trades)),
                  known_kept=payoffs.summary(payoffs.by_date(kept)), paired=None)
    if not complete or not dates or len(kept) == len(all_trades):
        return result

    base, filtered, deltas = [], [], []
    for group in dates.values():
        base.append(_mean([x for x, _ in group]))
        filtered.append(_mean([ZERO if skip else x for x, skip in group]))
        deltas.append(filtered[-1] - base[-1])
    # Same number of skips per side and date, uniform without replacement.
    # An all-skipped cell has no alternative. Report its count and withhold
    # the random comparison rather than change the sample silently.
    expected, forced = defaultdict(Fraction), 0
    for (day, _), group in cells.items():
        k = sum(skip for _, skip in group)
        forced += int(k == len(group))
        expected[day] -= k * _mean([x for x, _ in group]) / len(dates[day])
    random_delta = None if forced else _mean(list(expected.values()))
    total, n = sum(deltas), len(deltas)
    omit = [(total - x)/(n - 1) for x in deltas] if n > 1 else []
    # The same change with every fill weighted alike. A thin date and a busy one can pull the two apart.
    per_slot = (sum(losses, ZERO) - sum(gains, ZERO)) / len(all_trades)
    result["paired"] = dict(baseline=_mean(base), filtered=_mean(filtered), delta=_mean(deltas), per_slot=per_slot,
                            sign_depends_on_weight=_mean(deltas) * per_slot < 0 or (not per_slot) != (not _mean(deltas)),
                            omit_day=[min(omit), max(omit)] if omit else None,
                            forced_cells=forced, random_delta=random_delta,
                            over_random=None if forced else _mean(deltas)-random_delta)
    return result


def _section(rows, costs):
    counts, fills = Counter(), []
    for row in rows:
        d = row["decision"]
        if d["action"] == "capacity":
            counts["capacity"] += 1
            continue
        shadow = d["action"] == "abstain"
        out = row["shadow"] if shadow else row["outcome"]
        status = out["result"] if out else "missing"
        counts[("skip_" if shadow else "enter_") + status] += 1
        if status == "traded":
            fills.append((d, out))
    unresolved = counts["skip_missing"] + counts["skip_unknown"] + counts["enter_unknown"]
    status = ("incomplete" if unresolved else "capacity requires portfolio replay" if counts["capacity"]
              else "no executable skips" if not counts["skip_traded"] else "descriptive only")
    return dict(status=status, candidates=len(rows), counts=dict(counts), unresolved=unresolved,
                filled_dates=len({d["session"] for d, _ in fills}),
                cases={c: _case(fills, c, costs, status == "descriptive only") for c in payoffs.CASES})


def report(ledger, costs=None, roster=None):
    """One generated experiment and rule. The caller supplies the complete frozen opportunity set.

    `roster` holds the candidate IDs that were frozen before any outcome. A ledger that lacks one, or has another, is refused.
    Without it a candidate left out earlier cannot be noticed, and the report says so.
    """
    costs = payoffs.COSTS if costs is None else costs
    payoffs.check_costs(costs)
    rows, shadows = ledger.rows(), ledger.shadows()
    if not rows or len({(r["decision"]["experiment"], r["decision"]["rule"]) for r in rows}) != 1:
        raise ValueError("Supply one non-empty experiment and rule")
    if roster is not None and (len(set(roster)) != len(roster) or {r["id"] for r in rows} != set(roster)):
        raise ValueError("The ledger does not hold exactly the frozen candidates")
    labels, groups = {}, defaultdict(list)
    seen = Counter((r["decision"]["security_id"], r["decision"]["session"]) for r in rows)
    for row in rows:
        d = row["decision"]
        if d["stage"] != "generated":
            raise ValueError("Invented fixtures only")
        label = d.get("regime", abstention.UNLABELLED)
        if "regime" in d and (d["regime_definition"] != abstention.DEFINITION or label not in abstention.TRENDS):
            raise ValueError("Unexpected regime definition")
        if labels.setdefault(d["session"], label) != label:
            raise ValueError("Conflicting or incomplete regime labels within date")
        row["shadow"] = shadows.get(row["id"])
        for section in ("all", d["side"], d["side"] + "/" + label):
            groups[section].append(row)
    sections = {k: _section(v, costs) for k, v in sorted(groups.items())}
    for part in sections.values():
        part["overall"] = sections["all"]["status"]  # So a complete part never hides an incomplete whole.
    first = rows[0]["decision"]
    return payoffs.plain(dict(schema="aegis.opportunity-value.v1", experiment=first["experiment"],
                              rule=first["rule"], stage="generated", costs=costs, standard_costs=costs == payoffs.COSTS,
                              roster="complete" if roster is not None else "not checked",
                              repeated=sum(n for n in seen.values() if n > 1),
                              unit="net bp per original fill slot, equal weight per filled date",
                              probability="No calibrated probability", promotion=False,
                              sections=sections))


def demo():
    # Rejecting a loss and a larger winner can improve hit rate while destroying value.
    ledger = Ledger()
    day = "2025-03-03"
    for i, (act, exit_price) in enumerate([("enter", "101"), ("enter", "101"),
                                          ("abstain", "99"), ("abstain", "104")]):
        key = ledger.decide(experiment="demo", stage="generated", rule="fictional.v1", side="long",
                            security_id=f"SIM-{i}", session=day, decided=day+"T10:00:00-05:00",
                            action=act, reason="Invented example")
        record = ledger.shadow if act == "abstain" else ledger.resolve
        record(key, result="traded", entered=day+"T10:01:00-05:00", exited=day+"T10:31:00-05:00",
               recorded=day+"T16:30:00-05:00", entry="100", exit=exit_price, carry="0")
    return report(ledger)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", required=True)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    doc = demo()
    if args.json:
        print(json.dumps(doc, indent=2, allow_nan=False))
    else:
        print("AEGIS · Invented fills · net bp per original slot · No calibrated probability")
        print("Cost case          Win % before/kept   Baseline   Filtered    Change    Largest missed bp")
        for name, c in doc["sections"]["all"]["cases"].items():
            p = c["paired"]
            print(f"{name:18} {c['known_baseline']['win_rate']:6.0%} / {c['known_kept']['win_rate']:4.0%}"
                  f"     {p['baseline']:9.2f} {p['filtered']:10.2f} {p['delta']:+9.2f} {c['largest_missed']:19.2f}")
        print("One fictional date. No confidence interval, portfolio return or rule promotion.")
