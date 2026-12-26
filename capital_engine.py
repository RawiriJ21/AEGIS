"""An offline single-account rehearsal from a generated market to the next open."""
import argparse
from collections import Counter, defaultdict
from dataclasses import replace
from datetime import datetime, time
from fractions import Fraction as F
import json

import adaptive_risk as risk
from aegis import NY, NZ
from capital_scan import VERSION, generated, scan
import risk_rehearsal as rr
import sessions


def exposure(policy, budget):
    totals = risk.usage(policy,budget,"all exposures")
    del totals["sector"]
    sectors, issuers = defaultdict(F), defaultdict(F)
    for lot in budget.lots:
        amount = lot.mark*lot.quantity
        sectors[risk.canonical(lot.sector)] += amount
        issuers[risk.canonical(lot.issuer)] += amount
    remaining = budget.cash-totals["reserved_cash"]
    limits = dict(zip(("trade","risk","issuer","sector","daily","weekly","drawdown","shock"),
                      (v*risk.BP*budget.equity for v in policy.caps),strict=True))
    return dict(**totals, sectors=dict(sectors), issuers=dict(issuers),
                free_cash=remaining,limits=limits,remaining_risk=limits["risk"]-totals["risk"],
                remaining_shock=limits["shock"]-totals["shock"])


def economics(policy, signal, quantity):
    """Both sides of the entry zone, including ticket minimums. Conditional payoffs only."""
    result = {}
    for costs in (1,2):
        endpoints = {}
        for which,price in (("low",signal.low),("high",signal.high)):
            entry = quantity*price
            stop = quantity*signal.stop
            target = quantity*signal.target
            fee = policy.fee(entry,costs)
            loss = entry-stop+fee+policy.fee(stop,costs)
            gain = target-entry-fee-policy.fee(target,costs)
            endpoints[which] = dict(entry=entry,entry_fee=fee,stop_fee=policy.fee(stop,costs),
                                    target_fee=policy.fee(target,costs),stop_loss=loss,target_gain=gain,
                                    net_reward_risk=gain/loss,
                                    binary_break_even=loss/(loss+gain) if gain>0 else None)
        result[costs] = endpoints
    return result


def describe(today, tape, state, policy):
    """A candidate can have a valid strategy plan but no available capital."""
    signals = {s.key:s for s in tape.days[-1].signals}
    for row in today["rows"]:
        line = dict(row)
        if row["action"]!="enter":
            line["instruction"] = "pass"
        elif row["side"]=="short":
            line["instruction"] = "short research only"
        else:
            signal = signals[row["key"]]
            d = state["decisions"][signal.key]
            p = d["plan"]
            quantity = p["shares"]
            line.update(instruction="reserve" if quantity else "no capacity" if p["state"]=="restricted"
                        else p["state"],shares=quantity,risk_plan=p,inputs=d["inputs"],
                        evidence=d["evidence"],hold=signal.hold)
            if quantity:
                line["conditional"] = economics(policy,signal,quantity)
                rr.require(line["conditional"][2]["high"]["stop_loss"] == p["planned"],
                           "Planned dollars differ from the reserved amount")
        yield line


def close_report(bundle,policy,capital,costs=1):
    """The input ends at the decision. Settlement sessions belong only to the audit."""
    tape, latest = bundle.tape, bundle.census[-1]
    day = latest["day"]
    rr.require(tape.source == VERSION+"/baseline", "Controls cannot reserve capital")
    rr.require(day==tape.days[-1].day and len(tape.days)==len(bundle.census)+60,
               "Unexpected observation beyond decision date")
    state = rr.at_close(tape,policy,capital,costs)
    budget = state["commitments"]
    current = replace(budget,lots=tuple(lot for lot in budget.lots if not lot.pending))
    lines = list(describe(latest,tape,state,policy))
    record = state["latest"]
    positions = state["holdings"]
    following = sessions.DAYS[sessions.DAYS.index(day)+1]
    rr.require(set(state["latest"]["plans"]) == {r["key"] for r in lines if "risk_plan" in r},
               "Missing offer in census")
    for h in positions:
        h["time_exit"] = sessions.DAYS[sessions.DAYS.index(day)+h["remaining"]]
    now, proposed = exposure(policy,current), exposure(policy,budget)
    rr.require(now["gross"]+record["cash"]+record["settling"]==record["nav"],"Cash mismatch")
    rr.require(sum((r["risk_plan"]["planned"] for r in lines if r.get("shares")),F()) ==
               proposed["risk"]-now["risk"], "Reservations disagree")
    submitted = [r for r in lines if r["instruction"]=="reserve"]
    why = dict(Counter(r["instruction"] for r in lines))
    decision = "reserve" if submitted else "hold only" if positions else "stay in cash"
    if budget.pauses:
        decision = "paused"
    today_exits = {k:state["exits"][k] for k in record["exits"]}
    labels = {k:d["security"] for k,d in state["decisions"].items()}
    ledger = [dict(k=k,security=labels[k],**v) for k,v in state["exits"].items()]
    return dict(version=VERSION,generated=True,as_of=day,decided_nz=latest["decided"].astimezone(NZ),
                next_open_nz=datetime.combine(following,time(9,30),NY).astimezone(NZ),
                decision=decision,regime=latest["regime"],reasons=why,positions=positions,
                today_exits=today_exits,ledger=ledger,capital=capital,nav=record["nav"],realised=state["realised"],
                cash=budget.cash,settling=record["settling"],current=now,if_all_fill=proposed,
                pauses=budget.pauses,rows=lines,orders_enabled=False,probability=None,
                account_receipt=state["receipt"],scan_receipt=latest["receipt"],
                receipt=risk.digest([VERSION,policy.identity,latest["receipt"],state["receipt"]]),
                profile=policy.profile,method=policy.method,costs=costs,ambiguous_order=policy.ambiguity,
                carry_close=policy.carry_close,
                opening_outcomes=dict(Counter(d["status"] for d in state["decisions"].values())))


