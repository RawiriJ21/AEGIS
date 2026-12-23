"""Why did the paper book gain or lose? And would a proposed block have helped? Offline only. It changes no rule and no record.

Every amount is a share of the capital at the start, so the lines of all months add up to the result exactly.
"""
import argparse
from datetime import date, datetime
import json
from math import fsum, isclose
import sqlite3
import sys

import forward_paper as v1
from paper_journal import Journal
import paper_rules as rules

SCHEMA = "aegis.loss-review.v1"
BOOK, AGAINST = "momentum", "benchmark"
NEEDED = rules.BLOCK_MONTHS*rules.BLOCKS
FEW = 5  # Names. If this many carry over half of the losses, the loss is called concentrated.
PARTS = dict(market="Market · the 500 moved", sector="Sectors · more or less of one than the 500", names="Shares · against others in their sector",
             funding="Funding", fees="Trading costs")
# What each part would need before anything could block it. A description, never a signal.
ANSWERS = dict(market="Only holding more cash could avoid this. That needs an exposure rule with its own forward test",
               sector="A cap for each sector could limit this. It also limits the gains, so test it forward first",
               names="Expected in a book of 100. Look at the largest ones for bad data, then leave the rule alone",
               funding="Certain, not a forecast. Compare it with the case where nothing is borrowed",
               fees="Certain, not a forecast. Trade less or pay less. Compare it with doubled costs")
PROCESS = "Can be fixed at once. It does not change which shares are picked"


def _moves(before, after, name):
    """{holding: (value at the start, gain or None)}. Worked out here again from prices. None means it had no price, so nobody knows."""
    result = {}
    for key, value in before["books"][name]["holdings"].items():
        if key in after["books"][name]["stuck"]:
            result[key] = value, None
            continue
        deal = after["actions"].get(key) or dict(into=key, ratio=[1, 1], cash=0)
        paid = deal["cash"]
        if deal["into"] is not None:
            paid += deal["ratio"][0]/deal["ratio"][1]*after["marks"][deal["into"]]
        paid += fsum(n/d*after["marks"][new] for new, (n, d) in deal.get("spun", {}).items())
        result[key] = value, value*(paid/before["marks"][key]-1)
    return result


def _checked(before, after, name, case):
    """The moves, funding and fees of one book in one period. They must explain its saved value to the last digit that counts."""
    bp, yearly = rules.CASES[case]
    start, end = before["books"][f"{name}.{case}"], after["books"][f"{name}.{case}"]
    days = (date.fromisoformat(after["session"])-date.fromisoformat(before["session"])).days
    moves, funding, fees = _moves(before, after, f"{name}.{case}"), -start["value"]*yearly*days/365, -end["traded"]*bp/10_000
    found = start["value"]+fsum(gain for _, gain in moves.values() if gain is not None)+funding+fees
    whole = all(isclose(fsum((*b["holdings"].values(), b["cash"])), b["value"], rel_tol=1e-9) for b in (start, end))
    if not whole or not isclose(found, end["value"], rel_tol=1e-9):
        raise ValueError(f"The {name} book of {after['session']} cannot be explained. Saved {end['value']:.6f}, found {found:.6f}")
    return moves, funding, fees


def _sectors(history, day):
    """Sector labels as they were frozen by one decision. A label that changes later never rewrites a month that has ended."""
    return rules._labels([e for e in history if e["kind"] == "decision" and e["day"] <= day], "sectors")


def _coverage(moves):
    """How much of a book had a price at the end of a period."""
    known = [v for v, g in moves.values() if g is not None]
    return dict(priced=len(known), held=len(moves), value=fsum(known)/fsum(v for v, _ in moves.values()))


