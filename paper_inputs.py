"""Restricted inputs for the paper trading rules. Refuses any date outside the plan before asking for it.

The real provider is locked. Everything here is tested with invented responses.
"""
import argparse
from collections import Counter
from datetime import date
import errno
from fractions import Fraction
import re
import sys
import time
from typing import NamedTuple
from urllib.parse import urlencode

from aegis import NY, NZ
import feeds
import forward_paper as v1
import paper_identity
import paper_rules as rules
from sessions import DAYS, DAY_SET, close, no_session
import stock_list
from study_output import aligned

# Changed only after Rawiri approves 2026 daily prices as ranking inputs. The approval goes in HANDOFF.md.
ACTIVE = False
RESERVE = (2026, 4)
BATCH = {"raw": 50, "split": 200, "all": 200}
EVENT = {"kind", "ex", "ratio", "cash", "into", "evidence"}
EVENTS = ("split", "dividend", "spin", "merger", "takeover")
TICK = Fraction(100)  # Allow for prices rounded to USD 0.0001.
PAGES, PAUSE = 60, 0.35
REFUSALS = 25  # More than this suggests a fault in the request, not odd symbols.
ROSTER = {"id", "symbol", "issuer", "sector", "kind", "listed", "evidence", "checked"}
REPEAT = 10  # Sessions. Two equal payouts closer than this are one payout recorded twice, unless each has its own reference.
NOTICE = {"kind", "source", "published"}
NO_TRADING = ("full-day halt", "no trading")  # A halt for part of a day proves nothing about the rest of it.


# Errors that come from our own keys, request, computer or internet connection. Everything else means the prices could not be had.
LOCAL = "|".join(str(getattr(errno, n)) for n in ("EPERM", "ENOENT", "EACCES", "ENOMEM", "ENFILE", "EMFILE", "ENOSPC", "EROFS", "EDQUOT", "EADDRNOTAVAIL", "ENETDOWN", "ENETUNREACH", "EHOSTUNREACH"))
OWN_FAULT = re.compile(r"(?:^|· )(?:\w+: HTTP 4(?!08|29)\d\d|\w+: \[Errno (?:" + LOCAL + r")\]|(?:PermissionError|FileNotFoundError|IsADirectoryError|NotADirectoryError|gaierror)\b)"
                       r"|denied|Blocked|TLS trust|TLS certificate")
# The only words that make a failure the provider's. Anything else happened on this computer, or nobody knows, so it is never an excuse.
# Each one describes a complete answer, such as HTTP 503. `feeds` checks that its headers, and any end it declared, really arrived. A connection that ended without one is in `paper_rules.NO_ANSWER`, because
# this Mac, its network or a firewall can cause it too. "network error" is in neither. `feeds` says it for whatever it does not recognise.
SERVICE_FAULT = re.compile(r"(?:FeedError|ProviderUnavailable|RateLimit): (?:HTTP (?!4)\d\d\d\b|HTTP 4(?:08|29)\b|rate limited"
                           r"|unexpected compression|empty or oversized|Invalid price response|Invalid page token|Page limit reached)")
FINER = re.compile(r"[.,]\d*[1-9]")  # A fraction of a second that is not zero.
MORE, DONE, REFUSED, FAILED, UNSENT = "more", "done", "refused", "failed", "unsent"  # How one request ended.


def told(exc):
    """An error in the words that are saved, with whatever caused it. A provider error can hide that this computer was offline."""
    parts, bad = [], feeds.untrusted(exc)
    while exc is not None and len(parts) < 4:
        parts.append(f"{type(exc).__name__}: {exc}")
        exc = exc.__cause__
    said = " · ".join(parts)
    return (said if bad is None or "TLS certificate" in said[:500] else "TLS certificate verification failed · "+said)[:500]


def blame(error):
    """Whose failure a saved error describes. It is worked out again from the same words when the journal is checked."""
    if OWN_FAULT.search(error):
        return rules.OURS
    return rules.PROVIDER if SERVICE_FAULT.match(error) else rules.UNCLEAR if rules.technical(error) else rules.OURS


class Request(NamedTuple):
    adjustment: str  # "raw", "split", or "all", which includes splits and dividends
    first: date
    last: date
    names: date | None = None  # The day on which each symbol means its company. Without it Alpaca takes the day of the request.


def _safe(request):
    days = [d for d in DAYS if request.first <= d <= request.last]
    if request.adjustment not in BATCH or not days or request.first not in DAY_SET or request.last not in DAY_SET:
        raise ValueError("Expected US sessions and a known adjustment")
    if any((d.year, d.month) == RESERVE for d in days):
        raise ValueError("Refused. The April 2026 reserve stays closed")
    return request


def ranking_plan(day):
    """The only three requests a decision may make. No continuous year is ever fetched."""
    w = v1.schedule(day)
    if v1.protected(w):
        raise ValueError("Refused. The April 2026 reserve stays closed")
    return tuple(map(_safe, (Request("raw", w["liquid"][0], w["liquid"][-1], day), Request("all", w["start"], w["start"], day),
                             Request("all", w["end"], w["end"], day))))


