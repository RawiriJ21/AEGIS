"""Generated R2 diagnostics only. No study seeds, journal, broker or real data."""
from collections import Counter
from dataclasses import asdict, replace
from fractions import Fraction as F

import adaptive_risk as risk
from risk_comparison import compare_fills, metrics
from risk_rehearsal import exit_at, replay, require, ZERO

GRID = tuple(F(i,20) for i in range(21))


def refused(tape, policy, costs, account):
    """Each in-zone refusal gets an isolated fixed plan on starting cash, without reuse."""
    capital = account["capital"]
    ref = replace(policy,method="fixed",scale=F(1))
    bars = [{b.security:b for b in row.bars} for row in tape.days]
    rows, unknown = [], {}
    for i,day in enumerate(tape.days):
        for s in day.signals:
            d = account["decisions"][s.key]
            if d["quantity"] or d["status"] == "no entry":
                continue
            setup = risk.Setup(**d["inputs"])
            plan, _ = risk.reserve(ref,risk.Budget(capital,capital),setup,peak=capital)
            q = plan["shares"]
            if not q:
                unknown[s.key] = plan["reasons"]
                continue
            entry = bars[i+1][s.security].opening
            require(s.low <= entry <= s.high, "Rejected entry outside zone")
            end = None
            for age,session in enumerate(bars[i+1:i+1+s.hold],1):
                end = exit_at(s,session[s.security],age,policy.ambiguity)
                if end:
                    break
            if end is None:
                unknown[s.key] = ("unfinished",)
                continue
            exit_price, reason = end
            net = q*(exit_price-entry)-policy.fee(q*entry,costs)-policy.fee(q*exit_price,costs)
            rows.append(dict(key=s.key,shares=q,reason=reason,regime=s.regime,
                             refused_for=d.get("recheck",d["plan"])["reasons"],
                             planned=plan["planned"],net=net,net_r=net/plan["planned"]))
    missed = [r["net_r"] for r in rows if r["net_r"] > 0]
    saved = [-r["net_r"] for r in rows if r["net_r"] < 0]
    return dict(rows=rows,unknown=unknown,missed_count=len(missed),avoided_count=len(saved),
                flat=len(rows)-len(missed)-len(saved),largest_missed_r=max(missed,default=ZERO),
                missed_r=sum(missed,ZERO),avoided_r=sum(saved,ZERO),
                delta_r=None if unknown else sum(saved,ZERO)-sum(missed,ZERO))


def nearest(control, exposure):
    """Discrete sizes, pauses and fee minima can make exposure nonmonotone."""
    fraction = min(control,key=lambda k:(abs(control[k]["mean_exposure"]-exposure),k))
    return fraction, control[fraction]


def report(tape, policy, capital=10000, *, grid=GRID):
    require(isinstance(policy,risk.Revised) and policy.profile!="fixed" and policy.scale==1,
            "Use a revised full-scale user profile")
    require(type(grid) is tuple and len(grid)>1 and grid[-1]==1 and grid[0]==0 and
            all(type(k) in (int,F) for k in grid) and tuple(sorted(set(grid)))==grid,"Invalid control grid")
    output = dict(version="generated.review.v2",tape=risk.digest(asdict(tape)),profile=policy.profile,
                  capital=capital,carry_close=policy.carry_close,grid=grid,
                  exposure_control="retrospective nearest grid only",scenarios={})
    for end in ("stop","target"):
        cases = {}
        for costs in (1,2):
            fixed = replace(policy,method="fixed",ambiguity=end)
            control = {}
            for fraction in grid:
                baseline = replay(tape,replace(fixed,scale=fraction),capital,costs)
                control[fraction] = metrics(baseline)
            methods = {}
            for method in risk.METHODS:
                choice = replace(fixed,method=method)
                book = baseline if method=="fixed" else replay(tape,choice,capital,costs)
                m = metrics(book)
                m["pause_flags_days"] = m.pop("paused_days")
                m["open_pause_days"] = sum(bool(d["open_pauses"]) for d in book["days"])
                m["paused_entry_days"] = sum(bool(d["paused_candidates"]) for d in book["days"])
                m["ambiguous_fills"] = sum(o["reason"].startswith("ambiguous") for o in book["outcomes"].values())
                m["trigger_counts"] = dict(Counter(t for d in book["days"] for t in d["close_hits"]))
                scale, simple = nearest(control,m["mean_exposure"]) if method!="fixed" else (F(1),control[1])
                methods[method] = dict(account=book,metrics=m,policy=asdict(choice),
                    difference=compare_fills(baseline,book),refused=refused(tape,choice,costs,book),
                    smaller=dict(scale=scale,net=simple["net"],exposure=simple["mean_exposure"],
                                 gap=simple["mean_exposure"]-m["mean_exposure"],
                                 delta=m["net"]-simple["net"],drawdown=simple["drawdown"]))
            cases[costs] = methods
        output["scenarios"][end] = cases
    return output


def summary(result):
    lines = ["Generated USD only · both exit orders · no verdict · carry close "+str(result["carry_close"]),
             "Simple = nearest fixed scale after seeing exposure. Gap = simple minus method in percentage points.",
             "Order  Cost Method         Net   Expos. Scale   Gap pp  Simple   Δsimple   Avoided    Missed   Extra Δ  Paused* Ambig"]
    for end,cases in result["scenarios"].items():
        for cost,methods in cases.items():
            for name,item in methods.items():
                m,a,b = item["metrics"],item["difference"],item["smaller"]
                lines.append(f'{end:6} {cost:>3}× {name:10} {float(m["net"]):8.2f} '
                             f'{float(m["mean_exposure"]):7.2%} {float(b["scale"]):5.2f} '
                             f'{100*float(b["gap"]):+7.3f} {float(b["net"]):8.2f} {float(b["delta"]):+8.2f} '
                             f'{float(a["avoided"]):9.2f} {float(a["missed"]):9.2f} {float(a["added"]):+9.2f} '
                             f'{m["paused_entry_days"]:6} {m["ambiguous_fills"]:5}')
    lines.append("* Days with in-zone candidates refused while paused. No claim that all would otherwise fill.")
    lines.append("Avoided, missed and extra vs full Fixed. Scenarios overlap. First scan unknown. Details in --json.")
    return "\n".join(lines)
