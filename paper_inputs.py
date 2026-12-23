"""Restricted inputs for the paper trading rules. Refuses any date outside the plan before asking for it.

The real provider is locked. Everything here is tested with invented responses.
"""
import argparse
from collections import Counter
from datetime import date
from fractions import Fraction
import sys
import time
from typing import NamedTuple
from urllib.parse import urlencode

from aegis import NY, NZ
import feeds
import forward_paper as v1
import paper_rules as rules
from sessions import DAYS, DAY_SET, close
from study_output import aligned

# Changed only after Rawiri approves 2026 daily prices as ranking inputs. The approval goes in HANDOFF.md.
ACTIVE = False
RESERVE = (2026, 4)
BATCH = {"raw": 50, "all": 200}
PAGES, PAUSE = 60, 0.35
REFUSALS = 25  # More than this suggests a fault in the request, not odd symbols.
ROSTER = {"id", "symbol", "issuer", "sector", "kind", "listed", "evidence"}


class Request(NamedTuple):
    adjustment: str  # "raw" or "all", which includes splits and dividends
    first: date
    last: date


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
    return tuple(map(_safe, (Request("raw", w["liquid"][0], w["liquid"][-1]), Request("all", w["start"], w["start"]),
                             Request("all", w["end"], w["end"]))))


def opening_plan(day, marked):
    """Raw and adjusted opens on the rebalance day, and on the days existing holdings were last priced."""
    opening = v1.schedule(day)["opening"].date()
    if any(d >= opening for d in marked):
        raise ValueError("A holding cannot have been priced after this rebalance")
    return tuple(_safe(Request(kind, d, d)) for d in sorted({opening, *marked}) for kind in BATCH)


class Reader:
    """`send(request, symbols, token)` returns one raw page. Requests outside `allowed` never reach it."""
    def __init__(self, allowed, send, ready, clock):
        self.allowed, self.send, self.ready, self.clock = frozenset(map(_safe, allowed)), send, ready, clock
        self.rejected, self.refused, self.pages, self.why = [], [], 0, Counter()

    def fetch(self, request, symbols):
        """{symbol: {session: (open, close, volume)}} in USD millionths. Missing stays missing."""
        if request not in self.allowed:
            raise ValueError("Refused. That request is not in the approved plan")
        if v1.check_time(self.clock()) < self.ready:
            raise ValueError("Too early. The day's data is not final")
        symbols = sorted(symbols)
        if len(set(symbols)) != len(symbols):
            raise ValueError("Duplicate symbols")
        found, size = {}, BATCH[request.adjustment]
        for i in range(0, len(symbols), size):
            self._batch(request, symbols[i:i+size], found)
        return found

    def _batch(self, request, symbols, found):
        token, seen = None, set()
        for _ in range(PAGES):
            try:
                raw = self.send(request, symbols, token)
            except feeds.FeedError as exc:
                if token is not None or not str(exc).startswith("HTTP 400"):
                    raise
                return self._split(request, symbols, found)
            self.pages += 1
            try:
                data = feeds.decode(raw)
                groups = {} if data["bars"] is None else data["bars"]
                if not isinstance(groups, dict) or not groups.keys() <= set(symbols):
                    raise ValueError
                for symbol, bars in groups.items():
                    for bar in bars:
                        self._bar(request, symbol, bar, found)
                token = data.get("next_page_token")
            except (KeyError, TypeError, ValueError, AttributeError, OverflowError, RecursionError):
                raise feeds.FeedError("Invalid price response. Nothing was kept") from None
            if token is None:
                return
            if not isinstance(token, str) or not 1 <= len(token) <= 2048 or not token.isprintable() or token in seen:
                raise feeds.FeedError("Invalid page token")
            seen.add(token)
        raise feeds.FeedError("Page limit reached")

    def _split(self, request, symbols, found):
        """The provider refuses a whole group over one symbol it does not know. Find it and leave it out, visibly."""
        if len(symbols) > 1:
            half = len(symbols)//2
            self._batch(request, symbols[:half], found)
            self._batch(request, symbols[half:], found)
            return
        self.refused.append(symbols[0])
        if len(self.refused) > REFUSALS:
            raise feeds.FeedError("The provider refused too many symbols. Nothing was kept")

    def _bar(self, request, symbol, bar, found):
        stamp = v1.datetime.fromisoformat(bar["t"])
        if stamp.utcoffset() is None:
            raise ValueError
        local = stamp.astimezone(NY)
        day = local.date()
        rows = found.setdefault(symbol, {})
        if (local.hour, local.minute, local.second) != (0, 0, 0) or not request.first <= day <= request.last or day not in DAY_SET or day in rows:
            raise ValueError
        try:
            opening, high, low, last, volume = (feeds.number(bar[k]) for k in ("o", "h", "l", "c", "v"))
            # Adjusted volume is never used, and a split can leave it with a fraction.
            sound = request.adjustment == "all" or (volume > 0 and volume == int(volume))
            if not sound:
                raise feeds.FeedError("no volume" if volume == 0 else "fractional volume")
            if not (0 < low <= opening <= high and low <= last <= high):
                raise feeds.FeedError("open or close outside the day's range")
            values = tuple(int((x*1_000_000).to_integral_value()) for x in (opening, last))
            if min(values) < 1:
                raise feeds.FeedError("price too small")
        except (KeyError, feeds.FeedError) as exc:
            self.why["missing field" if isinstance(exc, KeyError) else str(exc)] += 1
            # Kept visible and treated as missing. Never repaired.
            self.rejected.append((symbol, str(day), request.adjustment))
            return
        rows[day] = (*values, int(volume))