def opening_plan(day, marked, first=None):
    """Raw, split-adjusted and fully adjusted opens on the rebalance day, and on the days existing holdings were last priced.

    `first` is the first opening of this test, 4 January 2027 at the earliest. So no opening price of 2026 can be asked for.
    """
    opening = v1.schedule(day)["opening"].date()
    marked = tuple(marked)
    earliest = rules.first_opening([])
    first = earliest if first is None else first
    if first < earliest or first > opening or any(d < first for d in marked):
        raise ValueError("A holding cannot have a price from before the first portfolio. No request was made")
    if any(d >= opening for d in marked):
        raise ValueError("A holding cannot have been priced after this rebalance")
    return tuple(_safe(Request(kind, d, d, opening)) for d in sorted({opening, *marked}) for kind in BATCH)


def held_plan(day, history, marked):
    """Every prior mark must belong to a completed rebalance in this account."""
    marked = tuple(marked)
    plan = opening_plan(day, marked, rules.first_opening(history))
    sessions = {date.fromisoformat(e["session"]) for e in history if e["kind"] == "rebalance"}
    if not sessions.issuperset(marked):
        raise ValueError("A holding needs a price from a recorded rebalance. No request was made")
    return plan


class Reader:
    """`send(request, symbols, token)` returns one raw page. Requests outside `allowed` never reach it."""
    def __init__(self, allowed, send, ready, clock, until=None, announce=None):
        self.allowed, self.send, self.ready, self.clock, self.until = frozenset(map(_safe, allowed)), send, ready, clock, until
        self.announce = announce  # Told about the first request just before it is sent.
        self.asked, self.fetches = [], []  # Every group sent, with its time and how it ended, and what each group was part of. See `replay`.
        self.rejected, self.refused, self.pages, self.why = [], [], 0, Counter()
        self.fault = None  # Why the last request failed, in the words of `paper_rules.CAUSES`.
        self.idle = set()  # (symbol, session) the provider reports with no trading at all.
        self.outside, self._dated = [], set()  # Sound bars dated on a day without a regular session. Kept apart and never used.

    def fetch(self, request, symbols):
        """{symbol: {session: (open, close, volume)}} in USD millionths. Missing stays missing."""
        if request not in self.allowed:
            raise ValueError("Refused. That request is not in the approved plan")
        if v1.check_time(self.clock()) < self.ready:
            raise ValueError("Too early. The day's data is not final")
        symbols = sorted(symbols)
        if len(set(symbols)) != len(symbols):
            raise ValueError("Duplicate symbols")
        self.fetches.append([request.adjustment, str(request.first), str(request.last), symbols])
        found, size = {}, BATCH[request.adjustment]
        for i in range(0, len(symbols), size):
            self._batch(request, symbols[i:i+size], found)
        return found

    def _late(self, now):
        return self.until is not None and now >= self.until

    def _failed(self, exc, cause=rules.PROVIDER):
        self.fault = cause
        if cause != rules.OURS:
            self.asked[-1][-1] = FAILED
        return exc

    def _unusable(self, raw, said):
        """The provider's fault only if the whole answer is known to be here. Thena decided this on 24 December 2026 (U49)."""
        if isinstance(raw, feeds.Unframed):
            return self._failed(feeds.FeedError("unverified end of the response. "+said), rules.UNCLEAR)
        return self._failed(feeds.FeedError(said))

    def _batch(self, request, symbols, found):
        token, seen = None, set()
        for _ in range(PAGES):
            if pace := getattr(self.send, "pace", None):     # Any waiting comes before the clock is read, never between that and the request.
                pace()
            now = v1.check_time(self.clock())
            if self._late(now):
                raise ValueError("The deadline has passed. No further request was made")
            line = [request.adjustment, str(request.first), str(request.last), len(symbols), symbols[0], now.isoformat(), FAILED]
            if self.announce and not self.asked:
                self.announce(line[:-1])                     # Saving the note can be slow, so the clock is read again.
                if self._late(v1.check_time(self.clock())):
                    self.asked.append([*line[:-1], UNSENT])
                    raise ValueError("The deadline passed while the try was being noted. No request was made")
            self.asked.append(line)
            try:
                raw = self.send(request, symbols, token)
            except (ValueError, OSError) as exc:
                refused = isinstance(exc, feeds.FeedError)
                if refused and token is None and str(exc).startswith("HTTP 400"):
                    line[-1] = REFUSED
                    return self._split(request, symbols, found)
                self._failed(exc, blame(told(exc)))
                raise
            self.pages += 1
            try:
                data = feeds.decode(raw)
                groups = {} if data["bars"] is None else data["bars"]
                if not isinstance(groups, dict) or not groups.keys() <= set(symbols):
                    raise ValueError
                for symbol, bars in groups.items():
                    if not isinstance(bars, list):               # An empty text or group is damage, not "no prices".
                        raise ValueError
                    for bar in bars:
                        self._bar(request, symbol, bar, found)
                token = data.get("next_page_token")
            except (KeyError, TypeError, ValueError, AttributeError, OverflowError, RecursionError):
                raise self._unusable(raw, "Invalid price response. Nothing was kept") from None
            line[-1] = DONE if token is None else MORE
            if token is None:
                return
            if not isinstance(token, str) or not 1 <= len(token) <= 2048 or not token.isprintable() or token in seen:
                raise self._unusable(raw, "Invalid page token")
            seen.add(token)
        raise self._failed(feeds.FeedError("Page limit reached"))

    def _split(self, request, symbols, found):
        """The provider refuses a whole group over one symbol it does not know. Find it and leave it out, visibly."""
        if len(symbols) > 1:
            half = len(symbols)//2
            self._batch(request, symbols[:half], found)
            self._batch(request, symbols[half:], found)
            return
        self.refused.append(symbols[0])
        if len(self.refused) > REFUSALS:
            raise self._failed(feeds.FeedError("The provider refused too many symbols. Nothing was kept"), rules.OURS)

    def _bar(self, request, symbol, bar, found):
        stamp = v1.datetime.fromisoformat(bar["t"])
        if stamp.utcoffset() is None:
            raise ValueError
        local = stamp.astimezone(NY)
        day = local.date()
        rows = found.setdefault(symbol, {})
        # A day's bar starts at midnight exactly. Fractions are read from the text, because Python drops the finest ones.
        if (local.hour, local.minute, local.second) != (0, 0, 0) or FINER.search(bar["t"]) or not request.first <= day <= request.last or day in rows:
            raise ValueError
        if day not in DAY_SET:
            return self._aside(request, symbol, day, bar)
        try:
            opening, high, low, last, volume = (feeds.number(bar[k]) for k in ("o", "h", "l", "c", "v"))
            # Adjusted volume is never used, and a split can leave it with a fraction.
            sound = request.adjustment != "raw" or (volume > 0 and volume == int(volume))
            if not sound:
                if volume == 0:
                    self.idle.add((symbol, day))
                raise feeds.FeedError("no volume" if volume == 0 else "fractional volume")
            if not (0 < low <= opening <= high and low <= last <= high):
                raise feeds.FeedError("open or close outside the day's range")
            values = tuple(int((x*1_000_000).to_integral_value()) for x in (opening, last))
            if min(values) < 1:
                raise feeds.FeedError("price too small")
        except (KeyError, feeds.FeedError) as exc:
            reason = "missing field" if isinstance(exc, KeyError) else str(exc)
            self.why[reason] += 1
            # Kept visible and treated as missing. Never repaired.
            self.rejected.append(dict(symbol=symbol, session=str(day), adjustment=request.adjustment, reason=reason,
                                      bar={k: str(bar[k])[:40] for k in ("o", "h", "l", "c", "v") if k in bar}))
            return
        rows[day] = (*values, int(volume))

    def _aside(self, request, symbol, day, bar):
        """Keep a sound bar dated on a weekend or holiday apart. Its prices and volume are never used, and never moved to another day.

        Evening trading can explain such a bar. `expected` says whether it does. Anything damaged, repeated or outside the request still
        makes the whole answer unusable, as before.
        """
        key, (opening, high, low, last, volume) = (request, symbol, day), (feeds.number(bar[k]) for k in ("o", "h", "l", "c", "v"))
        if key in self._dated or not (0 < low <= opening <= high and low <= last <= high) or volume <= 0 or request.adjustment == "raw" and volume != int(volume):
            raise ValueError
        self._dated.add(key)
        name, expected = no_session(day)
        self.outside.append(dict(symbol=symbol, date=str(day), day=name, expected=expected, adjustment=request.adjustment, bar={k: str(bar[k])[:40] for k in ("o", "h", "l", "c", "v")}))

    def facts(self):
        """What was asked for, refused, thrown away or set aside. Saved with the record it led to."""
        return dict(asked=self.asked, refused=sorted(self.refused), rejected=self.rejected, outside=self.outside)


