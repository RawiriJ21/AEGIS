"""Why was a trade made, not made, or impossible? One main reason, every other reason, and what each refusal cost. Offline and invented data only.

It reads decisions that were made elsewhere. It changes no decision, no limit and no size.
"""
import argparse
from dataclasses import dataclass
from fractions import Fraction as F
import sys

import adaptive_risk as risk
import capital_recovery as cr
import risk_rehearsal as rr
import sessions
from study_output import aligned

# What comes first is the main reason. Without a trade at the opening nothing was refused. A check that could not be made comes before any limit.
KINDS = dict(market="No purchase was possible", unavailable="A required check could not be made", account="The account itself has an open question", pause="Losses paused new purchases",
             company="The company is already held or at its limit", limit="A limit left no whole share", cost="Too small for its costs")
KNOWN = {"opening outside the zone": "market", "halted": "market", "no longer listed": "market",
         "unknown liquidity": "unavailable", "no single company and sector": "unavailable", "no complete history": "unavailable", "withheld at the opening": "unavailable",
         "unresolved stop": "account", "another possible history": "account", "daily": "pause", "weekly": "pause", "drawdown": "pause", "issuer already held": "company", "issuer": "company",
         "trade": "limit", "aggregate": "limit", "sector": "limit", "shock": "limit", "cash": "limit", "gross": "limit", "liquidity": "limit", "prior reservation": "limit",
         "trade budget below one share": "limit", "refused again at the opening": "limit", "stop too close to costs": "cost"}
REQUIRED = ("price", "volume", "company", "sector", "notices", "account")
STATES = dict(waiting="Its opening is still to come", unfilled="No purchase was possible. An observation, never a result", skipped="Could have been bought and was refused", open="Bought and still held", realised="Bought and sold")


@dataclass(frozen=True)
class Flag:
    kind: str
    text: str

    def __post_init__(self):
        if self.kind not in KINDS or type(self.text) is not str or not self.text.strip():
            raise ValueError("A reason needs a kind and words")


def flags(*reasons, kind=None):
    """Every reason once, the main one first. Words without a known kind are refused, so nothing is filed under the wrong one."""
    found = []
    for text in reasons:
        if type(text) is not Flag:
            if kind is None and text not in KNOWN:
                raise ValueError("No kind is known for the reason "+repr(text))
            text = Flag(kind or KNOWN[text], text)
        if text.text in KNOWN and text.kind != KNOWN[text.text]:
            raise ValueError("A known reason cannot change its kind")
        if text not in found:
            found.append(text)
    order = list(KNOWN)
    return tuple(sorted(found, key=lambda f: (list(KINDS).index(f.kind), order.index(f.text) if f.text in KNOWN else -1, f.text)))


# Before a purchase

def guarded(policy, book, setup, checks, **more):
    """adaptive_risk.reserve, but nothing new is bought while a required check is missing. The book, its value and its corrections are not touched.

    checks = {name: "passed", "failed" or "unavailable"} for every name in REQUIRED. A name that is left out counts as unavailable.
    """
    if set(checks)-set(REQUIRED) or not all(v in ("passed", "failed", "unavailable") for v in checks.values()):
        raise ValueError("Unknown check or answer")
    missing = [Flag("unavailable" if (v := checks.get(k, "unavailable")) == "unavailable" else "account", f"{k} check {v}") for k in REQUIRED if checks.get(k) != "passed"]
    if missing and (not setup or {"company", "sector"} & {k for k in REQUIRED if checks.get(k) != "passed"}):
        return dict(state="blocked", shares=0, reasons=flags(*missing)), book      # The limits need both, so they are not calculated either.
    plan, after = risk.reserve(policy, book, setup, **more)
    if missing:
        return dict(plan, state="blocked", shares=0, planned=F(0), after=plan["before"], reasons=flags(*missing, *(() if plan["shares"] else plan["reasons"]))), book
    return dict(plan, reasons=flags(*plan["reasons"])), after


def companies(policy, equity, lots):
    """{company: (USD, above its limit?)} with every share class together. Above can happen after a correction or a price rise. It sells nothing."""
    held = {}
    for x in lots:
        name = risk.canonical(x.issuer)
        held[name] = held.get(name, F(0))+x.quantity*x.mark
    return {k: (v, v > policy.caps[2]*risk.BP*equity) for k, v in sorted(held.items())}


# What happened to each plan

def follow(policy, signal, opening, path, costs):
    """The result of one share for each unit of planned risk, bought at `opening`. `path` = the session of the purchase and those after it, or None for a gap."""
    if policy.minimum:
        raise ValueError("With a minimum commission the result depends on the size")
    fee = lambda value: policy.fee(value, costs)
    planned = signal.high-signal.stop+policy.fee(signal.high, 2)+policy.fee(signal.stop, 2)
    for age, bar in enumerate(path[:signal.hold], 1):
        if bar is None:
            return None, "a price is missing before the exit"
        try:
            end = rr.exit_at(signal, bar, age, policy.ambiguity)
        except ValueError:
            return None, "stop and target were both touched"
        if end:
            return (end[0]-opening-fee(opening)-fee(end[0]))/planned, end[1]
    return None, "not finished yet"


