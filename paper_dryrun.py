"""Practise one paper trading decision with real prices, as if today were 31 December 2025.

It cannot ask for a 2026 price. It shows no returns or picks, saves nothing and places no orders.

Exit codes: 0 the strict ranking is complete, 1 a technical error, 2 finished but blocked by unresolved listings.
"""
import argparse
from collections import Counter
from datetime import date, datetime, timezone
import json
from pathlib import Path
import sys
import time

from aegis import NZ
import feeds
import forward_paper as v1
import market
import paper_inputs as inputs
import paper_rules as rules
from sessions import BUFFER, DAYS, close
import stock_list
from study_output import aligned
import universe_check

DAY, LAST = date(2025, 12, 31), date(2025, 12, 31)


def window():
    """The same offsets as a real decision."""
    i = DAYS.index(DAY)
    return dict(decision=DAY, start=DAYS[i-252], end=DAYS[i-21], liquid=DAYS[i-59:i+1], ready=close(DAY)+BUFFER)


def plan():
    w = window()
    requests = (inputs.Request("raw", w["liquid"][0], w["liquid"][-1]), inputs.Request("all", w["start"], w["start"]),
                inputs.Request("all", w["end"], w["end"]))
    return tuple(map(_past, requests))


def _past(request):
    if request.last > LAST:
        raise ValueError("Refused. The dry run cannot ask for a 2026 price")
    return inputs._safe(request)


class PastOnly(inputs.Alpaca):
    """The real provider, limited to past dates. The lock on 2026 prices stays in place."""
    def __init__(self, paper, pause=time.sleep):
        if not paper:
            raise ValueError("Paper credentials are needed")
        self.paper, self.pause, self.calls, self.retries = paper, pause, 0, 0

    def __call__(self, request, symbols, token):
        _past(request)
        for attempt in range(3):
            self.calls += 1
            if self.calls % 25 == 0:
                print(f"  {self.calls} requests so far", file=sys.stderr, flush=True)
            try:
                return super().__call__(request, symbols, token)
            except feeds.ProviderUnavailable:
                raise
            except feeds.FeedError as exc:
                if attempt == 2 or str(exc).startswith("HTTP 4"):
                    raise feeds.FeedError(f"{exc} · group {symbols[0]} to {symbols[-1]}") from None
                self.retries += 1
                self.pause(65 if isinstance(exc, feeds.RateLimit) else 3)


def listings():
    return stock_list.build(*(feeds.download(feeds.LISTING_HOST, path) for path in feeds.LISTING_PATHS))


def check(rows, rejected):
    """The strict result, and a separate diagnostic with unresolved names set aside. Scores are never shown."""
    w = window()
    full, unresolved, out = rules.screen(w, rows)
    stop = rules.blocking(full, unresolved)
    asked = {r["symbol"]: bool(r["raw"]) for r in rows if r["kind"] in ("common", "unknown")}
    symbols = {r["id"]: r["symbol"] for r in rows}
    doc = dict(asked=len(asked), answered=sum(asked.values()), complete=len(full), rejected=len(rejected), blocking=len(stop),
               untyped=sorted(s for _, s, why, _ in stop if why == "type unknown" and asked[s]),
               gaps=sorted(s for _, s, why, _ in stop if why != "type unknown" and asked[s]),
               silent=sorted(s for _, s, _, _ in stop if not asked[s]),
               short=sorted(symbols[k] for k, why in out.items() if why == "short history"),
               ranked=0, blocked=None, diagnostic=0, diagnostic_blocked=None)
    aside = {key for key, _, _, _ in stop}
    for name, reason, some in (("ranked", "blocked", rows), ("diagnostic", "diagnostic_blocked", [r for r in rows if r["id"] not in aside])):
        try:
            doc[name] = len(rules.rank(w, some)[0])
        except ValueError as exc:
            doc[reason] = str(exc)
    return doc


def terminal(doc, listed, info):
    kinds = Counter(r["kind"] for r in listed)
    names = lambda key: f"{len(doc[key])} · {', '.join(doc[key]) or 'none'}"
    print(f"\nStock list · made {info['created'].astimezone(NZ):%d %b %Y %H:%M} NZ · {len(listed):,} listings · {info['tests']} test entries left out")
    aligned([("Type", "Listings")]+[(k, f"{kinds[k]:,}") for k in rules.KINDS])
    print(f"\nPrices · {doc['answered']:,} of {doc['asked']:,} stocks answered · {doc['complete']:,} complete · {doc['rejected']:,} bars left out")
    if doc["why"]:
        print("  Why · "+" · ".join(f"{k} {v:,}" for k, v in doc["why"].items()))
    print(f"Symbols Alpaca does not know · {names('refused')}")
    print(f"Listed too recently, left out by the rules · {names('short')}")
    print("\nUnresolved and possibly large enough for the top 500")
    print(f"  Type unknown · {names('untyped')}")
    print(f"  Sessions missing · {names('gaps')}")
    print(f"  No prices at all · {names('silent')}")
    print(f"\nSTRICT RESULT · {'complete, '+str(doc['ranked'])+' stocks ranked' if doc['ranked'] else 'BLOCKED · '+doc['blocked']}")
    if not doc["ranked"]:
        rest = f"the other listings rank {doc['diagnostic']} stocks" if doc["diagnostic"] else "the other listings still cannot rank · "+doc["diagnostic_blocked"]
        print(f"Diagnostic only, not a usable ranking · with those {doc['blocking']} set aside, {rest}")
    print("\nToday's stock list was used with past prices, so this tests the plumbing and nothing else.")
    print("No returns or picks shown. Nothing saved. No orders.")


