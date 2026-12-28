"""Dividends, splits, mergers, takeovers, spin-offs and renames from dated records. Invented data only.

The real provider is locked. A holding whose records are not enough to value it is withheld with the reason. Nothing is guessed.
"""
import argparse
from collections import Counter
from datetime import date, timedelta
from fractions import Fraction
from hashlib import sha256
from itertools import groupby
import re
import sys
from urllib.parse import urlencode
from uuid import UUID

from aegis import NY
import feeds
import forward_paper as v1
import paper_inputs as inputs
import paper_rules as rules
from sessions import DAYS, DAY_SET
from study_output import aligned

# Changed only after Rawiri approves this source. The price provider's own lock applies as well.
ACTIVE = False
SOURCE = "Alpaca corporate actions"
# Alpaca searches by the day it processes a record. Its examples process a dividend when it is paid, about two weeks after the shares trade
# without it. So the search looks ahead as well. Its documents do not say whether a day after today is accepted.
BACK, AHEAD = timedelta(days=75), timedelta(days=120)
GROUP, LIMIT, PAGES, ROUNDS = 50, 1000, 20, 5
REPEAT = inputs.REPEAT
SYMBOL, CUSIP = re.compile(r"[A-Z0-9][A-Z0-9.-]{0,14}"), re.compile(r"[0-9A-Z*@#]{9}")
# type: (group in the answer, the share it happens to, its CUSIP, the day that decides who receives it, its numbers, other needed names)
SHAPES = {
    "cash_dividend": ("cash_dividends", "symbol", "cusip", "ex_date", ("rate",), ()),
    "forward_split": ("forward_splits", "symbol", "cusip", "ex_date", ("old_rate", "new_rate"), ()),
    "reverse_split": ("reverse_splits", "symbol", "old_cusip", "ex_date", ("old_rate", "new_rate"), ("new_cusip",)),
    "stock_dividend": ("stock_dividends", "symbol", "cusip", "ex_date", ("rate",), ()),
    "spin_off": ("spin_offs", "source_symbol", "source_cusip", "ex_date", ("source_rate", "new_rate"), ("new_symbol", "new_cusip")),
    "cash_merger": ("cash_mergers", "acquiree_symbol", "acquiree_cusip", "effective_date", ("rate",), ()),
    "stock_merger": ("stock_mergers", "acquiree_symbol", "acquiree_cusip", "effective_date", ("acquirer_rate", "acquiree_rate"), ("acquirer_symbol", "acquirer_cusip")),
    "stock_and_cash_merger": ("stock_and_cash_mergers", "acquiree_symbol", "acquiree_cusip", "effective_date", ("acquirer_rate", "acquiree_rate", "cash_rate"), ("acquirer_symbol", "acquirer_cusip")),
    "name_change": ("name_changes", "old_symbol", "old_cusip", "process_date", (), ("new_symbol", "new_cusip")),
    # Read and dated, but always settled by a person. Their terms do not say enough about what one share became.
    "unit_split": ("unit_splits", "old_symbol", "old_cusip", "effective_date", (), ()),
    "redemption": ("redemptions", "symbol", "cusip", "process_date", ("rate",), ()),
    "worthless_removal": ("worthless_removals", "symbol", "cusip", "process_date", (), ()),
    "rights_distribution": ("rights_distributions", "source_symbol", "source_cusip", "ex_date", ("rate",), ()),
    "partial_call": ("partial_calls", "symbol", "cusip", "process_date", (), ()),
    "reorganization": ("reorganizations", "symbol", "cusip", "effective_date", (), ()),
    "capital_gains_distribution": ("capital_gains_distributions", "symbol", "cusip", "ex_date", (), ())}
KINDS = {shape[0]: kind for kind, shape in SHAPES.items()}
SPLITS = ("forward_split", "reverse_split", "stock_dividend")
MERGERS = ("stock_merger", "stock_and_cash_merger")
AUTOMATIC = ("cash_dividend", *SPLITS, "spin_off", "cash_merger", *MERGERS)
OPTIONAL = ("payable_date", "record_date", "sub_type", "due_bill_on_date", "due_bill_off_date", "due_bill_redemption_date", "expiration_date")
ENDS = ("cash_merger", *MERGERS, "worthless_removal", "redemption")  # After these a bar under the same symbol is another company's.
PLAN = 2  # What is read for a rebalance. 1 was the holdings alone. 2 adds every share that is about to be bought.
LEAVE, SEPARATE, REPLACE = "leave out", "separate", "replace"  # What a person can settle about one record.
FINDINGS = (LEAVE, SEPARATE, REPLACE)


def _symbol(value):
    if not isinstance(value, str) or not SYMBOL.fullmatch(value):
        raise ValueError
    return value


def _cusip(value):
    if not isinstance(value, str) or not CUSIP.fullmatch(value):
        raise ValueError
    return value


def _date(value):
    if not isinstance(value, str) or str(date.fromisoformat(value)) != value:
        raise ValueError
    return value


def _rate(value):
    if isinstance(value, (str, bool)) or (amount := feeds.number(value)) <= 0:
        raise ValueError
    return format(amount.normalize(), "f")


def _currency(value):
    if not isinstance(value, str) or not re.fullmatch("[A-Z]{3}", value):
        raise ValueError
    return value


def _flag(value):
    if type(value) is not bool:
        raise ValueError
    return value


def parse(kind, item):
    """One record in plain fields. Without a usable ID and share the whole answer is refused. Any other gap is listed in `missing`."""
    _, symbol, cusip, day, numbers, names = SHAPES[kind]
    record = dict(id=str(UUID(item["id"])), kind=kind, symbol=_symbol(item[symbol]), missing=[])

    def take(name, field, read, needed=True):
        value = item.get(field)
        try:
            record[name] = None if value in (None, "") and not needed else read(value)
        except (TypeError, ValueError, ArithmeticError):
            record[name] = None
            record["missing"].append(field)

    take("cusip", cusip, _cusip, kind != "partial_call")
    take("process", "process_date", _date)
    take("day", day, _date)
    for field in numbers:
        take(field, field, _rate)
    for field in names:
        take(field, field, _cusip if field.endswith("cusip") else _symbol)
    if kind == "reverse_split":
        take("new_symbol", "new_symbol", _symbol, False)
    if kind == "stock_dividend":
        take("additional_rate", "additional_rate", _rate, False)
    if kind == "cash_dividend":
        for field in ("special", "foreign"):
            take(field, field, _flag)
    take("currency", "currency", _currency, False)
    record["details"] = {k: str(item[k]) for k in OPTIONAL if item.get(k) not in (None, "")}
    return record


def terms(record):
    """What decides the money and the shares. A changed payment date alone does not count, nor does "USD" filled in later."""
    kept = {k: v for k, v in record.items() if k not in ("id", "process", "details", "currency", "missing")}
    return dict(kept, currency=record["currency"] or "USD")


def stamp(record):
    return sha256(v1.encode(terms(record)).encode()).hexdigest()


