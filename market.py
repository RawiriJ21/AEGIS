"""AEGIS 0.6.13 • opt-in daily history refresh and network-free snapshot screening."""
import argparse
import getpass
import os
import warnings
from datetime import date, datetime, timezone
from decimal import Decimal
import json
import re
import sqlite3
import ssl
import sys
import time

import aegis
import brief
import brief_output
import premarket
import intraday
import intraday_study
import execution_costs
import archive
import splits
from backtest import audit
from backtest.portfolio import Limits
from feeds import AlpacaIEX, FEEDS, Feed, FeedError, ProviderUnavailable, RateLimit
from sessions import DAYS, FIRST, expected, window
from screening import analyse, build_report, saved_bars, select
from presentation import render
import snapshots
import sec
import sec_context
import news
import news_context
import scenarios
from research import load_research, attach_research, render_research
from backtest.diagnostics import compare_gaps, render_diagnostics
from backtest.report import backtest
from backtest.terminal import render_backtest
from swing.report import build_swing, find_replay
from swing.entry import minimum_rr
from swing.terminal import ask_budget, render_swing


def online_provider(provider, now):
    """Only called after validating an explicit network command."""
    if provider.name != AlpacaIEX.name:
        return provider
    target = expected(now)
    window(target)
    return AlpacaIEX(paper_credentials(), target)


def paper_credentials():
    if not sys.stdin.isatty() or os.environ.get("SSLKEYLOGFILE"):
        raise ValueError("Paper access requires an interactive terminal with TLS logging disabled")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            key = getpass.getpass("Alpaca PAPER key ID (hidden): ").strip()
            if not re.fullmatch(r"PK[A-Z0-9]{10,62}", key):
                raise ValueError("Expected a PK-prefixed paper key ID. Do not use live credentials.")
            secret = getpass.getpass("Alpaca PAPER secret (hidden): ").strip()
            if not re.fullmatch(r"[!-~]{16,128}", secret):
                raise ValueError("Invalid paper secret format")
    except (getpass.GetPassWarning, KeyboardInterrupt, EOFError, OSError):
        raise ValueError("Hidden input unavailable or cancelled") from None
    return key, secret


def sec_contact():
    if not sys.stdin.isatty() or os.environ.get("SSLKEYLOGFILE"):
        raise ValueError("SEC access requires an interactive terminal with TLS logging disabled")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            return getpass.getpass("Contact email sent to data.sec.gov in User-Agent (hidden): ").strip()
    except (getpass.GetPassWarning, KeyboardInterrupt, EOFError, OSError):
        raise ValueError("Hidden input unavailable or cancelled") from None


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


def saved_session(record, symbol, day, now):
    started = datetime.fromisoformat(record["started"])
    if started > now or day > expected(started) or day not in DAYS:
        raise ValueError("Session unavailable at snapshot time")
    if symbol not in record["symbols"] or symbol in record["errors"]:
        raise ValueError("Missing saved symbol")
    bars = saved_bars(record, symbol, day)
    if not bars or bars[-1].session != day:
        raise ValueError("Missing saved session")
    return bars[-1]


def verify(provider, symbol, old):
    """Re-read one approved symbol. Never amend the record or mix feeds."""
    day = old.session
    try:
        current = next((b for b in fetch_series(provider, symbol) if b.session == day), None)
    except FeedError as exc:
        print(f"Verification unavailable: {exc}", file=sys.stderr)
        return 2
    if current is None:
        print("Verification unavailable: session absent from current feed.", file=sys.stderr)
        return 2
    print(f"{provider.name} | {symbol} | {day} | same-source comparison")
    for label, b in (("Saved", old), ("Current", current)):
        print(f"{label:7} open {b.opening/100:.2f} high {b.high/100:.2f} low {b.low/100:.2f} "
              f"close {b.close/100:.2f} volume {b.volume:,}")
    print("MATCH at stored precision" if old == current else "DIFFERENCE | manual review")
    return 0 if old == current else 2


