"""Why so little of the account is in shares, one restriction at a time. Research on generated prices. It changes no rule and proposes none.

Each restriction is lifted alone and the whole account is run again, so what follows later is counted too. See CAPITAL_USE.md.
PYTHONPATH=. python3.13 -B capital_use.py --seeds 6
"""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from datetime import timedelta
from fractions import Fraction as F
from statistics import fmean, stdev
import sys

import adaptive_risk as risk
import capital_scan as cs
from capital_second import split
import pair_study
import risk_rehearsal as rr
from screening import build_report
import sessions
from swing.entry import minimum_rr
from swing.levels import cents
from swing.report import evaluate
from swing.scoring import regime
from trade_ledger import candidate_id

LIMITS = {                                                   # What each restriction is made of. The first six act on the signals, the others on the money.
    "price and turnover": "At least USD 5 a share, and USD 20 million a day",
    "relative volume": "At least 1.5 times the usual volume",
    "score and target": "At least 60 points, and a target of 1.5 times the risk",
    "market points": "The 10 points of the score that depend on the market",
    "occupied place": "No new plan while an earlier plan for the same share is open",
    "entry zone": "The next opening must be inside the zone",
    "risk of a trade": "0.5% of the account for each trade, 2% for all together",
    "company and sector": "10% in one company, 25% in one sector",
    "joint fall": "A fall of 20% in everything may cost 8%",
    "cash": "No borrowed money",
    "cost floor": "The stop must be three times the costs away",
    "loss pause": "2% in a day, 4% in a week, 10% from the peak",
}
MONEY = {"risk of a trade": {"trade", "aggregate"}, "company and sector": {"issuer", "sector"}, "joint fall": {"shock"}, "cash": {"cash", "gross"}, "cost floor": {"floor"}}
LADDER = ("relative volume", "score and target", "occupied place", "entry zone", "risk of a trade", "joint fall", "company and sector")


def raw(bars, count):
    """Every share on every evening with its plan, before any filter. Only prices up to that evening."""
    start = sessions.DAYS.index(cs.FIRST)
    out = []
    for n in range(count):
        day, i = sessions.DAYS[start+n], 219+n
        ready = sessions.close(day)+sessions.BUFFER
        now = ready+timedelta(minutes=5)
        record = dict(schema=1, source="market-history", started=ready.isoformat(), symbols=list(cs.NAMES), bars={k: bars[k][i-99:i+1] for k in cs.NAMES}, errors={})
        doc = build_report(1, record, now, day, details=True)
        market = regime(next(r for r in doc["rows"] if r["symbol"] == "SPY"))
        trend, rows = pair_study.regime([b[4] for b in bars["SPY"][i-219:i+1]]), []
        for r in sorted(doc["rows"], key=lambda r: r["symbol"]):
            view = dict(r, state="qualified", reasons=[])
            both = [e for e in (evaluate(view, market, None, minimum_rr("1.5"), record, None, side) for side in ("long", "short")) if e["state"] == "ranked"]
            rr.require(r["state"] in ("qualified", "filtered") and len(both) <= 1, "Unexpected row")
            row = dict(security=r["symbol"], failed=tuple(r["reasons"]))
            if both:
                e, side = both[0], both[0].get("direction", "long")
                levels, points = e["levels"], e["components"]["market"]
                row.update(side=side, setup=levels["setup"], gone=e["entry"]["group"] == "invalidated", score=e["score"], spare=points["maximum"]-points["points"], enough=e["entry"]["passes_min_rr"],
                           low=F(cents(levels["entry_low"]), 100), high=F(cents(levels["entry_high"]), 100), stop=F(cents(levels["invalidation"]), 100), target=F(cents(levels["target1"]), 100),
                           key=candidate_id(dict(experiment="INVENTED-SWING", rule="swing.daily.v1", stage="generated", security_id=r["symbol"], side=side, decided=now.isoformat())))
            rows.append(row)
        out.append((day, now, trend, rows))
    return out


