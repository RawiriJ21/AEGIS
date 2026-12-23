"""The whole of AEGIS paper trading in one invented run: ranking, paper books, your own trades, one ledger, NZD.

Stops at the first step that does not agree. Saves nothing, fetches nothing and places no orders.
"""
import argparse
from datetime import date, datetime, time, timezone
from fractions import Fraction
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from aegis import NY
import book_account
import book_match
import book_returns
import book_trades
from sessions import DAYS

BOOK, BENCHMARK = "momentum.unborrowed", "benchmark.unborrowed"
CAPITAL, OWN = 10_000_000, 100_000                           # Invented USD.
CENTS = 1e-5                                                 # Whole cents on this smaller account need up to 0.001% of the book.
TRADES = (("AAK", 3, 9, 400, "2.50"), ("AAZ", 20, 24, 900, "3.00"), ("ABD", 41, 41, 250, "1.99"))   # Symbol, sessions in and out, shares, fees.


class Stopped(ValueError):
    pass


def own_trades(market, first):
    """Three closed trades, one skip and one short, typed into a temporary trade journal as they would have happened."""
    import trade_journal
    at = lambda day, hour: datetime.combine(day, time(hour), NY).astimezone(timezone.utc)
    start, clock = DAYS.index(first), {"now": at(first, 10)}
    dollars = lambda symbol, day, up=1: f"{float(round(market.price(symbol, day)*up, 2)):.2f}"
    with TemporaryDirectory() as folder:
        journal = trade_journal.Journal(Path(folder).resolve()/"AEGIS", lambda: clock["now"])
        journal.start(10)
        for symbol, a, b, shares, fees in TRADES:
            day, out = DAYS[start+a], DAYS[start+b]
            clock["now"] = at(day, 10)
            key = journal.decide(symbol, "long", "enter", "invented reason")
            clock["now"] = at(out, 16)
            journal.close(key, dollars(symbol, day), dollars(symbol, out, Fraction(101, 100)), at(day, 11), at(out, 15), shares=str(shares), fees_usd=fees)
        journal.decide("ACA", "long", "abstain", "invented reason")
        journal.decide("ACB", "short", "enter", "invented reason")
        records = journal.records()
        return records, trade_journal.report(records)


