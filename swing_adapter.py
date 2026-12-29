"""The existing daily swing strategy, long and short, for the shadow journal. Invented prices only. It adds no rule of its own and sends no order.

What to trade, when to enter, when to exit and when to do nothing: every answer is saved before the next session opens.
"""
import argparse
from collections import Counter, defaultdict
from dataclasses import replace
from datetime import date, datetime, timedelta
from fractions import Fraction
from hashlib import sha256
import json
from math import exp
from pathlib import Path
import random
import sys
from tempfile import TemporaryDirectory

from aegis import Bar as Daily
import abstention
from backtest.execution import simulate
import pair_study
import payoffs
import peer_facts
from screening import saved_bars
import sessions
import shadow_journal as journal
import shadow_setup as setup
from swing.levels import cents
from swing.report import build_swing
from trade_ledger import candidate_id, price

HERE = Path(__file__).resolve().parent
RULES = json.loads((HERE/"swing_freeze.json").read_text())
EXPERIMENT, RULE, HOLD = "INVENTED-SWING", RULES["rule"], RULES["hold"]
CLOSES = 220                                                 # The market label needs this many SPY closes.
UNSEEN = {"manual_review", "excluded", "insufficient_history", "missing_benchmark"}


def calendar():
    return sha256(json.dumps([[str(d), sessions.close(d).isoformat()] for d in sessions.DAYS if str(d) < "2026-01-01"]).encode()).hexdigest()


def code():
    """The checksum of the frozen strategy and this adapter. A changed strategy file is another strategy and is refused."""
    for name, want in RULES["files"].items():
        if sha256((HERE/name).read_bytes()).hexdigest() != want:
            raise ValueError(f"{name} is not the frozen version. A changed strategy needs a new rule name and a new journal")
    if calendar() != RULES["calendar_to_2025"]:
        raise ValueError("The trading calendar is not the frozen one")
    return journal.digest_of([RULES, *(sha256((HERE/name).read_bytes()).hexdigest() for name in ("swing_adapter.py", "shadow_setup.py", "peer_facts.py"))])


def strategy(first):
    return dict(experiment=EXPERIMENT, rule=RULE, adapter="swing_adapter", code=code(), score_version=RULES["score_version"],
                universe="Every share in the saved daily record", hold=HOLD, first=str(first))


def usd(value):
    return f"{value//100}.{value%100:02d}"


def gather(book, day, record, closes, changes=None, sectors=None):
    """Everything one decision may know. `closes` = {available, rows: [[day, cents]]} for SPY. `book` is the journal.

    `sectors` = {source, covers, available, labels, closes}, see `peer_facts.facts`. They change no decision. A share without one is saved as unknown.
    """
    return dict(dict(sectors=sectors) if sectors else {}, session=str(day), record=record, closes=closes, changes=changes or {}, earlier=earlier([r["event"] for r in book.records()], str(day)))


def earlier(history, day):
    """Plans of the last sessions that may still be running, exactly as they were frozen."""
    recent = {str(d) for d in sessions.DAYS[sessions.DAYS.index(date.fromisoformat(day))-HOLD:sessions.DAYS.index(date.fromisoformat(day))]}
    return [p for e in history if e["kind"] == "session" and e["session"] in recent for p in e["plans"]]


def _running(plan, bars, day):
    """Is this earlier plan still open after today's close? A data break keeps the place until its last possible exit, as in the backtest."""
    p = setup.Plan(**plan)
    seen = [d for d in p.days() if str(d) <= day]
    if len(seen) == p.hold:
        return False
    known = {(p.security_id, b[0]): setup.Bar(p.security_id, b[0], *(usd(x) for x in b[1:5]), "0") for b in bars if plan["session"] < b[0] <= day}
    why, _ = setup._result(replace(p, hold=len(seen)), known, "")
    return why in ("time exit", "missing session", "gap review", "corporate action")


def _label(closes, spy, day):
    rows, i = closes["rows"], sessions.DAYS.index(date.fromisoformat(day))+1
    if [d for d, _ in rows] != [str(d) for d in sessions.DAYS[i-CLOSES:i]]:
        raise ValueError(f"The market label needs the last {CLOSES} SPY closes without a gap")
    known = dict(rows)
    if any(known.get(b[0], b[4]) != b[4] for b in spy):
        raise ValueError("Two sources disagree about a SPY close")
    return pair_study.regime([c for _, c in rows])


