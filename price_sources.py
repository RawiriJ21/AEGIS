"""Delayed prices from more than one source, compared before one is shown. Offline: it reads answers that were saved, and cannot ask for any.

No connection to a provider exists here. Each one needs Rawiri's approval, and keys are never read. See PRICE_SOURCES.md.
"""
import argparse
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from fractions import Fraction
import json
from pathlib import Path
import re
import sys

from aegis import NY
import sessions
from trade_ledger import price

# What each source may be used for, checked on 26 December 2026. The first one that is good is the one shown.
ENGINE = ("Alpaca", "IBKR", "Tiger")
REFUSED = dict(TradingView="Its terms allow prices for a person to look at. A program may not use them, and alerts and webhooks are included",
               CMC="It quotes contracts for difference, not the share itself, and its site forbids automatic extraction. Type a CMC price by hand, for a CMC position only")
NEAR, TOGETHER, OLD = Fraction(1, 200), timedelta(minutes=5), timedelta(minutes=30)  # 0.5%, for prices at most five minutes apart. A delay of 15 to 20 minutes is normal.
# What Tiger's documents call the numbers in `halted`. They explain none of them, so only a normal share gets a price.
TIGER = {0: None, 3: "Halted", 4: "Delisted", 7: "New share", 8: "Changed share"}
FIELDS = dict(Tiger={"symbol", "pre_close", "time", "volume", "open", "high", "low", "close", "halted"})
SHARE = re.compile(r"[A-Z]{1,5}(?:[.-][A-Z])?")


def _moment(ms):
    if type(ms) is not int or not 10**12 <= ms < 10**13:
        raise ValueError("Expected a time in milliseconds")
    return datetime.fromtimestamp(ms/1000, timezone.utc)


def _quote(source, share, value, at, got, *, halted=False, exact=True, why="Halted"):
    if not isinstance(share, str) or not SHARE.fullmatch(share):
        raise ValueError(f"{source}: expected a US ticker")
    if at > got+timedelta(seconds=5):
        raise ValueError(f"{source}: the price of {share} is from the future. Check the clock")
    return dict(source=source, share=share, price=price(str(value), "price"), at=at, halted=halted, exact=exact, why=why)


def alpaca(answer, got, feed):
    """The answer of /v2/stocks/snapshots. The feed is not in the answer, so it must be told."""
    if feed not in ("delayed_sip", "sip"):
        raise ValueError("Alpaca: use the feed of all exchanges, 15 minutes late. The free live feed is one small exchange only")
    out = []
    for share, x in answer.items():
        trade = x["latestTrade"]
        # Nanoseconds are cut to microseconds. Python reads no more.
        at = datetime.fromisoformat(re.sub(r"(\.\d{6})\d*", r"\1", trade["t"]))
        if at.utcoffset() is None:
            raise ValueError("Alpaca: a time without a zone")
        out.append(_quote("Alpaca", share, trade["p"], at.astimezone(timezone.utc), got))
    return out


def tiger(answer, got):
    """The delayed briefs of US shares, one row for each: symbol, close, time of the last trade in milliseconds, and halted. Not yet compared with a real answer."""
    out = []
    for x in answer:
        code = x["halted"]
        if type(code) not in (int, float) or code not in TIGER:
            raise ValueError(f"Tiger: unknown state {code!r} for {x['symbol']}")
        out.append(_quote("Tiger", x["symbol"], x["close"], _moment(x["time"]), got, halted=code != 0, why=TIGER[code]))
    return out


def ibkr(answer, got):
    """A snapshot of the web interface: 55 ticker, 31 last price, 6509 kind of data. Not yet compared with a real answer.

    It gives the time of the update and not of the trade, so its age is not exact.
    """
    out = []
    for x in answer:
        kind, last = x["6509"][:1], x["31"]
        if kind not in "RD" or not kind:
            raise ValueError(f"IBKR: no live or delayed price for {x['55']} (kind {kind or 'missing'})")
        if last[:1] == "C":
            continue                                         # Yesterday's close. No trade today.
        out.append(_quote("IBKR", x["55"], last.removeprefix("H").replace(",", ""), _moment(x["_updated"]), got, halted=last[:1] == "H", exact=False))
    return out


def read(source, answer, got, **more):
    """Prices from one saved answer. A shape that was not expected stops everything. Nothing is guessed."""
    if source in REFUSED:
        raise ValueError(f"{source} cannot be used. {REFUSED[source]}")
    readers = dict(Alpaca=alpaca, IBKR=ibkr, Tiger=tiger)
    if source not in readers:
        raise ValueError(f"Unknown source {source}")
    if got.utcoffset() is None:
        raise ValueError("The time of the answer needs a zone")
    try:
        return readers[source](answer, got, **more)
    except (KeyError, TypeError, AttributeError, IndexError, OverflowError) as exc:
        raise ValueError(f"{source}: the answer has another form than expected ({type(exc).__name__})") from None


def typed(share, value, got):
    """A price the user read somewhere and typed in."""
    return _quote("Typed by you", share.upper(), value, got, got)


