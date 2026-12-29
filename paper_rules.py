"""Monthly momentum paper trading, rules draft 4. Made-up prices only. No feeds, orders or saved files."""
import argparse
from datetime import date, datetime, timedelta
from fractions import Fraction
from hashlib import sha256
import json
from math import fsum
import re
import sys

from aegis import NZ
import forward_paper as v1
from sessions import BUFFER, DAYS, close, decide_from

RULE = "monthly-252-21.draft4"
FIRST = date(2026, 12, 31)
REFERENCE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/#+-]*")
POOL, PICKS = v1.POOL, v1.PICKS
BOOKS = v1.BOOKS
# Trading cost in bp per dollar traded, then yearly funding. The first two are Thena's original experiment.
# Nothing is borrowed, so that funding is an opportunity cost. The third case leaves it out and is shown separately.
CASES = {"original": (5, 0.05), "doubled": (10, 0.10), "unborrowed": (5, 0.0)}
MAIN = "original"
# Opening prices only. Above five names the feed is a likelier cause than five separate events.
GAPS = 5
WEIGHT = 0.05  # Most of either book that may be unpriced at one rebalance.
AGE = 60        # Days since a real price before a carried holding needs a written review.
BLOCK_MONTHS, BLOCKS = 8, 8  # A 95% range needs eight blocks of eight one-month holds.
REVIEW = -0.30
FIELDS = {"id", "symbol", "issuer", "sector", "kind", "listed", "raw", "adjusted"}
KINDS = ("common", "fund", "preferred", "reit", "depositary", "foreign", "unit", "other", "unknown")
DISCRETIONARY = "discretionary"  # The month could have gone ahead as far as the record shows. Never mixed with the others.
WITHHELD = "opening prices withheld"
# Why a try at recording opening prices failed. The last one is about our own settings, events or timing, not the prices.
PROVIDER, MISSING, OURS = "provider", "missing prices", "ours"
NOT_SENT = "not sent"  # Time ran out before the first request could leave. It says nothing about the prices, so an earlier try still decides.
UNCLEAR = "unclear"    # The connection ended without a complete answer, which looks the same from either side. Only another try that shows more can decide.
# What `feeds` or Python says when no answer came. Then the technical reason, most exact first, for the report. It never decides anything.
NO_ANSWER = re.compile(r"(?:FeedError|ProviderUnavailable|RateLimit): (?:timeout while|connection interrupted|connection refused|TLS error|truncated response|unverified end|invalid or incomplete HTTP)"
                       r"|(?:TimeoutError|ConnectionResetError|ConnectionAbortedError|ConnectionRefusedError|BrokenPipeError|IncompleteRead|BadStatusLine|RemoteDisconnected):")
TECHNICAL = {"connection reset": "ConnectionResetError:", "connection aborted": "ConnectionAbortedError:", "broken pipe": "BrokenPipeError:",
             "closed without an answer": "RemoteDisconnected:", "connection refused": "ConnectionRefusedError:|connection refused",
             "timeout": "TimeoutError:|timeout while", "TLS error": "TLS error",
             "incomplete read": "IncompleteRead:", "malformed status line": "BadStatusLine:", "truncated response": "truncated response", "end not verifiable": "unverified end",
             "malformed answer": "invalid or incomplete HTTP"}
CAUSES = (PROVIDER, MISSING, OURS, NOT_SENT, UNCLEAR)
SLACK = timedelta(minutes=5)  # A request sent just before the window closes may still be answered and saved after it.
MISSES = {False: ("deadline passed", "inputs incomplete", DISCRETIONARY), True: (WITHHELD, DISCRETIONARY)}  # Before and after a decision.


class Withheld(ValueError):
    """The provider answered, but without enough opening prices to use.

    `parts` lists what is missing as [size, [names]]. It is too much once the sizes add up to more than `limit`.
    """
    def __init__(self, text, parts, limit):
        super().__init__(text)
        self.parts, self.limit = [[size, sorted(names)] for size, names in parts], limit


class Unsettled(ValueError):
    """Listings that could change the 500. `listings` has every one of them, as (symbol, reason)."""
    def __init__(self, text, listings):
        super().__init__(text)
        self.listings = listings


def lacking(parts, limit, ours=()):
    """Whether prices are still too few once the names in `ours` are set aside. Those were our request's fault, not missing prices."""
    return fsum(size for size, names in parts if set(names)-set(ours)) > limit


def _months():
    return [d for i, d in enumerate(DAYS[:-1]) if d >= FIRST and d.month != DAYS[i+1].month]


def marks_window(window):
    """When opening prices may be recorded: once that day's data is final, and for five sessions after it.

    The decision is already frozen, so waiting for the finished daily bar adds no hindsight.
    """
    i = DAYS.index(window["opening"].date())
    return close(DAYS[i])+BUFFER, close(DAYS[i+5])+BUFFER


def _reach(known, sessions):
    """The highest median daily dollar volume possible, given the sessions we know. None means no limit."""
    half, values = sessions//2, sorted(Fraction(p*q) for p, q in known.values())  # Any missing session belongs at the top end.
    return (values[half-1]+values[half])/2 if len(values) > half else None


