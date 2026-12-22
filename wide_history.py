"""Wide sample, step 1 only. Probe whether Alpaca keeps delisted US stocks. Saves nothing.

Exit codes: 0 criteria passed, 1 the probe could not finish, 2 it finished but a criterion failed.
"""
import argparse
from collections import Counter
from datetime import date, datetime
from decimal import Decimal
import re
import sys
import time
from typing import NamedTuple
from urllib.parse import urlencode

from aegis import NY
import feeds
import market
import sessions
from study_output import aligned

START, END = date(2016, 1, 4), date(2025, 12, 31)
CALENDAR = tuple(d for d in sessions.DAYS if START <= d <= END)
PASSED, FAILED, STOPPED = 0, 1, 2


class Name(NamedTuple):
    company: str
    final: date            # last regular session with trading on the listing exchange
    suspended: date        # date the exchange suspended the listing
    event: str
    basis: str             # what the final date rests on
    successor: str = ""


# Checked against exchange, clearing and SEC notices. Links and open points are in WIDE_PROBE.md.
NAMES = {
    "TWTR": Name("Twitter", date(2022, 10, 27), date(2022, 10, 28), "acquisition",
                 "NYSE suspended it before the open on 2022-10-28"),
    "ATVI": Name("Activision", date(2023, 10, 12), date(2023, 10, 16), "acquisition",
                 "Nasdaq states this last trading date, then halted all of 2023-10-13"),
    "SIVB": Name("SVB Financial", date(2023, 3, 9), date(2023, 3, 28), "trading halt, then bankruptcy",
                 "Nasdaq halted it before the open on 2023-03-10, then suspended it", "SIVBQ (OTC) from 2023-03-28"),
    "FRC": Name("First Republic", date(2023, 4, 28), date(2023, 5, 2), "bank receivership",
                "halted from 2023-05-01, suspended by NYSE on 2023-05-02", "FRCB (OTC) from 2023-05-03"),
    "CELG": Name("Celgene", date(2019, 11, 20), date(2019, 11, 21), "acquisition",
                 "Nasdaq states this last trading date"),
    "WFM": Name("Whole Foods", date(2017, 8, 25), date(2017, 8, 29), "acquisition",
                "inferred: merger closed before the open on 2017-08-28. Some price sites show that day"),
}
# No mapping, a date when all six traded, and the end of the sample.
ASOF = ("-", "2016-12-30", "2025-12-31")
FIELDS = dict(o="open", h="high", l="low", c="close", v="volume")
COMPARE = (*FIELDS, "n", "vw")
PAGES = 10
PAUSE = 0.4
SHOWN = 20


class Invalid(NamedTuple):
    """A provider row that failed validation. Kept and reported, never repaired or dropped."""
    values: tuple
    reasons: tuple


def faults(item):
    """Name every check a rejected bar fails. feeds.make_bar alone decides whether it is rejected."""
    found, good = [], {}
    for key, name in FIELDS.items():
        try:
            good[key] = feeds.number(item[key])
        except KeyError:
            found.append(f"{name} is missing")
        except feeds.FeedError:
            found.append(f"{name} is not a plain non-negative number")
    prices = {k: v for k, v in good.items() if k != "v"}
    for key, value in prices.items():
        if value < Decimal("0.005"):
            found.append(f"{FIELDS[key]} is zero or below one cent")
        elif value > 10**10:
            found.append(f"{FIELDS[key]} is too large")
    for key in "oc":
        if key in prices and "h" in prices and prices[key] > prices["h"]:
            found.append(f"high is below {FIELDS[key]}")
        if key in prices and "l" in prices and prices[key] < prices["l"]:
            found.append(f"low is above {FIELDS[key]}")
    if "v" in good:
        if good["v"] == 0:
            found.append("volume is zero")
        elif good["v"] != int(good["v"]):
            found.append("volume is not a whole number")
        elif good["v"] > 10**12:
            found.append("volume is too large")
    return tuple(found) or ("fails the ordinary bar check",)


def shown(item, key):
    """Provider numbers only. Any other content is described, never echoed."""
    if key not in item:
        return "missing"
    value = item[key]
    if isinstance(value, bool) or not isinstance(value, int | Decimal):
        return "not a number"
    text = str(value)
    return text if len(text) <= 24 else "too long to show"


def _read_series(symbol, asof, paper):
    """Keep the original comparison fields in memory alongside the usual checked bars."""
    query = dict(symbols=symbol, timeframe="1Day", feed="sip", adjustment="raw", asof=asof,
                 start=f"{START}T00:00:00Z", end=sessions.close(END).strftime("%Y-%m-%dT%H:%M:%SZ"),
                 sort="asc", limit=1000)
    rows, original, seen = {}, {}, set()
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
                # make_bar rounds prices to cents and drops trade count and VWAP.
                # Compare even rejected rows before display sanitisation. Keep missing
                # fields distinct from nulls and booleans distinct from 0 and 1.
                original[day] = {k: (type(item[k]) is bool, item[k]) for k in COMPARE if k in item}
                try:
                    rows[day] = feeds.make_bar(day, [item[k] for k in FIELDS])
                except (KeyError, feeds.FeedError):
                    rows[day] = Invalid(tuple(shown(item, k) for k in (*FIELDS, "n")), faults(item))
            token = data.get("next_page_token")
            if token is None:
                return rows, original
            if not isinstance(token, str) or not 1 <= len(token) <= 2048 or not token.isprintable() or token in seen:
                raise ValueError
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError):
            raise feeds.FeedError("invalid daily bar page") from None
        seen.add(token)
        query["page_token"] = token
    raise feeds.FeedError("page limit reached")