def _period(before, after, case, sectors):
    mine, funding, fees = _checked(before, after, BOOK, case)
    others, *_ = _checked(before, after, AGAINST, case)
    of = lambda key: sectors.get(key, "Unknown")
    def average(keep):
        """Gain for each dollar the 500 had in the priced shares that count."""
        rows = [m for k, m in others.items() if m[1] is not None and keep(k)]
        return fsum(g for _, g in rows)/fsum(v for v, _ in rows) if rows else None
    market = average(lambda k: True)
    if market is None:
        raise ValueError(f"No share of the {AGAINST} book had a price on {after['session']}")
    known = {k: m for k, m in mine.items() if m[1] is not None}
    typical = {s: average(lambda k: of(k) == s) for s in {of(k) for k in known}}
    unmatched = sorted(s for s, v in typical.items() if v is None)   # No share of the 500 in that sector had a price.
    typical = {s: market if v is None else v for s, v in typical.items()}
    by_sector = {s: fsum(v for k, (v, _) in known.items() if of(k) == s)*(r-market) for s, r in typical.items()}
    names = {k: g-v*typical[of(k)] for k, (v, g) in known.items()}
    parts = dict(market=market*fsum(v for v, _ in known.values()), sector=fsum(by_sector.values()), names=fsum(names.values()), funding=funding, fees=fees)
    months = rules._months()
    at = [months.index(date.fromisoformat(e["day"])) for e in (before, after)]
    result = after["books"][f"{BOOK}.{case}"]["value"]-before["books"][f"{BOOK}.{case}"]["value"]
    worst = min(parts, key=parts.get)
    losses = sorted(g for _, g in known.values() if g < 0)
    return dict(start=before["session"], end=after["session"], decided=before["day"], months=at[1]-at[0], result=result, parts=parts, sectors=by_sector,
                gains={k: g for k, (_, g) in known.items()}, unpriced=sorted(set(mine)-set(known)),
                unpriced_value=fsum(v for v, g in mine.values() if g is None),
                benchmark_unpriced=sorted(k for k, m in others.items() if m[1] is None), coverage={BOOK: _coverage(mine), AGAINST: _coverage(others)}, unmatched_sectors=unmatched,
                worst=worst if result < 0 else None, falling=len(losses), priced=len(known),
                few=fsum(losses[:FEW])/fsum(losses) if losses else None)


def _process(history, periods):
    """Faults in running the test. These are ours to fix and say nothing about the strategy."""
    found = [f"{m['day']} missed · {m['reason']} · the old holdings were kept, and what new ones would have done is not known"
             for m in history if m["kind"] == "missed" and not m["planned"]]
    found += [f"{e['day']} opening prices failed · {e['error']}" for e in history if e["kind"] == "attempt" and e["cause"] == rules.OURS]
    found += [f"{e['day']} no complete answer ({rules.technical(e['error'])}), and nothing shows whose failure it was. Check this side first: network, firewall, VPN" for e in history if e["kind"] == "attempt" and e["cause"] == rules.UNCLEAR]
    for p in periods:
        if p["benchmark_unpriced"]:
            c = p["coverage"][AGAINST]
            found.append(f"{p['end']} · the 500 had prices for {c['priced']} of {c['held']}, {c['value']:.1%} of their value. The market and sector lines use only those")
        if p["unmatched_sectors"]:
            found.append(f"{p['end']} · no share of the 500 had a price in {', '.join(p['unmatched_sectors'])}, so those sectors were compared with the whole market")
    return found+[f"{p['end']} · {len(p['unpriced'])} holding{'s' * (len(p['unpriced']) > 1)} without a price, {p['unpriced_value']:.1%} of starting capital. Counted at the old price, so a loss may still be hidden"
                  for p in periods if p["unpriced"]]


def explain(history, case=rules.MAIN):
    """Where the result came from, month by month. A description of what happened, not of what comes next."""
    done = [e for e in history if e["kind"] == "rebalance"]
    if not done:
        raise ValueError("No rebalance has been recorded yet")
    first = done[0]["books"][f"{BOOK}.{case}"]
    opening = -first["traded"]*rules.CASES[case][0]/10_000
    if not isclose(1+opening, first["value"], rel_tol=1e-9):
        raise ValueError("The first purchase cannot be explained")
    symbols = rules._labels(history, "symbols")
    periods = [_period(a, b, case, _sectors(history, a["day"])) for a, b in zip(done, done[1:])]
    latest = {k: s for a in done[:-1] for frozen in [_sectors(history, a["day"])] for k, s in frozen.items()}
    total = {p: fsum(x["parts"][p] for x in periods) for p in PARTS}
    total["fees"] += opening
    result = done[-1]["books"][f"{BOOK}.{case}"]["value"]-1
    if not isclose(1+fsum(total.values()), 1+result, rel_tol=1e-9):
        raise ValueError("The months do not add up to the result")
    names = {}
    for p in periods:
        for k, gain in p["gains"].items():
            names[k] = names.get(k, 0.0)+gain
    return dict(schema=SCHEMA, rule=done[-1]["rule"], case=case, through=done[-1]["session"], result=result, opening=opening, parts=total, periods=periods,
                names=[dict(id=k, symbol=symbols.get(k, k), sector=latest.get(k, "Unknown"), gain=g) for k, g in sorted(names.items(), key=lambda i: (i[1], i[0]))],
                process=_process(history, periods), enough=f"{len(periods)} of {NEEDED} monthly results")


