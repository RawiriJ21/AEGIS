"""AEGIS 0.2 • opt-in daily history refresh and network-free snapshot screening."""
import argparse
from datetime import date, datetime, timezone
import sqlite3
import ssl
import sys
import time

import aegis
from feeds import FEEDS, Feed, FeedError, ProviderUnavailable, RateLimit, ordered
from sessions import DAYS, FIRST, close, expected, window
import snapshots


def select(provider, selection):
    symbols = list(provider.universe) if selection is None else [
        s.strip().upper() for s in selection.split(",")]
    if not symbols or any(s not in provider.universe for s in symbols) or len(set(symbols)) != len(symbols):
        raise ValueError("Use unique symbols from " + ", ".join(provider.universe))
    return symbols


def fetch_series(provider: Feed, symbol):
    try:
        return provider.fetch(symbol)
    except FeedError:
        raise
    except (ValueError, TypeError, KeyError, IndexError, OverflowError, RecursionError) as exc:
        raise FeedError("malformed provider response") from exc


def doctor():
    """Probe fixed public examples without touching the snapshot database."""
    try:
        roots = ssl.create_default_context().cert_store_stats()["x509_ca"]
    except OSError:
        print("TLS trust setup failed before any requests")
        return 1
    print(f"Python {sys.version.split()[0]} | CA certificates preloaded: {roots}")
    ok = True
    for source, symbol in (("market-history", "AAPL"), ("ibm-demo", "IBM")):
        print(f"{source} ({symbol}): ", end="", flush=True)
        try:
            bars = fetch_series(FEEDS[source], symbol)
        except FeedError as exc:
            print(exc)
            ok = False
        else:
            print(f"OK | {len(bars)} daily bars through {bars[-1].session}")
    return 0 if ok else 2


def collect(provider: Feed, symbols, now, pause=time.sleep):
    target = expected(now)
    window(target)
    rows, errors = {}, {}
    skip_reason = None
    for idx, sym in enumerate(symbols):
        if skip_reason:
            errors[sym] = skip_reason
            continue
        if idx:
            pause(2.1)
        try:
            series = fetch_series(provider, sym)
            if any(b.session > now.astimezone(aegis.NY).date() for b in series):
                raise FeedError("future session")
            if any(b.session >= FIRST and b.session not in DAYS for b in series):
                raise FeedError("non-trading date")
            # Never promote a partial bar from this snapshot later, even after close.
            bars = [b for b in series if FIRST <= b.session <= target]
            if not bars:
                raise FeedError("no completed history")
            rows[sym] = [[b.session.isoformat(), b.opening, b.high, b.low, b.close, b.volume]
                         for b in bars]
        except RateLimit as exc:
            skip_reason = "skipped after rate limit"
            errors[sym] = str(exc)
        except ProviderUnavailable as exc:
            skip_reason = "skipped after provider connection failure"
            errors[sym] = str(exc)
        except FeedError as exc:
            errors[sym] = str(exc)
    return {"schema": 1, "source": provider.name, "started": now.isoformat(),
            "symbols": symbols, "bars": rows, "errors": errors}


def opening_gaps(bars):
    """Describe each flagged pair from an already validated session window."""
    gaps = []
    for prev, curr in zip(bars, bars[1:]):
        change = curr.opening - prev.close
        if abs(change) * 4 >= prev.close:
            gaps.append(f"{prev.session} close ${prev.close/100:.2f} -> "
                        f"{curr.session} open ${curr.opening/100:.2f} ({change/prev.close:+.2%})")
    return gaps


def analyse(record, target, symbols):
    provider = FEEDS[record["source"]]
    dates = window(target)
    items, issues = [], {}
    for sym in symbols:
        if sym not in record["symbols"]:
            issues[sym] = "not in snapshot"
            continue
        if sym in record["errors"]:
            error = record["errors"][sym]
            issues[sym] = error if error.isprintable() and len(error) <= 120 else "invalid diagnostic"
            continue
        bars = ordered([aegis.Bar(date.fromisoformat(d), o, h, low, c, v)
                        for d, o, h, low, c, v in record["bars"][sym]])
        prior = tuple(b for b in bars if b.session <= target)[-21:]
        if not prior or prior[-1].session != target:
            last = prior[-1].session.isoformat() if prior else "none"
            issues[sym] = f"missing target or stale (last {last})"
            continue
        item = aegis.Series(sym, provider.universe[sym], prior)
        check = aegis.evaluate(item, sessions=dates)
        if not check.close:
            issues[sym] = ", ".join(check.reasons)
            continue
        # Raw bars have no corporate-action confirmations. Quarantine conspicuous jumps.
        gaps = opening_gaps(prior)
        if gaps:
            issues[sym] = "opening gap >=25% (review prices and corporate actions)\n  " + "\n  ".join(gaps)
            continue
        items.append(item)
    passed, filtered = aegis.scan(items, sessions=dates)
    return passed, filtered, issues, {i.symbol: i.bars for i in items}