def usable(record):
    """The same record, with a reason in `errors` for every share whose saved prices cannot be read. One bad row must not stop the others. The journal keeps the rows as they came."""
    errors = dict(record["errors"])
    for name in record["symbols"]:
        if name not in errors:
            try:
                saved_bars(record, name, sessions.LAST)
            except (KeyError, ValueError, TypeError, OverflowError) as why:
                errors[name] = f"unusable prices: {why}"[:120]
    return dict(record, errors=errors)


def adapter(facts, now):
    """The journal calls this with facts from before the next open. It gives one verdict for every share."""
    day, record, closes = facts["session"], facts["record"], facts["closes"]
    if any(b[0] > day for bars in record["bars"].values() for b in bars):
        raise ValueError("The record holds a later session")
    record = usable(record)
    found = {side: build_swing(1, record, now, date.fromisoformat(day), min_rr=RULES["min_rr"], direction=side) for side in ("long", "short")}
    docs = {side: {r["symbol"]: r for r in doc["rows"]} for side, doc in found.items()}
    spy, universe = found["long"]["regime"], sorted(record["symbols"])
    label = _label(closes, record["bars"].get("SPY", []), day)
    if now < (final := sessions.volume_final(date.fromisoformat(day))) or datetime.fromisoformat(record["started"]) < final:
        raise ValueError(f"The volume of {day} is final from {final.isoformat()}. The screen needs it, so nothing can be decided before")
    busy = {}
    for plan in facts["earlier"]:
        if plan["action"] in ("enter", "abstain") and _running(plan, record["bars"].get(plan["security_id"], []), day):
            busy.setdefault(plan["security_id"], {})[plan["action"]] = plan["session"]
    plans, passed = [], {}
    for name in universe:
        rows = {side: docs[side][name] for side in docs}
        states = {r["state"] for r in rows.values()}
        ranked = [side for side, r in rows.items() if r["state"] == "ranked"]
        if not ranked:
            kind = journal.UNKNOWN if states & UNSEEN else journal.INELIGIBLE if "filtered" in states else journal.NO_SETUP
            passed[name] = [kind, "; ".join(dict.fromkeys(f"{side.capitalize()}: {', '.join(r['reasons'])}" if kind == journal.NO_SETUP else ", ".join(r["reasons"]) for side, r in rows.items()))[:500]]
            continue
        if len(ranked) > 1:
            raise ValueError(f"{name} has a long and a short setup on one day")
        side, r = ranked[0], rows[ranked[0]]
        levels, entry = r["levels"], r["entry"]
        if levels["setup"] in RULES["parked"]:
            passed[name] = [journal.INELIGIBLE, "Breakout setup. Breakouts are parked"]
            continue
        if entry["group"] == "invalidated":
            passed[name] = [journal.NO_SETUP, "The close is already beyond the invalidation"]
            continue
        failed = [text for wrong, text in ((r["score"] < RULES["min_score"], f"Score below {RULES['min_score']}"), (not entry["passes_min_rr"], f"Target 1 below {RULES['min_rr']}R")) if wrong]
        held = busy.get(name, {})
        if "enter" in held:
            passed[name] = [journal.INELIGIBLE, f"Already in a trade from the signal of {held['enter']}"]
            continue
        if failed and "abstain" in held:                      # Otherwise one missed move would count once for every day it lasts.
            passed[name] = [journal.INELIGIBLE, f"The skipped setup of {held['abstain']} is still running"]
            continue
        parts = ", ".join(f"{k.replace('_', ' ')} {v['points']}/{v['maximum']}" for k, v in r["components"].items())
        plans.append(setup.Plan(EXPERIMENT, RULE, name, day, sessions.close(date.fromisoformat(day)).isoformat(), now.isoformat(), side,
                                "abstain" if failed else "enter", " and ".join(failed) or "Passed every rule", label, r["score"], RULES["score_version"],
                                usd(cents(levels["invalidation"])), usd(cents(levels["target1"])), HOLD, usd(cents(levels["entry_low"])), usd(cents(levels["entry_high"])), usd(cents(levels["close"])),
                                f"{levels['setup'].replace('_', ' ')} · {parts} · SPY {spy} · target 2 at {levels['target2']:.2f} is not used"))
    known = [dict(source="Daily bars, invented", covers=day, available=record["started"], sha256=journal.digest_of(record)),
             dict(source="SPY closes, invented", covers=day, available=closes["available"], sha256=journal.digest_of(closes))]
    made = dict(session=day, available=known, universe=universe, changes=facts["changes"], regime=label, plans=plans, passed=passed)
    if s := facts.get("sectors"):
        known.append(dict(source=s["source"], covers=s["covers"], available=s["available"], sha256=journal.digest_of(s)))
        made["peers"] = dict(source=s["source"], labels=peer_facts.facts(s, day, {name: record["bars"].get(name, []) for name in universe}, closes["rows"]))
    return made