def set_aside(outside):
    """[(date, day, expected, bars, symbols)] for the bars kept apart, oldest first. One line for each date."""
    found = {}
    for b in outside:
        found.setdefault((b["date"], b["day"], b["expected"]), []).append(b["symbol"])
    return [(*k, len(names), len(set(names))) for k, names in sorted(found.items())]


def outside_lines(outside):
    """The bars kept apart, in plain words. Empty when there are none."""
    return [f"Set aside, not used · {day} is a {name} without a regular session · {bars:,} bars for {symbols:,} stocks · "
            + ("evening trading explains it" if expected else "NOT EXPLAINED by evening trading. Ask the provider")
            for day, name, expected, bars, symbols in set_aside(outside)]


class Alpaca:
    """The real provider. Refuses to exist until paper trading is approved."""
    def __init__(self, paper, pause=time.sleep):
        if not ACTIVE:
            raise ValueError("Locked. Rawiri has not approved 2026 daily ranking inputs")
        if not paper:
            raise ValueError("Paper credentials are needed")
        self.paper, self.pause = paper, pause

    def pace(self):
        """Wait between requests. `Reader` calls this before it reads the clock."""
        self.pause(PAUSE)

    def __call__(self, request, symbols, token):
        query = dict(symbols=",".join(symbols), timeframe="1Day", feed="sip", adjustment=request.adjustment,
                     start=f"{request.first}T00:00:00Z", end=close(request.last).strftime("%Y-%m-%dT%H:%M:%SZ"), sort="asc", limit=3000)
        if request.names:                                    # A share can be renamed, and its old symbol reused, before we ask.
            query["asof"] = str(request.names)
        if token:
            query["page_token"] = token
        return feeds.download(feeds.ALPACA_HOST, "/v2/stocks/bars?"+urlencode(query), paper=self.paper)


