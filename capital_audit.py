"""Completed invented accounts only. Never feed a later outcome into a decision."""
from collections import Counter
from dataclasses import replace
from fractions import Fraction as F

from capital_scan import scan
from risk_rehearsal import replay, require
from risk_comparison import metrics


def contrast(before, after):
    """Reduced exposure and added exposure can occur on entirely different signals."""
    require(before["capital"] == after["capital"] and before["costs"] == after["costs"] and
            [d["day"] for d in before["days"]] == [d["day"] for d in after["days"]],
            "Unmatched accounts")
    rows = []
    a, b = before["outcomes"], after["outcomes"]
    for key in sorted(a.keys() | b.keys()):
        x, y = a.get(key), b.get(key)
        if x and y:
            require(all(x[k] == y[k] for k in ("entry","exit","day","regime","reason")),
                    "Shared fill followed different prices")
        q, r = x["shares"] if x else 0, y["shares"] if y else 0
        change = (y["net"] if y else 0) - (x["net"] if x else 0)
        if q == r:
            require(change == 0, "Identical fills have different payoffs")
            continue
        d = (before if x else after)["decisions"][key]
        rows.append(dict(key=key, security=d["security"], day=d["day"], regime=d["regime"],
                         before=q, after=r, delta=change,
                         avoided=max(change,0) if q>r else 0,
                         missed=max(-change,0) if q>r else 0,
                         added=change if r>q else 0))
    totals = {k:sum((row[k] for row in rows),F()) for k in ("avoided","missed","added","delta")}
    require(totals["avoided"]-totals["missed"]+totals["added"] == totals["delta"] ==
            after["days"][-1]["nav"]-before["days"][-1]["nav"], "Unexplained account change")
    return dict(**totals, changes=rows, informative=bool(rows),
                losses_avoided=sum(v["avoided"]>0 for v in rows),
                gains_missed=sum(v["missed"]>0 for v in rows),
                largest_missed=max((v["missed"] for v in rows),default=0),
                skipped=sum(v["after"]==0 for v in rows),
                partial=sum(0<v["after"]<v["before"] for v in rows))


def describe(book):
    m = metrics(book)
    result = {k:m[k] for k in ("net","fees","drawdown","fills","mean_exposure","statuses")}
    result["ambiguous"] = sum(o["reason"].startswith("ambiguous") for o in book["outcomes"].values())
    return dict(**result,receipt=book["receipt"])


def audit(prices, count, profile, capital):
    """One change per comparator. The extra exit days generate no new signals."""
    chosen = scan(prices,count,settle=True)
    volume = scan(prices,count,settle=True,relax_volume=True)
    rows = [row for day in volume.census for row in day["rows"] if row["volume_exception"]]
    # Remove entries, never the held lots or the observations used by exits.
    pause = replace(chosen, tape=replace(chosen.tape,source=chosen.tape.source+"/pause-falling",
                    days=tuple(replace(d,signals=tuple(s for s in d.signals if s.regime!="falling"))
                               for d in chosen.tape.days)))
    comparisons = []
    for order in ("stop","target"):
        policy = replace(profile,ambiguity=order)
        alternatives = [("relax volume",volume,policy),
                        ("pause falling",pause,policy),
                        ("reset at open",chosen,replace(policy,carry_close=False))]
        if policy.method == "adaptive":
            alternatives.append(("half fixed",chosen,replace(policy,method="fixed",scale=F(1,2))))
        for costs in (1,2):
            current = replay(chosen.tape,policy,capital,costs)
            for name,bundle,other in alternatives:
                reference = replay(bundle.tape,other,capital,costs)
                if name == "pause falling":
                    before, after = current, reference
                else:
                    before, after = reference, current
                comparisons.append(dict(control=name,costs=costs,order=order,
                                        direction="control minus profile" if before is current else "profile minus control",
                                        reference=describe(reference),selected=describe(current),
                                        effect=contrast(before,after)))
    return dict(generated=True,profile=profile.profile,capital=capital,decisions=count,
                regimes=dict(Counter(d["regime"] for d in chosen.census)),
                screen_exceptions=dict(Counter(r["action"] for r in rows)),
                scan_receipts=[chosen.receipt,volume.receipt],comparisons=comparisons)


def summary(report):
    lines = ["AEGIS · generated accounts · net USD vs idle cash earning zero",
             f'{report["profile"]} · {report["decisions"]} closes · '
             f'{sum(report["screen_exceptions"].values())} low-volume rows reconsidered',
             "Signal sessions · "+", ".join(f'{k} {report["regimes"].get(k,0)}' for k in ("rising","mixed","falling")),
             "Order   Cost Change         After    Before   Avoided    Missed     Added     Delta"]
    for pair in report["comparisons"]:
        t = pair["effect"]
        effect = ("".join(f"{float(t[k]):10.2f}" for k in ("avoided","missed","added","delta"))
                  if t["informative"] else "   — no changed fills")
        left, right = pair["selected"], pair["reference"]
        name = {"relax volume":"apply volume","reset at open":"carry pause",
                "half fixed":"vs half fixed","pause falling":"pause falling"}[pair["control"]]
        if pair["direction"] == "control minus profile":
            left,right = right,left
        lines.append(f'{pair["order"]:7} {pair["costs"]}×   {name:13} '
                     f'{float(left["net"]):7.2f} {float(right["net"]):9.2f}'+effect)
    lines.extend(["Delta = avoided losses − missed gains + net from extra exposure.",
                  "Order applies if both exits touch. Alternative paths overlap. No evidence of an edge."])
    return "\n".join(lines)