def span(marked, today):
    """The processing days to search. It goes back far enough to see whether a record from the month before was changed or withdrawn."""
    first, last = min(marked)-BACK, today+AHEAD
    if first <= date(2026, 4, 30) and last >= date(2026, 4, 1):
        raise ValueError("Refused. The April 2026 reserve stays closed")
    return first, last


class Alpaca:
    """The real source. It refuses to exist until Rawiri approves it."""
    def __init__(self, paper):
        if not (ACTIVE and inputs.ACTIVE):
            raise ValueError("Locked. Rawiri has not approved corporate action records")
        if not paper:
            raise ValueError("Paper credentials are needed")
        self.paper = paper

    def __call__(self, query, token):
        return feeds.download(feeds.ALPACA_HOST, "/v1/corporate-actions?"+urlencode(dict(query, **({"page_token": token} if token else {}))), paper=self.paper)


def read(send, symbols, first, last, clock):
    """Every record for these symbols, and for the names they lead to. All of it or nothing.

    `data_quality=all` also returns announced records that still lack a date or CUSIP. They are kept, and marked as incomplete.
    """
    if first <= date(2026, 4, 30) and last >= date(2026, 4, 1) or first > last:
        raise ValueError("Refused. Expected a period that leaves the April 2026 reserve closed")
    records, asked, todo, done = {}, [], sorted(set(map(_symbol, symbols))), set()
    started = v1.check_time(clock())
    for _ in range(ROUNDS):
        if not todo:
            break
        for i in range(0, len(todo), GROUP):
            _group(send, todo[i:i+GROUP], first, last, clock, records, asked)
        done |= set(todo)
        # A renamed share, a buyer or a new company can have records of its own under another symbol.
        found = {r.get(k) for r in records.values() if r["symbol"] in done for k in ("new_symbol", "acquirer_symbol")}
        found |= {r["symbol"] for r in records.values() if r["kind"] == "name_change" and r["new_symbol"] in done}
        todo = sorted(found-done-{None})
    if todo:
        raise feeds.FeedError("The records lead to too many other names. Nothing was kept")
    return dict(source=SOURCE, first=str(first), last=str(last), symbols=sorted(done), asked=asked, started=started.isoformat(), finished=v1.check_time(clock()).isoformat(),
                records=sorted(records.values(), key=lambda r: (r["process"] or "", r["id"])))


def _group(send, symbols, first, last, clock, records, asked):
    query = dict(symbols=",".join(symbols), start=str(first), end=str(last), data_quality="all", sort="asc", limit=LIMIT)
    token, seen, wanted = None, set(), set(symbols)
    for _ in range(PAGES):
        asked.append([len(symbols), symbols[0], v1.check_time(clock()).isoformat()])
        raw = send(query, token)
        try:
            data = feeds.decode(raw)
            groups = data["corporate_actions"]
            if not isinstance(groups, dict) or not groups.keys() <= KINDS.keys():
                raise ValueError
            for group, items in groups.items():
                if items is not None and not isinstance(items, list):    # Only a list, or null, can say that there are none.
                    raise ValueError
                for item in items or ():
                    r = parse(KINDS[group], item)
                    if not {r["symbol"], r.get("new_symbol"), r.get("acquirer_symbol")} & wanted:
                        raise ValueError
                    if records.setdefault(r["id"], r) != r:       # One ID in two versions within one reading.
                        raise ValueError
            token = data.get("next_page_token")
            if token is not None and (not isinstance(token, str) or not 1 <= len(token) <= 2048 or not token.isprintable() or token in seen):
                raise ValueError
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError, RecursionError):
            raise feeds.FeedError("Invalid corporate action answer. Nothing was kept") from None
        if token is None:
            return
        seen.add(token)
    raise feeds.FeedError("Corporate action page limit reached. Nothing was kept")


def changes(before, after):
    """What the source changed since an earlier reading: [(change, record ID, holding's symbol, in plain words)].

    `late` means the event had already happened when the earlier reading was made. A record that is gone counts as withdrawn only if the new search would have shown it.
    """
    old, new = ({r["id"]: r for r in c["records"]} for c in (before, after))
    found = []
    for key, r in new.items():
        if key not in old:
            twin = next((o for o in old.values() if o["id"] not in new and terms(o) == terms(r)), None)
            late = r["day"] and r["day"] <= before["finished"][:10] and r["symbol"] in before["symbols"]
            found.append(("reissued", key, r["symbol"], f"the same record had the ID {twin['id']}") if twin else ("late" if late else "new", key, r["symbol"], describe(r)))
        elif old[key] != r:
            gone = [k for k in sorted(terms(r)) if terms(r)[k] != terms(old[key]).get(k)]
            found.append(("corrected" if gone else "details", key, r["symbol"], ", ".join(f"{k} {terms(old[key]).get(k)} is now {terms(r)[k]}" for k in gone) or "nothing that changes money or shares"))
    for key, r in old.items():
        if key not in new and seen(r, after) and not any(n["id"] not in old and terms(n) == terms(r) for n in new.values()):
            found.append(("withdrawn", key, r["symbol"], describe(r)))
    return sorted(found, key=lambda f: (f[2], f[0], f[1]))


def seen(record, capture):
    """Whether this search would have shown the record, had the source still held it."""
    return record["symbol"] in capture["symbols"] and record["process"] is not None and capture["first"] <= record["process"] <= capture["last"]


def describe(r):
    rate = {"cash_dividend": "pays {rate} a share", "stock_dividend": "{rate} shares for each one", "forward_split": "{new_rate} for {old_rate}", "reverse_split": "{new_rate} for {old_rate}",
            "spin_off": "{new_rate} {new_symbol} for {source_rate}", "cash_merger": "bought for {rate} a share", "stock_merger": "{acquirer_rate} {acquirer_symbol} for {acquiree_rate}",
            "stock_and_cash_merger": "{acquirer_rate} {acquirer_symbol} and {cash_rate} for {acquiree_rate}", "name_change": "becomes {new_symbol}"}.get(r["kind"], "")
    return f"{r['kind'].replace('_', ' ')} of {r['symbol']} on {r['day'] or 'an unknown day'} · {rate.format(**r)}".rstrip(" ·")


def positions(history, labels=None):
    """What must be known about each holding: its symbol then, the day of that symbol, its symbol now, since when it is held, and its last real price and day."""
    done = [e for e in history if e["kind"] == "rebalance"]
    if not done:
        return {}
    names = lambda events: {**rules._labels(events, "symbols"), **(labels or {})}
    # A symbol belongs to the day of the decision before the last real price. A share that waits without a price keeps both, also when it is renamed.
    last, latest, found, then = done[-1], names(history), {}, {}
    for i, e in enumerate(history):
        if e["kind"] == "decision":
            named = e["day"]
        elif e["kind"] == "rebalance":
            then[e["session"]] = names(history[:i]), named
    for key in sorted({k for b in last["books"].values() for k in b["holdings"]}):
        since = None
        for e in reversed(done):
            if not any(key in b["holdings"] for b in e["books"].values()):
                break
            since = e["session"]
        old, named = then[last["marked"][key]]
        found[key] = dict(symbols=[old[key], latest[key]], named=named, since=since, marked=last["marked"][key], mark=last["marks"][key])
    return found