def judged(row, lifted):
    """(what happens to this row, why) before the question whether its place is free."""
    waived = {"price below minimum", "low historical turnover"} if "price and turnover" in lifted else set()
    waived |= {"low relative volume"} if "relative volume" in lifted else set()
    if left := [x for x in row["failed"] if x not in waived]:
        return "filtered", left[0]
    if "side" not in row:
        return "no setup", "no setup"
    if row["setup"] == "breakout_retest":
        return "parked", "breakout, parked"
    if row["gone"]:
        return "no setup", "already beyond the stop"
    score = row["score"]+(row["spare"] if "market points" in lifted else 0)
    if "score and target" not in lifted and (score < 60 or not row["enough"]):
        return "abstain", "score below 60" if score < 60 else "target below 1.5R"
    return "enter", "passed"


def signals(bars, table, lifted=frozenset()):
    """(tape, {fate: count}) with some restrictions lifted. With none it is the tape of the frozen scan."""
    base, active, days, fates = _frame(bars, len(table)), {}, [], Counter()
    for n, (day, now, trend, rows) in enumerate(table):
        offers, i = [], 219+n
        for r in rows:
            action, why = judged(r, lifted)
            if action in ("enter", "abstain") and "occupied place" not in lifted:
                for status in ("enter", action):
                    old = active.get((r["security"], status))
                    if old and cs.running(old[0], bars[r["security"]], i, old[1]):
                        action, why = "occupied", "place taken by an earlier plan"
                        break
                else:
                    active[r["security"], action] = r, i
            if action == "enter" and r["side"] == "short":
                action, why = "short", "short, research only"
            if action == "enter":
                offers.append(rr.Signal(r["key"], r["security"], now, r["low"], r["high"], r["stop"], r["target"], cs.HOLD, r["score"], trend))
            fates["passed" if action == "enter" else why] += 1
        days.append(replace(base.days[60+n], signals=tuple(offers)))
    return replace(base, days=base.days[:60]+tuple(days)+base.days[60+len(table):]), fates


def _frame(bars, count):
    """Prices only, checked like the frozen scan, with five sessions to finish."""
    start = sessions.DAYS.index(cs.FIRST)
    dates = sessions.DAYS[start-60:start+count+cs.HOLD]
    assets = tuple(rr.Asset(k, "fixture-"+k, group, dates[0], sessions.close(dates[0]), "invented roster") for k, group in zip(cs.NAMES, cs.GROUPS, strict=True))
    row = lambda k, i: rr.Bar(k, *(F(x, 100) for x in bars[k][i][1:5]), bars[k][i][5])
    return rr.Tape("capital-use", assets, tuple(rr.Day(d, tuple(row(k, 159+j) for k in cs.NAMES)) for j, d in enumerate(dates)))