def screen(window, rows):
    """Sort every listing into three groups: complete, unresolved or left out with a reason.

    complete    (id, median dollar volume, score ratio), busiest first
    unresolved  (id, symbol, reason, highest possible median)
    """
    if v1.protected(window):
        raise ValueError("Protected April input required. No ranking")
    ids, symbols, full, unresolved, out = set(), set(), [], [], {}
    days, ends = set(map(str, window["liquid"])), {str(window["start"]), str(window["end"])}
    for row in rows:
        if set(row) != FIELDS or not all(isinstance(row[k], str) and row[k].strip() for k in ("id", "symbol", "issuer", "sector")) or row["kind"] not in KINDS:
            raise ValueError("Unexpected listing fields")
        key, listed = row["id"], date.fromisoformat(row["listed"]) if row["listed"] else None
        if key in ids or row["symbol"] in symbols:
            raise ValueError("Duplicate identity")
        ids.add(key)
        symbols.add(row["symbol"])
        if (listed and listed > window["decision"]) or not set(row["raw"]) <= days or not set(row["adjusted"]) <= ends:
            raise ValueError("Data outside the permitted dates")
        # [0, 0] is a session known to have had no trading. That is a fact, not a gap.
        known = {d: v for d, v in row["raw"].items() if len(v) == 2 and (all(map(v1.positive, v)) or list(v) == [0, 0])}
        last, reach = known.get(str(window["decision"])), _reach(known, len(days))
        if row["kind"] not in ("common", "unknown"):
            out[key] = "not eligible: "+row["kind"]
        elif last and last[1] == 0:
            out[key] = "did not trade on the decision day"
        elif last and last[0] < 5_000_000:
            out[key] = "close below $5"
        elif row["kind"] == "unknown":
            unresolved.append((key, row["symbol"], "type unknown", reach))
        elif listed and listed > window["start"]:
            out[key] = "short history"
        elif set(known) != days:
            unresolved.append((key, row["symbol"], f"{len(days)-len(known)} of {len(days)} sessions missing", reach))
        elif set(row["adjusted"]) != ends or not all(map(v1.positive, row["adjusted"].values())):
            unresolved.append((key, row["symbol"], "adjusted price missing", reach))
        else:
            full.append((key, reach, Fraction(row["adjusted"][str(window["end"])], row["adjusted"][str(window["start"])])))
    full.sort(key=lambda c: (-c[1], c[0]))
    return full, unresolved, out


def blocking(full, unresolved):
    """Unresolved listings that could belong in the 500.

    The 500th complete stock is the lowest the true cutoff could be, because adding any other stock can only raise it.
    """
    cutoff = full[POOL-1][1] if len(full) >= POOL else 0
    return [u for u in unresolved if u[3] is None or u[3] >= cutoff]


def rank(window, rows):
    """Score = adjusted close 21 sessions ago / adjusted close 252 sessions ago - 1. Highest first.

    Every listing that is left out gets a reason. Prices are USD millionths. One unresolved listing that could
    change the 500 stops the ranking.
    """
    full, unresolved, out = screen(window, rows)
    if len(full) < POOL:
        raise ValueError("Fewer than 500 eligible stocks")
    if stop := blocking(full, unresolved):
        names = ", ".join(f"{symbol} ({reason})" for _, symbol, reason, _ in stop[:8])
        raise Unsettled(f"{len(stop)} unresolved listings could change the 500. Settle them first · {names}{' and more' if len(stop) > 8 else ''}", [(symbol, reason) for _, symbol, reason, _ in stop])
    out.update({key: f"too small to matter: {reason}" for key, _, reason, _ in unresolved})
    out.update({key: "outside liquid 500" for key, _, _ in full[POOL:]})
    ordered = sorted(full[:POOL], key=lambda c: (-c[2], c[0]))
    return [(key, float(score-1)) for key, _, score in ordered], out


def _state(history):
    """Check the order of events. Return the next month due, any open decision and the last rebalance."""
    months, plan, last = _months(), None, None
    due = 0
    for n, event in enumerate(history):
        if event["kind"] == "start":                         # Where this test begins. Only ever the first record.
            if n or event["rule"] != RULE or date.fromisoformat(event["day"]) not in months:
                raise ValueError("The starting month is wrong, or was not recorded first")
            due = months.index(date.fromisoformat(event["day"]))
            continue
        if event["kind"] in ("review", "attempt"):  # Facts about a month. They never complete one.
            continue
        if due == len(months):
            raise ValueError("Past the supported US calendar")
        if event["rule"] != RULE or event["day"] != str(months[due]):
            raise ValueError("Wrong rule version or month out of order")
        if event["kind"] == "decision" and plan is None:
            plan = event
            continue
        if event["kind"] == "rebalance" and plan is not None:
            last = event
        elif event["kind"] != "missed":
            raise ValueError("Events out of order")
        plan, due = None, due+1
    return months[due] if due < len(months) else None, plan, last


def _due(history, day):
    due, plan, last = _state(history)
    if day != due:
        raise ValueError(f"The next month to record is {due}")
    return v1.schedule(day), plan, last


def first_opening(history):
    """The first opening of this test. No holding can have a price from before it."""
    start = next((date.fromisoformat(e["day"]) for e in history if e["kind"] == "start"), FIRST)
    return v1.schedule(start)["opening"].date()