def session(now):
    """(first moment, last moment) of the latest regular session that has begun."""
    day = now.astimezone(NY).date()
    for d in reversed(sessions.DAYS[:sessions.DAYS.index(day)+1] if day in sessions.DAY_SET else [d for d in sessions.DAYS if d < day]):
        opened = datetime(d.year, d.month, d.day, 9, 30, tzinfo=NY).astimezone(timezone.utc)
        if opened <= now:
            return opened, sessions.close(d)
    raise ValueError("Outside the supported US calendar")


def compare(quotes, now):
    """{share: one price or the reason why there is none}. A price is shown only when the sources that can be compared agree.

    agreed      two sources within 0.5% of each other, at most five minutes apart
    one source  shown, and it says so
    disagree    no price
    halted      no price, when any source reports a halt
    old         no price, when the last trade is more than 30 minutes behind the market
    """
    opened, closed = session(now)
    market, found, out = min(now, closed), defaultdict(list), {}
    for q in quotes:
        if any(q["source"] == x["source"] for x in found[q["share"]]):
            raise ValueError(f"{q['source']} gave {q['share']} twice")
        found[q["share"]].append(q)
    order = ("Typed by you", *ENGINE)
    for share, items in sorted(found.items()):
        items.sort(key=lambda q: order.index(q["source"]))
        fresh = [q for q in items if q["at"] >= opened and market-q["at"] <= OLD]
        result = dict(share=share, price=None, at=None, source=None, sources=[q["source"] for q in items], after_hours=False)
        halted = [q for q in items if q["halted"]]
        best = fresh[0] if fresh else None
        partners = [q for q in fresh[1:] if q["exact"] and best["exact"] and abs(q["at"]-best["at"]) <= TOGETHER or not (q["exact"] and best["exact"])]
        apart = [q for q in partners if abs(q["price"]-best["price"]) > NEAR*best["price"]]
        if halted:
            result.update(state="halted", says=", ".join(f"{q['why']}, says {q['source']}" for q in halted))
        elif not fresh:
            result.update(state="old", says="No recent price")
        elif apart:
            result.update(state="disagree", says=f"{best['source']} and {apart[0]['source']} differ by {float(100*abs(apart[0]['price']-best['price'])/best['price']):.1f}%")
        else:
            result.update(state="agreed" if partners else "one source", price=best["price"], at=best["at"], source=best["source"], after_hours=best["at"] > closed,
                          says=" and ".join([best["source"], *(q["source"] for q in partners)]) if partners else f"{best['source']} only")
        out[share] = result
    return out


def age(result, now):
    """How old a shown price is, in words."""
    minutes = int((now-result["at"]).total_seconds()//60)
    return "just now" if minutes < 1 else f"{minutes} min old" if minutes < 90 else f"from {result['at'].astimezone(NY):%-d %b %H:%M} New York"


def form(saved):
    """Does one saved real answer look as the documents say? `saved` = {source, got, answer}. Names and counts only, never a price."""
    if not isinstance(saved, dict) or set(saved) != {"source", "got", "answer"} or saved["source"] not in FIELDS:
        raise ValueError(f"Expected source ({', '.join(FIELDS)}), got and answer")
    source, rows, got = saved["source"], saved["answer"], datetime.fromisoformat(saved["got"])
    if not isinstance(rows, list) or not rows or not all(isinstance(x, dict) for x in rows):
        raise ValueError("Expected a list with one row for each share")
    names, want = set().union(*rows), FIELDS[source]
    quotes = read(source, rows, got)
    opened, closed = session(got)
    behind = sorted((min(got, closed)-q["at"]).total_seconds()/60 for q in quotes)
    return dict(source=source, shares=len(quotes), missing=sorted(want-names), extra=sorted(names-want), not_normal=sorted(q["share"] for q in quotes if q["halted"]),
                behind=[round(behind[0]), round(behind[-1])], after_hours=sum(q["at"] > closed for q in quotes), before_opening=sum(q["at"] < opened for q in quotes))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Compare one saved answer with the form in the documents. It asks nobody and shows no price", allow_abbrev=False)
    parser.add_argument("--check", type=Path, required=True, metavar="FILE", help="JSON with source, got and answer")
    try:
        doc = form(json.loads(parser.parse_args(argv).check.read_text()))
    except (OSError, ValueError, TypeError) as exc:
        print(f"Not usable: {exc}", file=sys.stderr)
        return 1
    listed = lambda x: ", ".join(x) or "none"
    print(f"{doc['source']} · {doc['shares']} shares read\n  fields missing   {listed(doc['missing'])}\n  fields new       {listed(doc['extra'])}\n  not normal       {listed(doc['not_normal'])}")
    print(f"  last trade       {doc['behind'][0]} to {doc['behind'][1]} minutes behind the market\n  after hours      {doc['after_hours']}\n  before opening   {doc['before_opening']}")
    return 0 if not doc["missing"] else 1


if __name__ == "__main__":
    sys.exit(main())
