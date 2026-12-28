"""Offline engineering exercise. Generated USD long setups only, no account or network."""
import argparse
from collections import defaultdict
from dataclasses import asdict, dataclass, replace
from datetime import date, datetime, timedelta
from fractions import Fraction as F
import json
from math import ceil
from statistics import correlation, mean, median, stdev

import adaptive_risk as risk
import sessions

ZERO = F()
ENGINE = "risk-rehearsal.generated.v1"


@dataclass(frozen=True)
class Asset:
    security: str
    issuer: str
    sector: str
    effective: date
    available: datetime
    source: str


@dataclass(frozen=True)
class Bar:
    security: str
    opening: F
    high: F
    low: F
    close: F
    volume: int


@dataclass(frozen=True)
class Signal:
    key: str
    security: str
    decided: datetime
    low: F
    high: F
    stop: F
    target: F
    hold: int
    score: int
    regime: str


@dataclass(frozen=True)
class Day:
    day: date
    bars: tuple
    signals: tuple = ()


@dataclass(frozen=True)
class Tape:
    source: str
    assets: tuple
    days: tuple


def require(ok, message):
    if not ok:
        raise ValueError("Incomplete rehearsal. "+message)


def utc(t):
    return type(t) is datetime and t.utcoffset() == timedelta(0)


def validate(tape, *, at_close=False):
    """Single frozen universe, fully observed uninterrupted regular sessions."""
    risk.label(tape.source)
    require(type(tape.days) is tuple and len(tape.days) >= (61 if at_close else 62), "Need history and an opening")
    require(type(tape.assets) is tuple and tape.assets, "Missing roster")
    assets, sectors, seen = {}, {}, set()
    for a in tape.assets:
        risk.label(a.security, a.issuer, a.sector, a.source)
        require(a.security not in assets and sectors.setdefault(a.issuer, a.sector) == a.sector,
                "Duplicate security or contradictory sector")
        require(type(a.effective) is date and a.effective <= tape.days[60].day and utc(a.available)
                and a.available <= sessions.close(tape.days[60].day), "Late identity or sector")
        assets[a.security] = a
    start = sessions.DAYS.index(tape.days[0].day)
    bars = []
    for i, row in enumerate(tape.days):
        require(start+i < len(sessions.DAYS) and row.day == sessions.DAYS[start+i], "Calendar gap")
        require(type(row.bars) is tuple and type(row.signals) is tuple, "Mutable tape")
        today = {b.security: b for b in row.bars}
        require(len(today) == len(row.bars) and today.keys() == assets.keys(), "Bar coverage")
        for b in row.bars:
            risk.exact(b.opening, b.high, b.low, b.close)
            require(0 < b.low <= min(b.opening,b.close) <= max(b.opening,b.close) <= b.high
                    and type(b.volume) is int and b.volume > 0, "Unpriced or invalid bar")
        bars.append(today)
        for s in row.signals:
            risk.label(s.key, s.security)
            risk.exact(s.target, s.low, s.high, s.stop)
            require(i >= 60 and s.security in assets and s.key not in seen and utc(s.decided)
                    and sessions.close(row.day) <= s.decided < sessions.close(row.day)+timedelta(hours=6),
                    "Early, late, duplicate or unknown signal")
            require(0 < s.stop < s.low <= s.high < s.target and type(s.hold) is int and 1 <= s.hold <= 5,
                    "Invalid plan")
            seen.add(s.key)
    return assets, bars


def trailing(bars, i, asset, signal, peers):
    """Only completed sessions through decision i. Round risk inputs upward to whole bp."""
    def history(name):
        return [day[name] for day in bars[i-60:i+1]]

    def returns(rows):
        return [float(F(b.close, a.close)-1) for a,b in zip(rows, rows[1:])]

    rows = history(asset.security)
    r = returns(rows)
    tr = [max(b.high,a.close)-min(b.low,a.close) for a,b in zip(rows,rows[1:])]
    vol = ceil(10000*max(stdev(r[-20:]), float(F(sum(tr[-14:]),14*rows[-1].close))))
    volume = median([F(b.volume*b.close) for b in rows[1:]])
    rho = None
    if peers and len(set(r)) > 1:
        samples = [returns(history(name)) for name in sorted(peers)]
        if all(len(set(x)) > 1 for x in samples):
            rho = min(10000, ceil(10000*max(correlation(r,x) for x in samples)))
    return risk.Setup(signal.key, asset.issuer, asset.sector, signal.low, signal.high,
                      signal.stop, volume, signal.score, signal.regime, vol, rho)