def run(change=None):
    """Yields (step, result). `change` lets a test damage one step."""
    import paper_fakes
    import paper_journal
    from paper_rules import _months
    change = change or (lambda step, value: value)

    market = paper_fakes.Market(_months()[0])
    checks, history = paper_journal.rehearse(market)
    checks = change("paper", checks)
    if bad := [text for text, ok in checks if not ok]:
        raise Stopped(f"Paper rehearsal · {bad[0]}")
    yield "Paper test", f"{len(checks)} of {len(checks)} checks passed"

    history = change("history", history)
    got = book_match.match(history)
    yield "Worked out twice", f"{got['compared']:,} amounts agree · largest difference {got['worst']:.0e} of a book"
    parts = dict(book_match.summary(got))
    yield "Company event dates", parts["Event dates"]

    symbols = {k: v for e in history if e["kind"] == "decision" for k, v in e["symbols"].items()}
    issuers = {k: v for e in history if e["kind"] == "decision" for k, v in e["issuers"].items()}
    sectors = {k: v for e in history if e["kind"] == "decision" for k, v in e["sectors"].items()}
    done = [e["session"] for e in history if e["kind"] == "rebalance"]
    dates = {k: x[s][0] if x is not market.gone else x[s] for x in (market.splits, market.dividends, market.gone) for k, s in symbols.items() if s in x}

    def close(security, day):
        """The invented closing price, always 1% above the open."""
        s = symbols.get(security, security.removeprefix("US:"))
        if day in market.halted.get(s, ()) or (s in market.gone and day >= market.gone[s]):
            return None
        return round(market.price(s, day)*Fraction(101, 100)*1_000_000)

    logs, daily = {}, {}
    for name in (BOOK, BENCHMARK):
        daily[name] = book_match.match(history, [name], CAPITAL, CENTS, dates, close)
        logs[name] = daily[name]["log"]
    left = [x for d in daily.values() for x in d["excluded"] if not x.get("partly")]
    yield "With daily closes", f"{sum(d['compared'] for d in daily.values()):,} amounts agree · {len(left)} left out for old prices · {dict(book_match.summary(daily[BOOK]))['Event dates']}"
    first = date.fromisoformat(done[0])
    records, journal = own_trades(market, first)
    mine, left = book_trades.events(records, {True: [(done[0], OWN*100)]})
    for symbol, a, b, *_ in TRADES:
        for day in DAYS[DAYS.index(first)+a:DAYS.index(first)+b]:
            mine.append(dict(id=f"close-{symbol}-{day}", kind="price", day=str(day), recorded=str(day), evidence="invented", security="US:"+symbol, price=close("US:"+symbol, day)))
    mine = change("own", mine)
    own = book_trades.result(book_trades.check(sorted(mine, key=lambda e: e["recorded"])))["own"]
    closed = [r for r in records if r["kind"] == "event" and r["details"].get("shares")]
    outcomes = {r["id"]: r["outcome"] for r in book_trades.Journal.ledger(records).rows()}
    want = sum((Fraction(outcomes[r["event"]["id"]]["exit"])-Fraction(outcomes[r["event"]["id"]]["entry"]))*int(r["details"]["shares"])-Fraction(r["details"]["fees_usd"]) for r in closed)
    if own != want or journal["groups"]["on_time"]["taken"]["long"]["closed"] != len(closed):
        raise Stopped(f"Own trades · the ledger has USD {float(own):,.2f} and the journal USD {float(want):,.2f}")
    yield "Own trades", f"{len(closed)} closed trades agree with the journal · USD {float(own):+,.2f} · {sum(left.values())} other entries left out and counted"

    log = sorted([*logs[BOOK], *mine], key=lambda e: e["recorded"])
    end = str(DAYS[DAYS.index(date.fromisoformat(done[-1]))-1])                   # The last session with closing prices.
    calc, bench = (book_match.Calculation([e for e in rows if e["day"] <= end]) for rows in (log, logs[BENCHMARK]))
    yield "One ledger", f"{len(calc.events):,} events · {len(calc.days)} sessions, every one balanced"

    for title, c, name in (("Momentum", calc, BOOK), ("Benchmark", bench, BENCHMARK), ("Own", calc, "own")):
        lines = dict(book_returns.terminal(c, name))
        yield title, " · ".join(f"{k.lower()} {lines[k]}" for k in ("Return", "Worst fall", "Volatility", "Days left out"))
    pair = book_returns.paired(book_returns.series(calc, BOOK), book_returns.series(bench, BENCHMARK), [d for d in done if d <= end])
    yield "Momentum less benchmark", f"{float(pair['gap'])*10_000:+.0f} bp a period over {len(pair['periods'])} periods · {pair['joined']} joined because a price was missing"

    rates = {str(d): 600_000+((n*37) % 41-20)*500 for n, d in enumerate(DAYS) if done[0] <= str(d) <= end}
    paid = {f: round(Fraction(e["amount"])/Fraction(rates[e["day"]], 1_000_000)*Fraction(1002, 1000)) for f, e in calc.events if e["kind"] == "deposit"}
    nzd = change("nzd", book_account.in_nzd(calc, rates, paid))
    if nzd["profit"] != nzd["trading"]+nzd["currency"]+nzd["conversion"]:
        raise Stopped("NZD account · the parts do not add up")
    yield "Account in NZD", " · ".join(f"{k} {float(nzd[k]):+,.0f}" for k in ("profit", "trading", "currency", "conversion"))
    labels = lambda known: {**known, **{"US:"+symbols[k]: v for k, v in known.items()}}   # Your own trades are recorded by ticker.
    worst = max(book_account.stress(calc.days[max(calc.days)], labels(issuers), labels(sectors))[2:], key=lambda r: r[1])
    yield "Largest stress loss", f"{float(worst[1]):.1%} · {worst[0]}"


def main(argv=None):
    argparse.ArgumentParser(description=__doc__, allow_abbrev=False).parse_args(argv)
    print("AEGIS · FULL REHEARSAL · INVENTED MARKET, TRADES AND EXCHANGE RATES · nothing saved, no orders\n", flush=True)
    try:
        for step, text in run():
            print(f"{step:<24}{text}", flush=True)
    except ImportError:
        print("STOPPED · this checkout does not have both the paper and the ledger branches")
        return 1
    except (ValueError, ArithmeticError) as exc:
        print(f"STOPPED · {exc}")
        return 2
    print("\nEvery step agrees. The market is invented, so the returns mean nothing.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