def proven(row, captured, session=None, item=None):
    """The type, or unknown if its evidence is too weak, or if a common stock is known only by its symbol. See `stock_list.supported`."""
    recent = not stock_list.supported(row, session, captured, item)
    nameless = row["kind"] == "common" and row["id"] in (row["symbol"], "SYMBOL-"+row["symbol"])
    return "unknown" if not recent or nameless else row["kind"]


def roster(doc, day, now):
    """A dated stock list with a reason for every classification.

    Old evidence, or a common stock known only by its symbol, is treated as an unknown type. Symbols get reused.
    `continuity` is optional: {symbol: proof that the share is unchanged since evidence that is 101 to 125 days old}. Such a
    row also needs `listing`, today's record of the same share from another source. See `stock_list.LISTING`.
    `given` is optional too: the company IDs that a person added, each with its evidence. See `paper_identity`.
    """
    w = v1.schedule(day)
    if not isinstance(doc, dict) or set(doc)-{"continuity", "given"} != {"schema", "source", "captured", "rows"} or not isinstance(doc.get("continuity", {}), dict) or doc["schema"] != 1:
        raise ValueError("Unexpected stock list format")
    if not isinstance(doc["source"], str) or not doc["source"].strip():
        raise ValueError("The stock list needs a source")
    if not w["ready"] <= v1.check_time(v1.datetime.fromisoformat(doc["captured"])) <= v1.check_time(now) < w["opening"]:
        raise ValueError("The stock list was not captured inside the decision window")
    for row in doc["rows"]:
        if set(row)-{"listing"} != ROSTER or row["kind"] not in rules.KINDS:
            raise ValueError("Unexpected stock list row")
        if row["kind"] != "unknown" and (not isinstance(row["evidence"], str) or not row["evidence"].strip()):
            raise ValueError(f"No evidence for the type of {row['symbol']}")
    if len({r["symbol"] for r in doc["rows"]}) != len(doc["rows"]) or len({r["id"] for r in doc["rows"]}) != len(doc["rows"]):
        raise ValueError("Duplicate listing")
    paper_identity.check_roster(doc.get("given", {}), doc["rows"], v1.datetime.fromisoformat(doc["captured"]), day)
    captured, unchanged = v1.datetime.fromisoformat(doc["captured"]), doc.get("continuity", {})
    if odd := sorted(set(unchanged)-{r["symbol"] for r in doc["rows"]}):
        raise ValueError("Continuity records for symbols that are not listed · "+", ".join(odd[:5]))
    return [dict(row, kind=proven(row, captured, day, unchanged.get(row["symbol"]))) for row in doc["rows"]]


def notice(item, clock):
    """Proof that a stock did not trade for a whole session, and that it was public when the inputs were captured. `clock` gives that time."""
    if not isinstance(item, dict) or set(item) != NOTICE or item["kind"] not in NO_TRADING or not isinstance(item["source"], str) or not item["source"].strip():
        raise ValueError(f"A halt needs {', '.join(sorted(NOTICE))}, and its kind must be {' or '.join(NO_TRADING)}")
    published = stock_list.moment(item["published"]) if isinstance(item["published"], str) else None
    if not isinstance(published, v1.datetime) or published > v1.check_time(clock()):
        raise ValueError("A halt notice needs the exact time it was published, before the inputs were captured")


def unchecked(days, opens, actions):
    """{holding: reason} for each holding whose old and new prices could not be compared. No other gap is allowed."""
    gone = {k: a["into"] for k, a in actions.items() if a["into"] != k}
    return {k: "ended for cash" if k in gone and gone[k] is None else f"became {gone[k]}" if k in gone else "no opening price"
            for k in days if k in gone or k not in opens}