def begin(history, day, now):
    """Choose the first month of the test, once, before anything else is recorded. Without it the test begins with FIRST.

    Months before it were never part of the test. They are listed as not started, and never counted as missed. It is refused once that
    month's open has passed, so nobody can choose a month after seeing how it began.
    """
    months = _months()
    if history:
        raise ValueError("The paper journal has already begun. Its first month cannot change")
    if day not in months:
        raise ValueError(f"Expected the last session of a month, from {FIRST} on")
    w = v1.schedule(day)
    if v1.protected(w):
        raise ValueError("That month needs a protected April 2026 price. It can only be a planned miss, so the test cannot begin with it")
    if v1.check_time(now) >= w["opening"]:
        raise ValueError("Too late. That month's decision window has closed")
    return dict(rule=RULE, kind="start", day=str(day), not_started=[str(m) for m in months[:months.index(day)]], logged=now.isoformat())


def overdue(history, day):
    """{holding: last real price date} for carried holdings that need a written review before this decision.

    Age is counted to the decision date itself. That is the day the old value is about to be relied on.
    """
    last = _state(history)[2]
    if last is None:
        return {}
    done = {e["about"] for e in history if e["kind"] == "review" and e["day"] == str(day)}
    return {k: last["marked"][k] for k in last.get("carried", ()) if (day-date.fromisoformat(last["marked"][k])).days > AGE and k not in done}


def review(history, key, finding, evidence, now):
    """What a person found out about a holding with no recent price. It counts for the next decision only.

    It never changes a value. If the holding is worthless or was replaced, record that as a dated corporate action.
    """
    due, plan, last = _state(history)
    if plan is not None:
        raise ValueError("This month is already decided")
    if last is None or key not in last.get("carried", ()):
        raise ValueError("Only a holding carried without a price needs a review")
    if not all(isinstance(x, str) and 10 <= len(x.strip()) <= 2000 for x in (finding, evidence)):
        raise ValueError("A review needs a finding and its evidence, each 10 to 2,000 characters")
    return dict(rule=RULE, kind="review", day=str(due), about=key, last_price=last["marked"][key], finding=finding, evidence=evidence,
                logged=v1.check_time(now).isoformat())


def decide(history, day, rows, *, source, captured, now):
    """Freeze the ranking after the close and before the next open. Durable storage is a separate job."""
    w, plan, _ = _due(history, day)
    if plan:
        raise ValueError("Already decided. A decision is never replaced")
    if not w["ready"] <= v1.check_time(captured) <= v1.check_time(now) < w["opening"]:
        raise ValueError("Decision outside the buffered pre-open window")
    if not isinstance(source, str) or not source.strip():
        raise ValueError("Missing source")
    if old := overdue(history, day):
        raise ValueError(f"No real price for more than {AGE} days. Write a review first · "+", ".join(f"{k} ({d})" for k, d in sorted(old.items())[:5]))
    ordered, out = rank(w, rows)
    picked = {key for key, _ in ordered}
    return dict(rule=RULE, kind="decision", day=str(day), source=source, captured=captured.isoformat(), frozen=now.isoformat(),
                opening=w["opening"].isoformat(), inputs=sha256(v1.encode(rows).encode()).hexdigest(), ranking=ordered,
                excluded=out, issuers={r["id"]: r["issuer"] for r in rows if r["id"] in picked}, sectors={r["id"]: r["sector"] for r in rows if r["id"] in picked},
                symbols={r["id"]: r["symbol"] for r in rows if r["id"] in picked})


def attempt(history, day, error, requests, started, now, cause=OURS):
    """One unsuccessful try at recording opening prices, with the error exactly as it was given.

    `paper_journal.take_opening` writes this by itself when a request was sent and the month could not be completed. It also
    works out the cause. It must be saved straight away, so nobody can add one after the window has closed.
    """
    w, plan, _ = _due(history, day)
    first, final = marks_window(w)
    if plan is None:
        raise ValueError("No frozen decision")
    if not first <= v1.check_time(started) <= final or not started <= v1.check_time(now) <= final+SLACK:
        raise ValueError("An attempt counts only inside the window for recording opening prices, and must be saved then")
    if type(requests) is not int or requests < 0 or (requests == 0) != (cause == NOT_SENT):
        raise ValueError("An attempt counts only if prices were requested")
    if not isinstance(error, str) or not error.strip():
        raise ValueError("An attempt needs the error it ended with")
    if cause not in CAUSES:
        raise ValueError("Unknown cause for a failed attempt")
    return dict(rule=RULE, kind="attempt", day=str(day), error=error[:500], cause=cause, requests=requests, started=started.isoformat(), logged=now.isoformat())


def technical(error):
    """Why no complete answer came, from the saved words of an error, or None if the error says something else. Kept apart from whose failure it was."""
    if not NO_ANSWER.match(error) or "CERTIFICATE_VERIFY_FAILED" in error:  # A failed certificate check is a security stop. It is never unclear.
        return None
    return next((name for name, words in TECHNICAL.items() if re.search(words, error)), "connection interrupted")


