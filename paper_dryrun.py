"""Practise one paper trading decision with real prices, as if today were 31 December 2025.

It cannot ask for a 2026 price. It shows no returns or picks, saves nothing and places no orders.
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
SHOWN = 15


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


def check(rows, listed, rejected):
    """Would the rules have been able to rank? Counts only. Scores are used to sort and are never shown."""
    w, days = window(), {str(d) for d in window()["liquid"]}
    kinds = {r["symbol"]: r["kind"] for r in listed}
    size, answered = {}, 0
    for r in rows:
        if r["kind"] not in ("common", "unknown"):
            continue
        answered += bool(r["raw"])
        last = r["raw"].get(str(DAY))
        if r["raw"] and (last is None or last[0] >= 5_000_000):
            size[r["symbol"]] = rules.median(rules.Fraction(p*q) for p, q in r["raw"].values())
    short = {r["symbol"] for r in rows if r["listed"] and date.fromisoformat(r["listed"]) > w["start"]}
    full = [r for r in rows if r["symbol"] in size and r["symbol"] not in short and set(r["raw"]) == days and len(r["adjusted"]) == 2]
    ranked = sorted((size[r["symbol"]] for r in full if r["kind"] == "common"), reverse=True)
    cutoff = ranked[rules.POOL-1] if len(ranked) >= rules.POOL else 0
    large = {s for s, v in size.items() if v >= cutoff}
    complete = {r["symbol"] for r in full}
    doc = dict(answered=answered, asked=sum(k in ("common", "unknown") for k in kinds.values()), complete=len(full),
               large=len(large), untyped=sorted(s for s in large if kinds[s] == "unknown"),
               gaps=sorted(large-complete-short-{s for s in large if kinds[s] == "unknown"}), short=sorted(large & short), provisional=sum(kinds[s] == "common" for s in large), rejected=len(rejected),
               no_prices=sorted(r["symbol"] for r in rows if r["kind"] in ("common", "unknown") and not r["raw"]), blocked=None)
    try:
        order, _ = rules.rank(w, rows)
        doc["ranked"] = len(order)
    except ValueError as exc:
        doc["ranked"], doc["blocked"] = 0, str(exc)
    # Leave out what still needs settling by hand, to see whether everything else works.
    settled = [r for r in rows if r["kind"] != "unknown" and r["symbol"] not in doc["gaps"] and (r["kind"] != "common" or r["raw"])]
    try:
        doc["ranked_without"] = len(rules.rank(w, settled)[0])
    except ValueError as exc:
        doc["ranked_without"], doc["blocked_without"] = 0, str(exc)
    return doc


def _some(names):
    return ", ".join(names[:SHOWN])+(f" and {len(names)-SHOWN} more" if len(names) > SHOWN else "") if names else "none"


def terminal(doc, listed, info):
    kinds = Counter(r["kind"] for r in listed)
    print(f"\nStock list · made {info['created'].astimezone(NZ):%d %b %Y %H:%M} NZ · {len(listed):,} listings · {info['tests']} test entries left out")
    aligned([("Type", "Listings")]+[(k, f"{kinds[k]:,}") for k in rules.KINDS])
    print(f"\nPrices · {doc['answered']:,} of {doc['asked']:,} stocks answered · {doc['complete']:,} complete · {doc['rejected']} bad bars left out")
    if doc["why"]:
        print("  Why · "+" · ".join(f"{k} {v:,}" for k, v in doc["why"].items()))
    print(f"No prices at all · {len(doc['no_prices'])} · expected for companies listed during 2026 · {', '.join(doc['no_prices']) or 'none'}")
    print(f"Symbols Alpaca does not know · {len(doc['refused'])} · {_some(doc['refused'])}")
    print(f"Busy enough for the top 500 · {doc['large']}")
    print(f"  Type unknown · {len(doc['untyped'])} · {', '.join(doc['untyped']) or 'none'}")
    print(f"  Missing history · {len(doc['gaps'])} · {', '.join(doc['gaps']) or 'none'}")
    print(f"  Listed too recently, left out by the rules · {len(doc['short'])} · {', '.join(doc['short']) or 'none'}")
    print(f"  Common stock {'by name only, still to check' if not info.get('sec') else 'confirmed by the SEC file or a note'} · {doc['provisional']}")
    print(f"\nRanking with everything · {'worked' if doc['ranked'] else 'would stop · '+doc['blocked']}")
    print(f"Ranking once those names are settled · {'worked, '+str(doc['ranked_without'])+' stocks' if doc['ranked_without'] else 'still stops · '+doc['blocked_without']}")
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
    return dict(check(rows, listed, reader.rejected), refused=reader.refused, why=dict(reader.why.most_common()))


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
        return 0 if doc["ranked_without"] else 2
    except KeyboardInterrupt:
        print("Interrupted. Nothing was saved.", file=sys.stderr)
    except (ValueError, OSError) as exc:
        print("Dry run stopped. Nothing was saved.", ascii(str(exc)), file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