def check_note(note):
    """What a person settled about one record, tied to its exact terms. If the source changes the record, the note no longer counts."""
    if not isinstance(note, dict) or set(note)-{"event"} != {"id", "of", "finding", "evidence"} or note["finding"] not in FINDINGS or ("event" in note) != (note["finding"] == REPLACE):
        raise ValueError(f"A settled record needs id, of, finding and evidence. The finding is {', '.join(FINDINGS)}, and {REPLACE} also needs the event")
    if not isinstance(note["evidence"], str) or not 10 <= len(note["evidence"].strip()) <= 2000 or not re.fullmatch("[0-9a-f]{64}", str(note["of"])):
        raise ValueError("A settled record needs its fingerprint, and evidence of 10 to 2,000 characters")
    if "event" in note and (not isinstance(note["event"], dict) or set(note["event"])-{"ref", "evidence"} != inputs.EVENT-{"evidence"} or not isinstance(note["event"]["ex"], str)):
        raise ValueError(f"The event of a settled record needs {', '.join(sorted(inputs.EVENT-{'evidence'}))}")
    return note


def current(key, ids, records, until, dates=()):
    """The symbol of a company at the open. If it is known by two, the dated renames must lead from both to one."""
    names = [s for s, k in ids.items() if k == key]
    if len(names) < 2:
        return None if not names else at_open(names[0], dates[names[0]], records, until)[0] or None if names[0] in dates else names[0]
    until = str(until)
    known = {n: dates[n] if n in dates else until for n in names}
    moves = {(r["day"], r["symbol"], r["new_symbol"]) for r in records if r["kind"] in ("name_change", "reverse_split") and r.get("new_symbol")
             and r["day"] and r["day"] <= until and r["symbol"] != r["new_symbol"]}
    # A name that somebody took by the day it is known was another company's until then. The list can also be behind, so nothing else limits it.
    start = {n: max((day for day, _, new in moves if new == n and day <= known[n]), default="") for n in names}
    now, taken = {n: n for n in names}, {n: known[n] if n in dates else start[n] for n in names}      # The symbol that each name has led to, and since when.
    for day, group in groupby(sorted(moves), key=lambda m: m[0]):
        group = [m[1:] for m in group]
        live = [n for n in names if start[n] <= day]
        ours, steps = {now[n] for n in live}, {}
        for n in live:
            to = {new for old, new in group if old == now[n]}
            into = {old for old, new in group if new in (to or {now[n]})}
            if len(to) > 1 or (len(into) != 1 if to else start[n] < day and into-ours):
                return None                                      # Two ways out, two ways in, or a stranger that takes a symbol we still have.
            if to:
                steps[n] = to.pop()
        now.update(steps)
        taken.update(dict.fromkeys(steps, day))
    if len(set(now.values())) != 1:
        return None
    # It can have ended itself. A bar under that symbol is then somebody else's.
    if any(r["kind"] in ENDS and r["symbol"] == now[n] and (r["day"] is None or r["day"] and taken[n] < r["day"] <= until) for r in records for n in names):
        return None
    return now[names[0]]


def picks(history):
    """The ranked shares that no book holds yet, {company ID: symbol}, and the day those symbols are from."""
    plan = rules._state(history)[1]
    held = positions(history)
    return ({k: plan["symbols"][k] for k, _ in plan["ranking"] if k not in held}, plan["day"]) if plan else ({}, None)


def dates(ids, given, day):
    """The day on which each symbol is known to mean its company: that of the decision, or the one a person gave with evidence."""
    return {s: given[s]["effective"] if s in given else str(day) for s in ids}


def at_open(symbol, since, records, until, linked=True, *, gaps=()):
    """The symbol at the open of the share that had `symbol` on the day `since`: (symbol, None).

    ("", why) means that share had ended by then, and (None, why) that the records cannot tell. A price is asked for in neither case.
    `linked` asks for one chain of security IDs as well. Whether a share left a symbol can be known without it.
    """
    until = str(until)
    path = Path(records, dict(symbols=[symbol, symbol], since=since, marked=since), until, gaps=gaps)
    names = {s for s, *_ in path.spans}
    renames = [r for r in records if r["kind"] == "name_change" or
               (r["kind"] == "reverse_split" and (r.get("new_symbol") or "new_symbol" in r["missing"]))]
    mine = {c for pair in path.links for c in pair if c}
    # A buyer often takes the symbol of the company it bought, on the same day. That end is not its own.
    before = lambda r: r["cusip"] not in mine and any(s == r["symbol"] and first == r["day"] for s, first, _ in path.spans)
    if gone := next((r for r in records if r["kind"] in ENDS and r["day"] and since < r["day"] <= until and path.ours(r) and not before(r)), None):
        return "", describe(gone)
    if path.reasons:
        return None, path.reasons[0]
    for r in records:
        if r["kind"] in ENDS and r["symbol"] in names and r["day"] is None:
            return None, f"{describe(r)}: no usable end date"
    for r in renames:
        if names & {r["symbol"], r["new_symbol"]} and (r["day"] is None or since < r["day"] <= until and r["new_symbol"] is None):
            return None, f"{describe(r)}: no usable {', '.join(r['missing'])}"
    if any(r["symbol"] == symbol != r["new_symbol"] and r["day"] == since for r in renames) and not any(r.get("new_symbol") == symbol and r["day"] == since for r in records):
        return None, f"{symbol} was given up on {since} itself, but the stock list of that day still shows it"
    # A matching ticker alone cannot connect two different securities. This
    # path starts at the decision, so all its links go forward in time.
    previous = None
    for name, first, last in path.spans if linked else ():
        if not first or last == "9999":
            continue
        links = {(r["cusip"], r["new_cusip"]) for r in renames
                 if r["symbol"] == name and r["day"] == last and r["new_symbol"] != name}
        if len(links) != 1:
            return None, f"{name} has conflicting security IDs on {last}"
        old, new = links.pop()
        if not old or not new or previous is not None and old not in _renumbered(previous, name, first, last, records):
            return None, f"{name} has no continuous security ID through {last}"
        previous = new
    return path.symbol, None


def _renumbered(cusip, name, first, last, records):
    """The security IDs that this share can have on the day `last`. A reverse split gives it a new one and often keeps the symbol."""
    same = sorted({(r["day"], r["cusip"], r["new_cusip"]) for r in records if r["kind"] in ("name_change", "reverse_split") and r["symbol"] == name and r.get("new_symbol") in (None, name)
                   and "new_symbol" not in r["missing"] and r["day"] and first <= r["day"] <= last and r["cusip"] and r["new_cusip"] and r["cusip"] != r["new_cusip"]})
    found = {cusip}
    for day, group in groupby(same, key=lambda m: m[0]):
        new = {after for _, before, after in group if before == cusip}
        if len(new) > 1:
            return set()
        if new:                                                  # On the last day itself the rename can name either.
            found, cusip = {*new, *([cusip] if day == last else ())}, *new
    return found


