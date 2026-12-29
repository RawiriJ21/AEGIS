"""All methods see the same generated tape. Diagnostics never feed sizing."""
from collections import Counter, defaultdict
from dataclasses import asdict, replace
from fractions import Fraction as F
from math import sqrt
from statistics import mean, stdev

import adaptive_risk as risk
from risk_rehearsal import replay, require, ZERO, ENGINE, exit_at


def metrics(book):
    days = book["days"]
    last = peak = book["capital"]
    depth = ZERO
    trough = None
    duration = longest = 0
    changes = []
    for row in days:
        nav = row["nav"]
        changes.append(F(nav-last,last))
        last = nav
        peak = max(peak,nav)
        loss = F(peak-nav,peak)
        duration = duration+1 if loss else 0
        longest = max(duration,longest)
        if loss > depth:
            depth, trough = loss, row["day"]
    n = len(days)
    downside = sqrt(mean(min(v,0)**2 for v in changes))
    vol = stdev(changes) if n >= 20 else None
    return dict(fills=len(book["outcomes"]),sessions=n,net=last-book["capital"],return_fraction=F(last,book["capital"])-1,
                drawdown=depth,trough=trough,longest_underwater=longest,unrecovered=duration,
                mean_exposure=mean(r["exposure"] for r in days),largest_issuer=max(r["largest"] for r in days),
                fees=sum(r["fees"] for r in days),turnover=F(sum(r["turnover"] for r in days),book["capital"]),
                daily_vol=vol,downside=downside if n>=20 else None,
                daily_sharpe=float(mean(changes))/vol if vol else None,
                daily_sortino=float(mean(changes))/downside if n>=20 and downside else None,
                worst_five_percent_mean=mean(sorted(changes)[:n//20]) if n >= 100 else None,
                paused_days=sum(bool(r["pauses"]) for r in days),
                statuses=dict(Counter(d["status"] for d in book["decisions"].values())),
                daily_returns=changes)


def compare_fills(base,other):
    require(base["decisions"].keys()==other["decisions"].keys(),"Candidate mismatch")
    rows = []
    for key,decision in other["decisions"].items():
        a = base["outcomes"].get(key)
        b = other["outcomes"].get(key)
        old, new = (a["shares"] if a else 0), (b["shares"] if b else 0)
        if a and b:
            require(all(a[k]==b[k] for k in ("entry","exit","day","regime","reason")), "Different exits")
        change = (b["net"] if b else ZERO)-(a["net"] if a else ZERO)
        if old == new:
            require(change == 0,"Same size and different P&L")
            continue
        reduced = old > new
        reasons = decision.get("recheck",decision["plan"])["reasons"]
        if "prior reservation" in reasons:
            reasons = decision["plan"]["reasons"]+reasons
        if decision["plan"]["factor"] < 1 and "trade" in decision["plan"]["reasons"] and new == decision["plan"]["shares"]:
            reasons = ("policy haircut",)+decision["plan"]["reasons"]
        rows.append(dict(key=key,regime=decision["regime"],before=old,after=new,delta=change,
                         reasons=reasons,primary=reasons[0] if reduced else "added exposure",
                         avoided=max(change,ZERO) if reduced else ZERO,
                         missed=max(-change,ZERO) if reduced else ZERO,added=ZERO if reduced else change,
                         pure_skip_delta=change if not new else ZERO))

    def totals(group):
        fields = ("avoided","missed","added","delta","pure_skip_delta")
        result = {k:sum((r[k] for r in group),ZERO) for k in fields}
        result.update(missed_count=sum(r["missed"]>0 for r in group),
                      avoided_count=sum(r["avoided"]>0 for r in group),
                      largest_missed=max((r["missed"] for r in group),default=ZERO),
                      partial=sum(0<r["after"]<r["before"] for r in group),
                      full_skips=sum(r["after"]==0 for r in group))
        return result
    result = totals(rows)
    for k in ("primary","regime"):
        groups = defaultdict(list)
        for row in rows:
            groups[row[k]].append(row)
        result["by_"+k] = {label:totals(group) for label,group in groups.items()}
    require(result["delta"] == other["days"][-1]["nav"]-base["days"][-1]["nav"],"Attribution mismatch")
    return dict(result,changes=rows)


def matched(base,other):
    """Ex-post constant dilution to common average opening gross. No compounding or refills."""
    a,b = base["mean_exposure"],other["mean_exposure"]
    if not a or not b:
        return None
    common = min(a,b)
    return dict(exposure=common,base_daily=mean(base["daily_returns"])*common/a,
                other_daily=mean(other["daily_returns"])*common/b)


def skip_probe(tape, policy, costs, account):
    """After all decisions. Separate one-share control without reinvestment or substitutions."""
    skipped, unknown = [], []
    bars = [{b.security:b for b in day.bars} for day in tape.days]
    for i,row in enumerate(tape.days):
        for s in row.signals:
            d = account["decisions"][s.key]
            if d["quantity"] or d["status"] == "no entry":
                continue
            entry = bars[i+1][s.security].opening
            require(s.low <= entry <= s.high, "Invalid skipped entry")
            outcome = None
            for age,day in enumerate(bars[i+1:i+1+s.hold],1):
                try:
                    outcome = exit_at(s,day[s.security],age)
                except ValueError:
                    break
                if outcome:
                    break
            if not outcome:
                unknown.append(s.key)
                continue
            price = outcome[0]
            pnl = price-entry-policy.fee(entry,costs)-policy.fee(price,costs)
            reasons = d.get("recheck",d["plan"])["reasons"]
            skipped.append(dict(key=s.key,reasons=reasons,regime=s.regime,net=pnl))
    avoided = [-r["net"] for r in skipped if r["net"] < 0]
    missed = [r["net"] for r in skipped if r["net"] > 0]
    return dict(skipped=skipped,unknown=unknown,avoided=sum(avoided,ZERO),missed=sum(missed,ZERO),
                avoided_count=len(avoided),missed_count=len(missed),largest_missed=max(missed,default=ZERO),
                delta=None if unknown else sum(avoided,ZERO)-sum(missed,ZERO))


def compare(tape,profile,capital=10000):
    require(profile.profile != "fixed","Use one of the four user profiles")
    cases = {}
    for costs in (1,2):
        methods = {}
        for method in risk.METHODS:
            policy = replace(profile,method=method)
            book = replay(tape,policy,capital,costs)
            m = metrics(book)
            if method == "fixed":
                baseline, reference = book, m
            methods[method] = dict(policy=asdict(policy),account=book,metrics=m,
                                   difference=compare_fills(baseline,book),matched=matched(reference,m),
                                   one_share_skips=skip_probe(tape,policy,costs,book))
        cases[costs] = methods
    return dict(engine=ENGINE,source=tape.source,tape=risk.digest(asdict(tape)),cases=cases,
                first_scan_cost=None,probability=None,generated_only=True)
