"""95% ranges for ledger payoffs that treat a block of sessions as one observation. Offline."""
import argparse
from bisect import bisect_left, bisect_right
from collections import Counter
from datetime import date
import hashlib
import json
from math import exp, fsum, log, sqrt, ulp
import random
import sys

from aegis import NY
import payoffs
from regimes import BLOCK, MIN_BLOCKS, quantile
import sessions
from study_output import aligned
from trade_ledger import stamp

SCHEMA = "aegis.confidence.v1"
# Overlapping holds tie neighbouring blocks together. Eight holds per block keeps that small.
PER_HOLD = 8
DRAWS, MIN_DRAW_BLOCKS, MAX_UNDEFINED = 999, 20, 0.01


def plan(anchor, end, hold, seed):
    """Everything that shapes a range, fixed before any outcome is read.

    `hold` is the most sessions one trade may touch, counting both its entry and exit sessions.
    """
    for day in (anchor, end):
        if day not in sessions.DAY_SET:
            raise ValueError("Start and end must be scheduled US sessions")
    if end < anchor or type(hold) is not int or not 1 <= hold <= 260 or type(seed) is not int or seed < 0:
        raise ValueError("Expected ordered dates, a hold from 1 to 260 sessions and a whole seed")
    body = dict(schema=SCHEMA, anchor=str(anchor), end=str(end), hold=hold, block=max(BLOCK, PER_HOLD*hold), seed=seed,
                draws=DRAWS, min_blocks=MIN_BLOCKS, min_draw_blocks=MIN_DRAW_BLOCKS, max_undefined=MAX_UNDEFINED)
    return dict(body, id=hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[:12])


def check_plan(p):
    try:
        same = p == plan(date.fromisoformat(p["anchor"]), date.fromisoformat(p["end"]), p["hold"], p["seed"])
    except (KeyError, TypeError) as exc:
        raise ValueError("Incomplete plan") from exc
    if not same:
        raise ValueError("The plan was changed after it was fixed")