def ranking_rows(day, listings, reader, plan=None, halts=None):
    """Join the stock list and prices into the exact rows `paper_rules.decide` freezes.

    `halts` is {symbol: {session: notice}} for whole sessions without trading that the provider leaves out. See `notice`.
    """
    raw_plan, start, end = plan or ranking_plan(day)
    if odd := sorted(set(halts or {})-{r["symbol"] for r in listings}):
        raise ValueError("Halts for symbols that are not listed · "+", ".join(odd[:5]))
    for s, found in (halts or {}).items():  # Before anything is fetched.
        if not isinstance(found, dict) or not found:
            raise ValueError(f"The halt recorded for {s} has no sessions")
        for item in found.values():
            notice(item, lambda: reader.clock())
    wanted = {r["symbol"] for r in listings if r["kind"] in ("common", "unknown")}
    raw = reader.fetch(raw_plan, wanted)
    # Nothing more is needed for a stock with no prices, or one already excluded for closing below $5.
    keep = {s for s in wanted if raw.get(s) and raw[s].get(day, (0, 5_000_000))[1] >= 5_000_000}
    ends = {r.first: reader.fetch(r, keep) for r in (start, end)}
    rows, idle = [], {}
    for name, d in reader.idle:
        idle.setdefault(name, []).append((name, d))
    for s, found in (halts or {}).items():
        for d in found:
            if date.fromisoformat(d) not in DAY_SET or date.fromisoformat(d) in raw.get(s, {}) or not raw_plan.first <= date.fromisoformat(d) <= raw_plan.last:
                raise ValueError(f"The halt recorded for {s} on {d} is outside the window, or the provider shows trading")
            idle.setdefault(s, []).append((s, date.fromisoformat(d)))
    for item in listings:
        s = item["symbol"]
        rows.append(dict({k: item[k] for k in ("id", "symbol", "issuer", "sector", "kind", "listed")},
                         raw={**{str(d): [0, 0] for name, d in idle.get(s, ())}, **{str(d): [v[1], v[2]] for d, v in raw.get(s, {}).items()}},
                         adjusted={str(d): got[s][d][1] for d, got in ends.items() if d in got.get(s, {})}))
    return rows


def mark_days(history):
    """The session each current holding last had a real price. Waiting on a merger partner does not renew it."""
    done = [e for e in history if e["kind"] == "rebalance"]
    if not done:
        return {}
    held = {k for b in done[-1]["books"].values() for k in b["holdings"]}
    return {k: date.fromisoformat(done[-1]["marked"][k]) for k in sorted(held)}


def restated(cash, amount):
    """Whether `cash`, a payout in whole USD millionths, could be `amount` written in today's share units. A notice may round it, to whole cents at most."""
    unit = next(u for u in (10_000, 1000, 100, 10, 1) if cash % u == 0)
    return abs(cash-amount) <= Fraction(unit, 2)


def compose(key, events, after, until):
    """What one old share became, from dated events in order. Payouts stay in cash until the rebalance.

    `cash` is USD millionths per share held just before that event. A spin-off gives `ratio` shares of the new company
    `into` for each share held, plus any cash actually paid for fractions. Its shares are never treated as cash.

    A dividend may carry `ref`, the reference its source gives that one payout. Two payouts on one day, or two equal
    payouts close together, also when a split between them only changed the share units, are only accepted when both have a reference and separate evidence. Otherwise they may be
    one payout recorded twice, and a person must decide.
    """
    shares, cash, into, seen, spun, refs = Fraction(1), Fraction(0), key, {}, {}, {}
    for e in sorted(events, key=lambda e: (e["ex"], str(e.get("ref", "")))):
        if set(e)-{"ref"} != EVENT or e["kind"] not in EVENTS or not isinstance(e["evidence"], str) or not e["evidence"].strip():
            raise ValueError(f"An event for {key} needs {', '.join(sorted(EVENT))}")
        day, kind = date.fromisoformat(e["ex"]), e["kind"]
        if not after < day <= until or day not in DAY_SET:
            raise ValueError(f"The {kind} for {key} is not dated between its last price and this open")
        if into != key:
            raise ValueError(f"{key} has an event after its shares were replaced")
        if "ref" in e:
            if kind != "dividend" or not isinstance(e["ref"], str) or not rules.REFERENCE.fullmatch(e["ref"]):
                raise ValueError(f"Only a dividend can carry a reference, and it cannot be blank or contain spaces · {key}")
            if (ref := rules.reference(e["ref"])) in refs:
                same = refs[ref] == {k: e[k] for k in ("ex", "cash")}
                raise ValueError(f"{key} has the payout {e['ref']} {'twice' if same else 'in two versions that disagree'}")
            refs[ref] = {k: e[k] for k in ("ex", "cash")}
        distinct = lambda other: "ref" in e and "ref" in other and e["evidence"].strip() != other["evidence"].strip()
        if any(not distinct(old) for old, _ in seen.get(day, ())):
            raise ValueError(f"{key} has two events on {day}. One may be recorded twice. Combine them, or give each dividend its own reference and evidence")
        same = lambda old, held: e["cash"] == old["cash"] or held != shares and restated(e["cash"], held*old["cash"]/shares)
        if kind == "dividend" and any(same(old, held) and DAYS.index(day)-DAYS.index(d) < REPEAT and not distinct(old) for d, group in seen.items() for old, held in group):
            raise ValueError(f"{key} has the same payout twice within {REPEAT} sessions. Check whether it was recorded twice")
        seen.setdefault(day, []).append((e, shares))
        top, bottom = e["ratio"]
        if type(top) is not int or type(bottom) is not int or bottom < 1 or type(e["cash"]) is not int or e["cash"] < 0:
            raise ValueError(f"Invalid ratio or cash for {key}")
        fine = {"split": top > 0 and e["cash"] == 0 and e["into"] is None,
                "dividend": top == bottom == 1 and e["cash"] > 0 and e["into"] is None,
                "spin": top > 0 and isinstance(e["into"], str) and e["into"] not in ("", key, *spun),
                "merger": top > 0 and isinstance(e["into"], str) and e["into"] not in ("", key),
                "takeover": top == 0 and e["into"] is None}[kind]
        if not fine:
            raise ValueError(f"Those details do not fit a {kind} for {key}")
        cash += shares*e["cash"]
        if kind == "spin":
            spun[e["into"]] = shares*Fraction(top, bottom)
            continue
        shares *= Fraction(top, bottom)
        if kind in ("merger", "takeover"):
            into = e["into"]
    if into in spun:
        raise ValueError(f"{key} was replaced by a company it also spun off. Record one combined event")
    extra = {"spun": {k: [r.numerator, r.denominator] for k, r in spun.items()}} if spun else {}
    if refs:  # Kept with the result, so a later month can see which payouts were already counted.
        extra["refs"] = {k: refs[k]["ex"] for k in sorted(refs)}
    return dict(extra,
                into=into, ratio=[shares.numerator, shares.denominator], cash=round(cash),
                evidence=" · ".join(f"{e['ex']} {e['kind']}{' '+e['ref'] if 'ref' in e else ''}: {e['evidence']}" for e in sorted(events, key=lambda e: (e["ex"], str(e.get("ref", ""))))))