def compare(provider, symbol, old, price, volume):
    """Offline comparison with a separately obtained daily reference."""
    if not re.fullmatch(r"[0-9]{1,11}(?:\.[0-9]{1,2})?", price) or not 0 < volume <= 10**12:
        raise ValueError("Expected a positive USD close in cents precision and whole shares")
    cents = int(Decimal(price) * 100)
    if not 0 < cents <= 10**12:
        raise ValueError("Invalid reference close")
    print(f"{provider.name} | {symbol} | {old.session} | manual reference")
    print(f"Close USD  saved {old.close/100:.2f}  reference {cents/100:.2f}  "
          f"difference {(old.close-cents)/100:+.2f}")
    print(f"Shares     saved {old.volume:,}  reference {volume:,}  "
          f"difference {old.volume-volume:+,} ({(old.volume-volume)/volume:+.2%})")
    matched = (old.close, old.volume) == (cents, volume)
    print("MATCH for close and volume" if matched else "DIFFERENCE | check session and trade coverage")
    return 0 if matched else 2


def history_limit(text):
    value = int(text)
    if not 21 <= value <= 100:
        raise argparse.ArgumentTypeError("use 21 to 100 daily sessions")
    return value


def main(argv=None, *, root=snapshots.ROOT, now=None):
    ap = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    ap.add_argument("action", choices=["brief", "intraday-backtest", "intraday-range-refresh",
                                       "intraday-refresh", "premarket-refresh", "refresh", "history-refresh",
                                       "splits-refresh", "news-refresh", "sec-refresh", "filings", "scan", "swing",
                                       "backtest", "doctor", "verify", "compare"],
                    help="Only refresh, intraday-range-refresh, intraday-refresh, premarket-refresh, history-refresh, splits-refresh, news-refresh, sec-refresh, doctor and verify connect online")
    ap.add_argument("--spread-bps", type=int, help="Assumed full spread in bps, pair with --slippage-bps on --intraday or intraday-backtest")
    ap.add_argument("--slippage-bps", type=int, help="Assumed slippage per side in bps, pair with --spread-bps on --intraday or intraday-backtest")
    ap.add_argument("--exclude", help="Comma-separated stocks to leave out of an intraday range refresh or backtest")
    ap.add_argument("--compare-opens", action="store_true",
                    help="Add a separate exploratory replay of opening discrepancies to intraday-backtest")
    ap.add_argument("--risk", action="store_true",
                    help="Compare a one-ATR stop cap with strict 30-minute exits on the same entries")
    ap.add_argument("--quant", action="store_true",
                    help="Audit a fixed same-clock volume and VWAP filter on strict 30-minute exits")
    ap.add_argument("--setups", action="store_true",
                    help="Compare retests, reversals, volume and a 30-minute exit on strict intraday data")
    ap.add_argument("--summary-only", action="store_true",
                    help="Print compact intraday-backtest tables in text, omitting daily replays")
    ap.add_argument("--pairs", help="Ordered premarket:intraday run IDs per session for intraday-backtest")
    ap.add_argument("--intraday", metavar="ID", help="Replay a pinned regular-session minute run with --review-premarket")
    ap.add_argument("--review-premarket", metavar="ID", help="Compare pinned morning levels to an evening archive's daily range")
    ap.add_argument("--premarket", metavar="RUN", help="Morning newsletter minute snapshot ID or latest for this archive and date")
    ap.add_argument("--positions", metavar="FILE", help="Private positions CSV for local newsletters")
    ap.add_argument("--local-editor", metavar="MODEL", help="Ask a local Ollama model to select a follow-up question")
    ap.add_argument("--newsletter", action="store_true", help="Write a story-led brief with historical comparisons")
    ap.add_argument("--summaries", action="store_true", help="Save optional short provider abstracts on news-refresh")
    ap.add_argument("--edition", choices=("morning", "evening"), help="US watchlist brief edition")
    ap.add_argument("--holdings", help="Comma-separated tickers to highlight in a brief, no quantities")
    ap.add_argument("--source", choices=tuple(FEEDS))
    ap.add_argument("--details", action="store_true", help="Show brief indicators and links, daily bars, swing scores or individual backtest outcomes")
    ap.add_argument("--research", metavar="FILE", help="Local, timestamped evidence for brief, scan, swing or backtest")
    ap.add_argument("--sec", metavar="RUN", help="Use a saved SEC run by number or latest, offline")
    ap.add_argument("--news", metavar="RUN", help="Attach saved Alpaca news by number or latest, offline")
    ap.add_argument("--speculate", action="store_true", help="Add conditional hypotheses to a scan or brief")
    ap.add_argument("--start", type=date.fromisoformat, help="First New York date for history-refresh, news-refresh or an intraday range")
    ap.add_argument("--end", type=date.fromisoformat, help="Last New York date for history-refresh, news-refresh or an intraday range")
    ap.add_argument("--feed", choices=("sip", "iex"), help="Historical Alpaca feed (history-refresh only, default sip)")
    ap.add_argument("--archive", type=int, help="Saved history ID for brief, backtests or archive-bound refreshes")
    ap.add_argument("--audit", action="store_true", help="Recheck archive counts, trade prices and net R")
    ap.add_argument("--splits", metavar="RUN", help="Audit against saved splits for this archive by ID or latest")
    ap.add_argument("--portfolio-usd", type=int, help="Simulate a hypothetical whole USD starting balance")
    ap.add_argument("--risk-bps", type=int, help="Planned loss per order in basis points (default 50)")
    ap.add_argument("--max-risk-bps", type=int, help="Combined planned loss in basis points (default 100)")
    ap.add_argument("--max-positions", type=int, help="Open and waiting orders combined (default 3)")
    ap.add_argument("--holdout", type=date.fromisoformat, help="First US session reserved for a swing or intraday holdout")
    ap.add_argument("--diagnostics", action="store_true", help="Show filter, gap and return diagnostics for backtest")
    ap.add_argument("--compare-gaps", metavar="RUN", help="Check gaps against a saved opposite feed run ID or latest")
    ap.add_argument("--size", action="store_true", help="Prompt privately for NZD sizing inputs (one swing symbol)")
    ap.add_argument("--direction", choices=("long", "short"), help="Research direction for swing or backtest (default long)")
    ap.add_argument("--min-rr", type=minimum_rr, metavar="R",
                    help="Minimum target 1 reward/risk for swing or backtest (default 0)")
    ap.add_argument("--hold", type=int, help="Backtest holding limit in sessions (1-20, default 5)")
    ap.add_argument("--cost-bps", type=int, help="Backtest cost per side in basis points (0-100, default 5)")
    models = ap.add_mutually_exclusive_group()
    models.add_argument("--entry", choices=("open", "touch"), help="Entry simulation (default open)")
    models.add_argument("--compare-entries", action="store_true", help="Compare next open and touch windows")
    ap.add_argument("--valid-days", type=int, help="Touch window in sessions (1-10, default 3)")
    ap.add_argument("--min-score", type=int, help="Minimum signal score (0-100)")
    ap.add_argument("--regime", choices=("any", "bullish", "mixed", "bearish"), help="SPY on signal day")
    ap.add_argument("--check-on", type=date.fromisoformat, metavar="YYYY-MM-DD",
                    help="Check frozen swing levels on the next US session in the same run")
    ap.add_argument("--find-replay", action="store_true",
                    help="Find the latest earlier swing setup meeting the floor and check the next session")
    ap.add_argument("--symbols", help="Comma-separated subset of approved tickers")
    ap.add_argument("--as-of", type=date.fromisoformat, help="US session for brief, filings, scan, swing, backtest, compare or verify")
    ap.add_argument("--run", type=int, help="Saved run number for brief, scan, swing, backtest, compare or verify")
    ap.add_argument("--close", help="Reference USD close (compare only)")
    ap.add_argument("--volume", type=int, help="Reference share count (compare only)")
    ap.add_argument("--format", choices=["text", "json", "html"], help="Report output format")
    ap.add_argument("--interval", choices=["1d", "1w"], help="Indicator interval only (default 1d)")
    ap.add_argument("--history", type=history_limit, help="Indicator input limit in daily sessions (21-100)")
    args = ap.parse_args(argv)
    study = args.action == "intraday-backtest"
    if args.risk:
        if not study or args.compare_opens or args.quant or not args.splits:
            ap.error("--risk requires intraday-backtest with --splits and without --compare-opens or --quant")
        args.setups = True
    if args.quant:
        if not study or args.compare_opens:
            ap.error("--quant requires intraday-backtest without --compare-opens")
        args.setups = True
    if args.setups and not study:
        ap.error("--setups requires intraday-backtest")
    if args.summary_only and (not study or args.details or args.format not in (None, "text")):
        ap.error("--summary-only requires intraday-backtest text output without --details")
    batch = args.action == "intraday-range-refresh"
    if study or batch:
        allowed = {"action", "archive", "start", "end", "symbols", "format", "exclude"}
        if study:
            allowed.update(("risk", "quant", "setups", "compare_opens", "pairs", "holdout", "splits", "details", "summary_only",
                            "spread_bps", "slippage_bps"))
            if not args.pairs or args.spread_bps is None or args.slippage_bps is None:
                ap.error("intraday-backtest requires --pairs, --spread-bps and --slippage-bps")
            if args.splits is not None and not re.fullmatch(r"[1-9][0-9]{0,17}", args.splits):
                ap.error("Pin --splits to a positive run ID")
        if (not args.archive or not args.start or not args.end
                or any(v is not None and v is not False for k, v in vars(args).items() if k not in allowed)):
            ap.error(f"{args.action} requires --archive, --start and --end with supported options only")
    elif args.compare_opens:
        ap.error("--compare-opens requires intraday-backtest")
    elif args.exclude is not None:
        ap.error("--exclude requires intraday-range-refresh or intraday-backtest")
    elif args.pairs is not None:
        ap.error("--pairs requires intraday-backtest")
    costs = None
    if args.spread_bps is not None or args.slippage_bps is not None:
        if not args.intraday and not study:
            ap.error("--spread-bps and --slippage-bps require --intraday")
        try:
            costs = execution_costs.assumptions(args.spread_bps, args.slippage_bps)
        except ValueError as exc:
            ap.error(str(exc))
    if args.intraday is not None and (
            not args.review_premarket or not re.fullmatch(r"[1-9][0-9]{0,17}", args.intraday)):
        ap.error("--intraday requires a pinned ID and --review-premarket")
    if args.review_premarket is not None and (
            args.action != "brief" or not args.newsletter or args.edition != "evening" or not args.archive
            or not re.fullmatch(r"[1-9][0-9]{0,17}", args.review_premarket)):
        ap.error("--review-premarket requires a pinned ID on an evening --archive newsletter")
    if any(v is not None for v in (args.positions, args.local_editor, args.premarket)):
        if args.action != "brief" or not args.newsletter:
            ap.error("--premarket, --positions and --local-editor require brief --newsletter")
        if args.positions is not None and args.holdings is not None:
            ap.error("Use either --positions or --holdings")
        if args.premarket is not None and (args.edition != "morning" or not args.archive
                or not re.fullmatch(r"latest|[1-9][0-9]{0,17}", args.premarket)):
            ap.error("Use --premarket with a positive ID or latest on a morning --archive newsletter")
    if args.summaries and args.action != "news-refresh":
        ap.error("--summaries requires news-refresh")
    if args.action == "brief":
        allowed = {"action", "edition", "newsletter", "holdings", "run", "source", "archive", "as_of", "symbols",
                   "format", "news", "sec", "research", "speculate", "details", "splits", "premarket", "review_premarket", "intraday",
                   "positions", "local_editor", "spread_bps", "slippage_bps"}
        if (not args.edition or not args.as_of or (args.run is None) == (args.archive is None)
                or (args.run is not None and not 1 <= args.run < 10**18)
                or any(v is not None and v is not False for k, v in vars(args).items() if k not in allowed)):
            ap.error("brief requires --edition, --as-of and exactly one positive --run or --archive")
    elif args.newsletter or args.edition or args.holdings is not None or (args.format == "html" and not study):
        ap.error("--newsletter, --edition, --holdings require brief. HTML also supports intraday-backtest")
    portfolio = None
    overrides = {k: v for k, v in vars(args).items()
                 if k in ("risk_bps", "max_risk_bps", "max_positions") and v is not None}
    if args.portfolio_usd is not None:
        if args.action != "backtest":
            ap.error("--portfolio-usd requires backtest")
        try:
            portfolio = Limits(args.portfolio_usd, **overrides)
        except ValueError as exc:
            ap.error(str(exc))
    elif overrides:
        ap.error("Portfolio limits require --portfolio-usd")
    if args.action == "history-refresh":
        allowed = {"action", "symbols", "start", "end", "feed", "format"}
        if (not args.symbols or not args.start or not args.end or
                any(v is not None and v is not False for k, v in vars(args).items() if k not in allowed)):
            ap.error("history-refresh requires --symbols, --start and --end. Only --feed and --format are optional")
    elif args.feed is not None:
        ap.error("--feed requires history-refresh")
    if args.action in ("premarket-refresh", "intraday-refresh"):
        allowed = {"action", "archive", "as_of", "symbols", "format"}
        if (not args.archive or not args.as_of
                or any(v is not None and v is not False for k, v in vars(args).items() if k not in allowed)):
            ap.error(f"{args.action} requires --archive and --as-of, optionally --symbols and --format")
    elif args.action == "splits-refresh":
        allowed = {"action", "archive", "format"}
        if not args.archive or any(v is not None and v is not False for k, v in vars(args).items() if k not in allowed):
            ap.error("splits-refresh requires --archive. Only --format is optional")
    elif not (study or batch) and args.action not in ("brief", "backtest") and (args.archive is not None or args.holdout):
        ap.error("--archive requires brief, backtest or splits-refresh. --holdout requires backtest")
    if args.splits is not None and not study:
        if not re.fullmatch(r"latest|[1-9][0-9]{0,17}", args.splits):
            ap.error("Use --splits with a positive split run ID or latest")
        if args.action == "brief":
            if args.archive is None:
                ap.error("A brief with --splits requires --archive")
        else:
            args.audit = True
    if args.audit and (args.action != "backtest" or args.archive is None):
        ap.error("--audit and --splits require backtest --archive")
    if args.archive is not None and (not 1 <= args.archive < 10**18 or args.run is not None
                                     or args.source or args.compare_gaps is not None):
        ap.error("Use a positive --archive ID without --run, --source or --compare-gaps")
    if args.action in ("sec-refresh", "filings"):
        allowed = {"action", "symbols", "format"}
        if args.action == "filings":
            allowed.update(("as_of", "sec", "details"))
            if args.sec is None:
                ap.error("filings requires --sec RUN or --sec latest")
        if any(v is not None and v is not False for k, v in vars(args).items() if k not in allowed):
            ap.error(f"{args.action} accepts only " + ", ".join(sorted(allowed - {"action"})))
    if args.sec is not None and (args.action not in ("brief", "scan", "swing", "backtest", "filings")
                                 or not re.fullmatch(r"latest|[1-9][0-9]{0,17}", args.sec)):
        ap.error("--sec requires a positive SEC run ID or latest on filings, brief, scan, swing or backtest")
    if args.action == "news-refresh":
        allowed = {"action", "symbols", "start", "end", "format", "summaries"}
        if not args.symbols or any(v is not None and v is not False for k, v in vars(args).items() if k not in allowed):
            ap.error("news-refresh requires --symbols, --start and --end. Optional flags are --format and --summaries")
    elif not (study or batch) and args.action != "history-refresh" and (args.start or args.end):
        ap.error("--start and --end require news-refresh or history-refresh")
    if args.news is not None and (args.action not in ("brief", "scan", "swing", "backtest")
                                  or not re.fullmatch(r"latest|[1-9][0-9]{0,17}", args.news)):
        ap.error("--news requires a positive news run ID or latest on brief, scan, swing or backtest")
    if args.speculate and args.action not in ("scan", "brief"):
        ap.error("--speculate requires scan or brief")
    if args.research is not None and args.action not in ("brief", "scan", "swing", "backtest"):
        ap.error("--research requires brief, scan, swing or backtest")
    if args.action != "backtest" and (args.diagnostics or args.compare_gaps is not None):
        ap.error("--diagnostics and --compare-gaps require backtest")
    if args.compare_gaps is not None:
        if args.source == "ibm-demo" or not re.fullmatch(r"latest|[1-9][0-9]{0,17}", args.compare_gaps):
            ap.error("--compare-gaps requires a positive run ID or latest and Market History or Alpaca IEX")
        args.diagnostics = True
    if args.find_replay:
        if args.action != "swing" or not args.run or args.run < 1:
            ap.error("--find-replay requires swing and a positive --run")
        if args.as_of or args.check_on or args.size:
            ap.error("--find-replay selects its own dates and cannot be combined with --size")
    if args.action == "backtest":
        if args.archive is None and (not args.run or args.run < 1):
            ap.error("backtest requires a positive --run or --archive")
        if args.valid_days is not None and not (args.entry == "touch" or args.compare_entries):
            ap.error("--valid-days requires --entry touch or --compare-entries")
    elif args.compare_entries or any(v is not None for v in (args.hold, args.cost_bps, args.entry,
                                                            args.valid_days, args.min_score, args.regime)):
        ap.error("Entry, regime, score, cost and hold options require backtest")
    if args.action not in ("swing", "backtest") and args.direction is not None:
        ap.error("--direction requires swing or backtest")
    if args.direction == "short" and args.size:
        ap.error("--size is not implemented for shorts")
    if args.action not in ("swing", "backtest") and args.min_rr is not None:
        ap.error("--min-rr requires swing or backtest")
    if args.action != "swing" and args.check_on:
        ap.error("--check-on requires swing")
    if args.check_on and not args.as_of:
        ap.error("--check-on requires --as-of")
    if args.size and (args.action != "swing" or not args.symbols or "," in args.symbols):
        ap.error("--size requires swing with exactly one --symbols ticker")
    if args.action in ("swing", "backtest") and (args.interval or args.history):
        ap.error("swing and backtest use fixed daily indicators with up to 100 sessions")
    if args.action != "compare" and (args.close is not None or args.volume is not None):
        ap.error("--close and --volume require compare")
    if args.action in ("doctor", "verify", "compare") and (args.details or args.format or args.interval or args.history):
        ap.error("report options require scan or refresh")
    if args.action == "doctor":
        if args.details or any(v is not None for v in (args.source, args.symbols, args.as_of, args.run)):
            ap.error("doctor takes no options")
        return doctor()
    provider = FEEDS[args.source or "market-history"]
    start = now or datetime.now(timezone.utc)
    try:
        if study or batch:
            return intraday_study.run(args, root, now, costs, paper_credentials)
        if args.action == "history-refresh":
            names = select(archive.History, args.symbols)
            archive.interval(names, args.start, args.end, start)
            record = archive.collect(names, args.start, args.end, start, args.feed or "sip", paper_credentials())
            number = snapshots.save(record, root)
            info = archive.summary(number, record)
            if args.format == "json":
                print(json.dumps(info))
            else:
                print(f"Alpaca archive {number} | {info['feed']} raw | {info['start']} to {info['end']} | "
                      f"{info['sessions']} sessions | {info['pages']} pages")
                for sym, item in info["coverage"].items():
                    print(f"{sym} | {item['bars']} bars from {item['first']} | missing {item['missing']}")
            return 2 if any(c["missing"] for c in info["coverage"].values()) else 0
        if args.action == "sec-refresh":
            names = sec.symbols(args.symbols)
            result = sec.collect(names, sec_contact(), now=now)
            number = snapshots.save(result, root)
            counts = {s: len(issuer["filings"]) for s, issuer in result["issuers"].items()}
            if args.format == "json":
                print(json.dumps(dict(run=number, source=sec.SOURCE, captured=result["captured"], counts=counts)))
            else:
                print(f"SEC EDGAR run {number} | captured {result['captured']} | recent forms")
                for symbol, count in counts.items():
                    print(f"{symbol} | CIK {sec.CIKS[symbol]:010d} | {count} filings")
            return 0
        if args.action == "filings":
            doc = sec_context.standalone(sec.load(root, args.sec, start), args.symbols, args.as_of, start)
            if args.format == "json":
                print(json.dumps(doc, allow_nan=False))
            else:
                sec_context.render(doc, args.details)
            return 0 if all(w["events"] for w in doc["sec"]["windows"]) else 2
        if args.action == "news-refresh":
            symbols = select(FEEDS[AlpacaIEX.name], args.symbols)
            begin, end = news.interval(args.start, args.end, start)
            result = news.collect(symbols, begin, end, paper_credentials(), summaries=args.summaries)
            captured = now or datetime.now(timezone.utc)
            number = news.save(result, root, captured)
            summary = {k: v for k, v in result.items() if k != "articles"}
            if args.summaries:
                summary["summaries"] = sum("summary" in a for a in result["articles"])
            summary.update(run=number, versions=len(result["articles"]), captured=captured.isoformat())
            if args.format == "json":
                print(json.dumps(summary))
            else:
                print(f"Alpaca news run {number} | {','.join(symbols)} | {begin.isoformat()} to {end.isoformat()}")
                print(f"{summary['versions']} article versions | {result['pages']} page(s) | skipped {result['skipped']}")
                if args.summaries:
                    print(f"Provider summaries saved · {summary['summaries']}")
                if result["skipped"]:
                    print("Partial coverage. Some records were invalid, unrelated or outside the update window.")
                if not result["articles"]:
                    print("Query returned no stories. This does not establish absence of news.")
            return 2 if result["skipped"] else 0
        events = load_research(args.research) if args.research is not None else None
        if args.action in ("verify", "compare"):
            if not args.symbols or not args.as_of or not args.run or args.run < 1:
                ap.error("provide --run, --as-of and one --symbols ticker")
            if args.action == "compare" and (args.close is None or args.volume is None):
                ap.error("compare requires --close and --volume")
            symbols = select(provider, args.symbols)
            if len(symbols) != 1:
                ap.error("select exactly one symbol")
            _, record = snapshots.load(provider.name, args.run, root)
            old = saved_session(record, symbols[0], args.as_of, start)
            if args.action == "compare":
                return compare(provider, symbols[0], old, args.close, args.volume)
            return verify(online_provider(provider, start), symbols[0], old)
        if args.action == "refresh":
            if args.run is not None or args.as_of is not None:
                ap.error("refresh cannot use --run or --as-of")
            symbols = select(provider, args.symbols)
            if args.format != "json":
                print(f"Requesting {len(symbols)} symbol(s) from {provider.name}...", flush=True)
            record = collect(online_provider(provider, start), symbols, start)
            if provider.name == AlpacaIEX.name and not record["bars"]:
                reason = next(iter(record["errors"].values()), "No IEX bars")
                raise ValueError("IEX refresh blocked. No snapshot saved. " + reason)
            num = snapshots.save(record, root)
        elif args.archive is not None:
            num, raw = snapshots.load(archive.SOURCE, args.archive, root)
            record = archive.History(raw)
            if args.action in ("premarket-refresh", "intraday-refresh"):
                names = select(record, args.symbols) if args.symbols is not None else record["symbols"]
                regular = args.action == "intraday-refresh"
                module = intraday if regular else premarket
                begin, end = module.window(record, args.as_of, start, names)
                saved = module.collect(num, record, args.as_of, start, names, paper_credentials())
                saved["captured"] = (now or datetime.now(timezone.utc)).isoformat()
                run = snapshots.save(saved, root)
                if regular:
                    counts = {s: len(rows) for s, rows in saved["bars"].items()}
                else:
                    counts = {s: obs["count"] if obs else 0 for s, obs in saved["observations"].items()}
                if args.format == "json":
                    print(json.dumps(dict(run=run, archive=num, feed=record["feed"], cutoff=saved["cutoff"],
                                          pages=saved["pages"], minutes=counts)))
                else:
                    print(f"Alpaca {module.__name__} run {run} | archive {num} | {record['feed']} raw | "
                          f"{args.as_of} {begin:%H:%M} to {end:%H:%M} ET | retrospective")
                    for symbol, count in counts.items():
                        print(f"{symbol} | {count} minute bars")
                return 0 if all(counts.values()) else 2
            if args.action == "splits-refresh":
                if datetime.fromisoformat(record["started"]) > start:
                    raise ValueError("Archive time is in the future")
                saved = splits.collect(num, record, start, paper_credentials())
                run = snapshots.save(saved, root)
                if args.format == "json":
                    print(json.dumps(dict(saved, run=run)))
                else:
                    print(f"Alpaca split run {run} | archive {num} | {len(saved['events'])} records | "
                          f"{saved['pages']} page(s) | retrospective")
                    for e in saved["events"]:
                        print(f"{e['symbol']} {e['ex_date']} | {e['kind']} {e['new_rate']} for {e['old_rate']}")
                    print("Missing records do not rule out a corporate action. Raw prices unchanged.")
                return 0
        else:
            num, record = snapshots.load(provider.name, args.run, root)
        clock = now or datetime.now(timezone.utc)
        if args.action == "brief":
            split_run = splits.load(root, args.splits, num, record, clock) if args.splits else None
            doc = brief.build(num, record, clock, args.as_of, args.edition, selection=args.symbols,
                              holdings=args.holdings, events=events, speculate=args.speculate, split_run=split_run,
                              newsletter=args.newsletter, positions_file=args.positions, editor=args.local_editor,
                              pre_open=premarket.load(root, args.premarket, num, record, args.as_of, clock)
                              if args.premarket else None,
                              review_open=premarket.load(root, args.review_premarket, num, record, args.as_of, clock)
                              if args.review_premarket else None,
                              costs=costs,
                              regular=intraday.load(root, args.intraday, num, args.as_of) if args.intraday else None,
                              news=news.load(root, args.news, clock) if args.news else None,
                              sec=sec.load(root, args.sec, clock) if args.sec else None)
            if args.format == "json":
                print(json.dumps(doc, allow_nan=False))
            else:
                brief_output.render(doc, args.details, html=args.format == "html")
            return 0 if doc["status"] == "COMPLETE" else 2
        if args.action == "backtest":
            split_run = splits.load(root, args.splits, num, record, clock) if args.splits else None
            window_days = 3 if args.entry == "touch" or args.compare_entries else 1
            doc = backtest(num, record, clock, args.symbols, as_of=args.as_of, holdout=args.holdout,
                           portfolio=portfolio, entry_model=args.entry or "open", compare=args.compare_entries,
                           valid_days=window_days if args.valid_days is None else args.valid_days,
                           min_score=args.min_score or 0, regime=args.regime or "any",
                           min_rr=args.min_rr or 0, hold=5 if args.hold is None else args.hold,
                           cost_bps=5 if args.cost_bps is None else args.cost_bps,
                           direction=args.direction or "long")
        elif args.find_replay:
            doc = find_replay(num, record, clock, args.symbols, min_rr=args.min_rr or 0, direction=args.direction or "long")
        elif args.action == "swing":
            options = dict(min_rr=args.min_rr or 0, check_on=args.check_on, direction=args.direction or "long")
            doc = build_swing(num, record, clock, args.as_of, args.symbols, **options)
            groups = doc["entry_review"]["groups"]
            if args.size and (groups["in_zone"] or groups["watchlist"]):
                doc = build_swing(num, record, clock, args.as_of, args.symbols, ask_budget(), **options)
        else:
            doc = build_report(num, record, clock, args.as_of, args.symbols, args.details,
                               interval=args.interval or "1d", history=args.history or 100)
        if args.audit:
            for period_doc in doc.get("periods", {"full": doc}).values():
                audit.attach(period_doc, record, split_run)
        result = doc
        news_run = news.load(root, args.news, clock) if args.news else None
        sec_run = sec.load(root, args.sec, clock) if args.sec else None
        reference = None
        if args.compare_gaps is not None:
            peer = "market-history" if provider.name == AlpacaIEX.name else AlpacaIEX.name
            peer_run = None if args.compare_gaps == "latest" else int(args.compare_gaps)
            try:
                reference = snapshots.load(peer, peer_run, root)
            except ValueError as exc:
                raise ValueError(f"Gap comparison with {peer} unavailable: {exc}") from None
        for period, doc in result.get("periods", {"full": result}).items():
            if period != "full" and args.format != "json":
                print(f"\n{period.upper()} | independent simulation | earlier prices for warm-up only")
            if reference:
                compare_gaps(doc, *reference, clock)
            if args.diagnostics:
                scenarios.attach_exit_context(doc, record)
            if events:
                attach_research(doc, events)
            if args.news:
                news_context.attach_news(doc, news_run, details=args.details)
            if args.sec:
                sec_context.attach(doc, sec_run)
            if (args.news or args.speculate) and ("session" in doc or "through" in doc):
                scenarios.attach_watch(doc, record)
            if args.speculate:
                scenarios.speculate(doc, record)
            if provider.name == AlpacaIEX.name or doc.get("source") == "alpaca-history-iex":
                doc["coverage"] = "IEX only"
                if args.format != "json":
                    print("IEX only | Prices and volume reflect one exchange. Keep comparisons within this feed.")
            if args.format == "json":
                continue
            if args.action == "backtest":
                render_backtest(doc, args.details)
                if args.audit:
                    audit.render(doc)
            elif args.action == "swing":
                render_swing(doc, args.details)
            else:
                render(doc)
            if args.diagnostics:
                render_diagnostics(doc)
            if events:
                render_research(doc, args.details)
            if args.news:
                news_context.render_news(doc, args.details)
            if args.sec:
                sec_context.render(doc, args.details)
            if args.news or args.speculate or args.diagnostics:
                scenarios.render(doc)
        if args.format == "json":
            print(json.dumps(result, allow_nan=False, separators=(",", ":")))
        return 0 if result["status"] == "COMPLETE" else 2
    except (sqlite3.Error, OSError, KeyError, TypeError, OverflowError, RecursionError):
        print("Scan blocked: invalid or unavailable private storage.", file=sys.stderr)
    except ValueError as exc:
        # Prevent control sequences in a damaged local snapshot from reaching Terminal.
        print(f"Scan blocked: {ascii(str(exc))[:180]}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