def judge(history, block):
    """What a proposed block would have done since it was written down. Losses avoided and gains given up, side by side.

    block = dict(name, reason, frozen, skips={month end: dict(made, ids)}). Months decided before `frozen` never count, so a block cannot be
    tested on the losses that suggested it. The skips of a month are chosen from its frozen picks, so they are made after that decision and before
    the opening. The caller vouches for the times, because this has no store of its own.

    A skipped share without a price has no known outcome. One that could not be traded at that opening was neither bought nor sold, so a skip
    changes nothing. Its later gain or loss is nobody's choice. If no skip can be measured there is no estimate at all, which is not the same as zero.
    """
    if set(block) != {"name", "reason", "frozen", "skips"} or not all(isinstance(block[k], str) and block[k].strip() for k in ("name", "reason")):
        raise ValueError("A block needs a name, a reason, the time it was frozen and its skips")
    frozen = v1.check_time(datetime.fromisoformat(block["frozen"]))
    periods = {p["decided"]: p for p in explain(history)["periods"]}
    decisions = {e["day"]: e for e in history if e["kind"] == "decision"}
    if odd := sorted(set(block["skips"])-set(decisions)):
        raise ValueError("No decision for "+", ".join(odd))
    books = {e["day"]: e["books"][f"{BOOK}.{rules.MAIN}"] for e in history if e["kind"] == "rebalance"}
    symbols, best = rules._labels(history, "symbols"), None
    rows, early, nothing, absent = [], [], [], []
    for day, plan in decisions.items():
        w = v1.schedule(date.fromisoformat(day))
        if frozen >= datetime.fromisoformat(plan["frozen"]):
            early.append(day)
        elif day not in block["skips"]:
            absent.append(day)
        else:
            skip = block["skips"][day]
            made, ids = v1.check_time(datetime.fromisoformat(skip["made"])), skip["ids"]
            if not datetime.fromisoformat(plan["frozen"]) <= made < w["opening"]:
                raise ValueError(f"The skips for {day} were not made between that month's frozen decision and the opening")
            picks = [k for k, _ in plan["ranking"][:rules.PICKS]]
            if len(ids) != len(set(ids)) or not set(ids) <= set(picks):
                raise ValueError(f"A skip for {day} is not one of the {rules.PICKS} picks")
            if day not in periods:
                nothing.append(day)
                continue
            held = books[day]["holdings"]
            fixed = {k for k in picks if k in books[day]["stuck"] or k not in held}   # An old holding that had no price, or a new one never bought.
            gains = {k: g for k, g in periods[day]["gains"].items() if k not in fixed}
            known, mean = [gains[k] for k in ids if k in gains], fsum(gains[k] for k in picks if k in gains)/max(1, sum(k in gains for k in picks))
            if known and max(known) > (best["gain"] if best else 0):
                key = max((k for k in ids if k in gains), key=gains.get)
                best = dict(id=key, symbol=symbols.get(key, key), day=day, gain=gains[key])
            rows.append(dict(day=day, skipped=len(ids), untradeable=len(fixed & set(ids)), unknown=len(set(ids)-fixed)-len(known), losses=sum(g < 0 for g in known), wins=sum(g > 0 for g in known), flat=known.count(0),
                             traded=fsum(2*held[k]+gains[k] for k in ids if k in gains),   # Bought at the start and sold at the end, at most.
                             **(dict(avoided=-fsum(g for g in known if g < 0), missed=fsum(g for g in known if g > 0), net=-fsum(known), random=-len(known)*mean)
                                if known else dict.fromkeys(("avoided", "missed", "net", "random")))))
    if absent:
        raise ValueError("Every month after freezing needs its skips, even if there are none · "+", ".join(absent))
    measured = [r for r in rows if r["skipped"] > r["unknown"]+r["untradeable"]]
    add = lambda key: fsum(r[key] for r in measured) if measured else None
    return dict(name=block["name"], reason=block["reason"], frozen=block["frozen"], months=rows, before_it=early, no_result=nothing,
                **{k: add(k) for k in ("avoided", "missed", "net", "random")}, better_than_random=add("net")-add("random") if measured else None, **{k: sum(r[k] for r in rows) for k in ("skipped", "untradeable", "unknown", "losses", "wins", "flat")},
                largest_missed=best, costs_saved_at_most={c: add("traded")*rules.CASES[c][0]/10_000 if measured else None for c in ("original", "doubled")},
                enough=len(measured) >= NEEDED, evidence=f"{len(measured)} of {NEEDED} monthly results with a skipped share that had a price")


def _bp(x):
    return f"{10_000*x:+,.0f}"