def _explained(key, action, p, opens, events=()):
    """The dated events must agree with the provider's own adjusted prices. Any difference stops the run.

    Adjusted prices show that a payout happened, but not its size in dollars. Its size also depends on the
    close before it, so a missing record is never guessed.
    """
    (raw0, raw1), (split0, split1), (all0, all1) = (tuple(map(Fraction, p[k])) for k in BATCH)
    slack = sum(TICK/x for x in (raw0, raw1, split0, split1, all0, all1))
    ratio, cash = Fraction(*action["ratio"]), Fraction(action["cash"])
    split = (split1/split0)/(raw1/raw0)
    if abs(split/ratio-1) > slack:
        raise ValueError(f"The provider shows a split of about {float(split):.4g} for {key}, but the dated events give {float(ratio):.4g}")
    growth = (all1/all0)/(split1/split0)
    paid = 1-1/growth  # Share of the price paid out.
    if action.get("spun"):
        if paid <= slack:
            raise ValueError(f"The dated spin-off from {key} is not in the provider's adjusted prices")
        if not set(action["spun"]) <= set(opens):
            return  # The whole holding waits for the new shares to trade. Its size is checked then.
        cash += sum(Fraction(*r)*opens[k] for k, r in action["spun"].items())
    if paid < -slack or (cash == 0 and paid > slack):
        raise ValueError(f"The provider shows a payout of about {float(paid):.2%} for {key} with no dated event")
    if cash and paid <= slack:
        if cash/raw0 > 2*slack:
            raise ValueError(f"The dated payout for {key} is not in the provider's adjusted prices")
    elif cash and not min(raw0, raw1*ratio)/2 <= cash/paid <= 2*max(raw0, raw1*ratio):
        # A new share can really double before the open. The adjusted prices keep its first value, so a person must have read the terms.
        terms = [("{} for {}".format(*e["ratio"]), e["evidence"]) for e in events if e["kind"] == "spin"]
        if terms and all(re.search(rf"(?<![\d.,]){t}(?![\d.,]*\d)", said) for t, said in terms):
            return
        raise ValueError(f"The dated {'spin-off' if terms else 'payout'} for {key} does not fit the provider's adjusted prices. Check its size"+(
                         f". If the company's notice says the same, settle the record with that event and write {' and '.join(t for t, _ in terms)} in its evidence" if terms else ""))


def _units(items, day):
    """Shares on `day` for each one held at the start, from splits alone."""
    ratio = Fraction(1)
    for e in items:
        if e["kind"] == "split" and e["ex"] <= day:
            ratio *= Fraction(*e["ratio"])
    return ratio


def _alike(x, y, old, new):
    """Whether payout `y` on the new share could be payout `x` on the old one, after a merger recorded in `old` and the splits of either."""
    deal = next(e for e in old if e["kind"] == "merger")
    each = x["cash"]*_units(old, x["ex"])/_units(old, deal["ex"])/Fraction(*deal["ratio"])
    return x["cash"] == y["cash"] or any(restated(y["cash"], a) for a in (each, each*_units(new, deal["ex"])/_units(new, y["ex"])))