class Alpaca:
    """The real provider. Refuses to exist until paper trading is approved."""
    def __init__(self, paper, pause=time.sleep):
        if not ACTIVE:
            raise ValueError("Locked. Rawiri has not approved 2026 daily ranking inputs")
        if not paper:
            raise ValueError("Paper credentials are needed")
        self.paper, self.pause = paper, pause

    def __call__(self, request, symbols, token):
        query = dict(symbols=",".join(symbols), timeframe="1Day", feed="sip", adjustment=request.adjustment,
                     start=f"{request.first}T00:00:00Z", end=close(request.last).strftime("%Y-%m-%dT%H:%M:%SZ"), sort="asc", limit=3000)
        if token:
            query["page_token"] = token
        self.pause(PAUSE)
        return feeds.download(feeds.ALPACA_HOST, "/v2/stocks/bars?"+urlencode(query), paper=self.paper)


def roster(doc, day, now):
    """A dated stock list with a reason for every classification."""
    w = v1.schedule(day)
    if not isinstance(doc, dict) or set(doc) != {"schema", "source", "captured", "rows"} or doc["schema"] != 1:
        raise ValueError("Unexpected stock list format")
    if not isinstance(doc["source"], str) or not doc["source"].strip():
        raise ValueError("The stock list needs a source")
    if not w["ready"] <= v1.check_time(v1.datetime.fromisoformat(doc["captured"])) <= v1.check_time(now) < w["opening"]:
        raise ValueError("The stock list was not captured inside the decision window")
    for row in doc["rows"]:
        if set(row) != ROSTER or row["kind"] not in rules.KINDS:
            raise ValueError("Unexpected stock list row")
        if row["kind"] != "unknown" and (not isinstance(row["evidence"], str) or not row["evidence"].strip()):
            raise ValueError(f"No evidence for the type of {row['symbol']}")
    if len({r["symbol"] for r in doc["rows"]}) != len(doc["rows"]) or len({r["id"] for r in doc["rows"]}) != len(doc["rows"]):
        raise ValueError("Duplicate listing")
    return doc["rows"]


