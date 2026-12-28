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
import company_ids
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


def view(rows):
    """What stops this ranking, if anything. Scores are never shown."""
    full, unresolved, out = rules.screen(window(), rows)
    stop, silent = rules.blocking(full, unresolved), {r["id"] for r in rows if not r["raw"]}
    doc = dict(complete=len(full), stop={u[0] for u in stop}, ranked=0, blocked=None,
               silent=sorted(s for k, s, _, _ in stop if k in silent),
               untyped=sorted(s for k, s, why, _ in stop if k not in silent and why == "type unknown"),
               gaps=sorted(s for k, s, why, _ in stop if k not in silent and why != "type unknown"),
               short=sorted(r["symbol"] for r in rows if out.get(r["id"]) == "short history"))
    try:
        doc["ranked"] = len(rules.rank(window(), rows)[0])
    except ValueError as exc:
        doc["blocked"] = str(exc)
    return doc


def check(rows, likely):
    """The strict result, then a separate diagnostic that trusts names and old lists and sets the rest aside."""
    asked = [bool(r["raw"]) for r in rows if r["kind"] in ("common", "unknown")]
    guessed = [dict(r, kind=likely[r["symbol"]]) for r in rows]
    strict, guess = view(rows), view(guessed)
    rest = view([r for r in guessed if r["id"] not in guess["stop"]])
    return dict(asked=len(asked), answered=sum(asked), strict=strict, guess=guess, rest=rest)


def terminal(doc, listed, info):
    kinds, likely = (Counter(r[k] for r in listed) for k in ("kind", "likely"))
    names = lambda found: f"{len(found)} · {', '.join(found) or 'none'}"
    strict, guess, rest = doc["strict"], doc["guess"], doc["rest"]
    print(f"\nStock list · made {info['created'].astimezone(NZ):%d %b %Y %H:%M} NZ · {len(listed):,} listings · {info['tests']} test entries left out")
    aligned([("Type", "Proven", "Likely")]+[(k, f"{kinds[k]:,}", f"{likely[k]:,}") for k in rules.KINDS])
    for line in info.get("remarks", ()):
        print(line)
    print(f"\nPrices · {doc['answered']:,} of {doc['asked']:,} stocks answered · {doc['rejected']:,} bars left out")
    if doc["why"]:
        print("  Why · "+" · ".join(f"{k} {v:,}" for k, v in doc["why"].items()))
    for line in inputs.outside_lines(doc.get("outside", ())):
        print("  "+line)
    print(f"Symbols Alpaca does not know · {names(doc['refused'])}")
    if strict["ranked"]:
        print(f"\nSTRICT RESULT · complete, {strict['ranked']} stocks ranked")
    else:
        print(f"\nSTRICT RESULT · BLOCKED · {len(strict['stop']):,} unresolved listings could change the 500"+("" if strict["stop"] else " · "+strict["blocked"]))
        print(f"  Type not proven {len(strict['untyped']):,} · sessions missing {len(strict['gaps']):,} · no prices at all {len(strict['silent']):,}")
        print("\nDIAGNOSTIC ONLY · not a usable ranking · trusts names and old lists, then sets aside what is still unclear")
        for title, key in (("Type unclear", "untyped"), ("Sessions missing", "gaps"), ("No prices at all", "silent"), ("Listed too recently", "short")):
            print(f"  {title} · {names(guess[key])}")
        print(f"  The other listings {'rank '+str(rest['ranked'])+' stocks, so the steps work' if rest['ranked'] else 'still cannot rank · '+rest['blocked']}")
    print("\nToday's stock list was used with past prices, so this tests the plumbing and nothing else.")
    print("No returns or picks shown. Nothing saved. No orders.")


def settle(listed, info, midas=None, notes=None, companies=None):
    """Use the SEC's quarterly file, then its company list for IDs, then any notes made by a person."""
    as_of, info = info["created"] if info else None, dict(info, remarks=[])
    if midas:
        text, _ = universe_check.read_member(midas)
        found, _ = universe_check.read_midas(text)
        last = max(d for days in found.values() for d in days)
        if last != LAST:
            raise ValueError(f"Expected the SEC file for October to December 2025. This one ends {last}")
        listed = stock_list.settle(listed, found, as_of)
        if as_of and not stock_list.fresh(last, as_of):
            info["remarks"].append(f"The SEC file ends {(as_of.date()-last).days} days before the stock list, so it proves nothing about today's tickers")
    if companies:
        listed, problems = company_ids.identify(listed, companies, as_of)
        info["remarks"].append(f"{len(problems):,} common stocks could not be matched to a company")
    if notes:
        listed, problems = stock_list.apply_notes(listed, json.loads(Path(notes).read_text()), as_of)
        info["remarks"] += ["Note not used · "+p for p in problems]
    if as_of:  # The journal would refuse these, so the strict result must too.
        strict = [dict(r, kind=inputs.proven(r, as_of)) for r in listed]
        if lost := sum(a["kind"] == "common" != b["kind"] for a, b in zip(listed, strict)):
            info["remarks"].append(f"{lost:,} common stocks have no company ID, only a symbol. The journal would refuse them")
        listed = strict
    return listed, info


def run(send, listed, clock=lambda: datetime.now(timezone.utc)):
    requests = plan()
    reader = inputs.Reader(requests, send, window()["ready"], clock)
    rows = inputs.ranking_rows(DAY, listed, reader, requests)
    return dict(check(rows, {r["symbol"]: r["likely"] for r in listed}), rejected=len(reader.rejected), outside=reader.outside, refused=reader.refused, why=dict(reader.why.most_common()))


def fake():
    """An invented market, plus invented listings for each type."""
    from paper_fakes import Market
    world = Market(DAY)
    names = [f"Invented Company {i} Common Stock" for i in range(520)]
    names[3], names[4], names[5], names[6] = "Invented Fund", "Invented REIT Common Stock", "Invented Ltd Common Shares", "Invented Ordinary Shares"
    head = "Symbol|Security Name|Market Category|Test Issue|Financial Status|Round Lot Size|ETF|NextShares\n"
    other = "ACT Symbol|Security Name|Exchange|CQS Symbol|ETF|Round Lot Size|Test Issue|NASDAQ Symbol\n"
    end = "File Creation Time: 1231202522:01|||||||\n"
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
        return 0 if doc["strict"]["ranked"] else 2
    except KeyboardInterrupt:
        print("Interrupted. Nothing was saved.", file=sys.stderr)
    except (ValueError, OSError) as exc:
        print("Dry run stopped. Nothing was saved.", ascii(str(exc)), file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