def taken_from(key, symbol, ids, dates, records, until, *, gaps=()):
    """The company that the stock list gives `symbol`, unless that company is `key`, or its records show that it had left the symbol by the open."""
    owner = ids.get(symbol, key)
    if owner == key or symbol in dates and at_open(symbol, dates[symbol], records, until, linked=False, gaps=gaps)[0] not in (None, symbol):
        return None
    return owner


class Path:
    """The symbols and CUSIPs one holding had, from dated renames only.

    On one day a share can leave a symbol and another take it. The IDs say nothing about which record comes first, so a day is read as a
    whole: a share moves once a day at most, and never on from a symbol that it took that same day.
    """
    def __init__(self, records, place, until, *, gaps=()):
        self.reasons, self.links, self.ended, (then, latest) = [], [], None, place["symbols"]
        moves = sorted((r for r in records if r.get("new_symbol") and r["kind"] in ("name_change", "reverse_split") and r["day"]), key=lambda r: (r["day"], r["id"]))
        named = place.get("named", place["marked"])              # A share can be renamed after the decision, on the very day of its price.
        self.spans, name, start = [], then, named
        for r in reversed(moves):                                # Back to when it was first held.
            if place["since"] < r["day"] <= named and r["new_symbol"] == name and r["symbol"] != name and (not self.links or r["day"] < start):
                self.spans.append((name, r["day"], start))
                self.links.append((r["cusip"], r["new_cusip"]))
                name, start = r["symbol"], r["day"]
        self.spans.append((name, "", start))
        name, start = then, named
        for day, group in groupby((r for r in moves if named < r["day"] <= str(until) and r["new_symbol"] != r["symbol"]), key=lambda r: r["day"]):
            group = list(group)
            if r := next((r for r in group if r["symbol"] == name), None):
                # A record ID cannot decide which company to price. Check every
                # step, including intermediate names and reverse splits.
                if len({m["new_symbol"] for m in group if m["symbol"] == name}) > 1:
                    self.reasons.append(f"{name} has conflicting destinations on {day}")
                    break
                if len({m["symbol"] for m in group if m["new_symbol"] == r["new_symbol"]}) > 1:
                    self.reasons.append(f"two shares take the symbol {r['new_symbol']} on {day}")
                    break
                self.spans.append((name, start, day))
                self.links.append((r["cusip"], r["new_cusip"]))
                name, start = r["new_symbol"], day
            # The buyer often takes the symbol, on that very day or later. The IDs must show that the end was ours and the new owner is another security.
            ended = {(r["day"], r["cusip"]) for r in records if r["kind"] in (*MERGERS, "cash_merger") and r["symbol"] == name and r["day"] and max(start, named) < r["day"] <= day and not r["missing"]}
            for r in group if day != start else ():
                if r["new_symbol"] != name:
                    continue
                if len(ended) == 1 and (end := next(iter(ended))) and r["cusip"] and r["new_cusip"] and end[1] not in (r["cusip"], r["new_cusip"]) and (not self.links or self.links[-1][1] == end[1]):
                    self.ended = end[0]
                    continue
                again = any(s == r["symbol"] for s, *_ in self.spans)
                self.reasons.append(f"its rename to {name} is recorded on two days" if again else f"{r['symbol']} takes the symbol {name} on {r['day']}, which this holding still uses")
            if self.ended:                                       # Whatever happens under the symbol from here on is not about this holding.
                break
        self.spans.append((name, start, self.ended or "9999"))
        # The same security cannot leave one symbol twice. Two notices for two days, with two destinations, are one change that was corrected.
        for r in moves:
            if named < r["day"] <= str(until) and r["new_symbol"] != r["symbol"] and (left := [(last, i) for i, (s, _, last) in enumerate(self.spans) if s == r["symbol"] and named < last < r["day"]]):
                if r["cusip"] and r["cusip"] in {c for pair in self.links for c in pair} and not any(s == r["symbol"] and last == r["day"] for s, _, last in self.spans):
                    self.reasons.append(f"{r['symbol']} was given up on {max(left)[0]}, and again on {r['day']}")
        # Two notices of one step that do not say the same. Their record IDs would choose which events are ours, so nobody may use the path as it is.
        self.unclear = [f"the notices for its rename to {s} on {first} do not say the same" for s, first, _ in self.spans if place["since"] < first
                        and len({(r["symbol"], r["cusip"], r["new_cusip"]) for r in moves if r["day"] == first and r["new_symbol"] == s != r["symbol"]}) > 1]
        # CUSIPs in the renames of a day when this holding took or left the same symbol. Those that are not its own belong to the other company.
        self.others = {(s, r["day"], c) for r in moves for s, first, last in self.spans if r["day"] in (first, last) and s in (r["symbol"], r["new_symbol"])
                       for c in (r["cusip"], r["new_cusip"]) if c}
        self.symbol, self.undated = name, None
        if latest not in (then, name) and name != then:
            self.reasons.append(f"the stock list calls it {latest}, but the dated renames lead to {name}")
        elif latest not in (then, name):
            self.symbol, self.undated = latest, f"{then} is now {latest} in the stock list, with no dated rename"
            self.spans.append((latest, named, "9999"))

        # A discarded move cannot establish that the ticker stayed put.
        # Include the day of the first mark, when a symbol can change hands.
        for symbol, day, r in gaps:
            if day and not place["since"] <= day <= str(until):
                continue
            if any(s == symbol and (not day or first <= day <= last) for s, first, last in self.spans) and not self._anyway(r, moves, records, place["since"], str(until)):
                self.reasons.append(f"{symbol}: no remaining rename evidence for {day or 'an undated move'} after leaving out {r['id']}")

    def _anyway(self, gone, moves, records, since, until):
        """True if this path makes the discarded move on another day before the open, and nothing else happened under its names or IDs in between.

        Then both days lead to the same symbol at the open and to the same events, so it does not matter which of the two notices was wrong.
        """
        spans, same = sorted(self.spans, key=lambda s: s[1]), lambda r: all(gone[k] in (None, r[k]) for k in ("new_symbol", "cusip", "new_cusip"))
        for (name, _, day), (new, *_) in zip(spans, spans[1:]):
            found = [r for r in moves if r["day"] == day and r["symbol"] == name and r["new_symbol"] == new]
            if name != gone["symbol"] or not found or not all(same(r) and not r["missing"] for r in found):
                continue
            first, last = sorted((gone["day"], day)) if gone["day"] else (since, until)
            ours = {name, new, *(r[k] for r in found for k in ("cusip", "new_cusip"))}
            return not any(r not in found and ours & {r[k] for k in ("symbol", "new_symbol", "cusip", "new_cusip", "acquirer_symbol", "acquirer_cusip") if r.get(k)}
                           and (r["day"] is None or first <= r["day"] <= last) for r in records)
        return False

    def cusips(self, records):
        """Groups of CUSIPs that a record links to each other. More than one group means more than one security."""
        groups = []
        for pair in [*self.links, *((r["cusip"], r["new_cusip"]) for r in records if r["kind"] == "reverse_split"), *((r["cusip"],) for r in records)]:
            joined = {c for c in pair if c}
            if not joined:
                continue
            touching = [g for g in groups if g & joined]
            groups = [g for g in groups if not g & joined]+[joined.union(*touching)]
        return groups

    def ours(self, r):
        """Whether a record is about this holding. A symbol can belong to another company before or after."""
        known = {c for pair in self.links for c in pair if c}
        names = [s for s, first, last in self.spans if s == r["symbol"]]
        if r["cusip"] not in known and (r["symbol"], r["day"], r["cusip"]) in self.others:
            return False
        inside = any(s == r["symbol"] and (r["day"] is None or first <= r["day"] <= last) for s, first, last in self.spans)
        return bool(names) and (inside or r["cusip"] in known)


