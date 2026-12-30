"""Optional: what delayed prices say about open simulated positions. Off, and apart from everything that decides or counts.

It takes prices that somebody else has already compared, as `price_sources.compare` returns them, and turns them into short notes for the page.
It opens no connection, writes nothing to the journal and cannot fill, close or change a trade. The daily run never waits for it.
"""
from datetime import datetime

import price_sources

ACTIVE = False                                               # Delayed prices need Rawiri's own approval, apart from the daily ones.


def notes(positions, prices, now):
    """{security ID: one line}. `positions` = [{security_id, ticker, side, stop, target, entered}], prices in cents and an exact time, `prices` as from `price_sources.compare`."""
    out = {}
    for p in positions:
        found = prices.get(p["ticker"])
        if not found or not found["display"]:
            out[p["security_id"]] = f"No delayed price to show. {found['says']}" if found else "No delayed price to show"
            continue
        if before := price_sources.predates(found, datetime.fromisoformat(p["entered"])):
            out[p["security_id"]] = f"{before}. It says nothing about this trade"
            continue
        at, sign = found["price"]*100, 1 if p["side"] == "long" else -1
        where = "past the invalidation" if sign*(at-p["stop"]) <= 0 else "past the target" if sign*(at-p["target"]) >= 0 else "between the invalidation and the target"
        out[p["security_id"]] = f"Delayed {float(found['price']):.2f}, {price_sources.age(found, now)}, {where}. For looking only. Only daily prices settle a trade"
    return out
