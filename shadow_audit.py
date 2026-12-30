"""One read-only audit of a shadow journal: M1, skipped opportunities, downside and exits on exactly the same frozen trades. Invented data."""
import argparse
from collections import defaultdict
from fractions import Fraction
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import exit_attribution
import opportunity_value
import payoff_downside
import payoffs
import shadow_setup as setup
from trade_ledger import candidate_id

NEAR = Fraction(1, 100_000)  # Every report rounds to six decimals. Nothing larger is a rounding difference.


def _same(outcome):
    return {k: v for k, v in outcome.items() if k != "recorded"}


def latest(book):
    """{session: its most complete saved bars, actions and evidence}. The journal enforces that they repeat every earlier known result."""
    inputs = book._inputs()
    return {e["session"]: dict(inputs[e["inputs"]]) for e in (r["event"] for r in book.records()) if e["kind"] in ("results", "late")}


def exits(book):
    """The exit comparison of every settled session, on the inputs and corporate actions that the journal saved."""
    history, found, last, saved = [r["event"] for r in book.records()], latest(book), book.through(), defaultdict(dict)
    for e in history:
        if e["kind"] == "results":
            saved[e["session"]].update(e["entered"] | e["hypothetical"])
    out, (counted, _) = [], book.releases()
    for e in history:
        if e["kind"] != "session" or e["session"] not in found or e["session"] > last:
            continue
        given, plans = found[e["session"]], [setup.Plan(**p) for p in e["plans"]]
        recorded = given["evidence"]["available"]
        released = [(x["security_id"], x["day"]) for x in counted if x["session"] == e["session"]]
        bars, actions = [setup.Bar(**b) for b in given["bars"]], [tuple(a) for a in given["actions"]]
        doc = exit_attribution.report(plans, e["frozen"], bars, recorded=recorded, actions=actions, released=released)
        ledger, _ = setup.replay(plans, e["frozen"], bars, recorded=recorded, actions=actions)
        again = {r["id"]: r["outcome"] for r in ledger.rows() if r["decision"]["action"] == "enter"} | ledger.shadows()
        if {k: _same(v) for k, v in again.items()} != {k: _same(v) for k, v in saved[e["session"]].items()}:
            raise ValueError(f"The exit comparison of {e['session']} does not start from the journal's own results")
        out.append(doc)
    return out


def pooled(docs, group):
    """Every session has one vote, as in M1. One unresolved session withholds the whole comparison."""
    parts = [(d["session"], d["groups"][group]) for d in docs if group in d["groups"]]
    open_, used = [day for day, p in parts if p["status"] == "incomplete"], [(day, p) for day, p in parts if p["status"] == "paired"]
    result = dict(status="incomplete" if open_ else "paired" if used else "no fills", incomplete_sessions=open_, sessions=len(used), fills=sum(p["counts"]["traded"] for _, p in used), cases={})
    if result["status"] != "paired":
        return result
    n = result["fills"]
    for key in payoffs.CASES:
        cases = [(p["counts"]["traded"], p["cases"][key]) for _, p in used]
        date_mean = lambda name: sum(Fraction(str(c[name])) for _, c in cases)/len(cases)
        total = lambda name: sum(Fraction(str(c[name])) for _, c in cases)
        benefit, per_fill = date_mean("mean_benefit"), sum(k*Fraction(str(c["mean_benefit"])) for k, c in cases)/n
        result["cases"][key] = dict(planned_net=date_mean("planned_net"), control_net=date_mean("control_net"), benefit=benefit, benefit_per_fill=per_fill, sign_depends_on_weight=benefit*per_fill < 0,
                                    losses_avoided=total("avoided_loss_sum"), gains_given_up=total("sacrificed_gain_sum"), losses_added=total("added_loss_sum"), gains_added=total("added_gain_sum"),
                                    largest_gain_given_up=max((c["largest_forgone_gain"] or 0 for _, c in cases)))
    result.update(sessions_held=sum(p["counts"]["traded"]*Fraction(str(p["sessions_held"])) for _, p in used)/n, control_sessions=sum(p["counts"]["traded"]*Fraction(str(p["control_sessions"])) for _, p in used)/n)
    return result