def actions_from(prices, events, days, opening, opens=None, used=None):
    """Corporate actions from saved prices and dated events. Repeating it later gives the same answer.

    `used` comes from `paper_rules.counted`. A reference stands for one payout, so it can never be counted in a second month, even
    with another date or amount, or under the new ID of a merged share. Nor can it be counted for two holdings in one month. Two
    holdings that were each paid need the reference each payout has of its own.
    """
    if odd := sorted(set(events)-set(days)):
        raise ValueError("Events for names that are not held · "+", ".join(odd[:5]))
    actions = {k: compose(k, items, days[k], opening) for k, items in events.items() if items}
    problems = [f"{k} has the payout {ref} dated {ex}, already counted for {used[ref][0]} on {used[ref][2]} with the date {used[ref][1]}"
                for k, a in sorted(actions.items()) for ref, ex in a.get("refs", {}).items() if ref in (used or {})]
    held, paid = {}, {k: [e for e in items if e["kind"] == "dividend"] for k, items in events.items()}
    for k, a in sorted(actions.items()):
        for ref in a.get("refs", {}):
            if held.setdefault(ref, k) != k:
                problems.append(f"{held[ref]} and {k} both have the payout {ref}. One reference is one payout")
        # A merged share has no opening price, so nothing else would show its payout entered again under the new name.
        for x in paid.get(k, ()) if a["into"] != k else ():
            for y in paid.get(a["into"], ()):
                near = abs(DAYS.index(date.fromisoformat(x["ex"]))-DAYS.index(date.fromisoformat(y["ex"]))) < REPEAT
                if near and _alike(x, y, events[k], events[a["into"]]) and not ("ref" in x and "ref" in y and x["evidence"].strip() != y["evidence"].strip()):
                    problems.append(f"{k} became {a['into']}, and both have the same payout. Give each its own reference and evidence")
    for k, p in prices.items():
        same = dict(into=k, ratio=[1, 1], cash=0)
        try:
            _explained(k, actions.get(k, same), p, opens or {}, events.get(k) or ())
        except ValueError as exc:
            problems.append(str(exc))
    if problems:
        raise ValueError(f"{len(problems)} holdings need dated evidence · "+" · ".join(problems[:5]))
    return actions


def one_each(ids, symbols):
    """Two securities can never use one ticker's price. A reused ticker needs a dated rename or event for the old holder."""
    used = {}
    for k in sorted(ids):
        if symbols[k] is None:
            raise ValueError(f"The symbol of {k} at the open is not known, so it cannot have a price")
        if used.setdefault(symbols[k], k) != k:
            raise ValueError(f"{used[symbols[k]]} and {k} both point to {symbols[k]}. Settle which security it is")


def wanted(day, history, events=None, renamed=None):
    """What a rebalance must ask for: (symbol by ID, needed IDs, holdings that were replaced). It follows from the frozen decision alone."""
    plan, days, events = rules._state(history)[1], mark_days(history), events or {}
    if plan is None:
        raise ValueError("No frozen decision")
    symbols = {**rules._labels(history, "symbols"), **(renamed or {})}
    opening = v1.schedule(day)["opening"].date()
    actions = {k: compose(k, items, days[k], opening) for k, items in events.items() if items and k in days}
    replaced = {k for k, a in actions.items() if a["into"] != k}
    ids = ({k for k, _ in plan["ranking"]} | set(days) | {a["into"] for a in actions.values() if a["into"]}
           | {s for a in actions.values() for s in a.get("spun", ())}) - replaced
    # A share about to be bought whose name the records cannot settle. See `corporate_actions.at_open`. Nothing is asked for it.
    if held := sorted((unsure := {k for k, s in (renamed or {}).items() if s is None})-{k for k, _ in plan["ranking"]} | unsure & set(days)):
        raise ValueError("Only a share that is about to be bought can be left without a symbol · "+", ".join(held[:5]))
    ids -= unsure
    # A name can be ranked before the open and gone by it. It then has no price, and the rules handle that.
    if missing := sorted(ids-set(symbols)):
        raise ValueError("No symbol for "+", ".join(missing[:5]))
    one_each(ids, symbols)
    return symbols, ids, replaced


def opening_rows(day, history, reader, events=None, renamed=None):
    """Opening prices, corporate actions from dated events, and the facts needed to repeat the calculation.

    `events` maps a holding to its dated events since it last had a real price.
    """
    symbols, ids, replaced = wanted(day, history, events, renamed)
    days, events, opening = mark_days(history), dict(events or {}), v1.schedule(day)["opening"].date()
    names = {symbols[k] for k in ids}
    now = {kind: reader.fetch(Request(kind, opening, opening, opening), names) for kind in BATCH}
    opens = {k: now["raw"][symbols[k]][opening][0] for k in sorted(ids) if opening in now["raw"].get(symbols[k], {})}
    prices, revised, last = {}, {}, [e for e in history if e["kind"] == "rebalance"][-1:]
    for past in sorted(set(days.values())):
        group = {k for k, d in days.items() if d == past and k in opens and k not in replaced}
        old = {kind: reader.fetch(Request(kind, past, past, opening), {symbols[k] for k in group}) for kind in BATCH} if group else {}
        gaps = [k for k in sorted(group) if any(d not in got[kind].get(symbols[k], {}) for got, d in ((old, past), (now, opening)) for kind in BATCH)]
        if gaps:
            named = next((k for k in gaps if symbols[k] not in reader.refused), gaps[0])
            raise rules.Withheld(f"No adjusted price for {symbols[named]}. The month cannot be checked", [[1, [k]] for k in gaps], 0)
        for k in sorted(group):
            s = symbols[k]
            prices[k] = {kind: [old[kind][s][past][0], now[kind][s][opening][0]] for kind in BATCH}
            if prices[k]["raw"][0] != last[0]["marks"][k]:
                revised[k] = dict(session=str(past), frozen=last[0]["marks"][k], now=prices[k]["raw"][0])
    actions = actions_from(prices, events, days, opening, opens, rules.counted(history))
    return opens, actions, dict(prices=prices, events=events, renamed=dict(renamed or {}), revised=revised, unchecked=unchecked(days, opens, actions))