def settle(listed, info, midas=None, notes=None):
    """Use the SEC's quarterly file, then any notes made by a person."""
    if midas:
        text, _ = universe_check.read_member(midas)
        found, _ = universe_check.read_midas(text)
        last = max(d for days in found.values() for d in days)
        if last != LAST:
            raise ValueError(f"Expected the SEC file for October to December 2025. This one ends {last}")
        listed, info = stock_list.settle(listed, found), dict(info, sec=True)
    if notes:
        listed = stock_list.apply_notes(listed, json.loads(Path(notes).read_text()))
    return listed, info


def run(send, listed, clock=lambda: datetime.now(timezone.utc)):
    requests = plan()
    reader = inputs.Reader(requests, send, window()["ready"], clock)
    listed = [{k: v for k, v in r.items() if k != "name"} for r in listed]
    rows = inputs.ranking_rows(DAY, listed, reader, requests)
    return dict(check(rows, reader.rejected), refused=reader.refused, why=dict(reader.why.most_common()))


def fake():
    """An invented market, plus invented listings for each type."""
    from paper_fakes import Market
    world = Market(DAY)
    names = [f"Invented Company {i} Common Stock" for i in range(520)]
    names[3], names[4], names[5], names[6] = "Invented Fund", "Invented REIT Common Stock", "Invented Ltd Common Shares", "Invented Ordinary Shares"
    head = "Symbol|Security Name|Market Category|Test Issue|Financial Status|Round Lot Size|ETF|NextShares\n"
    other = "ACT Symbol|Security Name|Exchange|CQS Symbol|ETF|Round Lot Size|Test Issue|NASDAQ Symbol\n"
    end = "File Creation Time: 1222202603:01|||||||\n"
    one = head+"".join(f"{world.symbol(i)}|{names[i]}|Q|N|N|100|{'Y' if i == 3 else 'N'}|N\n" for i in range(300))+"ZTEST|Invented test|Q|Y|N|100|N|N\n"+end
    two = other+"".join(f"{world.symbol(i)}|{names[i]}|N|{world.symbol(i)}|N|100|N|{world.symbol(i)}\n" for i in range(300, 520))+end
    return world, one.encode(), two.encode()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--plan", action="store_true", help="Show what it would ask for. Offline")
    mode.add_argument("--demo", action="store_true", help="Run it on an invented market. Offline")
    mode.add_argument("--run", action="store_true", help="Run it with your paper keys")
    parser.add_argument("--midas", metavar="FILE", help="SEC file individual_security_2025_q4.zip, to settle company types")
    parser.add_argument("--notes", metavar="FILE", help="Types and listing dates settled by hand, as JSON")
    args = parser.parse_args(argv)
    try:
        if args.plan:
            aligned([("Prices", "First session", "Last session")]+[("Raw close and volume" if r.adjustment == "raw" else "Adjusted close", str(r.first), str(r.last)) for r in plan()])
            print("Also two public stock list files from nasdaqtrader.com. Nothing was requested.")
            return 0
        if args.demo:
            world, one, two = fake()
            listed, info = settle(*stock_list.build(one, two), args.midas, args.notes)
            print("INVENTED MARKET · offline")
            doc = run(world, listed)
        else:
            settle([], {}, args.midas, None)  # Find a wrong file before asking for keys.
            paper = market.paper_credentials()
            print("Downloading today's stock list, then past prices. This takes a few minutes.", file=sys.stderr, flush=True)
            listed, info = settle(*listings(), args.midas, args.notes)
            started, send = time.monotonic(), PastOnly(paper)
            doc = run(send, listed)
            print(f"AEGIS · Dry run as if on {DAY} · {send.calls} price requests, {send.retries} repeated · {time.monotonic()-started:.0f} seconds")
        terminal(doc, listed, info)
        return 0 if doc["ranked"] else 2
    except KeyboardInterrupt:
        print("Interrupted. Nothing was saved.", file=sys.stderr)
    except (ValueError, OSError) as exc:
        print("Dry run stopped. Nothing was saved.", ascii(str(exc)), file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