def audit(book):
    """The four reports together. Where two of them describe the same trades they must give the same number."""
    book.verify()
    start = book.records()[0]["event"]
    if start["costs"] != payoffs.COSTS:
        raise ValueError("The costs changed since the start. That is another experiment")
    ledger, roster = book.ledger()
    doc = dict(schema="aegis.shadow-audit.v1", stage="generated", through=book.through(), candidates=len(roster), probability="No calibrated probability", promotion=False,
               opportunity=None, downside=None, exits={}, agreement=0)
    if not roster:
        return doc
    docs = exits(book)
    doc.update(opportunity=opportunity_value.report(ledger, roster=roster), downside=payoff_downside.report(ledger, roster=roster),
               exits={g: pooled(docs, g) for g in sorted({g for d in docs for g in d["groups"]})})
    for g, part in doc["exits"].items():
        part["overall"] = doc["exits"][g.split("/")[0]]["status"]
    for name in ("all", "long", "short"):
        one, two = doc["opportunity"]["sections"].get(name), doc["downside"]["sections"][name]
        three = doc["exits"].get("taken" if name == "all" else "taken/"+name, dict(cases={}))
        for case in payoffs.CASES:
            values = [one["cases"][case]["known_kept"]["expectancy"] if one and one["cases"][case]["known_kept"] else None,
                      two["cases"][case]["distribution"]["mean"] if two["cases"][case]["distribution"] else None,
                      three["cases"][case]["planned_net"] if three["cases"] else None]
            values = [Fraction(str(v)) for v in values if v is not None]
            if values and max(values)-min(values) > NEAR:
                raise ArithmeticError(f"The reports disagree about the same trades ({name}, {case})")
            doc["agreement"] += len(values) > 1
    return payoffs.plain(doc)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--demo", action="store_true", required=True, help="Sixty invented sessions in a temporary folder")
    parser.add_argument("--seed", type=int, default=3, help="Another invented market. 3 is the first one in which a taken setup is filled")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    import swing_adapter
    with TemporaryDirectory() as folder:
        doc = audit(swing_adapter.rehearse(Path(folder), args.seed))
    if args.json:
        print(json.dumps(doc, indent=1, allow_nan=False))
        return 0
    down, skip, out = doc["downside"]["sections"]["all"], doc["opportunity"]["sections"]["all"], doc["exits"]
    print(f"AEGIS · Shadow audit · INVENTED DATA · {doc['candidates']} frozen plans through {doc['through']}\n")
    print(f"Taken trades   {down['status']}")
    if d := down["cases"]["baseline"]["distribution"]:
        print(f"  mean per date {d['mean']:+.1f} bp · per fill {d['per_fill']:+.1f} · worst date {d['worst']:+.1f} · worst fill {d['worst_fill']:+.1f} · {d['fills']} fills on {d['dates']} dates")
    c = skip["cases"]["baseline"]
    print(f"Skipped        {skip['status']}\n  losses avoided {c['avoided_sum']:.1f} bp ({c['avoided']}) · profits given up {c['missed_sum']:.1f} ({c['missed']})")
    for name, title in (("taken", "Exits, taken"), ("shadow", "Exits, skipped")):
        p = out.get(name, dict(status="none", cases={}))
        print(f"{title:15}{p['status']}")
        if p["cases"]:
            b = p["cases"]["baseline"]
            print(f"  planned {b['planned_net']:+.1f} bp · held to the horizon {b['control_net']:+.1f} · difference {b['benefit']:+.1f} · in the market {p['sessions_held']:.1f} of {p['control_sessions']:.1f} sessions")
    print(f"\n{doc['agreement']} shared averages agree between the reports. No rule changes on this. {doc['probability']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