def _tried(history, day):
    """The failed attempts for one month, by when they started. Every part of each one is checked again, so a made-up entry never counts.

    One whose request never left is not an attempt at getting prices, so it is left out.
    """
    found = [e for e in history if e["kind"] == "attempt" and e["day"] == str(day)]
    for e in found:
        before = history[:next(i for i, x in enumerate(history) if x is e)]
        try:
            same = attempt(before, day, e["error"], e["requests"], datetime.fromisoformat(e["started"]), datetime.fromisoformat(e["logged"]), e["cause"]) == e
        except (KeyError, TypeError):
            same = False
        if not same:
            raise ValueError(f"A failed attempt for {day} is incomplete or edited")
    # The newest start decides, however long an older request took to answer. Equal times keep the order of the record.
    return sorted((e for e in found if e["cause"] != NOT_SENT), key=lambda e: datetime.fromisoformat(e["started"]))


def miss(history, day, reason, now):
    """Log a month without a rebalance. Holdings carry on unchanged. It cannot be used to dodge a decision.

    Prices are already known when a decided month is missed. "opening prices withheld" therefore needs a recorded
    attempt, and the latest one that shows whose failure it was must have failed because the prices could not be had. If it
    failed on our side, the prices were there. A connection that ended without a complete answer shows nothing. In both cases the
    only honest reason is "discretionary", which is counted on its own.
    """
    w, plan, _ = _due(history, day)
    planned = v1.protected(w)
    if planned:
        early = v1.check_time(now) < w["ready"]
    else:
        early = v1.check_time(now) <= marks_window(w)[1] if plan else v1.check_time(now) < w["opening"]
    if early:
        raise ValueError("The month can still be completed")
    allowed, tries = MISSES[plan is not None], _tried(history, day)
    if not planned and reason not in allowed:
        raise ValueError("Expected one of: " + ", ".join(allowed))
    if reason == WITHHELD and not planned and not tries:
        raise ValueError(f"No failed attempt to record opening prices is saved for {day}. Log it as {DISCRETIONARY}")
    if reason == WITHHELD and not planned:
        shown = [e for e in tries if e["cause"] != UNCLEAR]
        if not shown:
            raise ValueError(f"Every attempt for {day} ended without a complete answer, which does not show that the provider failed. Log it as {DISCRETIONARY}")
        if shown[-1]["cause"] == OURS:
            raise ValueError(f"The last attempt for {day} failed on our side, not for want of prices. Log it as {DISCRETIONARY}")
    return dict(rule=RULE, kind="missed", day=str(day), planned=planned, logged=now.isoformat(), decided=plan is not None, attempts=len(tries),
                discretionary=not planned and reason == DISCRETIONARY, reason="protected April input" if planned else reason)


def reference(text):
    """The one spelling of a payout reference. Spaces are refused and capitals make no difference, so one payout cannot look like two."""
    if not isinstance(text, str) or not REFERENCE.fullmatch(text):
        raise ValueError("A payout reference cannot be blank or contain spaces. Use letters, digits and . _ : / # + -")
    return text.upper()


def counted(history):
    """{payout reference: (holding, ex-date, rebalance session)} for every payout already added to the books.

    A holding that was still waiting for a price has had nothing added yet, so its events are entered again later.
    """
    return {reference(ref): (k, ex, e["session"]) for e in history if e["kind"] == "rebalance" for k, a in e["actions"].items()
            if k not in e["carried"] for ref, ex in a.get("refs", {}).items()}


def _action(item):
    """What one old share became: `ratio` shares of `into`, cash in USD millionths, and any `spun` shares of new companies.

    `refs` is optional: {payout reference: ex-date}, so a payout cannot be counted in a second month.
    """
    if set(item)-{"spun", "refs"} != {"into", "ratio", "cash", "evidence"} or not isinstance(item["evidence"], str) or not item["evidence"].strip():
        raise ValueError("A corporate action needs into, ratio, cash and evidence")
    top, bottom = item["ratio"]
    if type(top) is not int or type(bottom) is not int or bottom <= 0 or top < 0 or (top > 0) != (item["into"] is not None):
        raise ValueError("Invalid share ratio")
    if type(item["cash"]) is not int or item["cash"] < 0:
        raise ValueError("Invalid cash amount")
    spun = item.get("spun", {})
    if not isinstance(spun, dict) or not all(isinstance(k, str) and k and len(r) == 2 and all(map(v1.positive, r)) for k, r in spun.items()) or item["into"] in spun:
        raise ValueError("Invalid spin-off shares")
    if not isinstance(refs := item.get("refs", {}), dict) or not all(isinstance(x, str) and x.strip() for pair in refs.items() for x in pair):
        raise ValueError("Invalid payout references")
    if len({reference(r) for r in refs}) != len(refs):
        raise ValueError("One payout reference is used twice for one holding")
    return item["into"], top/bottom, item["cash"], {k: top/bottom for k, (top, bottom) in spun.items()}