def _near(a, b):
    """Within ten sessions of each other. Days that are not sessions count by the calendar."""
    if a in DAY_SET and b in DAY_SET:
        return abs(DAYS.index(a)-DAYS.index(b)) < REPEAT
    return abs((a-b).days) < REPEAT*7/5


def _twins(a, b, factors=()):
    """Two records that may be one event: the same kind of change with the same terms, close together. Different IDs prove nothing.

    `factors` are the splits of this share. One payout can be written in the share units before or after a split.
    """
    if a["id"] == b["id"] or not a["day"] or not b["day"] or not _near(date.fromisoformat(a["day"]), date.fromisoformat(b["day"])):
        return False
    if a["kind"] == b["kind"] == "cash_dividend":
        x, y = (round(Fraction(r["rate"])*1_000_000) for r in (a, b))
        return x == y or any(inputs.restated(x, y*f) or inputs.restated(x, y/f) for f in factors)
    if a["kind"] in SPLITS and b["kind"] in SPLITS:
        return ratio(a) == ratio(b)
    if a["kind"] == b["kind"] == "spin_off":
        return a["new_symbol"] == b["new_symbol"]
    return a["kind"] == b["kind"] or {a["kind"], b["kind"]} <= {"cash_merger", *MERGERS}


def ratio(r):
    """Shares afterwards for each share before, or None if the record contradicts itself or lacks a number."""
    if None in ((r["rate"],) if r["kind"] == "stock_dividend" else (r["new_rate"], r["old_rate"])):
        return None
    if r["kind"] == "stock_dividend":
        each = Fraction(r["rate"])                              # Alpaca: a 5% stock dividend is 1.05, and `additional_rate` is then 0.05.
        return each if each > 1 and (r["additional_rate"] is None or Fraction(r["additional_rate"]) == each-1) else None
    each = Fraction(r["new_rate"])/Fraction(r["old_rate"])
    return each if (each > 1) == (r["kind"] == "forward_split") and each != 1 else None


def event(r, ids, evidence=None):
    """One record as a dated event for `paper_inputs.compose`. Raises if its terms are not enough.

    Every record of this source has the same evidence. So `compose` refuses two payouts that may be one, whatever their IDs say, until a
    person adds separate evidence.
    """
    base = dict(ex=r["day"], cash=0, into=None, ratio=[1, 1], evidence=evidence or (SOURCE if r["kind"] == "cash_dividend" else f"{SOURCE} {r['id']}"))
    if r["currency"] not in (None, "USD"):
        raise ValueError(f"paid in {r['currency']}, not US dollars")
    if r["kind"] == "cash_dividend":
        if r["foreign"] and r["currency"] is None:
            raise ValueError("a foreign payout without a currency")
        cash = round(Fraction(r["rate"])*1_000_000)
        if not cash:
            raise ValueError("a payout too small to count")
        return dict(base, kind="dividend", cash=cash, ref=f"ALPACA:{r['id']}")
    if r["kind"] in SPLITS:
        if (each := ratio(r)) is None:
            raise ValueError("its share numbers contradict each other")
        return dict(base, kind="split", ratio=[each.numerator, each.denominator])
    if r["kind"] != "spin_off" and r["kind"] != "stock_merger" and r["currency"] is None:
        raise ValueError("cash without a currency. Nothing else can check a takeover's price")
    if r["kind"] == "cash_merger":
        return dict(base, kind="takeover", ratio=[0, 1], cash=round(Fraction(r["rate"])*1_000_000))
    symbol, top, bottom = (r["new_symbol"], r["new_rate"], r["source_rate"]) if r["kind"] == "spin_off" else (r["acquirer_symbol"], r["acquirer_rate"], r["acquiree_rate"])
    if symbol not in ids:
        raise ValueError(f"{symbol} is not in the stock list, so it has no company ID")
    each = Fraction(top)/Fraction(bottom)
    if r["kind"] == "stock_and_cash_merger" and Fraction(bottom) != 1:
        raise ValueError("it does not say how many shares the cash is for")
    cash = round(Fraction(r["cash_rate"])*1_000_000) if r["kind"] == "stock_and_cash_merger" else 0
    return dict(base, kind="spin" if r["kind"] == "spin_off" else "merger", ratio=[each.numerator, each.denominator], into=ids[symbol], cash=cash)


def entitled(records):
    """What one share received, worked out from the source's own numbers. It shares no step with `event` or `paper_inputs.compose`.

    Returns (shares left, {other symbol: shares}, [(payable day, USD for that one original share, shares it was paid on)]).
    """
    left, others, paid = Fraction(1), {}, []
    for r in sorted(records, key=lambda r: r["day"]):
        n = lambda field: Fraction(r[field])
        pay = lambda field: paid.append((r["details"].get("payable_date"), left*n(field), left))
        match r["kind"]:
            case "cash_dividend":
                pay("rate")
            case "stock_dividend":
                left += left*(n("rate")-1)
            case "forward_split" | "reverse_split":
                left = left*n("new_rate")/n("old_rate")
            case "spin_off":
                others[r["new_symbol"]] = others.get(r["new_symbol"], 0)+left/n("source_rate")*n("new_rate")
                if r.get("cash_rate"):                       # Only an event entered by a person has it: cash for fractions.
                    pay("cash_rate")
            case "cash_merger":
                pay("rate")
                left = Fraction(0)
            case "stock_merger" | "stock_and_cash_merger":
                if r["kind"] == "stock_and_cash_merger":
                    pay("cash_rate")
                others[r["acquirer_symbol"]] = others.get(r["acquirer_symbol"], 0)+left/n("acquiree_rate")*n("acquirer_rate")
                left = Fraction(0)
    return left, others, paid


def as_record(e, names):
    """An event entered by a person, in the shape `entitled` reads. So one such event does not switch the second calculation off for the rest.

    `names` gives the symbol of each company ID.
    """
    (top, bottom), cash = e["ratio"], Fraction(e["cash"], 1_000_000)
    kind, numbers = {"dividend": ("cash_dividend", dict(rate=cash)), "split": ("forward_split", dict(old_rate=bottom, new_rate=top)), "takeover": ("cash_merger", dict(rate=cash)),
                     "spin": ("spin_off", dict(source_rate=bottom, new_rate=top, cash_rate=cash, new_symbol=names.get(e["into"]))),
                     "merger": ("stock_and_cash_merger", dict(acquiree_rate=bottom, acquirer_rate=top, cash_rate=cash, acquirer_symbol=names.get(e["into"])))}[e["kind"]]
    return dict(numbers, kind=kind, day=e["ex"], details={})