def observe(signal, opening, path):
    """How far the price moved from that opening to the close of the last planned session. Nobody could buy there under the rules, so this is no return."""
    path = path[:signal.hold]
    if any(b is None for b in path):
        return None, "gap"
    return (path[-1].close/opening-1, "observed") if len(path) == signal.hold else (None, "not finished yet")


def _row(policy, costs, signal, day, session, status, reasons, opening, path, shares=0, net=None, limited=()):
    """status = entered, or anything else for no purchase."""
    row = dict(key=signal.key, security=signal.security, decided=day, session=session, regime=signal.regime, state="waiting", primary=None, flags=(), limited_by=limited,
               opening=opening, shares=shares, net=net, net_r=None, seen=None, note=None)
    if status == "waiting":
        return dict(row, flags=flags(*reasons), primary=flags(*reasons)[0] if reasons else None)
    if status == "entered":
        return dict(row, state="open" if net is None else "realised")
    inside = opening is not None and signal.low <= opening <= signal.high
    if opening is None and not any(f.kind == "market" for f in flags(*reasons)):
        found = flags(*reasons) or flags("withheld at the opening")
        return dict(row, state="skipped", flags=found, primary=found[0], note="no price at that opening")
    if opening is not None and not inside:
        reasons = [*reasons, "opening outside the zone"]
    found = flags(*reasons)
    if not found:
        raise ValueError("No reason for "+signal.key)
    row.update(flags=found, primary=found[0])
    if found[0].kind == "market":
        seen, note = observe(signal, opening, path) if opening is not None else (None, "no opening")
        return dict(row, state="unfilled", seen=seen, note=note)
    result, note = follow(policy, signal, opening, path, costs)
    return dict(row, state="skipped", net_r=result, note=note)


def from_replay(tape, policy, account):
    """One row for each plan of risk_rehearsal.replay."""
    bars, rows, costs = [{b.security: b for b in d.bars} for d in tape.days], [], account["costs"]
    for i, day in enumerate(tape.days):
        for s in day.signals:
            d, plan = account["decisions"][s.key], account["decisions"][s.key]["plan"]
            path = [b.get(s.security) for b in bars[i+1:i+1+s.hold]]
            done = account["outcomes"].get(s.key)
            reasons = plan["reasons"] if not plan["shares"] else d["recheck"]["reasons"] if "recheck" in d and not d["recheck"]["shares"] else ()
            if d["status"] == "no entry":
                reasons = plan["reasons"] if not plan["shares"] else ()
            rows.append(_row(policy, costs, s, day.day, tape.days[i+1].day, "entered" if d["quantity"] else "refused", reasons, path[0].opening, path, d["quantity"], done and done["net"],
                             plan["reasons"] if plan["shares"] else ()))
    return rows


def from_account(account):
    """One row for each long plan of a practice account. The reasons stay as they were saved. Prices and results are the newest ones that this account knows."""
    a, rows = account, []
    evenings = [e for e in a.events if e["kind"] == "evening"]
    if not evenings:
        return rows
    view, last = cr.View(a.evidence, a.moment, a.last, a.names), a.last
    settled = {o["key"]: o for e in evenings for o in e["openings"]}
    worlds = a.state(view, last)
    outcomes = [{o["key"]: o for o in w.outcomes} for w in worlds]
    for e in evenings:
        for r in e["rows"]:
            if r["action"] != "enter" or r["side"] != "long":
                continue
            s = rr.Signal(r["key"], r["security"], r["decided"], r["low"], r["high"], r["stop"], r["target"], r["hold"], r["score"], r["regime"])
            session, o = cr.after(e["session"]), settled.get(r["key"])
            reasons, limited = [], ()
            if "withheld" in r:
                reasons = [x if x in KNOWN else Flag("unavailable", x) for x in r["withheld"]]
            elif r["instruction"] != "reserve":
                reasons = list(dict.fromkeys(x for d in r["decisions"] for x in d["reasons"]))
            else:
                limited = r["decisions"][0]["reasons"]
            if session > last or (r["instruction"] == "reserve" and o is None):
                rows.append(_row(a.policy, a.costs, s, e["session"], session, "waiting", reasons, None, (), limited=limited))
                continue
            if o and o["shares"]:
                known = [x.get(s.key) for x in outcomes]
                net = known[0]["net"] if all(known) and len({k["net"] for k in known}) == 1 else None
                rows.append(_row(a.policy, a.costs, s, e["session"], session, "entered", (), o["opening"], (), o["shares"], net, limited))
                continue
            status, problem = o["status"] if o else None, view.problem(s.security, session)
            if status in ("halted", "no longer listed") or problem in ("halted", "no longer listed"):
                reasons.append(status if status in KNOWN else problem)
            elif status == "withheld":
                reasons.append("withheld at the opening")
            elif status in ("paused", "restricted", "blocked"):
                reasons.append("refused again at the opening")
            days = [d for d in sessions.DAYS[sessions.DAYS.index(session):][:s.hold] if d <= last]
            path, bar = [view.bar(s.security, d) for d in days], view.bar(s.security, session)
            row = _row(a.policy, a.costs, s, e["session"], session, "refused", reasons, bar and bar.opening, path)
            if any((s.security, d) in view.events for d in days) and row["state"] != "waiting":
                row.update(net_r=None, seen=None, note="a company event during the plan")
            rows.append(row)
    if len({r["key"] for r in rows}) != len(rows):
        raise ValueError("Two plans with one key")
    return rows