def _rebalance(held, stuck, cash, targets, count, opens, bp):
    """Equal weights after fees. Unpriced holdings stay put, and an unpriced new pick leaves its share in cash."""
    total, idle = fsum((*held.values(), cash)), fsum(stuck.values())
    slots = count-sum(k in stuck for k in targets)
    buyable = [k for k in targets if k in opens and k not in stuck]
    wanted = set(buyable)
    sold = fsum(v for k, v in held.items() if k not in wanted)
    fee = bp/10_000

    def traded(free):
        return sold+fsum(abs(free/slots-held.get(k, 0.0)) for k in buyable)

    if total <= 0 or fee*traded(0) >= total:
        raise ValueError("Not enough capital left to trade")
    low, high = 0.0, total
    for _ in range(80):
        mid = (low+high)/2
        low, high = (low, mid) if mid+fee*traded(mid) > total else (mid, high)
    unit, amount = low/slots, traded(low)
    return dict(value=low+idle, traded=amount, fees=fee*amount, cash=low-unit*len(buyable), before=total+idle,
                holdings={**dict.fromkeys(buyable, unit), **stuck}, stuck=sorted(stuck))


def execute(history, day, opens, actions, *, observed, source):
    """Mark every holding at the next open, apply documented corporate actions, then rebalance both books."""
    w, plan, last = _due(history, day)
    if plan is None:
        raise ValueError("No frozen decision")
    first, final = marks_window(w)
    if not first <= v1.check_time(observed) <= final:
        raise ValueError("Outside the window for recording opening prices")
    if not isinstance(source, str) or not source.strip():
        raise ValueError("Missing source")
    ranked = [key for key, _ in plan["ranking"]]
    old = {k for b in last["books"].values() for k in b["holdings"]} if last else set()
    changes, used = {key: _action(item) for key, item in actions.items()}, counted(history)
    refs = sorted(reference(ref) for item in actions.values() for ref in item.get("refs", {}))
    if again := sorted(set(refs) & set(used)):
        raise ValueError("Payouts already counted in an earlier month · "+", ".join(again[:5]))
    if twice := sorted({a for a, b in zip(refs, refs[1:]) if a == b}):
        raise ValueError("One payout reference is used for two holdings · "+", ".join(twice[:5]))
    if not set(changes) <= old:
        raise ValueError("A corporate action must be for a holding")
    if replaced := sorted(k for k, (into, *_) in changes.items() if into != k and k in opens):
        raise ValueError("A share that was replaced cannot also have an opening price · "+", ".join(replaced[:5]))
    needed = set(ranked) | {changes[k][0] if k in changes else k for k in old} | {s for *_, spun in changes.values() for s in spun}
    needed.discard(None)
    if not set(opens) <= needed or not all(map(v1.positive, opens.values())):
        raise ValueError("Unexpected or invalid opening price")
    unpriced = sorted(needed-set(opens))
    if len(unpriced) > GAPS:
        raise Withheld("Too many opening prices are missing. Withhold both books", [[1, [k]] for k in unpriced], GAPS)
    books, marks, marked = {}, dict(opens), dict.fromkeys(opens, str(w["opening"].date()))
    waiting = {k for k, (into, _, _, spun) in changes.items() if into is not None and into not in opens or not set(spun) <= set(opens)}
    buyable = {k: p for k, p in opens.items() if k not in waiting}      # A holding that waits keeps its old price, so no book may buy the same share at today's.
    elapsed = (w["opening"].date()-date.fromisoformat(last["session"])).days if last else 0
    for name, count in BOOKS.items():
        for case, (bp, yearly) in CASES.items():
            held, stuck, cash = {}, {}, 1.0
            if last:
                book = last["books"][f"{name}.{case}"]
                cash = book["cash"]-(book["value"]*yearly*elapsed/365)
                for key, value in book["holdings"].items():
                    into, ratio, paid, spun = changes.get(key, (key, 1.0, 0, {}))
                    if (into is not None and into not in opens) or not set(spun) <= set(opens):  # Wait for every part, even any cash.
                        stuck[key] = value
                        marks[key], marked[key] = last["marks"][key], last["marked"][key]  # Its last real price and date.
                        continue
                    cash += value*paid/last["marks"][key]
                    if into is not None:
                        held[into] = held.get(into, 0.0)+value*ratio*opens[into]/last["marks"][key]
                    for new, each in spun.items():  # Shares, not cash. They are sold here at a real price and cost, unless ranked.
                        held[new] = held.get(new, 0.0)+value*each*opens[new]/last["marks"][key]
            book = books[f"{name}.{case}"] = _rebalance(held, stuck, cash, ranked[:count], count, buyable, bp)
            unknown = fsum(stuck.values())/book["value"]+sum(k not in buyable and k not in stuck for k in ranked[:count])/count
            if unknown > WEIGHT+1e-9:
                waits = {k: {*([into] if into else []), *spun}-set(opens) for k in {*stuck, *(waiting & set(opens))} for into, _, _, spun in [changes.get(k, (k, 1.0, 0, {}))]}
                raise Withheld(f"Names worth {unknown:.1%} of the {name} book have no opening price. Withhold both books",
                               [*([v/book["value"], waits[k]] for k, v in sorted(stuck.items())), *([1/count, waits.get(k, [k])] for k in ranked[:count] if k not in buyable and k not in stuck)], WEIGHT+1e-9)
    return dict(rule=RULE, kind="rebalance", day=str(day), session=str(w["opening"].date()), observed=observed.isoformat(),
                source=source, actions=actions, unpriced=unpriced, marks=marks, marked=marked,
                carried=sorted({k for b in books.values() for k in b["stuck"]}), books=books)