def paired(booked, records, left=()):
    """{new record ID: old record ID} where the source gave the same record another ID. One for one, so a withdrawn payout cannot hide behind an equal one.

    `left` holds the copies a person left out. They were never the counted record.
    """
    known, found = {r["id"] for r in records}, {}
    fresh = [r for r in records if r["id"] not in booked and r["id"] not in left]
    for number, b in sorted(booked.items()):
        if number not in known and (again := next((r for r in fresh if r["id"] not in found and terms(r) == terms(b["record"])), None)):
            found[again["id"]] = number
    return found


def agrees(key, action, records, ids):
    """Shares and cash, each compared on its own with the second calculation. Returns the reasons they differ."""
    left, others, paid = entitled(records)
    shares = {k: Fraction(*r) for k, r in action.get("spun", {}).items()}
    if action["into"]:
        shares[action["into"]] = Fraction(*action["ratio"])
    expected = {ids[s]: n for s, n in others.items()}
    if left:
        expected[key] = left
    cash, slack, reasons = sum(x for _, x, _ in paid), 1+sum(n for *_, n in paid), []  # Every amount is rounded to a millionth once, and the total again.
    if shares != expected:
        reasons.append("two calculations of its shares differ")
    if abs(Fraction(action["cash"], 1_000_000)-cash) > Fraction(slack)/2_000_000:
        reasons.append("two calculations of its cash differ")
    return reasons


def _rename_gaps(records, named):
    """Keep uncertainty at each affected end of a move when all its notices were dismissed."""
    if len(records) == len(named):
        return ()
    kept = {r["id"] for r in named}
    moves = [r for r in named if r["kind"] in ("name_change", "reverse_split") and r["day"]
             and r.get("new_symbol") and r["new_symbol"] != r["symbol"] and not r["missing"]]
    covered = {(r["day"], field, r[field]) for r in moves for field in ("symbol", "new_symbol")}
    return [(r[field], r["day"], r) for r in records
            if r["id"] not in kept and r["symbol"] != r.get("new_symbol")
            for field in ("symbol", "new_symbol")
            if r.get(field) and (r["day"], field, r[field]) not in covered]


def collect(capture, held, until, ids, *, booked=None, used=None, settled=(), fresh=None, dates=None):
    """Dated events for each holding, and the holdings that must be withheld.

    held     from `positions`
    until    the session of the open being recorded
    ids      {symbol: company ID} from the checked stock list
    booked   {record ID: {"holding", "record"}} for records already counted in an earlier month
    used     from `paper_rules.counted`, payouts already counted, also those entered by hand
    settled  what a person decided, see `check_note`
    fresh    {company ID: symbol} for shares about to be bought, from `picks`
    dates    {symbol: the day on which `ids` is known to be right}

    A share about to be bought has no earlier price that could show a mix-up. So its symbol at the open comes from dated renames. If they cannot
    tell, `renamed` holds None and it gets no price: the rules leave its place in cash, as for any other missing price. `unsure` has the reason.

    The past is never rewritten. A record that arrives, changes or disappears after its month was saved withholds the holding.
    """
    notes, booked, used, until = {}, booked or {}, used or {}, str(until)
    for note in map(check_note, settled):
        if notes.setdefault(note["id"], note) is not note:
            raise ValueError(f"Two settled notes for the record {note['id']}")
    records, taken = capture["records"], {}
    present, again = {r["id"]: r for r in records}, paired(booked, records, {r["id"] for r in records if (n := notes.get(r["id"])) and n["finding"] == LEAVE and n["of"] == stamp(r)})

    def lost(number, b):
        """Why a record that is already in the books no longer stands, or None. A person's note about its present terms settles it."""
        r = present.get(number)
        note = notes.get(number)
        if note and note["finding"] == LEAVE and note["of"] == stamp(r or b["record"]):
            return None
        if r is None:
            return "withdrawn after it was counted" if seen(b["record"], capture) and number not in again.values() else None
        return "changed after it was counted" if stamp(r) != stamp(b["record"]) else None
    # A rename that a person left out leads nowhere. Its line below still says so.
    named = [r for r in records if not (r["kind"] == "name_change" and (n := notes.get(r["id"])) and n["finding"] == LEAVE and n["of"] == stamp(r))]
    gaps = _rename_gaps(records, named)
    result, dates = dict(events={}, renamed={}, withheld={}, booked={}, lines=[], by_hand=[], unsure={}), dates or {}
    for key, place in sorted(held.items()):
        path = Path(named, place, until, gaps=gaps)
        reasons, events, using, by_hand = [*path.reasons, *path.unclear], [], [], []
        # A payout of another holding, counted before we bought this one under the symbol that the other had then, is never this one's.
        theirs = lambda r: r["day"] and r["day"] <= place["since"] and booked.get(r["id"], dict(holding=key))["holding"] != key
        mine = sorted((r for r in records if path.ours(r) and not theirs(r)), key=lambda r: (r["day"] or "9999", r["id"]))
        say = lambda r, status: result["lines"].append((key, r["id"], describe(r), status))
        if path.undated:
            result["lines"].append((key, "", path.undated, "accepted, because the company ID is the same"))
        for r in mine:
            if r["day"] and r["day"] <= place["since"] and r["id"] not in booked:
                pass                                             # From before we held it, when the symbol could be another company's. It counts for nothing here.
            elif taken.setdefault(r["id"], key) != key:
                reasons.append(f"the record {r['id']} also belongs to {taken[r['id']]}")
        factors = {f for r in mine if r["kind"] in SPLITS and r["day"] and not r["missing"] and (f := ratio(r))}
        early = [r for r in mine if r["day"] and r["day"] <= place["since"] and r["id"] not in booked]   # Not ours to be paid, but a copy of it could be dated later.
        now = [r for r in mine if r["day"] and place["marked"] < r["day"] <= until and notes.get(r["id"], {}).get("finding") != LEAVE]
        if len(path.cusips([r for r in mine if r["day"] and place["since"] < r["day"] <= until and r["kind"] != "name_change"])) > 1:
            reasons.append("its records name more than one security (CUSIP)")
        for r in mine:
            note, old, why = notes.get(r["id"]), booked.get(r["id"]), None
            if note and note["of"] != stamp(r):
                reasons.append(f"{describe(r)}: changed since a person settled it")
                say(r, "WITHHELD")
                continue
            if note and note["finding"] == LEAVE:
                say(r, "left out by a person")
                continue
            if old and stamp(old["record"]) == stamp(r):
                say(r, "already counted")
                continue
            if old:
                why = "changed after it was counted in an earlier month"
            elif note and note["finding"] == REPLACE and (r["day"] is None or place["marked"] < r["day"] <= until):
                events.append(dict(note["event"], evidence=note["evidence"].strip()))
                by_hand.append((r, events[-1]))
                say(r, "replaced by a person's event")
                continue
            elif r["day"] is None:
                if r["process"] and r["process"] > until:
                    say(r, "waiting for its date")            # If it did happen already, the adjusted prices show it.
                    continue
                why = "no usable "+", ".join(r["missing"])
            elif r["day"] > until:
                say(r, "still to come")
                continue
            elif r["day"] <= place["since"]:
                say(r, "before it was held")
                continue
            elif r["day"] <= place["marked"]:
                if r["id"] in again or r["kind"] == "name_change":
                    say(r, "already counted under another ID" if r["id"] in again else "used for its name")
                    continue
                why = "arrived after its month was saved"
                if r["kind"] == "cash_dividend" and any(k == key and ex == r["day"] for k, ex, _ in used.values()):
                    why += ". A payout of that day is already in the books, and it may be this one, a correction or a second one"
            elif r["missing"]:
                why = "no usable "+", ".join(r["missing"])
            elif r["kind"] == "name_change":
                say(r, "used for its name")
                continue
            elif r["kind"] not in AUTOMATIC:
                why = "a person must settle this kind"
            elif date.fromisoformat(r["day"]) not in DAY_SET:
                why = "its day is not a US session"
            elif any(b["holding"] == key and _twins(b["record"], r, factors) for b in booked.values()) and not (note and note["finding"] == SEPARATE):
                why = "may be a payout or change that was already counted under another ID"
            elif any(_twins(x, r, factors) and SEPARATE not in (notes.get(y["id"], {}).get("finding") for y in (x, r)) for x in (*early, *now)):
                why = "may be one event recorded twice"
            else:
                try:
                    events.append(event(r, ids, note["evidence"].strip() if note else None))
                    using.append(r)
                except ValueError as exc:
                    why = str(exc)
            if why:
                reasons.append(f"{describe(r)}: {why}")
            say(r, "WITHHELD" if why else "used")
        for number, b in booked.items():                         # Also a record that was moved to another share, held or not.
            if b["holding"] == key and number not in {r["id"] for r in mine} and (why := lost(number, b)):
                reasons.append(f"{describe(b['record'])}: {why}"+(f". It is now: {describe(present[number])}" if number in present else ""))
                say(b["record"], "WITHHELD")
        if odd := sorted({e["into"] for e in events if e["into"]}-set(ids.values())):
            reasons.append(f"{odd[0]} is not a company in the stock list")
        if not any(e["kind"] in ("merger", "takeover") for e in events) and (owner := taken_from(key, path.symbol, ids, dates, named, until, gaps=gaps)):
            reasons.append(f"its symbol {path.symbol} belongs to {owner} in the stock list")
        after = {e["into"]: current(e["into"], ids, named, until, dates) for e in events if e["into"]}
        if odd := sorted(k for k, s in after.items() if s is None and k in ids.values()):
            reasons.append(f"{odd[0]} has more than one symbol, and the dated renames do not say which one it has at the open")
        if not reasons and events:
            reasons += _sound(key, events, using, place, until, ids, named, by_hand, after, gaps=gaps)
        if reasons:
            result["withheld"][key] = reasons
            continue
        if events:
            result["events"][key] = events
        if path.symbol != place["symbols"][1]:
            result["renamed"][key] = path.symbol
        result["renamed"].update(after)
        result["booked"].update({r["id"]: dict(holding=key, record=r) for r in (*using, *(r for r, _ in by_hand))})
        result["by_hand"] += [key] if by_hand else []
    for key, symbol in sorted((fresh or {}).items()):
        name, why = at_open(symbol, dates[symbol], named, until, gaps=gaps)
        if name and (owner := taken_from(key, name, ids, dates, named, until, gaps=gaps)):
            name, why = None, f"{name} belongs to {owner} in the stock list"
        if why:
            result["unsure"][key], result["renamed"][key] = why, None
            result["lines"].append((key, "", f"{symbol} is not bought", why))
        elif name != symbol:
            result["renamed"][key] = name
            result["lines"].append((key, "", f"{symbol} is now {name}", "used for its name"))
    for number, b in sorted(booked.items()):                     # A share that was replaced or sold since. Its past value is still in the books.
        if b["holding"] not in held and (why := lost(number, b)):
            result["withheld"].setdefault(b["holding"], []).append(f"{describe(b['record'])}: {why}")
    if odd := sorted(set(notes)-{r["id"] for r in records}-set(booked)):
        raise ValueError("Settled notes for records that do not exist · "+", ".join(odd[:3]))
    return result