def exit_at(s, bar, age, ambiguity=None):
    if bar.opening <= s.stop:
        return bar.opening, "gap through stop"
    if bar.opening >= s.target:
        return s.target, "target"
    down, up = bar.low <= s.stop, bar.high >= s.target
    if down and up and ambiguity in ("stop","target"):
        return (s.stop if ambiguity == "stop" else s.target), "ambiguous "+ambiguity
    require(not (down and up), "Both boundaries touched for "+s.key)
    if down:
        return s.stop, "stop"
    if up:
        return s.target, "target"
    if age == s.hold:
        return bar.close, "time"
    return None


def stress(policy, lots):
    values = [F(lot.mark*lot.quantity) for lot in lots]
    out = {str(p): sum((v*p/100+policy.fee(v*(100-p)/100,2) for v in values),ZERO)
           for p in (5,10,20,40)}
    out["largest_to_zero"] = max(values, default=ZERO)
    out["all_to_zero"] = sum(values,ZERO)
    return out


def replay(tape, policy, capital=10000, costs=1, checkpoint=None):
    return _run(tape, policy, capital, costs, checkpoint, False)


def at_close(tape, policy, capital=10000, costs=1, checkpoint=None):
    """Reconcile an unfinished R2 book without creating a completed performance record."""
    require(isinstance(policy, risk.Revised), "Close snapshots require R2")
    return _run(tape, policy, capital, costs, checkpoint, True)


