"""Wide sample, step 1 only. Probe whether Alpaca keeps delisted US stocks. Saves nothing."""
import argparse
from bisect import bisect_right
from collections import Counter
from datetime import date, datetime
import re
import sys
import time
from urllib.parse import urlencode

from aegis import NY
import feeds
import market
import sessions
from study_output import aligned

START, END = date(2016, 1, 4), date(2025, 12, 31)
CALENDAR = tuple(d for d in sessions.DAYS if START <= d <= END)
# Final regular trading days entered by hand. Compared loosely, so check the printed dates.
NAMES = {"TWTR": ("Twitter", date(2022, 10, 27)), "ATVI": ("Activision", date(2023, 10, 13)),
         "SIVB": ("SVB Financial", date(2023, 3, 9)), "FRC": ("First Republic", date(2023, 4, 28)),
         "CELG": ("Celgene", date(2019, 11, 20)), "WFM": ("Whole Foods", date(2017, 8, 28))}
TOLERANCE = 5
# No mapping, a date when all six traded, and the end of the sample.
ASOF = ("-", "2016-12-30", "2025-12-31")
PAGES = 10
PAUSE = 0.4


def bars(symbol, asof, paper):
    """Return dated raw bars and a count of rows that fail the ordinary price checks."""
    query = dict(symbols=symbol, timeframe="1Day", feed="sip", adjustment="raw", asof=asof,
                 start=f"{START}T00:00:00Z", end=sessions.close(END).strftime("%Y-%m-%dT%H:%M:%SZ"),
                 sort="asc", limit=1000)
    rows, bad, seen = {}, 0, set()
    for _ in range(PAGES):
        time.sleep(PAUSE)
        raw = feeds.download(feeds.ALPACA_HOST, "/v2/stocks/bars?" + urlencode(query), paper=paper)
        try:
            data = feeds.decode(raw)
            groups = data["bars"] or {}
            if not isinstance(groups, dict) or not groups.keys() <= {symbol}:
                raise ValueError
            for item in groups.get(symbol, []):
                stamp = datetime.fromisoformat(item["t"])
                if stamp.utcoffset() is None:
                    raise ValueError
                local = stamp.astimezone(NY)
                day = local.date()
                if (any((local.hour, local.minute, local.second, local.microsecond))
                        or not START <= day <= END or (rows and day <= next(reversed(rows)))):
                    raise ValueError
                try:
                    rows[day] = feeds.make_bar(day, [item[k] for k in ("o", "h", "l", "c", "v")])
                except feeds.FeedError:
                    rows[day], bad = None, bad+1
            token = data.get("next_page_token")
            if token is None:
                return rows, bad
            if not isinstance(token, str) or not 1 <= len(token) <= 2048 or not token.isprintable() or token in seen:
                raise ValueError
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError):
            raise feeds.FeedError("invalid daily bar page") from None
        seen.add(token)
        query["page_token"] = token
    raise feeds.FeedError("page limit reached")


def compare_calendar(rows, first=START, last=END):
    """Scheduled sessions without a bar, and bars on unscheduled dates."""
    scheduled = {d for d in CALENDAR if first <= d <= last}
    return sorted(scheduled - rows.keys()), sorted(rows.keys() - scheduled)


def judge(symbol, rows, bad):
    if not rows:
        return dict(status="none", bars=0)
    first, last = min(rows), max(rows)
    missing, extra = compare_calendar(rows, first, last)
    drift = bisect_right(CALENDAR, last) - bisect_right(CALENDAR, NAMES[symbol][1])
    full = first == START and not missing and not extra and not bad and abs(drift) <= TOLERANCE
    # Bars long after the final trading day suggest another company took the ticker.
    status = "full" if full else "runs on" if drift > TOLERANCE else "partial"
    return dict(status=status, bars=len(rows), first=first, last=last, missing=len(missing), extra=len(extra), bad=bad)


def names(paper):
    result = {}
    for symbol in NAMES:
        series = {}
        result[symbol] = {}
        for asof in ASOF:
            try:
                rows, bad = bars(symbol, asof, paper)
            except (feeds.RateLimit, feeds.ProviderUnavailable):
                raise
            except feeds.FeedError as exc:
                result[symbol][asof] = dict(status="error", bars=0, reason=str(exc))
                continue
            series[asof] = rows
            result[symbol][asof] = judge(symbol, rows, bad)
        for asof, rows in series.items():
            result[symbol][asof]["same"] = rows == series.get("-")
    return result