def _sound(key, events, using, place, until, ids, records, by_hand, after, *, gaps=()):
    """The last checks on one holding whose records were each readable."""
    try:
        action = inputs.compose(key, events, date.fromisoformat(place["marked"]), date.fromisoformat(until))
    except ValueError as exc:
        return [str(exc)]
    own = {r["id"] for r in (*using, *(r for r, _ in by_hand))}  # A new company can take the symbol its parent leaves. These are the parent's.
    using = [*using, *(dict(as_record(e, {k: s for s, k in ids.items()}), symbol=r["symbol"]) for r, e in by_hand)]
    reasons = agrees(key, action, using, ids)
    for r in using:
        symbol = r.get("acquirer_symbol") or (r["kind"] == "spin_off" and r["new_symbol"])
        if not symbol:
            continue
        # The buyer's ticker in the terms is dated at delivery. The roster can
        # be newer. Neither an older ticker nor a later processing date proves
        # which shares the opening quote represents.
        day, expected = r["day"], after.get(ids[symbol])
        if "id" not in r and expected:                           # A person names the company, not a symbol. So go back from the open to the day of the deal.
            back = Path(records, dict(symbols=[expected, expected], since=str(date.fromisoformat(day)-timedelta(days=1)), marked=until), until)
            symbol = next(s for s, first, _ in back.spans if not first)
        security = r.get("acquirer_cusip") or r.get("new_cusip")
        # A spun-off company can inherit its parent's old ticker, and that rename is the parent's.
        parent = r["kind"] == "spin_off" and r.get("symbol") == symbol
        # Its own rename of that day is followed, if the security ID does not say it is another company's. The terms then name it as it was before.
        moved = any(x["kind"] == "name_change" and x["day"] == day and x["symbol"] == symbol != x["new_symbol"] and x["cusip"] in (None, security or x["cusip"]) and x["id"] not in own and not parent for x in records)
        begin = str(date.fromisoformat(day)-timedelta(days=1)) if moved else day
        received = Path(records, dict(symbols=[symbol, symbol], since=begin, marked=begin), until, gaps=gaps)
        if received.reasons or received.symbol != expected:
            reasons.append(f"{symbol}: the delivery and stock list disagree about the opening symbol")
        if security and received.links and received.links[0][0] != security:
            reasons.append(f"{symbol}: the first rename does not match the security ID in the terms")
        if any(new != old for (_, new), (old, _) in zip(received.links, received.links[1:])):
            reasons.append(f"{symbol}: its renames do not lead from one security ID to the next")
        known = {security, *(c for pair in received.links for c in pair)}-{None}
        # Even an identical ticker path can describe two different securities.
        # A record ID may order notices, but cannot choose between their terms.
        moves = [x for x in records if x["kind"] in ("name_change", "reverse_split")
                 and x.get("new_symbol") and x["symbol"] != x["new_symbol"]]
        for name, first, last in received.spans:
            if not first or last == "9999":
                continue
            links = {(x["cusip"], x["new_cusip"]) for x in moves
                     if x["symbol"] == name and x["day"] == last}
            if len(links) > 1:
                reasons.append(f"{name}: conflicting security IDs for the same delivery path on {last}")
        # A different firm leaving this ticker on delivery day is consistent
        # with the deal only if we can identify the arriving security.
        if security and not moved and not parent:
            arrivals = {(x["symbol"], x["new_cusip"]) for x in moves
                        if x["day"] == day and x["new_symbol"] == symbol}
            leaves = any(x["day"] == day and x["symbol"] == symbol for x in moves)
            if (arrivals or leaves) and (len(arrivals) != 1 or next(iter(arrivals))[1] != security):
                reasons.append(f"{symbol}: no unique matching security arriving on the delivery day")
        left = max(last for s, _, last in received.spans if s == symbol)
        for x in records:
            # The terms can name the ID of a record that is filed under a symbol which no rename shows.
            if x["id"] in own or not (x["symbol"] == symbol or x["cusip"] in known or received.ours(x)):
                continue
            if x["symbol"] == symbol and x["cusip"] and x["cusip"] not in known and x["day"] and x["day"] > left:
                continue                                         # Another security under a symbol that these shares had left.
            if x["day"] is None:
                reasons.append(f"{describe(x)}: an event on the received shares has no effective date")
            elif x["kind"] == "name_change":
                if begin < x["day"] <= until and x["missing"]:
                    reasons.append(f"{symbol}: incomplete rename of the received shares")
            elif day <= x["day"] <= until:
                reasons.append(f"{describe(x)}: the new shares had an event of their own before the open")
    if action["into"] is None and not action.get("spun") and not Fraction(place["mark"], 2) <= action["cash"] <= 2*place["mark"]:
        # Real, but rare: a bankruptcy, or an offer of twice the price. A person must have read it. The notice states the takeover alone, without earlier payouts.
        amount = next(f"{e['cash']/1e6:,.2f}" for e in events if e["kind"] == "takeover")
        if not any(e["kind"] == "takeover" and amount in re.findall(r"\d[\d,]*\.\d\d(?!\d)", e["evidence"]) for _, e in by_hand):
            reasons.append(f"the takeover pays {action['cash']/1e6:,.2f} for a share last priced {place['mark']/1e6:,.2f}. Check it. If the company's notice says so, "
                           f"settle the record with that event and write {amount} in its evidence")
    return reasons