def bars(symbol, asof, paper):
    """Return every dated bar or its Invalid record."""
    return _read_series(symbol, asof, paper)[0]


def examine(rows, final=END):
    """Split every difference from the calendar at the final trading date. No tolerance."""
    expected = [d for d in CALENDAR if d <= final]
    inside = [d for d in rows if d <= final]
    last = max(inside, default=None)
    absent = [d for d in expected if d not in rows]
    after = [d for d in rows if d > final]
    result = dict(bars=len(rows), actual=max(rows, default=None),
                  missing=[d for d in absent if last and d < last],
                  terminal=[d for d in absent if not last or d > last],
                  unscheduled=[d for d in inside if d not in sessions.DAY_SET],
                  invalid={d: rows[d] for d in inside if isinstance(rows[d], Invalid)},
                  after=after, invalid_after={d: rows[d] for d in after if isinstance(rows[d], Invalid)})
    result["complete"] = bool(rows) and not (result["missing"] or result["terminal"] or result["unscheduled"] or result["invalid"])
    result["clean"] = not after
    return result


def status(r):
    if "error" in r:
        return "error"
    if not r["bars"]:
        return "none"
    if r["complete"]:
        return "complete" if r["clean"] else "bars after"
    return "incomplete"


def names(paper):
    result = {}
    for symbol, name in NAMES.items():
        series = {}
        result[symbol] = {}
        for asof in ASOF:
            try:
                rows, series[asof] = _read_series(symbol, asof, paper)
            except (feeds.RateLimit, feeds.ProviderUnavailable):
                raise
            except feeds.FeedError as exc:
                result[symbol][asof] = dict(error=str(exc))
                continue
            result[symbol][asof] = examine(rows, name.final)
        if "-" in series:
            base = series["-"]
            for asof, observed in series.items():
                differences = sorted(d for d in base.keys() | observed.keys() if base.get(d) != observed.get(d))
                result[symbol][asof].update(same=not differences, differences=differences)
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
    for symbol, name in NAMES.items():
        other = {i["symbol"] for i in items if name.company.lower() in (i["name"] or "").lower()} - {symbol}
        found[symbol] = dict(listed=symbol in tickers, other=sorted(s for s in other if re.fullmatch(r"[\w./-]{1,24}", s)))
    return dict(total=len(items), exchanges=Counter(i["exchange"] for i in items), found=found,
                repeated=sum(n > 1 for n in tickers.values()),
                dated=sorted({k for i in items for k in i if re.search(r"date|_at$|_on$|time", k)}))


def spans(days, limit=6):
    return ", ".join(map(str, days[:limit])) + (f" and {len(days)-limit} more" if len(days) > limit else "")


def show_invalid(label, invalid):
    if not invalid:
        return
    print(f"  {label} ({len(invalid)})")
    for day, row in list(invalid.items())[:SHOWN]:
        values = " ".join(f"{k} {v}" for k, v in zip(("O", "H", "L", "C", "V"), row.values))
        print(f"    {day} · {values} · trades {row.values[5]} · {'; '.join(row.reasons)}")
    if len(invalid) > SHOWN:
        print(f"    and {len(invalid)-SHOWN} more")


def show_after(name, r):
    """Say what late bars can and cannot show about the ticker."""
    if not r["bars"]:
        print("  No bars returned")
        return
    if not r["after"]:
        print("  No bars after the final trading date, so no ticker reuse appears in these bars")
        return
    print(f"  Bars after the final trading date ({len(r['after'])}) · {spans(r['after'])}")
    halted = [d for d in r["after"] if d < name.suspended]
    later = [d for d in r["after"] if d >= name.suspended]
    if halted:
        print(f"    {len(halted)} before the listing was suspended on {name.suspended}, while trading was halted or closed")
    if later:
        print(f"    {len(later)} on or after suspension on {name.suspended}. Ticker reuse, a late record or OTC trading. Identity unresolved")


def show_name(symbol, asof, r):
    name = NAMES[symbol]
    label = "" if asof == "-" else f" · asof {asof} · baseline unavailable"
    if r.get("differences"):
        label = f" · differs with asof {asof}"
    print(f"\n{symbol} · {name.company} · {name.event}" + label)
    if r.get("differences"):
        print(f"  Dates differing from - ({len(r['differences'])}) · {spans(r['differences'])}")
    print(f"  Expected final {name.final} · {name.basis}")
    print(f"  Actual last bar {r['actual'] or 'none'}")
    if name.successor:
        print(f"  Ticker changed to {name.successor}. This probe does not request it")
    for label, key in (("Missing inside the trading period", "missing"), ("Missing at the end", "terminal"),
                       ("Bars on unscheduled dates", "unscheduled")):
        if r[key]:
            print(f"  {label} ({len(r[key])}) · {spans(r[key])}")
    show_invalid("Invalid during the trading period", r["invalid"])
    show_after(name, r)
    show_invalid("Invalid after trading ceased", r["invalid_after"])


