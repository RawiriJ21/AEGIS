"""Generated M1 payoffs. Date-weighted downside and sensitivity to individual securities."""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
import json
from statistics import median

import abstention
import payoffs
from trade_ledger import Ledger, SIDES

ZERO = Fraction()


def _tail(ordered):
    """Mean of exactly the bottom tenth of the empirical mass. One date has ten units."""
    n = len(ordered)
    if n < 10:
        return None
    full, part = divmod(n, 10)
    return (10*sum(ordered[:full], ZERO) + part*ordered[full]) / n


def _sensitivity(trades, means):
    """Drop each name separately. Recompute only the dates touched by that name."""
    count = len(means)
    total = sum(means.values(), ZERO)
    sizes = defaultdict(int)
    names = defaultdict(lambda: defaultdict(list))
    for day, name, net in trades:
        sizes[day] += 1
        names[name][day].append(net)

    omissions = {}
    for name, group in sorted(names.items()):
        remaining, dates = total, count
        for day, removed in group.items():
            remaining -= means[day]
            left = sizes[day] - len(removed)
            if left:
                remaining += (sizes[day]*means[day] - sum(removed)) / left
            else:
                dates -= 1
        omissions[name] = dict(dates=dates, mean=remaining/dates if dates else None)
    return omissions


def _distribution(trades):
    if not trades:
        return None
    daily = payoffs.daily([(day, net) for day, _, net in trades])
    means = {day: row["net"] for day, row in daily.items()}
    ordered = sorted(means.values())
    n = len(ordered)
    losses = [-x for x in ordered if x < 0]
    total = sum(ordered, ZERO)
    # The same fills with one vote each. One crowded bad date can pull the two means apart.
    per_fill = sum((x for _, _, x in trades), ZERO)/len(trades)
    return dict(dates=n, mean=total/n, median=median(ordered), fills=len(trades), per_fill=per_fill,
                sign_depends_on_weight=(total > 0) - (total < 0) != (per_fill > 0) - (per_fill < 0),
                largest_date_fills=max(Counter(day for day, _, _ in trades).values()),
                positive=sum(x > 0 for x in ordered), flat=ordered.count(0), negative=len(losses),
                mean_loss=sum(losses, ZERO)/len(losses) if losses else None,
                worst=ordered[0], worst_dates=[d for d, v in means.items() if v == ordered[0]],
                worst_fill=min(x for _, _, x in trades), worst_tenth=_tail(ordered),
                best_dates=[d for d, v in means.items() if v == ordered[-1]],
                without_one_best=(total-ordered[-1])/(n-1) if n > 1 else None,
                without_security=_sensitivity(trades, means))


def _section(rows, costs):
    # Abstentions are outside the taken book. They are evaluated in M3.
    days = sorted({r["decision"]["session"] for r in rows})
    m1 = payoffs.section(rows, days, costs)
    filled = [r for r in rows if r["state"] == "traded"]
    unresolved = m1["states"]["unknown"]
    status = "incomplete" if unresolved else "known fills" if filled else "no fills"
    result = dict(status=status, states=m1["states"], unknown=m1["unknown"],
                  decision_dates=len(days), known_fill_dates=m1["dates"]["scored"], cases={})
    for case, ref in m1["cases"].items():
        # If even a bounded exit remains unknown we can bound a mean, but
        # do not display the observed subset as the sample's downside.
        distribution = None
        if filled and not unresolved:
            trades = []
            for r in filled:
                d = r["decision"]
                net = abstention._net(d["side"], r["outcome"], costs, case)
                trades.append((d["session"], d["security_id"], net))
            distribution = _distribution(trades)
            if distribution["mean"] != ref["by_date"]["expectancy"]:
                raise ArithmeticError("Inconsistent date weighting")
        result["cases"][case] = dict(distribution=distribution, mean_bounds=ref["bounds"])
    return result