def newer_closes(history, closes, through):
    """Later real closes for shares carried at an old price. Shown beside the paper value and never used in it.

    `closes` is {holding: (session, USD millionths)}, in the same share units as the last price. `through` is the last
    session the caller is permitted to show. The frozen value, its date and its zero-value case all stay as they are.
    """
    last = _state(history)[2]
    if last is None:
        return []
    found, symbols = [], _labels(history, "symbols")
    if odd := sorted(set(closes)-set(last["carried"])):
        raise ValueError("Newer closes are only shown for shares carried at an old price · "+", ".join(odd[:5]))
    for key in last["carried"]:
        row = dict(id=key, symbol=symbols.get(key, key), paper_price=last["marks"][key], paper_date=last["marked"][key], newer_price=None, newer_date=None, move=None, effect=None, note="no newer close given")
        found.append(row)
        if key not in closes:
            continue
        session, price = closes[key]
        if session not in DAYS or not v1.positive(price) or not date.fromisoformat(last["marked"][key]) < session <= through:
            raise ValueError(f"The newer close for {key} must be a real price after {last['marked'][key]} and no later than {through}")
        if (session.year, session.month) == (2026, 4):
            raise ValueError("Refused. The April 2026 reserve stays closed")
        if key in last["actions"]:
            row["note"] = "a company event is waiting for a price, so the two prices are not comparable"
            continue
        move = price/last["marks"][key]-1
        row.update(newer_price=price, newer_date=str(session), move=move, note="not used in any result",
                   effect={n: b["holdings"].get(key, 0.0)*move/b["value"] for n, b in last["books"].items() if n.endswith("."+MAIN)})
    return found


def _labels(history, field):
    """Latest known symbol or sector for every name ever ranked."""
    return {k: v for e in history if e["kind"] == "decision" for k, v in e[field].items()}


def _waiting(event):
    """Names with no price at a rebalance, including a holding whose merger partner has none."""
    return {*event["unpriced"], *event.get("carried", ())}


def _pairs(done):
    """One paired result per holding period: both books over the same dates, after costs. This is the unit for statistics.

    A hundred holdings in one month move together, so they are not a hundred results. Names ranked 101 to 500 were
    never declined trades, so they are not counted as skips.
    """
    result = []
    for a, b in zip(done, done[1:]):
        row = dict(start=a["session"], end=b["session"], months=_months().index(date.fromisoformat(b["day"]))-_months().index(date.fromisoformat(a["day"])))
        for case in CASES:
            grown = {n: b["books"][f"{n}.{case}"]["value"]/a["books"][f"{n}.{case}"]["value"]-1 for n in BOOKS}
            row[case] = dict(grown, difference=grown["momentum"]-grown["benchmark"])
        result.append(row)
    return result


def orders(history):
    """The latest buy, sell and hold list. Weights are fixed before the open, so nothing depends on a later price."""
    _, plan, last = _state(history)
    events = [e for e in history if e["kind"] == "decision"]
    if plan is None:
        if not events:
            raise ValueError("No decision yet")
        plan = events[-1]
        earlier = [e for e in history if e["kind"] == "rebalance" and e["day"] < plan["day"]]
        last = earlier[-1] if earlier else None
    held = set(last["books"]["momentum."+MAIN]["holdings"]) if last else set()
    picks = [key for key, _ in plan["ranking"][:PICKS]]
    scores = dict(plan["ranking"])
    return dict(day=plan["day"], buy=[k for k in picks if k not in held], hold=[k for k in picks if k in held],
                sell=sorted(held-set(picks)), scores={k: scores[k] for k in picks}, symbols=_labels(history, "symbols"))