def _run(tape, policy, capital, costs, checkpoint, snapshot):
    assets, bars = validate(tape, at_close=snapshot)
    v2 = isinstance(policy,risk.Revised)
    if v2:
        names, sectors = set(), {}
        for a in assets.values():
            security = risk.canonical(a.security)
            issuer, sector = risk.canonical(a.issuer), risk.canonical(a.sector)
            require(security not in names and sectors.setdefault(issuer,sector) == sector,
                    "Conflicting security or issuer evidence")
            names.add(security)
    policy.fee(1,costs)
    circuit = risk.Circuit.start(capital)
    cash = F(capital)
    held, outcomes, decisions, days, pending = {}, {}, {}, [], []
    history = defaultdict(list)
    chain = risk.digest([ENGINE,policy.identity,capital,costs,tape.source,
                         [asdict(a) for a in tape.assets], [asdict(d) for d in tape.days[:60]]])
    for i in range(60,len(tape.days)):
        row, today = tape.days[i], bars[i]
        day = row.day

        def marked(field):
            lots = []
            for s,q,entry,paid,first in held.values():
                a = assets[s.security]
                lots.append(risk.Lot(a.issuer,a.sector,q,getattr(today[s.security],field),s.stop))
            return tuple(lots), cash+sum((x.mark*x.quantity for x in lots),ZERO)

        lots, opening = marked("opening")
        circuit = circuit.mark(policy,day,"open",opening)
        require(opening > 0, "Insolvent at open")
        entry_pauses = circuit.reasons()
        book = risk.Budget(min(circuit.close,opening), cash, lots, entry_pauses)
        fees = turnover = ZERO
        fills = []
        # An unused slot stays reserved throughout this batch, even after a price gap.
        for s,setup,prior,limit in pending:
            price = today[s.security].opening
            d = decisions[s.key]
            d["opening"] = price
            inside = s.low <= price <= s.high
            if not limit:
                d["status"] = "no entry" if not inside else d["plan"]["state"]
                continue
            test = replace(setup,low=price,high=price) if inside else setup
            res, _ = risk.reserve(policy,book,test,peak=circuit.peak,evidence=prior,ceiling=limit)
            d["recheck"] = res
            q = res["shares"] if inside else 0
            d["status"] = "no entry" if not inside else "entered" if q else res["state"]
            reservation = risk.Lot(setup.issuer,setup.sector,limit,setup.high,s.stop,True)
            book = replace(book,lots=book.lots+(reservation,))
            if q:
                value = q*price
                fee = policy.fee(value,costs)
                fees += fee
                turnover += value
                cash -= value+fee
                require(cash >= 0, "Negative settled cash")
                held[s.key] = (s,q,price,fee,i)
                d["quantity"] = q
                d["exit_days_at_one_bp"] = F(value*10000,setup.volume)
                fills.append(s.key)
        live, _ = marked("opening")
        gross = sum((lot.mark*lot.quantity for lot in live),ZERO)
        exposure = F(gross,opening)
        daily = defaultdict(list)
        sold = ZERO
        exits = []
        for key,(s,q,entry,paid,first) in list(held.items()):
            result = exit_at(s,today[s.security],i-first+1,policy.ambiguity if v2 else None)
            if result is None:
                continue
            price, reason = result
            value = q*price
            fee = policy.fee(value,costs)
            pnl = q*(price-entry)-paid-fee
            sold += value-fee
            turnover += value
            fees += fee
            outcomes[key] = dict(net=pnl, shares=q, entry=entry, exit=price, buy_fee=paid,
                                 sell_fee=fee, reason=reason, day=day, regime=s.regime)
            daily[s.regime].append(F(pnl,q*entry))
            exits.append(key)
            del held[key]
        for trend, values in daily.items():
            history[trend].append(mean(values))
        lots, mark = marked("close")
        closing = mark+sold
        close_hits = ()
        if v2:
            if closing <= circuit.close*(1-policy.caps[4]*risk.BP):
                close_hits += ("daily",)
            if closing <= circuit.week*(1-policy.caps[5]*risk.BP):
                close_hits += ("weekly",)
        circuit = circuit.mark(policy,day,"close",closing)
        require(closing > 0 and cash >= 0, "Nonpositive equity or overdrawn")
        # Today's sales count towards NAV, but cannot fund this close's reservations.
        # Only pauses still active next session block a forecast reservation.
        paused = circuit.locked
        if circuit.weekly and row.signals:
            following = sessions.DAYS.index(day)+1
            require(following < len(sessions.DAYS), "Missing next scheduled session")
            if day.isocalendar()[:2] == sessions.DAYS[following].isocalendar()[:2]:
                paused += ("weekly",)
        if v2 and policy.carry_close:
            paused += tuple(k for k in close_hits if k not in paused)
        book = risk.Budget(closing,cash,lots,paused)
        peers = {h[0].security for h in held.values()}
        pending = []
        plans = []
        for s in sorted(row.signals,key=lambda s:(s.decided,s.security,s.key)):
            setup = trailing(bars,i,assets[s.security],s,peers)
            prior = tuple(history[s.regime] if v2 else history[s.regime][-20:])
            plan,book = risk.reserve(policy,book,setup,peak=circuit.peak,evidence=prior)
            if plan["shares"]:
                peers.add(s.security)
            pending.append((s,setup,prior,plan["shares"]))
            decisions[s.key] = dict(day=day,regime=s.regime,security=s.security,inputs=asdict(setup),
                                    evidence=prior,plan=plan,quantity=0,status="pending")
            plans.append(s.key)
        record = dict(day=day,opening=opening,nav=closing,cash=cash,settling=sold,
                      turnover=turnover,fees=fees,exposure=exposure,stress=stress(policy,live),
                      pauses=circuit.reasons(),fills=fills,exits=exits,plans=plans,
                      peak=circuit.peak,week_anchor=circuit.week,
                      close_stress=stress(policy,lots),
                      largest=F(max((x.quantity*x.mark for x in live),default=ZERO),opening))
        if v2:
            record.update(open_pauses=entry_pauses, close_hits=close_hits,
                          next_reservation_pauses=paused,
                          paused_candidates=[s.key for s in tape.days[i-1].signals
                                             if decisions[s.key]["status"] == "paused"])
        chain = risk.digest([chain,asdict(row),record,asdict(circuit),
                             [decisions[k] for k in plans],[outcomes[k] for k in exits],
                             [decisions[s.key] for s in tape.days[i-1].signals]])
        record["receipt"] = chain
        days.append(record)
        cash += sold
    if checkpoint is not None:
        require(any((d["day"],d["receipt"]) == checkpoint for d in days),"Receipt mismatch or rollback")
    if snapshot:
        holdings = []
        for s,q,entry,paid,first in held.values():
            price = today[s.security].close
            holdings.append(dict(key=s.key, security=s.security, shares=q, entry=entry,
                                 entry_day=tape.days[first].day, entry_fee=paid, mark=price,
                                 marked_change=q*(price-entry)-paid, stop=s.stop, target=s.target,
                                 remaining=s.hold-(i-first+1)))
        closed = sum((o["net"] for o in outcomes.values()),ZERO)
        require(closing-capital == closed+sum((h["marked_change"] for h in holdings),ZERO),
                "Close mark failed to reconcile")
        return dict(as_of=day,receipt=chain,latest=record,holdings=holdings,
                    commitments=book,decisions=decisions,exits=outcomes,realised=closed)
    require(not pending and not held,"Unfinished entries or exits")
    require(cash-capital == sum((o["net"] for o in outcomes.values()),ZERO), "P&L mismatch")
    return dict(policy=policy.identity,capital=capital,costs=costs,days=days,
                decisions=decisions,outcomes=outcomes,receipt=chain)