def replay(day, history, audit):
    """Follow a saved try request by request. Returns the symbols that were refused.

    Which requests are sent, in what order and in what groups follows from the frozen decision, the dated events and each answer.
    So a list that was typed in, or shortened, does not fit. It cannot prove that a well-made copy was really sent.
    """
    bad = ValueError("The saved requests do not follow from the frozen decision")
    symbols, ids, replaced = wanted(day, history, audit["events"], audit["renamed"])
    days, opening = mark_days(history), str(v1.schedule(day)["opening"].date())
    names, fetches, asked, refused, at = sorted({symbols[k] for k in ids}), audit["fetches"], audit["asked"], [], 0
    held = {str(d): {symbols[k] for k in days if days[k] == d and k not in replaced} for d in set(days.values())}
    past, kinds = fetches[3:], list(BATCH)
    if not fetches or not asked or fetches[:3] != [[kind, opening, opening, names] for kind in kinds][:len(fetches)]:
        raise bad
    for n, (kind, first, last, group) in enumerate(past):
        if n % 3 == 0 and (n and first <= past[n-1][1] or not group or group != sorted(set(group)) or not set(group) <= held.get(first, set())):
            raise bad
        if kind != kinds[n % 3] or first != last or [first, group] != past[n-n % 3][1::2]:
            raise bad

    def follow(line, group):
        """False once the list ends or a request failed. Nothing may come after that, which is checked below."""
        nonlocal at
        for _ in range(PAGES):
            if at == len(asked):
                return False
            *said, _, answer = asked[at]
            at += 1
            if said != [*line, len(group), group[0]] or answer not in (MORE, DONE, REFUSED, FAILED, UNSENT) or answer == UNSENT and len(asked) != 1:
                raise bad
            if answer == REFUSED:
                if len(group) == 1:
                    refused.append(group[0])
                    return True
                half = len(group)//2
                return follow(line, group[:half]) and follow(line, group[half:])
            if answer != MORE:
                return answer == DONE
        return False

    whole = all(follow([kind, first, last], group[i:i+BATCH[kind]]) for kind, first, last, group in fetches for i in range(0, len(group), BATCH[kind]))
    times = [v1.check_time(v1.datetime.fromisoformat(t)) for t in (audit["started"], *(a[5] for a in asked), audit["finished"])]
    if at != len(asked) or times != sorted(times) or times[-2] >= rules.marks_window(v1.schedule(day))[1] or sorted(refused) != audit["refused"]:
        raise bad
    return refused, whole and (not past or len(past) % 3 == 0) and len(fetches) >= 3


def cause(day, history, error, audit):
    """Why a saved try failed, worked out again from its requests, their answers and the saved error."""
    refused, whole = replay(day, history, audit)
    unsent = audit["asked"][-1][-1] == UNSENT
    if unsent and v1.datetime.fromisoformat(audit["finished"]) < rules.marks_window(v1.schedule(day))[1]:
        raise ValueError("A request that was held back needs a deadline that had passed")
    fault = blame(error) if audit["asked"][-1][-1] == FAILED else rules.OURS if len(refused) > REFUSALS else None
    if audit["fault"] != fault or audit["missing"] != (audit["short"] is not None):
        raise ValueError("The saved reason for the failure does not follow from the requests")
    if fault or unsent:
        return fault or rules.NOT_SENT
    if not whole or not audit["short"]:
        return rules.OURS                                    # Stopped by the clock, or by our own events or settings.
    parts, limit = audit["short"]["parts"], audit["short"]["limit"]
    if audit["opens"] is not None:                           # The rebalance itself found too few prices. It must find the same again.
        try:
            rules.execute(history, day, audit["opens"], audit["actions"], observed=v1.datetime.fromisoformat(audit["started"]), source="check")
        except rules.Withheld as again:
            parts, limit = again.parts, again.limit
    if v1.encode([parts, limit]) != v1.encode([audit["short"][k] for k in ("parts", "limit")]):
        raise ValueError("The saved shortage of prices does not follow from the saved prices")
    symbols = wanted(day, history, audit["events"], audit["renamed"])[0]
    return rules.MISSING if rules.lacking(parts, limit, [k for _, names in parts for k in names if symbols[k] is None or symbols[k] in refused]) else rules.OURS


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--plan", metavar="YYYY-MM-DD", required=True, help="Show the only dates a decision could ask for")
    args = parser.parse_args(argv)
    try:
        day = date.fromisoformat(args.plan)
        plan = ranking_plan(day)
    except ValueError as exc:
        print(f"No requests · {exc}", file=sys.stderr)
        return 1
    print(f"Decision {day} US · nothing is requested by this command")
    aligned([("Prices", "First session", "Last session")]+[("Raw close and volume" if r.adjustment == "raw" else "Adjusted close", str(r.first), str(r.last)) for r in plan])
    w = v1.schedule(day)
    print(f"Allowed from {w['ready'].astimezone(NZ):%d %b %Y %H:%M} NZ · April 2026 is never requested · provider {'open' if ACTIVE else 'LOCKED'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
