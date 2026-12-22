"""Private long-only holdings, valued at the edition's last regular close."""
import csv
from decimal import Decimal, ROUND_HALF_UP
from io import StringIO
from pathlib import Path
import re

from editorial import percent

HEADER = ["as_of", "symbol", "shares", "average_cost_usd"]


def read(path, session):
    positions = {}
    try:
        with Path(path).open("rb") as f:
            raw = f.read(16385)
        rows = csv.reader(StringIO(raw.decode("utf-8-sig")), strict=True)
        if len(raw) > 16384 or next(rows) != HEADER:
            raise ValueError
        for day, symbol, qty, cost in rows:
            if (day != session or not re.fullmatch("[A-Z]{1,5}", symbol) or symbol in positions
                    or not all(re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]{1,8})?", v) and Decimal(v) > 0
                               for v in (qty, cost))):
                raise ValueError
            positions[symbol] = Decimal(qty), Decimal(cost)
        if not positions:
            raise ValueError
    except (ValueError, StopIteration, OSError, csv.Error):
        raise ValueError(f"Check local positions CSV, unique tickers, positive amounts and as_of {session}") from None
    return positions


def _usd(amount):
    return format(amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), "f")


def report(rows, positions):
    values = []
    total = profit = Decimal(0)
    for row in rows:
        if not row["held"]:
            continue
        sec = row.get("sec", {})
        item = dict(symbol=row["symbol"], state=row["state"],
                    updates=[f["form"] for f in sec.get("updates", [])])
        if sec.get("non_reliance"):
            item["updates"].append("8-K item 4.02")
        if sec:
            item["sec_coverage"] = sec["coverage"]
        values.append(item)
        if row["state"] not in ("qualified", "filtered"):
            continue
        price = row["price"]
        move = price["moves"]["1d"]
        item.update(close=price["close"], change_pct=move["change_pct"], vs_spy_pp=move["vs_spy_pp"])
        if positions:
            qty, cost = positions[row["symbol"]]
            value = qty * Decimal(str(price["close"]))
            gain = value - qty * cost
            item.update(value_usd=_usd(value), unrealized_usd=_usd(gain))
            total += value
            profit += gain
    result = dict(rows=values, valued=bool(positions))
    if positions and all("value_usd" in v for v in values):
        result.update(value_usd=_usd(total), unrealized_usd=_usd(profit))
        for v in values:
            qty = positions[v["symbol"]][0]
            v["weight_pct"] = round(float(100 * qty * Decimal(str(v["close"])) / total), 2)
    return result


def lines(book):
    yield "h3", "Your holdings · regular close"
    for item in book["rows"]:
        parts = [item["symbol"]]
        if "close" in item:
            parts.append(percent(item["change_pct"]))
            if item["vs_spy_pp"] is not None:
                parts.append(f"{item['vs_spy_pp']:+.2f} pp vs SPY")
        else:
            parts.append("valuation withheld · " + item["state"].replace("_", " "))
        if "value_usd" in item:
            parts.append(f"USD {item['value_usd']} · unrealized {item['unrealized_usd']}")
        if "weight_pct" in item:
            parts.append(f"{item['weight_pct']:.1f}% of listed positions")
        caveat = {"outside_run": "absent from this SEC run", "unsupported": "SEC coverage unsupported",
                  "no_visible_forms": "no visible SEC filings at cutoff",
                  "snapshot_ends_early": "SEC coverage ends before cutoff"}.get(item.get("sec_coverage"))
        if caveat:
            parts.append(caveat)
        if item["updates"]:
            parts.append("review " + ", ".join(item["updates"]))
        yield "p", " · ".join(parts)
    if "value_usd" in book:
        yield "strong", f"Listed value USD {book['value_usd']} · unrealized USD {book['unrealized_usd']}"
    elif book["valued"]:
        yield "small", "Totals and weights withheld until every position has a comparable close."
    if book["valued"]:
        yield "small", "Private snapshot. Price P&L versus supplied cost, excluding cash, fees, FX, taxes and dividends."