def grouped(days, size, count):
    """Totals of (dates, gain, loss) per block. `days` holds (session index from the anchor, gain, loss)."""
    totals = [[0, 0.0, 0.0] for _ in range(count)]
    for index, gain, loss in days:
        b = totals[index//size]
        b[0] += 1
        b[1] += gain
        b[2] += loss
    return totals


def expectancy(blocks):
    """The date-weighted mean with a Student t range over occupied blocks.

    The error comes from leaving out one block at a time. With equal blocks it is the usual block error.
    With uneven ones the usual error runs small, which failed the first recorded check.
    """
    n, dates = sum(b[0] > 0 for b in blocks), sum(b[0] for b in blocks)
    result = dict(value=None, low=None, high=None, occupied=n, empty=len(blocks)-n, withheld=None)
    if not dates:
        return dict(result, withheld="No scored trade")
    mean = result["value"] = fsum(b[1]-b[2] for b in blocks)/dates
    if n < MIN_BLOCKS:
        return dict(result, withheld=f"Fewer than {MIN_BLOCKS} occupied blocks")
    shifts = (((b[1]-b[2]-mean*b[0])/(dates-b[0]))**2 for b in blocks if b[0])
    width = quantile(n-1)*sqrt((n-1)/n*fsum(shifts))
    return dict(result, low=mean-width, high=mean+width)


def _log_ratio(n, gain, loss, gg, gl, ll):
    """log(gain/loss) and its block standard error, from sums over blocks. None when undefined."""
    if n < 2 or gain <= 0 or loss <= 0:
        return None
    terms = (gg/gain**2, -2*gl/(gain*loss), ll/loss**2)
    spread = fsum(terms)
    # Subtracting nearly equal moments can leave a rounding residue for
    # identical ratios. Withhold the interval at floating-point resolution.
    if spread <= max(1e-18, 16*ulp(max(map(abs, terms)))):
        return None
    return log(gain/loss), sqrt(n/(n-1)*spread)


def profit_factor(blocks, seed):
    """Studentised bootstrap of whole blocks on the log scale. Empty blocks stay in the draw."""
    n = sum(b[0] > 0 for b in blocks)
    columns = [[float(b[0] > 0) for b in blocks], [b[1] for b in blocks], [b[2] for b in blocks],
               [b[1]*b[1] for b in blocks], [b[1]*b[2] for b in blocks], [b[2]*b[2] for b in blocks]]
    sums = [fsum(c) for c in columns]
    result = dict(value=sums[1]/sums[2] if sums[2] else None, low=None, high=None, occupied=n, empty=len(blocks)-n,
                  undefined=None, withheld=None)
    if not sums[2]:
        return dict(result, withheld="No losses" if n else "No scored trade")
    if n < MIN_DRAW_BLOCKS:
        return dict(result, withheld=f"Fewer than {MIN_DRAW_BLOCKS} occupied blocks")
    centre = _log_ratio(*sums)
    if centre is None:
        return dict(result, withheld="No usable spread between blocks")
    rng, every, draws = random.Random(seed), range(len(blocks)), []
    for _ in range(DRAWS):
        pick = rng.choices(every, k=len(blocks))
        drawn = _log_ratio(*(sum(map(c.__getitem__, pick)) for c in columns))
        if drawn:
            draws.append((drawn[0]-centre[0])/drawn[1])
    result["undefined"] = DRAWS-len(draws)
    if result["undefined"] > MAX_UNDEFINED*DRAWS:
        return dict(result, withheld="Too many resamples without a gain or a loss")
    draws.sort()
    tail = int(0.025*(len(draws)+1))
    return dict(result, low=exp(centre[0]-draws[-tail]*centre[1]), high=exp(centre[0]-draws[tail-1]*centre[1]))


def _span(outcome):
    """Sessions a trade touches, from its entry date to its exit date."""
    first, last = (stamp(outcome[k], k).astimezone(NY).date() for k in ("entered", "exited"))
    if first not in sessions.DAY_SET or last not in sessions.DAY_SET:
        raise ValueError("Entry and exit must fall on scheduled US sessions")
    return bisect_right(sessions.DAYS, last)-bisect_left(sessions.DAYS, first)


def report(ledger, p, costs=payoffs.COSTS):
    """Payoff measures from M1, unchanged, with a separate set of ranges for the same trades."""
    check_plan(p)
    if any(r["state"] == "traded" and _span(r["outcome"]) > p["hold"] for r in ledger.rows()):
        raise ValueError("A trade was held longer than the plan allows")
    doc = payoffs.measure(ledger, date.fromisoformat(p["anchor"]), date.fromisoformat(p["end"]), costs)
    days = [str(d) for d in sessions.DAYS if p["anchor"] <= str(d) <= p["end"]]
    index, count = {d: i for i, d in enumerate(days)}, -(-len(days)//p["block"])
    ranges = []
    for block in doc["blocks"]:
        name = {k: block[k] for k in ("experiment", "rule", "stage")}
        entry = dict(name)
        for side in ("long", "short", "all"):
            entry[side] = {}
            for case, value in block[side]["cases"].items():
                totals = grouped([(index[d], float(v["gain"]), float(v["loss"])) for d, v in value["daily"].items()],
                                 p["block"], count)
                # The same draws for every cost case, so the cases stay comparable.
                key = json.dumps([p["id"], *name.values(), side])
                seed = int(hashlib.sha256(key.encode()).hexdigest()[:16], 16)
                entry[side][case] = dict(expectancy=expectancy(totals), profit_factor=profit_factor(totals, seed))
        ranges.append(entry)
    return dict(schema=SCHEMA, plan=p, blocks=count, payoffs=payoffs.plain(doc), ranges=ranges)


def terminal(doc):
    p = doc["plan"]
    payoffs.terminal(doc["payoffs"])
    print(f"\n95% ranges · plan {p['id']} · {doc['blocks']} blocks of {p['block']} sessions from {p['anchor']} · "
          f"longest hold {p['hold']} session(s)")
    shown, reasons = 0, Counter()
    for entry in doc["ranges"]:
        print(f"\n{entry['experiment']} · {entry['rule']} · evidence: {entry['stage']}")
        rows = [("Side", "Costs", "Blocks used", "Empty", "Expectancy bp", "95% range", "Profit factor", "95% range")]
        for side in ("long", "short", "all"):
            for case, v in entry[side].items():
                cells = []
                for name, form in (("expectancy", "{:+.2f}"), ("profit_factor", "{:.2f}")):
                    e = v[name]
                    cells.append("—" if e["value"] is None else form.format(e["value"]))
                    if e["low"] is None:
                        cells.append("withheld")
                        reasons[name.replace("_", " ").capitalize(), e["withheld"]] += 1
                    else:
                        cells.append(f"{form.format(e['low'])} to {form.format(e['high'])}")
                        shown += 1
                e = v["expectancy"]
                rows.append((side.capitalize(), payoffs.LABELS[case], e["occupied"], e["empty"], *cells))
        aligned(rows)
    for (name, reason), n in sorted(reasons.items()):
        print(f"{name} range withheld {n} times · {reason}")
    if shown:
        print(f"{shown} ranges shown. Even a perfect 95% method misses about 1 time in 20.")
    print("Persistent market shocks can make these intervals much too narrow.")
    print("Ranges cover scored trades only. They do not cover unknown results or a market unlike the sample.")


def example(seed=11):
    """Two and a half years of made-up trades with a small planted edge."""
    from trade_ledger import Ledger
    rng, ledger, n = random.Random(seed), Ledger(), 0
    for day in (d for d in sessions.DAYS if date(2023, 1, 3) <= d <= date(2025, 6, 30)):
        if rng.random() > 0.4:
            continue
        market = rng.gauss(0, 1)
        for side in ("long", "short"):
            for _ in range(rng.randrange(3)):
                n += 1
                sign = 1 if side == "long" else -1
                net = 25+80*(0.5*sign*market+0.85*rng.gauss(0, 1))
                times = {k: f"{day}T{v}:00-05:00" for k, v in (("decided", "12:00"), ("entered", "12:01"),
                                                             ("exited", "12:31"), ("recorded", "18:00"))}
                key = ledger.decide(experiment="EXAMPLE", rule="planted-edge.v1", stage="generated", security_id=f"SIM-{n}",
                                    side=side, session=str(day), decided=times.pop("decided"), action="enter",
                                    reason="Made-up signal")
                ledger.resolve(key, result="traded", entry="100", exit=f"{100+sign*net/100:.4f}", carry="0", **times)
    return ledger


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--demo", action="store_true", required=True, help="Show ranges for made-up trades with a planted edge")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args(argv)
    doc = report(example(), plan(date(2023, 1, 3), date(2025, 6, 30), 1, 2026))
    if args.format == "json":
        print(json.dumps(doc, allow_nan=False, separators=(",", ":")))
    else:
        terminal(doc)
    return 0


if __name__ == "__main__":
    sys.exit(main())