def largest(policy, equity, cash, lots, s, issuer, sector, volume, high, low, off, most=None):
    """(shares, what stops one more). The limits of the corrected risk rules, each of which can be lifted by name."""
    caps, fee = [c*risk.BP*equity for c in policy.caps], lambda x: policy.fee(x, 2)
    value = lambda x: x.quantity*x.mark
    loss = sum((max(F(0), value(x)-x.quantity*x.stop)+(fee(value(x)) if x.pending else 0)+fee(x.quantity*x.stop) for x in lots), F(0))
    taken = sum(((fee(value(x))+value(x) if x.pending else 0)+fee(x.quantity*x.stop) for x in lots), F(0))
    shock = sum((value(x)*F(1, 5)+(fee(value(x)) if x.pending else 0)+fee(value(x)*F(4, 5)) for x in lots), F(0))
    gross, group = sum(map(value, lots), F(0)), sum((value(x) for x in lots if x.sector == sector), F(0))

    def wrong(q):
        v, st = q*high, q*s.stop
        mine = v-st+fee(v)+fee(st)
        tests = dict(trade=mine > caps[0]*policy.scale, aggregate=loss+mine > caps[1], issuer=v > caps[2], sector=group+v > caps[3], shock=shock+v*F(1, 5)+fee(v)+fee(v*F(4, 5)) > caps[7],
                     cash=taken+mine+st > cash, gross=gross+v > equity, liquidity=v > volume*10*risk.BP, reservation=most is not None and q > most)
        return [k for k, bad in tests.items() if bad and k not in off]

    a, b = 0, int(volume*10*risk.BP//high)+2
    while b-a > 1:
        mid = (a+b)//2
        a, b = (a, mid) if wrong(mid) else (mid, b)
    if a and "floor" not in off and a*(low-s.stop) < 3*(fee(low*a)+fee(s.stop*a)):
        return 0, ["floor"]
    return a, wrong(a+1)


def account(tape, policy, lifted=frozenset(), costs=1, capital=10000, allocate=None):
    """The single account of capital_engine.py for a fixed size rule, written again so that each limit can be lifted alone.

    {trades: {setup: (shares, net)}, net, use, at: {what happened at the opening: count}, bound: {limit: count}, sizes, days}
    `allocate` may put the setups of one evening in another order and lower their size. It cannot lift a limit. Without it the order is that of the frozen account.
    """
    rr.require(policy.method == "fixed", "Only the fixed size rule")
    assets, bars = rr.validate(tape)
    off = {x for k in lifted for x in MONEY.get(k, ())}
    free, anywhere = "loss pause" in lifted, "entry zone" in lifted
    circuit, cash = risk.Circuit.start(capital), F(capital)
    held, waiting, trades, at, bound, used, sizes, spans, planned, navs, refused = {}, [], {}, Counter(), Counter(), [], [], [], [], [F(capital)], {}
    for i in range(60, len(tape.days)):
        day, today = tape.days[i].day, bars[i]
        lots = lambda field: tuple(risk.Lot(assets[s.security].issuer, assets[s.security].sector, q, getattr(today[s.security], field), s.stop) for s, q, *_ in held.values())
        opening = lots("opening")
        worth = cash+sum((x.mark*x.quantity for x in opening), F(0))
        circuit = circuit.mark(policy, day, "open", worth)
        equity, budget, book = min(circuit.close, worth), cash, opening
        stopped = circuit.reasons() and not free or any(x.mark <= x.stop for x in opening)      # A held share beyond its stop first has to leave.
        for s, volume, limit in waiting:
            price, who = today[s.security].opening, assets[s.security]
            inside = s.stop < price < s.target if anywhere else s.low <= price <= s.high
            q = largest(policy, equity, budget, book, s, who.issuer, who.sector, volume, price, price, off, limit)[0] if limit and inside and not stopped else 0
            at["entered" if q else "no place in the account" if not limit else "refused at the opening" if inside else "opened below the zone" if price < s.low else "opened above the zone, and came into it later that day" if today[s.security].low <= s.high else "opened above the zone and stayed there"] += 1
            if limit:
                book += (risk.Lot(who.issuer, who.sector, limit, s.high, s.stop, True),)
            if q:
                fee = policy.fee(q*price, costs)
                cash -= q*price+fee
                held[s.key] = s, q, price, fee, i
                sizes.append(F(q*price, worth))
        used.append(F(sum((q*today[s.security].opening for s, q, *_ in held.values()), F(0)), worth))
        sold = F(0)
        for key, (s, q, entry, paid, first) in list(held.items()):
            end = rr.exit_at(s, today[s.security], i-first+1, policy.ambiguity)
            if end:
                fee = policy.fee(q*end[0], costs)
                sold += q*end[0]-fee
                trades[key] = q, q*(end[0]-entry)-paid-fee
                spans.append(i-first+1)
                del held[key]
        closing = lots("close")
        nav = cash+sold+sum((x.mark*x.quantity for x in closing), F(0))
        hits = nav <= circuit.close*(1-policy.caps[4]*risk.BP) or nav <= circuit.week*(1-policy.caps[5]*risk.BP)
        circuit = circuit.mark(policy, day, "close", nav)
        rr.require(nav > 0, "Nothing left")
        following = sessions.DAYS[sessions.DAYS.index(day)+1]
        paused = bool(circuit.locked or circuit.weekly and following.isocalendar()[:2] == day.isocalendar()[:2] or policy.carry_close and hits) and not free
        navs.append(nav)
        waiting, book = [], closing
        turn = [(s, rr.trailing(bars, i, assets[s.security], s, ()).volume, None) for s in sorted(tape.days[i].signals, key=lambda s: (s.decided, s.security, s.key))]
        if allocate and turn:
            # Supply only observed sessions and isolate the allocator's scratch data.
            room = dict(policy=policy, equity=nav, cash=cash, lots=closing,
                        held=[s.security for s, *_ in held.values()], assets=assets.copy(),
                        bars=[row.copy() for row in bars[:i+1]], i=i, off=off.copy())
            frozen = {s.key: (s, v) for s, v, _ in turn}
            chosen = list(allocate(room, [x[:2] for x in turn]))
            rr.require(sorted(x[0].key for x in chosen) == sorted(frozen), "An allocation keeps every setup")
            turn = []
            for s, v, cap in chosen:
                rr.require((s, v) == frozen[s.key], "An allocation cannot rewrite a setup or its volume")
                rr.require(cap is None or (type(cap) is int and cap >= 0), "Invalid share ceiling")
                turn.append((*frozen[s.key], cap))
        for s, volume, most in turn:
            who, q, why = assets[s.security], 0, ["pause"]
            if any(x.mark <= x.stop for x in book):
                why = ["open position beyond its stop"]
            elif any(x.issuer == who.issuer for x in book):
                why = ["company already held"]
            elif not paused:
                q, why = largest(policy, nav, cash, book, s, who.issuer, who.sector, volume, s.high, s.low, off, most)
            bound[why[0]] += 1
            waiting.append((s, volume, q))
            if not q:
                refused[s.key] = why[0]
            if q:
                planned.append(F(q*(s.high-s.stop), nav))
                book += (risk.Lot(who.issuer, who.sector, q, s.high, s.stop, True),)
        cash += sold
    rr.require(not held and cash-capital == sum((net for _, net in trades.values()), F(0)), "The trades do not explain the money")
    return dict(trades=trades, net=cash-capital, use=sum(used)/len(used), at=at, bound=bound, sizes=sizes, spans=spans, planned=planned, navs=navs, refused=refused, days=len(used))


def compare(without, with_rule):
    """What the rule avoided and missed. `later` = trades that only the account with the rule makes, and `resized` = the same trade with another size."""
    a, b = without["trades"], with_rule["trades"]
    out = split(a, b)
    rr.require(out["avoided"]-out["missed"]+out["added"] == with_rule["net"]-without["net"], "Unexplained difference")
    return dict(out, effect=with_rule["net"]-without["net"], skipped=len(a.keys()-b.keys()), later=len(b.keys()-a.keys()), resized=sum(a[k][0] != b[k][0] for k in a.keys() & b.keys()),
                losers=sum(a[k][1] <= 0 for k in a.keys()-b.keys()), winners=sum(a[k][1] > 0 for k in a.keys()-b.keys()))


def smaller(tape, policy, lifted, use, costs):
    """The account without the restriction, traded smaller until about as much money is in shares. Seven halvings of the size, so the match is close but not exact."""
    low, high, best = F(0), F(1), None
    for _ in range(7):
        scale = (low+high)/2
        got = account(tape, replace(policy, scale=scale), lifted, costs)
        best = got if best is None or abs(got["use"]-use) < abs(best["use"]-use) else best
        low, high = (scale, high) if got["use"] < use else (low, scale)
    return best


def one(job):
    seed, market, count, costs = job
    bars = cs.generated(count, seed, settle=True, market=market)
    table, policy = raw(bars, count), risk.revised("balanced", carry_close=True)
    normal, fates = signals(bars, table)
    base = account(normal, policy, costs=costs)
    show = lambda x: dict(use=float(x["use"]), net=float(x["net"]), trades=len(x["trades"]))
    out = {}
    for name in LIMITS:
        lifted = frozenset((name,))
        tape = signals(bars, table, lifted)[0] if name in ("price and turnover", "relative volume", "score and target", "market points", "occupied place") else normal
        got = account(tape, policy, lifted, costs)
        out[name] = {k: float(v) for k, v in compare(got, base).items()} | show(got) | dict(better=0.0, gap=0.0)
        if got["use"] > base["use"] and name not in ("risk of a trade", "cash"):               # Lifting these also lifts what a smaller size works through.
            small = smaller(tape, policy, lifted, base["use"], costs)
            out[name].update(better=float(base["net"]-small["net"]), gap=float(abs(small["use"]-base["use"])))
    ladder, lifted = [("as it is", show(base))], set()
    for name in LADDER:
        lifted.add(name)
        ladder.append((name, show(account(signals(bars, table, frozenset(lifted))[0], policy, frozenset(lifted), costs))))
    return seed, dict(limits=out, ladder=ladder, fates=fates, at=base["at"], bound=base["bound"], base=show(base), sizes=list(map(float, base["sizes"])), planned=list(map(float, base["planned"])), spans=base["spans"], days=base["days"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--seeds", type=int, choices=range(2, 41), default=6, metavar="2-40")
    parser.add_argument("--days", type=int, choices=range(20, 91), default=60, metavar="20-90")
    parser.add_argument("--costs", type=int, choices=(1, 2), default=1)
    a, found = parser.parse_args(argv), {}
    with ProcessPoolExecutor(8) as pool:
        for seed, row in pool.map(one, [(s, m, a.days, a.costs) for s in range(3, 3+a.seeds) for m in ("down", "neutral", "up")]):
            found.setdefault(seed, []).append(row)
    rows = [r for x in found.values() for r in x]
    total = lambda k: sum((r[k] for r in rows), Counter())
    mean = lambda f: (lambda x: (fmean(x), stdev(x)/len(x)**0.5))([fmean(map(f, x)) for x in found.values()])
    fates, sizes, spans = total("fates"), [x for r in rows for x in r["sizes"]], [x for r in rows for x in r["spans"]]
    n = sum(fates.values())
    print(f"AEGIS · generated prices · {a.seeds} seeds in three markets · {a.days} evenings · costs {a.costs}× · practice, no evidence of an edge\n")
    print(f"Of {n:,} shares looked at, one for each evening:")
    for k, v in fates.most_common():
        print(f"  {k:32} {v:6,} {v/n:7.2%}")
    print("At the next opening: "+", ".join(f"{k} {v}" for k, v in total("at").most_common()))
    print("What stopped one more share: "+", ".join(f"{k} {v}" for k, v in total("bound").most_common()))
    print(f"\nMoney in shares {mean(lambda r: r['base']['use'])[0]:.2%} = {len(sizes)/len(rows):.2f} entries x {fmean(sizes):.2%} of the account x {fmean(spans):.2f} days / {rows[0]['days']} days\nPlanned loss of a reservation: {fmean([x for r in rows for x in r['planned']]):.2%} of the account on average, where 0.50% is allowed\n")
    print("Each restriction lifted alone. USD per 10,000: what the restriction avoided and missed, and later trades it changed")
    print(f"{'restriction':20} {'use without':>11} {'avoided':>8} {'missed':>8} {'other':>8}   {'net effect':>15} {'better than smaller':>19} {'losers/winners skipped':>23} {'later':>6} {'resized':>8}")
    for name in LIMITS:
        g = lambda k: mean(lambda r: r["limits"][name][k])
        s = lambda k: sum(r["limits"][name][k] for r in rows)
        print(f"{name:20} {g('use')[0]:11.2%} {g('avoided')[0]:8.2f} {g('missed')[0]:8.2f} {g('added')[0]:+8.2f}   {g('effect')[0]:+7.2f} ± {g('effect')[1]:5.2f} {g('better')[0]:+10.2f} ± {g('better')[1]:5.2f} {s('losers'):12.0f}/{s('winners'):<10.0f} {s('later'):6.0f} {s('resized'):8.0f}")
    print("\nLifted one after another, only to see what would fill the account:")
    for k, name in enumerate(("as it is", *LADDER)):
        g = lambda key: mean(lambda r: r["ladder"][k][1][key])
        print(f"  {'and '+name if k else name:26} money in shares {g('use')[0]:7.2%} · trades {g('trades')[0]:5.1f} · net {g('net')[0]:+8.2f} ± {g('net')[1]:.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