# Together

def _weigh(rows):
    """What refusing these saved and what it gave up. Without every result there is no net, and that is not zero."""
    known = [r for r in rows if r["net_r"] is not None]
    lost, won = [-r["net_r"] for r in known if r["net_r"] < 0], [r["net_r"] for r in known if r["net_r"] > 0]
    best = max((r for r in known if r["net_r"] > 0), key=lambda r: r["net_r"], default=None)
    return dict(count=len(rows), measured=len(known), coverage=F(len(known), len(rows)) if rows else None, avoided=len(lost), avoided_r=sum(lost, F(0)), missed=len(won), missed_r=sum(won, F(0)),
                flat=len(known)-len(lost)-len(won), net_r=sum(lost, F(0))-sum(won, F(0)) if rows and len(known) == len(rows) else None,
                largest_missed=best and (best["key"], best["security"], best["net_r"]), unknown={r["key"]: r["note"] for r in rows if r["net_r"] is None})


def report(rows):
    """Each kind of answer apart. Only refused plans that could have been bought are weighed, and only trades that were made have a result in money."""
    rows = tuple(rows)
    if len({r["key"] for r in rows}) != len(rows):
        raise ValueError("Two plans with one key")
    if any(r["state"] not in STATES for r in rows):
        raise ValueError("Unknown plan state")
    of = {k: [r for r in rows if r["state"] == k] for k in STATES}
    skipped, done, free = of["skipped"], of["realised"], of["unfilled"]
    seen = [r["seen"] for r in free if r["seen"] is not None]
    main = {f: [r for r in skipped if r["primary"] == f] for f in flags(*(r["primary"] for r in skipped))}
    every = {}
    for r in skipped:
        for f in r["flags"]:
            named, alone = every.get(f, (0, 0))
            every[f] = named+1, alone+(len(r["flags"]) == 1)
    return dict(counts={k: len(v) for k, v in of.items()}, realised=dict(net=sum((r["net"] for r in done), F(0)), wins=sum(r["net"] > 0 for r in done), losses=sum(r["net"] < 0 for r in done), flat=sum(r["net"] == 0 for r in done)),
                skipped=_weigh(skipped), by_reason={f: _weigh(v) for f, v in main.items()}, named={f: every[f] for f in flags(*every)},
                unfilled=dict(count=len(free), observed=len(seen), rose=sum(x > 0 for x in seen), fell=sum(x < 0 for x in seen), also_refused=sum(len(r["flags"]) > 1 for r in free)))


def show(doc):
    r = lambda x: "—" if x is None else f"{float(x):+.2f}"
    print("Plans · "+", ".join(f"{k} {n}" for k, n in doc["counts"].items()))
    print(f"Made · {doc['realised']['wins']} won, {doc['realised']['losses']} lost, {doc['realised']['flat']} flat, together {float(doc['realised']['net']):+,.2f} USD")
    print(f"No purchase possible · {doc['unfilled']['count']}, later {doc['unfilled']['rose']} rose and {doc['unfilled']['fell']} fell. An observation. It is in no total")
    print()
    print("Refused although it could have been bought. R is the planned risk of one trade")
    line = lambda name, w: (name, str(w["count"]), f"{w['measured']} of {w['count']}", f"{w['avoided']} · {r(w['avoided_r'])}", f"{w['missed']} · {r(w['missed_r'])}", r(w["net_r"]), f"{w['largest_missed'][1]} {r(w['largest_missed'][2])}" if w["largest_missed"] else "—")
    aligned([("Main reason", "Plans", "Known", "Losses avoided R", "Gains missed R", "Net R", "Largest missed"), *(line(f.text, w) for f, w in doc["by_reason"].items()), line("Together", doc["skipped"])])
    print()
    print("Every reason, also beside another one · "+", ".join(f"{f.text} {n} (alone {a})" for f, (n, a) in doc["named"].items()))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--demo", action="store_true", required=True, help="Invented prices")
    parser.parse_args(argv)
    tape, policy = rr.demo(64), risk.revised("balanced", carry_close=True)
    print("AEGIS · why each plan was or was not traded · invented prices, no orders\n")
    show(report(from_replay(tape, policy, rr.replay(tape, policy))))
    print("\nA refusal is judged on its own here. Its money might have been used elsewhere. This is no advice to loosen a limit.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