def ranking_rows(day, listings, reader, plan=None):
    """Join the stock list and prices into the exact rows `paper_rules.decide` freezes."""
    raw_plan, start, end = plan or ranking_plan(day)
    wanted = {r["symbol"] for r in listings if r["kind"] in ("common", "unknown")}
    raw = reader.fetch(raw_plan, wanted)
    # Nothing more is needed for a stock with no prices, or one already excluded for closing below $5.
    keep = {s for s in wanted if raw.get(s) and raw[s].get(day, (0, 5_000_000))[1] >= 5_000_000}
    ends = {r.first: reader.fetch(r, keep) for r in (start, end)}
    rows = []
    for item in listings:
        s = item["symbol"]
        rows.append(dict({k: item[k] for k in ("id", "symbol", "issuer", "sector", "kind", "listed")},
                         raw={str(d): [v[1], v[2]] for d, v in raw.get(s, {}).items()},
                         adjusted={str(d): got[s][d][1] for d, got in ends.items() if d in got.get(s, {})}))
    return rows


def mark_days(history):
    """The session each current holding was last priced on."""
    done = [e for e in history if e["kind"] == "rebalance"]
    if not done:
        return {}
    held = {k for b in done[-1]["books"].values() for k in b["holdings"]}
    result = {}
    for event in done:
        result.update({k: date.fromisoformat(event["session"]) for k in event["marks"] if k in held and k not in event["unpriced"]})
    return {k: result[k] for k in sorted(held)}


def opening_rows(day, history, reader, manual=None, renamed=None):
    """Opening prices, plus splits and dividends worked out from the provider's adjusted prices.

    Takeovers, mergers and anything else that ends a listing need a `manual` action with evidence.
    """
    plan, days, manual = rules._state(history)[1], mark_days(history), dict(manual or {})
    if plan is None:
        raise ValueError("No frozen decision")
    symbols = {**rules._labels(history, "symbols"), **(renamed or {})}
    opening = v1.schedule(day)["opening"].date()
    targets = {a["into"] for a in manual.values() if a["into"]}
    ids = ({k for k, _ in plan["ranking"]} | set(days) | targets) - {k for k, a in manual.items() if a["into"] != k}
    # A name can be ranked before the open and gone by it. It then has no price, and the rules handle that.
    if missing := sorted(ids-set(symbols)):
        raise ValueError("No symbol for "+", ".join(missing[:5]))
    names = {symbols[k] for k in ids}
    now = {kind: reader.fetch(Request(kind, opening, opening), names) for kind in BATCH}
    opens = {k: now["raw"][symbols[k]][opening][0] for k in sorted(ids) if opening in now["raw"].get(symbols[k], {})}
    marks = {}
    for event in history:
        if event["kind"] == "rebalance":
            marks.update(event["marks"])
    actions, revised = {}, []
    for past in sorted(set(days.values())):
        group = {k for k, d in days.items() if d == past and k in opens and k not in manual}
        old = {kind: reader.fetch(Request(kind, past, past), {symbols[k] for k in group}) for kind in BATCH} if group else {}
        for k in sorted(group):
            s = symbols[k]
            try:
                raw_old, adjusted_old = old["raw"][s][past][0], old["all"][s][past][0]
                adjusted_new = now["all"][s][opening][0]
            except KeyError:
                raise ValueError(f"No adjusted price for {s}. Add its action by hand") from None
            if raw_old != marks[k]:
                revised.append(k)
            if (adjusted_old, adjusted_new) != (raw_old, opens[k]):
                # Total growth since the last mark, written as shares of itself with payouts reinvested.
                ratio = Fraction(adjusted_new, adjusted_old)/Fraction(opens[k], raw_old)
                actions[k] = dict(into=k, ratio=[ratio.numerator, ratio.denominator], cash=0, evidence="provider split and dividend adjustment")
    return opens, {**actions, **manual}, revised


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