def decision(bundle,profile,capital=10000,costs=1):
    """Never pick a favourable history when two possible exit orders affect the account."""
    rr.require(isinstance(profile,risk.Revised),"The single account needs the revised risk rules")
    books = [close_report(bundle,replace(profile,ambiguity=end),capital,costs) for end in ("stop","target")]
    unresolved = any(row["reason"].startswith("ambiguous") for b in books for row in b["ledger"])
    if unresolved:
        return dict(version=VERSION,generated=True,decision="withheld",reason="Ambiguous prior exit",
                    orders_enabled=False,as_of=books[0]["as_of"],scenarios=books,
                    receipt=risk.digest([b["receipt"] for b in books]))
    return books[0]


def render(book):
    lines = [f'AEGIS · invented USD account · {book["as_of"]} US · no orders']
    if book["decision"]=="withheld":
        return "\n".join(lines+["WITHHELD · "+book["reason"]+" · scenarios only, see --json"])
    lines.extend([f'{book["profile"]} · {book["method"]} · {book["regime"]} market · {book["decision"].upper()}',
                  f'Decided {book["decided_nz"].isoformat()} · next open {book["next_open_nz"].isoformat()} NZ',
                  f'Equity {float(book["nav"]):,.2f} · settled {float(book["cash"]):,.2f} · '
                  f'settling {float(book["settling"]):,.2f} · realised {float(book["realised"]):+,.2f}',
                  "Entry pauses · "+(", ".join(book["pauses"]) or "none")])
    for h in book["positions"]:
        lines.append(f'Hold {h["security"]} × {h["shares"]} · stop {float(h["stop"]):.2f} · '
                     f'target {float(h["target"]):.2f} · time exit {h["time_exit"]}')
    for row in book["ledger"]:
        if row["k"] in book["today_exits"]:
            lines.append(f'Exit {row["security"]} · {row["reason"]} · net {float(row["net"]):+.2f}')
    for r in book["rows"]:
        title = f'{r["security"]:5} {r["instruction"]}'
        if r.get("shares"):
            outcome = r["conditional"][2]["high"]
            title += (f' {r["shares"]} only at next open {float(r["low"]):.2f}–{float(r["high"]):.2f}'
                      f' · stop {float(r["stop"]):.2f} · target {float(r["target"]):.2f} · {r["hold"]} sessions max'
                      f'\n      At zone high, 2× costs · target {float(outcome["target_gain"]):+.2f}'
                      f' · stop −{float(outcome["stop_loss"]):.2f} · ceiling from '
                      +", ".join(r["risk_plan"]["reasons"]))
        else:
            title += " · "+", ".join(r.get("risk_plan",r)["reasons"] or [r.get("setup","no plan")])
        lines.append(title)
    for label,key in (("Held","current"),("With all reservations","if_all_fill")):
        v = book[key]
        lines.append(f'{label} · gross {float(v["gross"]):.2f} · planned loss {float(v["risk"]):.2f}'
                     f' · 20% shock {float(v["shock"]):.2f} · unreserved cash {float(v["free_cash"]):.2f}')
    lines.append("Opening recheck required. Stops can gap. No calibrated probability.")
    lines.append("Receipt · "+book["receipt"])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument("--demo",required=True,action="store_true")
    parser.add_argument("--days",type=int,default=40)
    parser.add_argument("--market",choices=("neutral","up","down"),default="neutral")
    parser.add_argument("--profile",choices=("balanced","dynamic","conservative","aggressive"),default="balanced")
    parser.add_argument("--capital",type=int,default=10000)
    parser.add_argument("--audit",action="store_true")
    parser.add_argument("--json",action="store_true")
    args = parser.parse_args()
    try:
        profile = risk.revised(args.profile,carry_close=True)
        prices = generated(args.days,settle=args.audit,market=args.market)
        if args.audit:
            from capital_audit import audit, summary
            data = audit(prices,args.days,profile,args.capital)
            show = summary
        else:
            data = decision(scan(prices,args.days),profile,args.capital)
            show = render
        data["market_fixture"] = args.market
        print(json.dumps(data,default=lambda x:str(x) if isinstance(x,F) else x.isoformat(),
                         sort_keys=True,allow_nan=False) if args.json else show(data))
        return 2 if data.get("decision")=="withheld" else 0
    except ValueError as exc:
        parser.error(str(exc))


if __name__=="__main__":
    raise SystemExit(main())
