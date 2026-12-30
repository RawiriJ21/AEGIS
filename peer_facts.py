"""What a fair comparison between shares needs: sector and usual market reaction, frozen before any result, and one length for every trade. Invented data.

It prepares rows and compares nothing. The comparison itself failed its later checks and is not switched on. See PEER_FACTS.md.
"""
from collections import Counter
from datetime import date
from fractions import Fraction
from math import isfinite

import exit_attribution
import payoffs
import sessions
import shadow_audit
import shadow_setup as setup
from trade_ledger import candidate_id, price

ENOUGH, JUMP = 120, Fraction(1, 4)                           # Shared daily moves for a reaction, and the move that asks for a check, as everywhere else.
NOBODY = {"unknown", "none", "other", "n/a", "na", "-", "?"}


def reaction(own, closes):
    """How much a share usually moves when SPY moves 1, from daily closes known before the decision. None when that cannot be said.

    Both are [[day, close]], of the share and of SPY. A move of 25% may be a split, so then nothing is said.
    """
    own, market = {str(d): c for d, c in own}, [(str(d), c) for d, c in closes]
    moves = [(own[d]/own[e]-1, c/b-1) for (e, b), (d, c) in zip(market, market[1:]) if d in own and e in own]
    if len(moves) < ENOUGH or any(abs(a) >= JUMP for a, _ in moves):
        return None
    x, y = sum(m for _, m in moves)/len(moves), sum(a for a, _ in moves)/len(moves)
    spread = sum((m-x)**2 for _, m in moves)
    return round(sum((m-x)*(a-y) for a, m in moves)/spread, 4) if spread else None


def facts(given, day, bars, spy):
    """The labels for one decision. `given` = {source, covers, available, labels: {share: sector}, closes: {share: [[day, close]]}}.

    The strategy sees 100 days, which is too short for a reaction, so the closes come apart from it. Where both show one day they must agree.
    """
    if any(d > day for rows in given["closes"].values() for d, _ in rows):
        raise ValueError("The closes for the market reaction hold a later session")
    out = {}
    for share, seen in bars.items():
        rows, same = given["closes"].get(share, []), {b[0]: b[4] for b in seen}
        out[share] = [given["labels"].get(share), reaction(rows, spy) if all(same.get(d, c) == c for d, c in rows) else None]
    return out


def check(peers, universe, sources):
    """The facts as they may be saved: `source` is one of the inputs of that decision, and every share has [sector or None, reaction or None]."""
    if not isinstance(peers, dict) or set(peers) != {"source", "labels"} or peers["source"] not in sources:
        raise ValueError("Peers need labels and a source that is one of the inputs")
    labels, spelled = peers["labels"], {}
    if not isinstance(labels, dict) or set(labels) != set(universe):
        raise ValueError("Peers need a label for every share of the universe, and for no other")
    for share, x in labels.items():
        if not isinstance(x, list) or len(x) != 2:
            raise ValueError(f"{share}: expected [sector or None, reaction or None]")
        sector, beta = x
        if sector is not None:
            if not isinstance(sector, str) or sector != " ".join(sector.split()) or not sector or not sector.isprintable() or len(sector) > 60 or sector.casefold() in NOBODY:
                raise ValueError(f"{share}: expected the name of a sector, or None when it is unknown")
            if spelled.setdefault(sector.casefold(), sector) != sector:
                raise ValueError(f"The same sector is spelled in two ways: {sector} and {spelled[sector.casefold()]}")
        if beta is not None and (type(beta) is not float or not isfinite(beta) or abs(beta) > 5):
            raise ValueError(f"{share}: expected a market reaction between -5 and 5, or None")
    return peers


def whole(plan, outcome, path, actions, released):
    """Net bp from the same entry to the last planned close, whatever the stop and the target did. None when it is not known.

    A trade that ends early is in the market for a shorter time. When the market drifts, that alone would move the comparison.
    """
    if "entry" not in outcome or any(str(d) not in path for d in plan.days()) or exit_attribution._control_gap(plan, plan.days()[0], path, actions, released):
        return None
    carry = sum(price(path[str(d)].carry, "carry", zero=True) for d in plan.days())
    gross, cost = exit_attribution._case(plan.side, price(outcome["entry"], "entry"), price(path[str(plan.days()[-1])].close, "close"), carry, payoffs.CASES["baseline"])
    return gross-cost


def rows(book, market):
    """(rows for a comparison, what was left out and why). `market` = {day: (SPY open, SPY close)} as text, for every day of a trade.

    `result` is the full length of the trade minus the share's own reaction times the market over exactly that time. None means unknown.
    """
    history = [r["event"] for r in book.records()]
    if not history or history[0]["costs"] != payoffs.COSTS:
        raise ValueError("The journal is empty, or the costs changed since its start")
    book.verify()
    found, last = shadow_audit.latest(book), book.through()
    first, known, out, left = sessions.DAYS.index(date.fromisoformat(history[0]["strategy"]["first"])), {}, [], Counter()
    counted, _ = book.releases()
    for e in history:
        if e["kind"] == "results":
            known.update(e["entered"] | e["hypothetical"])
    for e in history:
        if e["kind"] != "session":
            continue
        if last is None or e["session"] > last:
            left["still waiting"] += len(e["plans"])
            continue
        labels = e.get("peers", {}).get("labels", {})
        given = found.get(e["session"], dict(bars=[], actions=[]))
        actions, released = {tuple(a) for a in given["actions"]}, {(x["security_id"], x["day"]) for x in counted if x["session"] == e["session"]}
        for p in (setup.Plan(**x) for x in e["plans"]):
            sector, beta = labels.get(p.security_id, (None, None))
            outcome = known.get(candidate_id(p.decision()))
            if p.action == "capacity":
                left["no place"] += 1
            elif outcome["result"] == "no_entry":            # As with the results: never a zero.
                left["not entered"] += 1
            elif sector is None or beta is None:
                left["no sector" if sector is None else "no market reaction"] += 1
            else:
                net = whole(p, outcome, {b["day"]: setup.Bar(**b) for b in given["bars"] if b["security_id"] == p.security_id}, actions, released)
                if net is not None:
                    days = [str(d) for d in (p.days()[0], p.days()[-1])]
                    if any(d not in market for d in days):
                        raise ValueError(f"The market from {days[0]} to {days[1]} is missing")
                    move = price(market[days[1]][1], "market close")/price(market[days[0]][0], "market open")-1
                    net -= (1 if p.side == "long" else -1)*Fraction(str(beta))*10000*move
                out.append(dict(day=sessions.DAYS.index(date.fromisoformat(e["session"]))-first, side=p.side, sector=sector, share=p.security_id, score=p.score, taken=p.action == "enter", result=None if net is None else float(net)))
    return out, dict(left)