def demo(count=36):
    """Mechanical paths exercise gaps, duplicate issuers, idle days and simultaneous decisions."""
    require(8 <= count <= 200,"Demo length")
    start = sessions.DAYS.index(date(2024,1,3))
    calendar = sessions.DAYS[start:start+60+count]
    assets = tuple(Asset(name,name[0],"A" if name[0] in "AB" else "B",calendar[0],
                         sessions.close(calendar[0]),"fixture-1") for name in ("A1","A2","B","C","D"))
    days = []
    for i,day in enumerate(calendar):
        bars, plans = [], []
        for j,a in enumerate(assets):
            close = 60+10*j+((i*(j+1))%7)
            opening = 60+10*j+(((i-1)*(j+1))%7)
            if i == 70:
                opening -= 15
            bars.append(Bar(a.security,opening,max(close,opening)+1,min(close,opening)-1,close,1_000_000))
            if 60 <= i < len(calendar)-5 and (i+j)%3 and i%6:
                trend = ("rising","mixed","falling")[(i//5)%3]
                plans.append(Signal(f"{i}-{j}",a.security,sessions.close(day),close-1,close+1,
                                    close-5,close+6,3,65+5*j,trend))
        days.append(Day(day,tuple(bars),tuple(plans)))
    return Tape("generated-v1",assets,tuple(days))


def main():
    from risk_comparison import compare
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo",action="store_true",required=True)
    parser.add_argument("--profile",choices=tuple(k for k in risk.CAPS if k!="fixed"),default="dynamic")
    parser.add_argument("--capital",type=int,default=10000)
    parser.add_argument("--json",action="store_true")
    parser.add_argument("--review-v2",action="store_true",help="Compare both possible exit orders")
    parser.add_argument("--carry-close",action="store_true",help="Experimental next-open pause")
    args = parser.parse_args()
    if args.carry_close and not args.review_v2:
        parser.error("--carry-close requires --review-v2")
    if args.review_v2:
        from risk_review import report, summary
        try:
            result = report(demo(),risk.revised(args.profile,carry_close=args.carry_close),args.capital)
        except ValueError as error:
            parser.error(str(error))
        if args.json:
            print(json.dumps(result,default=lambda x: str(x) if isinstance(x,F) else x.isoformat(),
                             sort_keys=True,allow_nan=False))
        else:
            print(summary(result))
        return
    try:
        result = compare(demo(),risk.preset(args.profile),args.capital)
    except ValueError as error:
        parser.error(str(error))
    if args.json:
        print(json.dumps(result,default=lambda x: str(x) if isinstance(x,F) else x.isoformat(),
                         sort_keys=True,allow_nan=False))
        return
    print("AEGIS · invented USD longs ·",args.profile,"· no orders or market evidence")
    print("Cost Method       Fills     Net USD    Max DD    Avoided    Missed    Other Δ")
    for cost, methods in result["cases"].items():
        for name,item in methods.items():
            m, a = item["metrics"],item["difference"]
            print(f'{cost:>3}× {name:12} {m["fills"]:5} {float(m["net"]):11.2f} '
                  f'{float(m["drawdown"]):9.2%} {float(a["avoided"]):10.2f} '
                  f'{float(a["missed"]):9.2f} {float(a["added"]):10.2f}')
    print("Versus fixed within each cost and profile. Other Δ includes added size.")
    print("First scan opportunity cost unknown. No calibrated probability. See --json for receipts.")


if __name__ == "__main__":
    main()