def require(result):
    """Stop before any price is requested if a holding is withheld. The rule that one unexplained holding stops the month is unchanged."""
    if held := result["withheld"]:
        raise ValueError(f"{len(held)} holdings withheld, records are not enough · "+" · ".join(f"{k}: {'; '.join(why)}" for k, why in sorted(held.items())[:5]))
    return result["events"], result["renamed"]


def reconcile(before, after, records, today, renamed=None):
    """Compare a statement with what the records say it should be. Shares and cash are judged separately, so neither can hide the other.

    before, after  {"shares": {symbol: whole or fractional number as text}, "cash": USD as text}, with nothing bought or sold between them
    records        the records used, from `collect`. `today` is the day of the second statement
    renamed        {old symbol: new symbol}
    Returns [(item, expected, stated, state)], where state is OK, FRACTION, DUE LATER or DIFFERENT.
    """
    shares, cash, later, unclear, payouts, renamed = Counter(), Fraction(before["cash"]), Fraction(0), False, 0, renamed or {}
    for symbol, n in before["shares"].items():
        left, others, paid = entitled([r for r in records if r["symbol"] in (symbol, renamed.get(symbol))])
        shares.update({renamed.get(symbol, symbol): left*Fraction(n)})
        shares.update({s: x*Fraction(n) for s, x in others.items()})
        for payable, each, _ in paid:
            payouts += 1
            if payable is None:
                unclear = True
            if payable is not None and payable <= str(today):
                cash += each*Fraction(n)
            else:
                later += each*Fraction(n)
    rows = []
    for symbol in sorted({s for s, n in shares.items() if n} | set(after["shares"])):
        want, got = Fraction(shares.get(symbol, 0)), Fraction(after["shares"].get(symbol, "0"))
        rows.append((symbol, want, got, "OK" if want == got else "FRACTION" if want.denominator > 1 and got == want.numerator//want.denominator else "DIFFERENT"))
    got, slack = Fraction(after["cash"]), Fraction(payouts, 200)  # Each payout is rounded to a cent.
    rows.append(("cash", cash, got, "OK" if abs(got-cash) <= slack and not unclear else "DIFFERENT"))
    if later:
        rows.append(("cash not paid yet" if not unclear else "cash without a payment date", later, Fraction(0), "DUE LATER" if not unclear else "DIFFERENT"))
    return rows


def terminal(result):
    print("\nCorporate actions · INVENTED RECORDS · nothing requested or saved\n")
    aligned([("Holding", "Record", "What happens to it")]+[(key, what, status) for key, _, what, status in result["lines"]])
    for key, why in sorted(result["withheld"].items()):
        print(f"\nWITHHELD · {key}\n  "+"\n  ".join(why))


def example():
    """One invented holding for each case a person will meet."""
    from paper_fakes import Notices
    feed = Notices()
    feed.add("cash_dividend", "AAA", "2027-01-15", rate=0.25, payable_date="2027-01-29", process_date="2027-01-29")
    feed.add("forward_split", "AAA", "2027-01-20", old_rate=1, new_rate=2)
    feed.add("stock_dividend", "BBB", "2027-01-12", rate=1.05)
    feed.add("stock_dividend", "BBB", "2027-01-12", rate=1.05, process_date="2027-01-13")
    feed.add("name_change", "CCC", "2027-01-19", new_symbol="CCX")
    feed.add("cash_merger", "DDD", "2027-01-21", rate=31.5, currency="USD")
    feed.add("cash_dividend", "EEE", "2027-02-10", rate=0.4)
    places = {f"CIK-{i}": dict(symbols=[s, s], since="2027-01-04", marked="2027-01-04", mark=30_000_000) for i, s in enumerate(("AAA", "BBB", "CCC", "DDD", "EEE"), 1)}
    at = v1.datetime(2027, 2, 1, 17, tzinfo=NY)
    first, last = span([date(2027, 1, 4)], at.date())
    capture = read(feed, [s for p in places.values() for s in p["symbols"]], first, last, lambda: at)
    return collect(capture, places, date(2027, 2, 1), {p["symbols"][0]: k for k, p in places.items()})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--demo", action="store_true", required=True, help="Show each case with invented records. Offline")
    parser.parse_args(argv)
    terminal(example())
    print(f"\nReal source · {'open' if ACTIVE and inputs.ACTIVE else 'LOCKED'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