def report(spy, checked, assets):
    """Print the summary and return its exit code."""
    s = examine(spy)
    print("AEGIS · Wide sample step 1 · probe only · nothing saved")
    print(f"\n1. SPY calendar · {START} to {END} · {'MATCH' if s['complete'] else 'MISMATCH'}")
    print(f"{s['bars']} bars · {len(CALENDAR)} scheduled sessions · {len(s['invalid'])} invalid bars")
    absent = s["missing"] + s["terminal"]
    if absent:
        print(f"Scheduled without a bar ({len(absent)}) · {spans(absent)}")
    if s["unscheduled"]:
        print(f"Bar on an unscheduled date ({len(s['unscheduled'])}) · {spans(s['unscheduled'])}")
    show_invalid("Invalid bars", s["invalid"])

    print("\n2. Delisted names · raw daily SIP")
    print("Same as - compares dates, unrounded OHLC, volume, trade count and VWAP.")
    table = [("Name", "asof", "Result", "Bars", "Expected end", "Last bar", "Missing", "End gap", "Invalid", "After", "Inv after", "Same as -")]
    for symbol, settings in checked.items():
        for asof, r in settings.items():
            same = "—" if asof == "-" or "same" not in r else "yes" if r["same"] else "no"
            counts = ["—"] * 7 if "error" in r else [r["bars"], r["actual"] or "—", *(
                len(r[k]) for k in ("missing", "terminal", "invalid", "after", "invalid_after"))]
            table.append((symbol, asof, status(r), counts[0], NAMES[symbol].final, *counts[1:], same))
    aligned(table)
    failed = False
    for symbol, settings in checked.items():
        for asof, r in settings.items():
            if "error" in r:
                failed = True
                print(f"{symbol} asof {asof} · request failed · {r['error']}")
            elif asof == "-" or not r.get("same"):
                show_name(symbol, asof, r)
    complete = [a for a in ASOF if all(s[a].get("complete") for s in checked.values())]
    clean = [a for a in ASOF if all(s[a].get("clean") for s in checked.values())]
    print("\nEvery expected session valid for all six with asof · " + (", ".join(complete) or "none"))
    print("No bars after the final date for all six with asof · " + (", ".join(clean) or "none"))

    print("\n3. Inactive US stocks")
    listed = None
    if isinstance(assets, str):
        failed = True
        print("Not available · " + assets)
    else:
        print(f"{assets['total']} listed · " + " · ".join(
            f"{re.sub(r'[^A-Za-z0-9 _-]', '', k) or 'blank'} {n}" for k, n in assets["exchanges"].most_common(8)))
        for symbol, f in assets["found"].items():
            print(f"{symbol} · {'found' if f['listed'] else 'not found'}"
                  + (f" · same company name under {', '.join(f['other'][:4])}" if f["other"] else ""))
        print(f"Tickers listed more than once · {assets['repeated']}")
        if not assets["dated"]:
            print("No listing or delisting dates. Each year's members would have to come from another source.")
        listed = all(f["listed"] for f in assets["found"].values())

    unknown = any("error" in r for settings in checked.values() for r in settings.values())
    # The last two must hold for the same asof setting before the names criterion can pass.
    tidy = any(a in clean for a in complete or ASOF)
    criteria = (("SPY matches the calendar", s["complete"]),
                ("Every session to the final date has a valid bar", True if complete else None if unknown else False),
                ("No bars after the final trading date", True if tidy else None if unknown else False),
                ("All six are on the inactive list", listed))
    code = FAILED if failed else PASSED if all(ok for _, ok in criteria) else STOPPED
    print("\nStep 1 result")
    for label, ok in criteria:
        print(f"{'UNKNOWN' if ok is None else 'PASS' if ok else 'STOP'} · {label}")
    print("Invalid bars are reported as received. None was removed, corrected or filled in.")
    print("Six known names cannot prove full coverage. No download has been built.")
    print(f"Exit code {code} · " + ("criteria passed", "a request failed, so the probe is unfinished",
                                    "probe finished, but a criterion failed")[code])
    return code


class Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse uses 2 for a bad command. Here 2 means a finished probe that failed.
        self.print_usage(sys.stderr)
        self.exit(FAILED, f"{self.prog}: error: {message}\n")


def main(argv=None):
    parser = Parser(description=__doc__, allow_abbrev=False, formatter_class=argparse.RawDescriptionHelpFormatter)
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
        return report(spy, checked, assets)
    except KeyboardInterrupt:
        print("Interrupted. Nothing was saved.", file=sys.stderr)
    except (ValueError, OSError) as exc:
        print("Probe stopped. Nothing was saved.", ascii(str(exc)), file=sys.stderr)
    return FAILED


if __name__ == "__main__":
    sys.exit(main())