def report(ledger, costs=None, roster=None):
    """One generated strategy ledger. Membership and outcomes come from its recorded events.

    `roster` holds the candidate IDs that were frozen before any outcome. A ledger that lacks one, or has another, is refused.
    Without it a losing trade left out earlier cannot be noticed, and the report says so.
    """
    costs = dict(payoffs.COSTS if costs is None else costs)
    payoffs.check_costs(costs)
    rows = ledger.rows()
    if not rows or len({(r["decision"]["experiment"], r["decision"]["rule"]) for r in rows}) != 1:
        raise ValueError("Use a single nonempty experiment and rule")
    if roster is not None and (len(set(roster)) != len(roster) or {r["id"] for r in rows} != set(roster)):
        raise ValueError("The ledger does not hold exactly the frozen candidates")
    groups = {k: [] for k in ("all", *SIDES)}
    regimes = {}
    for row in rows:
        d = row["decision"]
        if d["stage"] != "generated":
            raise ValueError("Generated fixtures only")
        label = d.get("regime", abstention.UNLABELLED)
        if "regime" in d and (label not in abstention.TRENDS or d["regime_definition"] != abstention.DEFINITION):
            raise ValueError("Unexpected regime or definition")
        if regimes.setdefault(d["session"], label) != label:
            raise ValueError("Different or missing labels for the same date")
        groups["all"].append(row)
        groups[d["side"]].append(row)
        groups.setdefault(d["side"] + "/" + label, []).append(row)
    first = rows[0]["decision"]
    seen = Counter((r["decision"]["security_id"], r["decision"]["session"]) for r in rows)
    sections = {k: _section(group, costs) for k, group in sorted(groups.items())}
    for part in sections.values():
        part["overall"] = sections["all"]["status"]  # So a complete part never hides an incomplete whole.
    return payoffs.plain(dict(schema="aegis.payoff-downside.v1", stage="generated", costs=costs, standard_costs=costs == payoffs.COSTS,
                              roster="complete" if roster is not None else "not checked",
                              repeated=sum(n for n in seen.values() if n > 1),
                              experiment=first["experiment"], rule=first["rule"],
                              regime_definition=abstention.DEFINITION,
                              unit="net bp of entry value per scored decision date",
                              probability="No calibrated probability", promotion=False,
                              sections=sections))


def demo():
    import sessions
    from datetime import date
    book = Ledger()
    start = sessions.DAYS.index(date(2025, 2, 3))
    for i, day in enumerate(sessions.DAYS[start:start+12]):
        # Two losses among ten modest winning dates, with a crowded first date.
        for j in range(5 if not i else 1):
            key = book.decide(experiment="demo", stage="generated", rule="fictional.v1", side="long",
                              security_id=f"SIM-{j if not i else i % 3}", session=str(day),
                              decided=f"{day}T10:00:00-05:00", action="enter", reason="Invented example")
            book.resolve(key, result="traded", entered=f"{day}T10:01:00-05:00", exited=f"{day}T10:31:00-05:00",
                         recorded=f"{day}T16:30:00-05:00", entry="100",
                         exit="100.40" if i < 10 else "98.80" if i == 10 else "98.50", carry="0")
    return report(book)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", required=True)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    doc = demo()
    if args.json:
        print(json.dumps(doc, indent=2, allow_nan=False))
    else:
        section = doc["sections"]["all"]
        print(f"Invented fills · {section['known_fill_dates']} decision dates · net bp · equal date weights")
        print("Cost case           Mean   Median    Worst   Bottom 10%    Drop one best date")
        for name, case in section["cases"].items():
            r = case["distribution"]
            print(f"{name:17}{r['mean']:+7.2f} {r['median']:+8.2f} {r['worst']:+8.2f}"
                  f" {r['worst_tenth']:+12.2f} {r['without_one_best']:+21.2f}")
        print(f"With one vote per fill the baseline mean is {section['cases']['baseline']['distribution']['per_fill']:+.2f} bp.")
        print("Descriptive only. No calibrated probability. No portfolio return.")