def report(history):
    """Results so far. Never a forecast, and never a rule change."""
    due, plan, last = _state(history)
    done = [e for e in history if e["kind"] == "rebalance"]
    missed = [e for e in history if e["kind"] == "missed"]
    doc = dict(schema="aegis.paper-report.v2", rule=RULE, next=str(due), awaiting_open=plan is not None, rebalances=len(done),
               missed=[{k: e[k] for k in ("day", "reason", "planned", "discretionary", "decided", "attempts")} for e in missed], warnings=[], books={},
               attempts=[dict({k: e[k] for k in ("day", "error", "cause", "requests", "started")}, technical=technical(e["error"])) for e in history if e["kind"] == "attempt"])
    if history and history[0]["kind"] == "start":
        doc["started"] = history[0]["day"]
    doc["discretionary"] = sum(e["discretionary"] for e in missed)
    if doc["discretionary"]:
        doc["warnings"].append(f"{doc['discretionary']} discretionary misses. Results after them depend partly on a choice")
    if not done:
        return doc
    for name in (f"{b}.{c}" for b in BOOKS for c in CASES):
        path = [1.0]+[e["books"][name]["value"] for e in done]
        peak, fall = 1.0, 0.0
        for value in path:
            peak = max(peak, value)
            fall = min(fall, value/peak-1)
        b = done[-1]["books"][name]
        doc["books"][name] = dict(value=b["value"], worst_fall=fall, traded=b["traded"]/b["before"], fees=fsum(e["books"][name]["fees"] for e in done),
                                  cash=b["cash"]/b["value"], if_unpriced_worthless=b["value"]-fsum(b["holdings"][k] for k in b["stuck"]))
    doc["pairs"] = _pairs(done)
    now, value = date.fromisoformat(done[-1]["session"]), done[-1]["books"]
    doc["carried"] = [dict(id=k, symbol=_labels(history, "symbols").get(k, k), last_price=done[-1]["marked"][k],
                           days=(now-date.fromisoformat(done[-1]["marked"][k])).days,
                           weight={n: value[f"{n}.{MAIN}"]["holdings"].get(k, 0.0)/value[f"{n}.{MAIN}"]["value"] for n in BOOKS})
                      for k in done[-1].get("carried", ())]
    doc["difference_if_worthless"] = {c: doc["books"][f"momentum.{c}"]["if_unpriced_worthless"]-doc["books"][f"benchmark.{c}"]["if_unpriced_worthless"] for c in CASES}
    doc["difference"] = {c: doc["books"][f"momentum.{c}"]["value"]-doc["books"][f"benchmark.{c}"]["value"] for c in CASES}
    intervals = len(done)-1
    doc["range"] = dict(low=None, high=None, withheld=f"{intervals} of {BLOCK_MONTHS*BLOCKS} monthly results")
    book = done[-1]["books"]["momentum."+MAIN]
    classes = {}
    for key, amount in book["holdings"].items():
        classes.setdefault(_labels(history, "issuers").get(key, "Unknown"), []).append(amount/book["value"])
    doc["several_classes"] = {k: fsum(v) for k, v in sorted(classes.items()) if len(v) > 1}
    for name in ("sector", "issuer"):
        labels, share = _labels(history, name+"s"), {}
        for key, value in book["holdings"].items():
            label = labels.get(key, "Unknown")
            share[label] = share.get(label, 0.0)+value/book["value"]
        doc["largest_"+name] = max(((v, k) for k, v in share.items()), default=(0, ""))[::-1]
    # Operating gates count process only. No return can pass or fail them.
    closed = [e for e in history if e["kind"] in ("rebalance", "missed") and not e.get("planned")]
    good = [e["kind"] == "rebalance" for e in closed]
    twice = sorted({k for a, b in zip(done, done[1:]) for k in _waiting(a) & _waiting(b)})
    doc["gates"] = dict(first_3="pending" if len(good) < 3 else "met" if all(good[:3]) else "not met",
                        first_12="pending" if len(good) < 12 else "met" if sum(good[:12]) >= 11 and not twice else "not met")
    if twice:
        doc["warnings"].append("Unpriced two rebalances running: "+", ".join(twice))
    for c in doc["carried"]:
        if plan is None and c["id"] in overdue(history, due):
            doc["warnings"].append(f"{c['symbol']} has had no real price since {c['last_price']}. The {due} decision is blocked until a review is written")
    if done[-1]["unpriced"]:
        doc["warnings"].append(f"{len(done[-1]['unpriced'])} names had no opening price")
    if doc["largest_sector"][1] > 0.4:
        doc["warnings"].append(f"{doc['largest_sector'][0]} is {doc['largest_sector'][1]:.0%} of the momentum book")
    months = [str(m) for m in _months()]
    at = months.index(done[-1]["day"])
    year = [e for e in done if months.index(e["day"]) == at-12]
    if year:
        now, then = ({n: e["books"][f"{n}.{MAIN}"]["value"] for n in BOOKS} for e in (done[-1], year[0]))
        doc["last_12_months"] = now["momentum"]/then["momentum"]/(now["benchmark"]/then["benchmark"])-1
        if doc["last_12_months"] <= REVIEW:
            doc["warnings"].append("INVESTIGATE · 30% or more behind over 12 months. Check data and code. The rule does not change and trading does not stop")
    return doc


def missed(m):
    """One missed month in words, the same wherever it is shown."""
    tries = f" · {m['attempts']} failed attempts" if m["attempts"] else " · opening prices never requested" if m["decided"] else ""
    return f"{'DISCRETIONARY MISS' if m['discretionary'] else 'Missed'} {m['day']} · {m['reason']}{' · planned' if m['planned'] else ''}{tries} · holdings carried"


def tried(a):
    """One failed try in words: whose failure it was, then the technical reason or the error."""
    whose = {PROVIDER: "the provider failed", MISSING: "too few prices", OURS: "our side", NOT_SENT: "never sent", UNCLEAR: "unclear whose failure"}[a["cause"]]
    return f"Failed try {a['day']} · {whose} · {a['technical'] or a['error']}"


