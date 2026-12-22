"""Read-only Alpaca forward/reverse split snapshots for retrospective price checks."""
from datetime import date, datetime, timedelta
from fractions import Fraction
from urllib.parse import urlencode
from uuid import UUID

import aegis
import feeds
import snapshots
from sessions import DAYS

TYPES = ("forward_split", "reverse_split")
MAX_PAGES = 20


def binding(number, history):
    return dict(archive=number, started=history["started"], feed=history["feed"],
                symbols=history["symbols"], start=history["start"], end=history["end"])


def _parse(kind, item, symbols, start, end):
    if kind not in TYPES or item["symbol"] not in symbols:
        raise ValueError
    key = str(UUID(str(item["id"])))
    process = date.fromisoformat(item["process_date"])
    ex = date.fromisoformat(item["ex_date"])
    if not start <= process <= end:
        raise ValueError
    old, new = (feeds.number(item[k]) for k in ("old_rate", "new_rate"))
    if min(old, new) <= 0 or old == new or (new > old) != (kind == "forward_split"):
        raise ValueError
    return dict(id=key, symbol=item["symbol"], kind=kind, process_date=str(process),
                ex_date=str(ex), old_rate=format(old, "f"), new_rate=format(new, "f"))


def _bounds(history, now):
    # Alpaca queries use process dates. Price comparisons use the exact ex-date.
    if datetime.fromisoformat(history["started"]) > now:
        raise ValueError("Archive time is in the future")
    padding = timedelta(days=30)
    return (date.fromisoformat(history["start"]) - padding,
            min(history.end + padding, now.astimezone(aegis.NY).date()))


def collect(number, history, now, paper):
    start, end = _bounds(history, now)
    if not paper:
        raise ValueError("Use paper credentials for splits")
    query = dict(symbols=",".join(history["symbols"]), types=",".join(TYPES),
                 start=str(start), end=str(end), sort="asc", limit=100)
    events, seen = {}, set()
    for page in range(1, MAX_PAGES + 1):
        raw = feeds.download(feeds.ALPACA_HOST, "/v1/corporate-actions?" + urlencode(query), paper=paper)
        try:
            data = feeds.decode(raw)
            groups = data["corporate_actions"]
            if not isinstance(groups, dict):
                raise ValueError
            for group, items in groups.items():
                if group not in ("forward_splits", "reverse_splits"):
                    if items == []:
                        continue
                    raise ValueError
                if not isinstance(items, list):
                    raise ValueError
                for item in items:
                    event = _parse(group[:-1], item, history["symbols"], start, end)
                    if events.setdefault(event["id"], event) != event:
                        raise ValueError
            token = data.get("next_page_token")
            if token is None:
                break
            if (not isinstance(token, str) or not 1 <= len(token) <= 2048
                    or not token.isprintable() or token in seen):
                raise ValueError
            seen.add(token)
            query["page_token"] = token
        except (KeyError, TypeError, ValueError, OverflowError, RecursionError):
            raise feeds.FeedError("Invalid split response. No split run saved.") from None
    else:
        raise feeds.FeedError("Split page limit reached. No split run saved.")
    rows = [e for e in events.values() if history["start"] <= e["ex_date"] <= history["end"]]
    return dict(schema=1, source=f"alpaca-splits:{number}", binding=binding(number, history),
                requested=now.isoformat(), query_start=str(start), query_end=str(end), pages=page,
                events=sorted(rows, key=lambda e: (e["ex_date"], e["symbol"], e["id"])))


def load(root, run, number, history, now):
    key = None if run == "latest" else int(run)
    num, saved = snapshots.load(f"alpaca-splits:{number}", key, root)
    requested = datetime.fromisoformat(saved["requested"])
    start, end = _bounds(history, requested)
    if (saved["binding"] != binding(number, history) or requested > now
            or saved["query_start"] != str(start) or saved["query_end"] != str(end)):
        raise ValueError("Split run does not match this archive or system clock")
    seen = set()
    for row in saved["events"]:
        if (row != _parse(row["kind"], row, history["symbols"], start, end)
                or not history["start"] <= row["ex_date"] <= history["end"] or row["id"] in seen):
            raise ValueError("Invalid split record")
        seen.add(row["id"])
    return dict(saved, run=num)


def reconcile(history, sym, day, events):
    """Compare adjacent sessions only. A matching ex-date never removes a review."""
    result = dict(symbol=sym, day=day, events=events)
    session = date.fromisoformat(day)
    bars = history.through(sym, session)
    if (len(bars) < 2 or bars[-1].session != session
            or DAYS[DAYS.index(session)-1] != bars[-2].session):
        return dict(result, status="missing_adjacent_bars")
    prev, curr = bars[-2:]
    result.update(previous=str(prev.session), close=prev.close/100, open=curr.opening/100,
                  raw_pct=round(100*(curr.opening/prev.close - 1), 6))
    if len(events) != 1:
        return dict(result, status="multiple_records" if events else "no_split_match")
    event = events[0]
    reference = prev.close * Fraction(event["old_rate"]) / Fraction(event["new_rate"])
    residual = (curr.opening - reference) / reference
    status = "large_residual" if abs(residual) >= Fraction(1, 4) else "below_review_threshold"
    return dict(result, status=status, split_basis_close=round(float(reference / 100), 8),
                residual_pct=round(float(residual * 100), 6))