def terminal(doc, show=5):
    print(f"Result {_bp(doc['result'])} bp of starting capital through {doc['through']} · {rules.CASES[doc['case']][0]} bp a trade, {rules.CASES[doc['case']][1]:.0%} a year funding\n")
    print(f"{'Where it came from':<45} {'bp':>8}")
    for part, label in PARTS.items():
        print(f"{label:<45} {_bp(doc['parts'][part]):>8}")
    print(f"{'Total':<45} {_bp(fsum(doc['parts'].values())):>8}\n")
    print("Holding period            Result   Market  Sectors   Shares  Funding    Costs")
    print(f"{'First purchase':<23} {_bp(doc['opening']):>8} {'':>35} {_bp(doc['opening']):>8}")
    for p in doc["periods"]:
        print(f"{p['start']} {p['end']}   {_bp(p['result']):>8} "+" ".join(f"{_bp(p['parts'][k]):>8}" for k in PARTS)+(f"  {p['months']} months" if p["months"] > 1 else ""))
    for p in doc["periods"]:
        if p["worst"]:
            shape = f"{p['falling']} of {p['priced']} shares fell"+(f", and {FEW} of them were {p['few']:.0%} of the losses" if p["few"] else "")
            print(f"\nLoss to {p['end']} · most from: {PARTS[p['worst']]}\n  {shape}{' · concentrated' if p['few'] and p['few'] > 0.5 else ''}\n  {ANSWERS[p['worst']]}")
    if low := [n for n in doc["names"][:show] if n["gain"] < 0]:
        print("\nLargest losses · "+", ".join(f"{n['symbol']} {_bp(n['gain'])}" for n in low))
    if high := [n for n in doc["names"][::-1][:show] if n["gain"] > 0]:
        print("Largest gains  · "+", ".join(f"{n['symbol']} {_bp(n['gain'])}" for n in high))
    if doc["process"]:
        print(f"\nFaults and gaps in running it · {PROCESS}")
        for text in doc["process"]:
            print("  "+text)
    print(f"\n{doc['enough']}. This says what happened, not whether the strategy works or what comes next.")


def verdict(doc):
    print(f"\nProposed block · {doc['name']} · {doc['reason']}")
    if doc["net"] is None:
        print("Not enough evidence for any estimate · no skipped share could be traded and had a known outcome")
    else:
        _estimate(doc)
    if doc["untradeable"]:
        print(f"Skipped, but not tradeable at that opening, so a skip changes nothing · {doc['untradeable']}")
    if doc["unknown"]:
        print(f"Skipped, but without a price, so not counted · {doc['unknown']}. The comparison is incomplete")
    if doc["before_it"]:
        print(f"Left out, because they were decided before the block was written down · {', '.join(doc['before_it'])}")
    if doc["no_result"]:
        print(f"No result yet, or the month was missed · {', '.join(doc['no_result'])}")
    print(f"{doc['evidence']}. "+("Now it needs a range from the frozen test plan, and Rawiri's decision" if doc["enough"] else "Not enough to turn it on"))


def _estimate(doc):
    print(f"Losses avoided {doc['losses']}, {_bp(doc['avoided'])} bp · gains given up {doc['wins']}, {_bp(-doc['missed'])} bp · flat {doc['flat']} · net {_bp(doc['net'])} bp, before costs")
    if best := doc["largest_missed"]:
        print(f"Largest gain given up · {best['symbol']} {_bp(best['gain'])} bp, decided {best['day']}")
    print(f"Trading costs saved on those, at most · {_bp(doc['costs_saved_at_most']['original'])} bp · doubled {_bp(doc['costs_saved_at_most']['doubled'])} bp. Not added above")
    print(f"Skipping as many at random {_bp(doc['random'])} · better than random by {_bp(doc['better_than_random'])} bp")


def example(history):
    """An invented block, written down after the first month: skip the ten picks with the highest scores."""
    decisions = [e for e in history if e["kind"] == "decision"]
    return dict(name="skip the ten highest scores", reason="invented example, not a proposal", frozen=next(e["observed"] for e in history if e["kind"] == "rebalance"),
                skips={e["day"]: dict(made=e["frozen"], ids=[k for k, _ in e["ranking"][:10]]) for e in decisions[1:]})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--demo", action="store_true", help="Six invented months")
    mode.add_argument("--saved", action="store_true", help="The paper journal on this Mac, read only and recalculated first")
    parser.add_argument("--case", choices=rules.CASES, default=rules.MAIN)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.demo:
            history = rules.demo()
        else:
            journal = Journal()
            journal.verify()
            history = journal.history()
        doc = explain(history, args.case)
        block = judge(history, example(history)) if args.demo else None
    except (ValueError, OSError, sqlite3.Error) as exc:
        print(f"Nothing explained · {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(dict(doc, block=block, invented=args.demo), allow_nan=False))
        return 0
    print("MADE-UP PRICES · nothing here is a market result\n" if args.demo else "AEGIS · Why the paper book gained or lost\n")
    terminal(doc)
    if block:
        verdict(block)
    return 0


if __name__ == "__main__":
    sys.exit(main())