def held(record, plans, borrow=pair_study.BORROW):
    """The bars that settle these plans. A short pays `borrow` a year on each earlier close, for every calendar day it is held. That is an assumption."""
    out = []
    for p in plans:
        rows, before = {b[0]: b for b in record["bars"].get(p.security_id, [])}, None
        for d in p.days():
            if (b := rows.get(str(d))) is None:
                before = None
                continue
            carry = Fraction(before[4], 100)*Fraction(str(borrow))*(d-date.fromisoformat(before[0])).days/365 if p.side == "short" and before else 0
            out.append(setup.Bar(p.security_id, b[0], *(usd(x) for x in b[1:5]), setup._usd(carry) if carry else "0"))
            before = b
    return out


def verify(book):
    """Everything the journal checks, and that each decision knew the true earlier plans."""
    result = book.verify(adapter, code())
    history, inputs = [], book._inputs() if result["records"] else {}
    for r in book.records():
        e = r["event"]
        if e["kind"] == "session" and inputs[e["facts"]]["earlier"] != earlier(history, e["session"]):
            raise ValueError(f"The decision of {e['session']} was given other earlier plans than the journal holds")
        history.append(e)
    return result


def reconcile(book):
    """Every settled plan again through the existing backtest, and each trade's costs split into their parts, in USD per share."""
    inputs, rows, counts = book._inputs(), [], Counter()
    history = [r["event"] for r in book.records()]
    costs = history[0]["costs"]
    fee = Fraction(str(costs["spread_bps"]))/2+Fraction(str(costs["slippage_bps"]))
    if fee.denominator != 1:
        raise ValueError("The existing backtest needs whole basis points")
    for e in history:
        if e["kind"] != "results":
            continue
        plans = next(x["plans"] for x in history if x["kind"] == "session" and x["session"] == e["session"])
        bars = defaultdict(dict)
        for b in inputs[e["inputs"]]["bars"]:
            d = date.fromisoformat(b["day"])
            bars[b["security_id"]][d] = Daily(d, *(cents(b[k]) for k in ("opening", "high", "low", "close")), 1)
        for p in (setup.Plan(**x) for x in plans):
            got = (e["entered"] | e["hypothetical"]).get(candidate_id(p.decision()))
            if got is None:
                continue
            levels = dict(entry_low=cents(p.entry_low), entry_high=cents(p.entry_high), invalidation=cents(p.stop), target1=cents(p.target), direction=p.side)
            risk = levels["invalidation"]-levels["entry_low"] if p.side == "short" else levels["entry_high"]-levels["invalidation"]
            signal = Daily(date.fromisoformat(p.session), *[cents(p.close)]*4, 1)
            old, _ = simulate(levels, signal, p.days(), bars[p.security_id], p.hold, int(fee))
            if got["result"] == "unknown" and old["ambiguous"]:      # It assumes the stop came first. Here that stays unknown, and the stop is one of the two limits.
                counts["both levels touched"] += 1
                ok = cents(got["entry"]) == cents(old["entry"]) and cents(old["exit"]) in (cents(got["exit_low"]), cents(got["exit_high"]))
            elif got["result"] == "unknown":
                counts["unknown in both"] += 1
                ok = old["outcome"] == "unavailable" or got["reason"].startswith("Corporate action")
            elif got["result"] == "no_entry":
                counts["not entered in both"] += 1
                ok = old["outcome"] == "no_entry"
            else:
                counts["same trade"] += 1
                a, b, carry = (price(got[k], k, zero=True) for k in ("entry", "exit", "carry"))
                gross, sign = (b-a)*(1 if p.side == "long" else -1), (a+b)/10000
                spread, slip = sign*Fraction(str(costs["spread_bps"]))/2, sign*Fraction(str(costs["slippage_bps"]))
                net = gross-spread-slip-carry
                ok = (old["gross_r"]*risk/100, old["net_r"]*risk/100, str(sessions.close(date.fromisoformat(old["exit_day"])).date())) == (gross, gross-spread-slip, got["exited"][:10]) \
                    and abstention._net(p.side, got, costs, "baseline") == 10000*net/a
                rows.append(dict(session=p.session, share=p.security_id, side=p.side, action=p.action, entry=got["entry"], exit=got["exit"], gross=gross, spread=spread, slippage=slip, carry=carry, net=net))
            if not ok:
                raise ValueError(f"The journal and the existing backtest disagree about {p.security_id} of {p.session}")
    return dict(counts=dict(counts), rows=rows, totals={k: sum((r[k] for r in rows), Fraction()) for k in ("gross", "spread", "slippage", "carry", "net")})


