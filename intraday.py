"""Archive-bound regular-session minutes for retrospective level checks."""
from datetime import datetime, time, timedelta

from aegis import Bar, NY, price_error
import minute_bars
import sessions
import snapshots
from splits import binding

MINUTE = timedelta(minutes=1)


def source(number, day):
    return f"alpaca-intraday:{number}:{day}"


def window(history, day, now, symbols):
    end = sessions.close(day).astimezone(NY)
    if (not history["start"] < str(day) <= history["end"]
            or now < end + sessions.BUFFER or datetime.fromisoformat(history["started"]) > now
            or not symbols or len(set(symbols)) != len(symbols)
            or not set(symbols) <= set(history["symbols"])):
        raise ValueError("Use a completed session, previous session and symbols from this archive")
    return datetime.combine(day, time(9, 30), NY), end


def collect(number, history, day, now, symbols, paper, *, batch=False):
    start, end = window(history, day, now, symbols)
    rows, pages = minute_bars.download(history, symbols, paper, start, end, batch=batch)
    bars = {s: [[(stamp-start)//MINUTE, b.opening, b.high, b.low, b.close, b.volume]
                for stamp, b in group] for s, group in rows.items()}
    return dict(source=source(number, day), schema=1, archive=binding(number, history),
                start=start.isoformat(), cutoff=end.isoformat(), captured=now.isoformat(),
                pages=pages, bars=bars)


def validate(doc, number, history, day, now):
    captured = datetime.fromisoformat(doc["captured"])
    bars = doc["bars"]
    if not isinstance(bars, dict) or captured.utcoffset() is None or captured > now:
        raise ValueError("Invalid intraday data or capture time")
    start, end = window(history, day, captured, bars)
    if (doc["source"] != source(number, day) or doc["archive"] != binding(number, history)
            or doc["start"] != start.isoformat() or doc["cutoff"] != end.isoformat()
            or type(doc["pages"]) is not int or not 1 <= doc["pages"] <= 10):
        raise ValueError("Intraday snapshot does not match this archive or session")
    count = (end-start)//MINUTE
    for group in bars.values():
        if not isinstance(group, list) or len(group) > count:
            raise ValueError("Invalid intraday series")
        previous = -1
        for row in group:
            if (not isinstance(row, list) or len(row) != 6 or type(row[0]) is not int
                    or not previous < row[0] < count or price_error([Bar(day, *row[1:])])):
                raise ValueError("Invalid or unordered intraday minute")
            previous = row[0]
    return count


def load(root, run, number, day):
    index, doc = snapshots.load(source(number, day), int(run), root)
    # brief.build validates the entire snapshot against the archive before use.
    return dict(doc, run=index)