def report(num, record, now, as_of=None, selection=None, details=False):
    provider = FEEDS[record["source"]]
    included = select(provider, ",".join(record["symbols"]))
    requested = select(provider, selection) if selection is not None else included
    started = datetime.fromisoformat(record["started"])
    if started > now:
        raise ValueError("Snapshot time is in the future. Check the system clock.")
    latest = expected(now)
    target = as_of or latest
    if target > latest:
        raise ValueError("Session not yet available under the one-hour publication buffer")
    if as_of and target > expected(started):
        raise ValueError("Requested session is newer than this snapshot")
    passed, filtered, issues, data = analyse(record, target, requested)
    mode = "HISTORICAL REPLAY" if as_of else "LAST EXPECTED SESSION"
    print(f"AEGIS 0.2 | {provider.name} | {mode} | run {num}")
    print(f"US session {target} | Auckland close time {close(target).astimezone(aegis.NZ):%Y-%m-%d %H:%M %Z}")
    print(f"Snapshot started {started.astimezone(aegis.NZ):%Y-%m-%d %H:%M:%S %Z} | daily raw USD")
    status = "UNAVAILABLE" if not data else "PARTIAL" if issues else "COMPLETE"
    print(f"{status} | {len(data)}/{len(requested)} valid | {len(passed)} passed")
    if provider.name == "market-history":
        print("Close uses the last regular-session minute. The official auction price can differ.")
        print("Volume and RVOL depend on this feed's trade coverage.")
    print("Filters: close >= $5, typical turnover >= $20M, relative volume >= 1.50x")
    print("Symbol   Type    Close    20d move    Typical $M     RVOL   Prior high   Breakout")
    for label, group in (("Qualified", passed), ("Below thresholds", filtered)):
        print(label if group else label + " — none")
        for r in group:
            move = r.close/data[r.symbol][0].close - 1
            print(f"{r.symbol:7} {r.kind:5} {r.close/100:8.2f} {move:10.2%} "
                  f"{float(r.turnover/100_000_000):13,.2f} {float(r.relative):7.2f}x "
                  f"{r.prior_high/100:12.2f}   {'Yes' if r.breakout else 'No'}")
            if r.reasons:
                print("  " + ", ".join(r.reasons))
    for sym, reason in issues.items():
        print(f"Excluded {sym}: {reason}")
    if details:
        for sym, bars in data.items():
            print(f"\n{sym} | US session      Open       High        Low      Close         Shares")
            for b in bars:
                print(f"      {b.session} {b.opening/100:10.2f} {b.high/100:10.2f} "
                      f"{b.low/100:10.2f} {b.close/100:10.2f} {b.volume:14,}")
    print("Unadjusted historical turnover only. Verify splits and quotes independently.")
    return 2 if issues else 0


def main(argv=None, *, root=snapshots.ROOT, now=None):
    ap = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    ap.add_argument("action", choices=["refresh", "scan", "doctor"],
                    help="refresh downloads data, scan works offline, doctor checks both providers online")
    ap.add_argument("--source", choices=tuple(FEEDS))
    ap.add_argument("--details", action="store_true", help="Print the 21 validated daily bars per symbol")
    ap.add_argument("--symbols", help="Comma-separated subset of approved tickers")
    ap.add_argument("--as-of", type=date.fromisoformat, help="Replay a past session (scan only)")
    ap.add_argument("--run", type=int, help="Use a saved run number (scan only)")
    args = ap.parse_args(argv)
    if args.action == "doctor":
        if args.details or any(v is not None for v in (args.source, args.symbols, args.as_of, args.run)):
            ap.error("doctor takes no options")
        return doctor()
    provider = FEEDS[args.source or "market-history"]
    start = now or datetime.now(timezone.utc)
    try:
        if args.action == "refresh":
            if args.run is not None or args.as_of is not None:
                ap.error("--run and --as-of require scan")
            symbols = select(provider, args.symbols)
            print(f"Requesting {len(symbols)} symbol(s) from {provider.name}...", flush=True)
            record = collect(provider, symbols, start)
            num = snapshots.save(record, root)
        else:
            num, record = snapshots.load(provider.name, args.run, root)
        return report(num, record, now or datetime.now(timezone.utc), args.as_of, args.symbols, args.details)
    except (sqlite3.Error, OSError, KeyError, TypeError, OverflowError, RecursionError):
        print("Scan blocked: invalid or unavailable private storage.", file=sys.stderr)
    except ValueError as exc:
        # Prevent control sequences in a damaged local snapshot from reaching Terminal.
        print(f"Scan blocked: {ascii(str(exc))[:180]}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
