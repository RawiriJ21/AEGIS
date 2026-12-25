"""How good frozen forecasts were: Brier improvement, same-day ranking and a reliability table. Generated data only. It never shows a probability."""
from collections import Counter, defaultdict
from datetime import date
from fractions import Fraction

import abstention
import confidence
import payoffs
import sessions

SCHEMA = "aegis.calibration.v1"
# The longest market condition, in sessions, that a range was shown to survive. See PERSISTENCE.md. Zero until Thena and Rawiri accept a result.
VALIDATED = 0
SAY = "No calibrated probability"


def gain(p, base, won):
    """Squared error of always saying the base rate, minus the forecast's own. Above zero is better."""
    return (base-won)**2-(p-won)**2


def _mean(values):
    return sum(values, Fraction())/len(values) if values else None


def _range(by_day, index, size, count):
    """M2's range for one value a date. Each date counts once."""
    return confidence.expectancy(confidence.grouped([(index[d], float(x), 0.0) for d, x in sorted(by_day.items())], size, count))


def _ranking(rows, index, size, count):
    """Twice the covariance of forecast and result within one date and side: the exact average gain over every possible shuffle.

    A group needs two different forecasts, which is known before any result. One where all won or all lost gives zero and stays in.
    """
    groups, dates, both = defaultdict(list), defaultdict(list), set()
    for r in rows:
        groups[r["day"], r["side"]].append(r)
    able = {k: g for k, g in groups.items() if len({r["p"] for r in g}) > 1}
    for (day, _), g in able.items():
        p, won = _mean([r["p"] for r in g]), _mean([Fraction(r["won"]) for r in g])
        dates[day].append(2*_mean([(r["p"]-p)*(r["won"]-won) for r in g]))
        if len({r["won"] for r in g}) > 1:
            both.add(index[day]//size)
    found = _range({d: _mean(x) for d, x in dates.items()}, index, size, count)
    if len(both) < confidence.MIN_BLOCKS:
        found.update(low=None, high=None, withheld="Too little to compare on the same day")
    return dict(found, groups=len(groups), comparable=len(able), varied=sum(len({r["won"] for r in g}) > 1 for g in able.values()))


def _table(rows, limits, index, size):
    """At most five groups, with borders fixed from training."""
    borders, out = [Fraction(x) for x in limits], []
    for n in range(len(borders)+1):
        g = [r for r in rows if sum(r["p"] >= b for b in borders) == n]
        blocks = len({index[r["day"]]//size for r in g})
        out.append(dict(group=n+1, count=len(g), dates=len({r["day"] for r in g}), blocks=blocks, forecast=_mean([r["p"] for r in g]), happened=_mean([Fraction(r["won"]) for r in g]) if blocks >= confidence.MIN_BLOCKS else None))
    return out


def _section(rows, unknown, base, limits, index, size, count):
    def improvement(extra=()):
        dates = defaultdict(list)
        for r in [*rows, *extra]:
            dates[r["day"]].append(gain(r["p"], base, r["won"]))
        return _range({d: _mean(x) for d, x in dates.items()}, index, size, count)
    known = improvement()
    # Every unknown once at its best and once at its worst for the forecast.
    ends = {name: improvement([dict(r, won=pick((0, 1), key=lambda w: gain(r["p"], base, w))) for r in unknown]) for name, pick in (("worst", min), ("best", max))} if unknown else {}
    above = {e["low"] is not None and e["low"] > 0 for e in (known, *ends.values())}
    dates = defaultdict(list)
    for r in rows:
        dates[r["day"]].append((base-r["won"])**2)
    return dict(forecasts=len(rows), simulated=sum(r["simulated"] for r in rows), unknown=len(unknown), wins=sum(r["won"] for r in rows), flat=sum(r["flat"] for r in rows), improvement=known, unknown_limits=ends,
                unknown_matters=len(above) > 1, base_error=_mean([_mean(x) for x in dates.values()]), ranking=_ranking(rows, index, size, count), table=_table(rows, limits, index, size))


def reason(section, missing, finished, condition):
    """The first reason why no probability may be shown, in the order of CONFIDENCE_DESIGN.md. None is only possible once ranges are validated."""
    found, rank = section["improvement"], section["ranking"]
    checks = ((missing, f"No frozen forecast for {missing} candidates"),
              (found["occupied"] < confidence.MIN_BLOCKS, f"Too few blocks: {found['occupied']} of {confidence.MIN_BLOCKS}"),
              (condition > VALIDATED, f"Lasting conditions not covered: ranges are validated for {VALIDATED} sessions, this test needs {condition}"),
              (not finished, "Test not finished"),
              (not section["base_error"], "Skill cannot be stated. The base rate made no error"),
              (rank["withheld"], rank["withheld"]),
              (section["unknown_matters"], "Missing results could change the verdict"),
              (found["low"] is None or found["low"] <= 0, "No skill shown"))
    return next((text for wrong, text in checks if wrong), None)


def report(ledger, forecasts, plan, *, condition, now, costs=payoffs.COSTS):
    """One block per calibrator, for long, short and both. `condition` is the longest market condition the test was registered to survive."""
    confidence.check_plan(plan)
    payoffs.check_costs(costs)
    if type(condition) is not int or condition < 1:
        raise ValueError("Register the longest market condition in whole sessions")
    days = [str(d) for d in sessions.DAYS if plan["anchor"] <= str(d) <= plan["end"]]
    index, count, size = {d: i for i, d in enumerate(days)}, -(-len(days)//plan["block"]), plan["block"]
    linked, shadows, blocks = forecasts.linked(ledger), ledger.shadows(), {}
    cards = {(c["rule"], c["score_version"]): c for c in forecasts.cards.values()}
    if len(cards) != len(forecasts.cards):
        raise ValueError("One calibrator for each rule and score version")
    for row in ledger.rows():
        d = row["decision"]
        card = cards.get((d["rule"], d.get("score_version")))
        if d["stage"] != "generated" or card is None or d["session"] not in index:
            raise ValueError("Generated decisions of a registered calibrator inside the plan only")
        b = blocks.setdefault(card["id"], dict(card=card, rows=[], unknown=[], missing=0, left=Counter()))
        outcome = shadows.get(row["id"]) if row["state"] == "abstained" else row["outcome"]
        state = "capacity" if row["state"] == "capacity" else outcome["result"] if outcome else "unknown"
        if row["id"] not in linked:
            b["missing"] += state in ("traded", "unknown")
            continue
        item = dict(day=d["session"], side=d["side"], p=Fraction(linked[row["id"]]["probability"]), simulated=row["state"] == "abstained")
        if state == "traded":
            if confidence._span(outcome) > plan["hold"]:
                raise ValueError("A trade was held longer than the plan allows")
            net = abstention._net(d["side"], outcome, costs, "baseline")
            b["rows"].append(dict(item, won=int(net > 0), flat=int(net == 0)))
        elif state == "unknown":
            b["unknown"].append(item)
        else:
            b["left"][state] += 1                            # Book full or never filled. Counted, never guessed.
    out = []
    for key, b in sorted(blocks.items()):
        sides = {}
        for side in ("long", "short", "all"):
            pick = lambda rows: [r for r in rows if side in ("all", r["side"])]
            sides[side] = _section(pick(b["rows"]), pick(b["unknown"]), Fraction(b["card"]["base"]), b["card"]["limits"], index, size, count)
        why = reason(sides["all"], b["missing"], str(now) > plan["end"], condition)
        out.append(dict(calibrator=key, **sides, not_forecast=b["missing"], left_out=dict(b["left"]), shown=False, probability=SAY+(f" · {why}" if why else " · validated, but showing one still needs approval")))
    return payoffs.plain(dict(schema=SCHEMA, plan=plan, condition=condition, validated=VALIDATED, event="net result above zero after costs, a flat result counts as no", blocks=out))