def inactive(paper):
    raw = feeds.download(feeds.ASSETS_HOST, feeds.ASSETS_PATH, paper=paper)
    try:
        items = feeds.decode(raw)
        if not isinstance(items, list):
            raise ValueError
        for item in items:
            if (item["status"] != "inactive" or item["class"] != "us_equity"
                    or not all(isinstance(item[k], str) for k in ("symbol", "exchange"))
                    or not isinstance(item["name"], str | None)):
                raise ValueError
    except (ValueError, KeyError, TypeError, RecursionError):
        raise feeds.FeedError("invalid asset list") from None
    tickers = Counter(item["symbol"] for item in items)
    found = {}
    for symbol, (company, _) in NAMES.items():
        other = {i["symbol"] for i in items if company.lower() in (i["name"] or "").lower()} - {symbol}
        found[symbol] = dict(listed=symbol in tickers, other=sorted(s for s in other if re.fullmatch(r"[\w./-]{1,24}", s)))
    return dict(total=len(items), exchanges=Counter(i["exchange"] for i in items), found=found,
                repeated=sum(n > 1 for n in tickers.values()),
                dated=sorted({k for i in items for k in i if re.search(r"date|_at$|_on$|time", k)}))


def spans(days, limit=6):
    return ", ".join(map(str, days[:limit])) + (f" and {len(days)-limit} more" if len(days) > limit else "")


def report(spy, checked, assets):
    rows, bad = spy
    missing, extra = compare_calendar(rows)
    calendar = not (missing or extra or bad)
    print("AEGIS · Wide sample step 1 · probe only · nothing saved")
    print(f"\n1. SPY calendar · {START} to {END} · {'MATCH' if calendar else 'MISMATCH'}")
    print(f"{len(rows)} bars · {len(CALENDAR)} scheduled sessions · {bad} invalid bars")
    if missing:
        print(f"Scheduled without a bar ({len(missing)}) · {spans(missing)}")
    if extra:
        print(f"Bar on an unscheduled date ({len(extra)}) · {spans(extra)}")

    print("\n2. Delisted names · raw daily SIP")
    table = [("Name", "asof", "Result", "Bars", "First", "Last", "Missing", "Extra", "Invalid", "Same as -")]
    for symbol, settings in checked.items():
        for asof, r in settings.items():
            same = "—" if asof == "-" or "same" not in r else "yes" if r["same"] else "no"
            table.append((symbol, asof, r["status"], r["bars"],
                          *(r.get(k, "—") for k in ("first", "last", "missing", "extra", "bad")), same))
    aligned(table)
    for symbol, settings in checked.items():
        for asof, r in settings.items():
            if "reason" in r:
                print(f"{symbol} asof {asof} · {r['reason']}")
    works = [a for a in ASOF if all(s[a]["status"] == "full" for s in checked.values())]
    print("Full history for all six with asof · " + (", ".join(works) or "none"))

    print("\n3. Inactive US stocks")
    if isinstance(assets, str):
        print("Not available · " + assets)
        listed = False
    else:
        print(f"{assets['total']} listed · " + " · ".join(
            f"{re.sub(r'[^A-Za-z0-9 _-]', '', k) or 'blank'} {n}" for k, n in assets["exchanges"].most_common(8)))
        for symbol, f in assets["found"].items():
            print(f"{symbol} · {'found' if f['listed'] else 'not found'}"
                  + (f" · same company name under {', '.join(f['other'][:4])}" if f["other"] else ""))
        print(f"Tickers listed more than once · {assets['repeated']}")
        if not assets["dated"]:
            print("No listing or delisting dates. Each year's members would have to come from the bars.")
        listed = all(f["listed"] for f in assets["found"].values())

    print("\nStep 1 result")
    for label, passed in (("SPY matches the calendar", calendar), ("Delisted names have full history", bool(works)),
                          ("All six are on the inactive list", listed)):
        print(f"{'PASS' if passed else 'STOP'} · {label}")
    print("Six known names cannot prove full coverage. No download has been built.")
    return calendar and bool(works) and listed


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--probe", action="store_true", required=True, help="Make about 35 read-only requests with paper keys")
    parser.parse_args(argv)
    try:
        paper = market.paper_credentials()
        print("Checking SPY, six delisted names and the inactive list. This takes about a minute.", file=sys.stderr, flush=True)
        spy = bars("SPY", "-", paper)
        checked = names(paper)
        try:
            assets = inactive(paper)
        except feeds.FeedError as exc:
            assets = str(exc)
        report(spy, checked, assets)
    except KeyboardInterrupt:
        print("Interrupted. Nothing was saved.", file=sys.stderr)
        return 130
    except (ValueError, OSError) as exc:
        print("Probe stopped. Nothing was saved.", ascii(str(exc)), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