def sacrifices(book):
    """For each reason to skip: losses avoided against profits given up, in net bp. Every profitable skipped trade is listed."""
    ledger, _ = book.ledger()
    costs, shadows = book.records()[0]["event"]["costs"], ledger.shadows()
    out = defaultdict(lambda: dict(skipped=0, avoided=0, avoided_bp=Fraction(), given_up=0, given_up_bp=Fraction(), flat=0, no_entry=0, unknown=0, winners=[]))
    crossed, taken = 0, [r["decision"] for r in ledger.rows() if r["decision"]["action"] == "enter"]
    for r in ledger.rows():
        d, o = r["decision"], shadows.get(r["id"])
        if d["action"] != "abstain":
            continue
        g = out[d["side"], d["reason"]]
        g["skipped"] += 1
        if o["result"] != "traded":
            g[o["result"]] += 1
            continue
        until = o["exited"][:10]
        crossed += any(t["security_id"] == d["security_id"] and d["session"] < t["session"] < until for t in taken)
        net = abstention._net(d["side"], o, costs, "baseline")
        g["avoided" if net < 0 else "given_up" if net > 0 else "flat"] += 1
        if net < 0:
            g["avoided_bp"] -= net
        elif net > 0:
            g["given_up_bp"] += net
            g["winners"].append(dict(session=d["session"], share=d["security_id"], side=d["side"], score=d["score"], net_bp=net))
    for g in out.values():
        g["winners"].sort(key=lambda w: (-w["net_bp"], w["session"]))
        g["benefit_bp"] = g["avoided_bp"]-g["given_up_bp"]
        g["verdict"] = "incomplete, some results are unknown" if g["unknown"] else "description only"
    # Without the filter such an entry would have been blocked, because the skipped trade would still be open.
    return dict(reasons=dict(sorted(out.items())), entered_while_a_skip_was_open=crossed)


def invented(seed, first, count):
    """Ten shares on an invented market, with conditions that last about 25 sessions. No price is real, and no edge is built in."""
    rng, i = random.Random(seed), sessions.DAYS.index(date.fromisoformat(first))
    days, names = sessions.DAYS[i-CLOSES-1:i+count+HOLD+1], ("AAPL", "AMD", "CLF", "IWM", "JPM", "LMT", "NVDA", "QQQ", "SOFI", "SPY")
    drift, market = 0.0, []
    for _ in days:
        drift = rng.gauss(0, 0.003) if rng.random() < 0.04 else drift
        market.append((drift, rng.gauss(0, 0.008)))
    bars = {}
    for name in names:
        last, rows = rng.uniform(40, 160)*100, []
        for d, (slow, quick) in zip(days, market):
            own = 0.0 if name == "SPY" else 1.0
            opening = last*exp(rng.gauss(0, 0.004)*(1+own))
            close = opening*exp(slow+quick+own*rng.gauss(0, 0.013))
            high, low = max(opening, close)*exp(abs(rng.gauss(0, 0.005))), min(opening, close)*exp(-abs(rng.gauss(0, 0.005)))
            o, h, l, c = (round(x) for x in (opening, high, low, close))
            rows.append([str(d), o, max(o, h, c), min(o, l, c), c, int(3_000_000*exp(rng.gauss(0, 0.5)))])
            last = c
        bars[name] = rows
    return bars


def snapshot(bars, day, started, since="", count=100):
    """What a daily download just after this close would hold."""
    return dict(schema=1, source="market-history", started=started.isoformat(), symbols=sorted(bars), bars={k: [b for b in v if since <= b[0] <= str(day)][-count:] for k, v in bars.items()}, errors={})