def terminal(history, symbols=8, newer=()):
    doc, latest = report(history), orders(history)
    print(f"AEGIS · Monthly momentum paper test · {RULE}")
    print(f"Decision {latest['day']} US · buy {len(latest['buy'])} · hold {len(latest['hold'])} · sell {len(latest['sell'])} · 1% each")
    for title, keys in (("Buy", latest["buy"]), ("Sell", latest["sell"])):
        if keys:
            names = [latest["symbols"].get(k, k)+(f" {latest['scores'][k]:+.0%}" if k in latest["scores"] else "") for k in keys[:symbols]]
            print(f"  {title} · "+", ".join(names)+(f" and {len(keys)-symbols} more" if len(keys) > symbols else ""))
    if doc["books"]:
        print("\nBook                    Value  Worst fall  Traded  Fees so far  In cash  If unpriced = 0")
        for name, b in doc["books"].items():
            print(f"{name:<21} {b['value']:7.4f} {b['worst_fall']:10.1%} {b['traded']:7.0%} {b['fees']:12.5f} {b['cash']:8.1%} {b['if_unpriced_worthless']:16.4f}")
        print("Worst fall is seen at rebalances only. Falls between them are not measured.")
        print(f"\nMomentum less benchmark · {10000*doc['difference'][MAIN]:+.0f} bp · doubled costs {10000*doc['difference']['doubled']:+.0f} bp · without funding {10000*doc['difference']['unborrowed']:+.0f} bp")
        if doc["carried"]:
            print("Carried at the last real price · "+", ".join(f"{c['symbol']} {c['last_price']}, {c['days']} days, {c['weight']['momentum']:.1%}" for c in doc["carried"]))
            print(f"  If those are worth nothing · momentum less benchmark {10000*doc['difference_if_worthless'][MAIN]:+.0f} bp")
        if doc["several_classes"]:
            print("Several share classes · "+", ".join(f"{k} {v:.1%}" for k, v in doc["several_classes"].items()))
        print(f"95% range withheld · {doc['range']['withheld']}")
        print(f"Largest sector · {doc['largest_sector'][0]} {doc['largest_sector'][1]:.0%} · largest company {doc['largest_issuer'][1]:.1%}")
        print(f"Process check after 3 months: {doc['gates']['first_3']} · after 12: {doc['gates']['first_12']}")
    for m in doc["missed"]:
        print(missed(m))
    for a in doc["attempts"]:
        print(tried(a))
    for r in newer:  # From `newer_closes`.
        seen = f"{r['newer_price']/1e6:,.2f} on {r['newer_date']}, {r['move']:+.1%}" if r["move"] is not None else r["note"]
        print(f"Newer close, not used · {r['symbol']} · paper {r['paper_price']/1e6:,.2f} from {r['paper_date']} · {seen}")
    for warning in doc["warnings"]:
        print("Warning · "+warning)


def fixtures(day):
    """507 invented listings. Four have problems that the rules must handle."""
    w = v1.schedule(day)
    rows = [dict(row, issuer=f"C{i:04}", kind="common", sector=f"Sector {i % 11}", listed="2015-01-02") for i, row in enumerate(v1.fixtures(day))]
    rows[0]["listed"] = str(w["end"])
    rows[0]["adjusted"] = {}
    rows[1]["raw"] = {str(d): [10_000_000, 10] for d in w["liquid"][:5]+w["liquid"][6:]}
    small = {str(d): [9_000_000, 10] for d in w["liquid"]}
    for n, kind in enumerate(("fund", "unknown")):
        rows.append(dict(id=f"ID09{n}0", symbol=f"SIM09{n}0", issuer=f"C09{n}0", kind=kind, sector="None", listed="2015-01-02", raw=small, adjusted={}))
    return rows


def demo():
    """Six invented months: a takeover, a split, a trading halt and the blocked April decision."""
    history = []
    for n, day in enumerate(_months()[:6]):
        w = v1.schedule(day)
        if v1.protected(w):
            history.append(miss(history, day, "", w["ready"]))
            continue
        history.append(decide(history, day, fixtures(day), source="invented", captured=w["ready"], now=w["ready"]))
        last = _state(history)[2]
        names = {k for k, _ in history[-1]["ranking"]} | ({k for b in last["books"].values() for k in b["holdings"]} if last else set())
        opens = {k: 10_000_000+(0 if n == 0 else (int(k[2:])*(n+1) % 13-6)*50_000) for k in names}
        actions = {}
        if n == 1:
            actions = {"ID0100": dict(into=None, ratio=[0, 1], cash=12_000_000, evidence="invented cash takeover"),
                       "ID0200": dict(into="ID0200", ratio=[2, 1], cash=0, evidence="invented 2 for 1 split")}
            opens["ID0200"] //= 2
            opens.pop("ID0100")
        if n == 2:
            opens.pop("ID0300")
        history.append(execute(history, day, opens, actions, observed=marks_window(w)[0], source="invented"))
    return history


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--demo", action="store_true", help="Six invented months")
    mode.add_argument("--schedule", action="store_true", help="Decision deadlines in New Zealand time")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.schedule:
        rows = [(d, v1.schedule(d)) for d in _months()[:12]]
        if args.json:
            print(v1.encode(dict(rule=RULE, months=[dict(day=str(d), ready=decide_from(d).astimezone(NZ).isoformat(), deadline=w["opening"].astimezone(NZ).isoformat(),
                                                         blocked=v1.protected(w)) for d, w in rows])))
            return 0
        print("US month-end  Decide from (NZ)      Before (NZ)")
        for d, w in rows:
            print(f"{d}    {decide_from(d).astimezone(NZ):%d %b %Y %H:%M}    {w['opening'].astimezone(NZ):%d %b %Y %H:%M}{'  skipped, holdings carried' if v1.protected(w) else ''}")
        return 0
    history = demo()
    if args.json:
        print(json.dumps(report(history), allow_nan=False, separators=(",", ":")))
        return 0
    print("MADE-UP PRICES · nothing here is a market result\n")
    terminal(history)
    print("\nNo orders. Nothing saved.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