def rehearse(folder, seed=1, first="2025-02-03", count=60, bars=None, since="", labels=None):
    """An invented stretch from start to last result: decide after each close, settle once the last bar is final. `labels` = {share: sector}."""
    bars, clock, base = bars or invented(seed, first, count), [None], Path(folder).resolve()
    book = journal.Journal(base/"journal", base/"another-drive", lambda: clock[0])
    i = sessions.DAYS.index(date.fromisoformat(first))
    clock[0] = sessions.close(sessions.DAYS[i])-timedelta(hours=1)
    book.start(strategy(first))
    waiting = []
    for n, day in enumerate(sessions.DAYS[i:i+count+HOLD]):
        ready = sessions.volume_final(day)                   # The relative volume decides, and it grows until then.
        record = snapshot(bars, day, ready, since)
        clock[0] = ready+timedelta(minutes=5)
        if n < count:
            closes = dict(available=ready.isoformat(), rows=[[b[0], b[4]] for b in bars["SPY"] if b[0] <= str(day)][-CLOSES:])
            peers = labels and dict(source="Sectors and closes, invented", covers=str(day), available=ready.isoformat(), labels=labels, closes={k: [[b[0], b[4]] for b in v if b[0] <= str(day)][-CLOSES:] for k, v in bars.items()})
            book.decide(gather(book, day, record, closes, sectors=peers), adapter)
            if plans := [setup.Plan(**p) for p in book.records()[-1]["event"]["plans"]]:
                waiting.append((day, plans))
        clock[0] += timedelta(minutes=5)
        while waiting and journal.ready(waiting[0][1]) <= clock[0]:
            old, plans = waiting.pop(0)
            book.settle(old, held(record, plans), actions=[], evidence=dict(source="Daily bars, invented", available=ready.isoformat()))
    return book


def page(event):
    """One session in the order of our four questions."""
    enter, skip = ([p for p in event["plans"] if p["action"] == a] for a in ("enter", "abstain"))
    yield f"{event['session']} · market {event['regime']} · {len(event['universe'])} shares"
    for p in enter:
        yield f"  1 Trade    {p['side'].upper()} {p['security_id']} · score {p['score']} of 100 · {p['note']}"
        yield f"  2 Enter    At the next open, only from {p['entry_low']} to {p['entry_high']}. Otherwise no trade"
        yield f"  3 Exit     {p['target']} target · {p['stop']} stop · or the close of session {p['hold']}"
    for p in skip:
        yield f"  4 Nothing  {p['side']} {p['security_id']} · {p['reason']} · score {p['score']} · followed as hypothetical"
    others = Counter(v[0] for v in event["passed"].values())
    yield "  4 Nothing  "+(" · ".join(f"{k} {n}" for k, n in sorted(others.items())) or "none left")+("" if enter else " · NO TRADE TODAY")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--demo", action="store_true", required=True, help="Invented prices in a temporary folder")
    parser.parse_args(argv)
    with TemporaryDirectory() as folder:
        book = rehearse(folder)
        events, checked, costs, doc, lost = [r["event"] for r in book.records()], verify(book), reconcile(book), book.report(), sacrifices(book)
    done = [e for e in events if e["kind"] == "session"]
    print("AEGIS · Daily swing, long and short · INVENTED PRICES · no edge is built in, so these results mean nothing\n")
    entered = lambda e: {p["side"] for p in e["plans"] if p["action"] == "enter"}
    for test in (lambda e: "long" in entered(e), lambda e: "short" in entered(e), lambda e: e["plans"] and not entered(e), lambda e: not e["plans"]):
        if found := next((e for e in done if test(e)), None):
            done.remove(found)
            print("\n".join(page(found))+"\n")
    c = doc["counts"]
    print(f"{c['sessions']} sessions · {c['empty']} without a candidate · "+" · ".join(f"{k} {n}" for k, n in sorted(c["verdicts"].items())))
    print("\nWhat each reason to skip cost and saved, net bp, hypothetical")
    for (side, why), g in lost["reasons"].items():
        print(f"  {side:5} {why} · {g['skipped']} skipped · avoided {g['avoided']} losses, {float(g['avoided_bp']):.0f} bp · gave up {g['given_up']} profits, {float(g['given_up_bp']):.0f} bp · not entered {g['no_entry']} · unknown {g['unknown']}")
    t = costs["totals"]
    print(f"\n{len(costs['rows'])} trades, entered and hypothetical, per share in USD: gross {float(t['gross']):+.2f} − spread {float(t['spread']):.2f} − slippage {float(t['slippage']):.2f} − borrowing {float(t['carry']):.2f} = net {float(t['net']):+.2f}")
    print("Same as the existing backtest: "+" · ".join(f"{k} {n}" for k, n in sorted(costs["counts"].items())))
    print(f"{checked['records']} records repeated, {checked['repeated']} decisions made again by the frozen strategy · {doc['probability']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
