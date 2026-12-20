"""Offline, timestamped evidence. All source attribution is supplied by the curator."""
from collections import defaultdict
from datetime import date, datetime, time
from pathlib import Path
import json
import re
from urllib.parse import urlsplit

from aegis import NY
from sessions import DAYS, close

MAX_BYTES = 512 * 1024


def _valid(ok):
    if not ok:
        raise ValueError("Invalid research record")


def _object(pairs):
    obj = dict(pairs)
    _valid(len(obj) == len(pairs))
    return obj


def _text(s, limit=240):
    return isinstance(s, str) and 0 < len(s) <= limit and s == s.strip() and s.isprintable()


def _time(s):
    _valid(_text(s, 40) and re.fullmatch(r"[0-9-]+T[0-9:.]+(?:Z|[+-][0-9]{2}:[0-9]{2})", s))
    stamp = datetime.fromisoformat(s.replace("Z", "+00:00"))
    _valid(stamp.utcoffset() is not None)
    return stamp


def load_research(path):
    """Strict, bounded, read-only input. Never fetch a URL or echo malformed content."""
    try:
        p = Path(path)
        _valid(p.is_file())
        with p.open("rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
        _valid(len(raw) <= MAX_BYTES)
        events = json.loads(raw.decode("utf-8"), object_pairs_hook=_object)
        _valid(isinstance(events, list) and 0 < len(events) <= 500)
        seen = set()
        for event in events:
            _valid(isinstance(event, dict) and set(event) == {
                "id", "claim", "symbols", "themes", "watch", "reason", "sources"})
            key = event["id"]
            _valid(_text(key, 64) and re.fullmatch("[a-z0-9_-]+", key) and key not in seen)
            seen.add(key)
            _valid(_text(event["claim"]) and _text(event["reason"]))
            for field in ("symbols", "themes", "watch"):
                values = event[field]
                pattern = "[a-z0-9_-]{1,32}" if field == "themes" else "[A-Z][A-Z0-9.]{0,11}"
                _valid(isinstance(values, list) and len(values) <= 100
                       and all(isinstance(v, str) and re.fullmatch(pattern, v) for v in values)
                       and len(values) == len(set(values)))
            _valid(event["symbols"] or (event["themes"] and event["watch"]))
            _valid(not set(event["symbols"]).intersection(event["watch"]))
            sources = event["sources"]
            _valid(isinstance(sources, list) and 1 <= len(sources) <= 20)
            urls = set()
            for evidence in sources:
                _valid(isinstance(evidence, dict) and set(evidence) == {
                    "origin", "url", "available_at", "expires_at", "stance", "kind"})
                _valid(_text(evidence["origin"], 64) and re.fullmatch("[a-z0-9_-]+", evidence["origin"]))
                _valid(evidence["stance"] in ("supports", "disputes"))
                _valid(evidence["kind"] in ("primary", "report"))
                url = evidence["url"]
                _valid(_text(url, 1024) and url.isascii() and " " not in url and "\\" not in url)
                parsed = urlsplit(url)
                _valid(parsed.scheme == "https" and parsed.hostname and parsed.netloc.lower() == parsed.hostname
                       and re.fullmatch(r"[a-z0-9.-]+", parsed.hostname))
                canonical = (parsed.hostname, parsed.path.rstrip("/"))
                _valid(canonical not in urls)
                urls.add(canonical)
                _valid(_time(evidence["available_at"]) < _time(evidence["expires_at"]))
        return events
    except (OSError, KeyError, ValueError, TypeError, RecursionError, OverflowError):
        raise ValueError("Cannot read research JSON. Check the file and event schema in README.") from None


def evidence_at(events, symbol, cutoff, *, after=None):
    """Only expose evidence available at this cutoff. Count original reporting groups."""
    matches = []
    for event in events:
        if symbol not in event["symbols"] and symbol not in event["watch"]:
            continue
        visible = [s for s in event["sources"]
                   if _time(s["available_at"]) <= cutoff < _time(s["expires_at"])]
        if not visible or (after is not None and not any(_time(s["available_at"]) > after for s in visible)):
            continue
        origins = {s["origin"] for s in visible}
        if any(s["stance"] == "disputes" for s in visible):
            status = "disputed"
        elif len(origins) >= 2:
            status = "multiple_origins"
        elif any(s["kind"] == "primary" for s in visible):
            status = "primary"
        else:
            status = "single_report"
        matches.append(dict(id=event["id"], claim=event["claim"], reason=event["reason"],
                            link="direct" if symbol in event["symbols"] else "thematic",
                            themes=event["themes"], status=status, origins=len(origins), sources=visible))
    return matches


def gap_context(gap, events):
    prior = close(date.fromisoformat(gap["previous"]))
    opening = datetime.combine(date.fromisoformat(gap["session"]), time(9, 30), NY)
    return evidence_at(events, gap["symbol"], opening, after=prior)


def attach_research(doc, events):
    """Attach context after selection, scoring, fills and statistics are final."""
    if doc["status"] == "NO_MATCH" and "session" not in doc and "through" not in doc:
        return
    cache = {}
    def at_close(symbol, day):
        key = symbol, day
        if key not in cache:
            cache[key] = evidence_at(events, symbol, close(date.fromisoformat(day)))
        return cache[key]

    if "through" not in doc:
        for row in doc["rows"]:
            row["research"] = at_close(row["symbol"], doc["session"])
            for gap in row["gaps"]:
                gap["research_at_open"] = gap_context(dict(gap, symbol=row["symbol"]), events)
        return
    for gap in doc["gap_events"]:
        gap["research_at_open"] = gap_context(gap, events)
    for report in doc.get("reports", [doc]):
        groups = defaultdict(list)
        for row in report["rows"]:
            matches = at_close(row["symbol"], row["signal_day"])
            row["research"] = matches
            if row["net_r"] is None:
                continue
            if any(m["status"] == "disputed" for m in matches):
                label = "disputed"
            elif any(m["link"] == "direct" for m in matches):
                label = "direct"
            else:
                label = "thematic" if matches else "unmatched"
            groups[label].append(row["net_r"])
        report["research_groups"] = {k: dict(closed=len(v), mean_net_r=round(sum(v) / len(v), 6))
                                     for k, v in sorted(groups.items())}


def render_research(doc, details=False):
    print("\nResearch | curated sources | context only | technical results unchanged")
    shown = set()

    def show(symbol, day, when, matches):
        if not matches or (symbol, day, when) in shown:
            return
        shown.add((symbol, day, when))
        for match in matches:
            tags = ", ".join(match["themes"])
            print(f"{symbol} {day} {when} | {match['link']} | {match['status']} | {tags}")
            print(f"  {match['claim']}")
            print(f"  Hypothesis: {match['reason']}")
            for source in match["sources"]:
                print(f"  {source['origin']} {source['stance']} | available {source['available_at']}")
                if details:
                    print(f"    {source['url']}")

    for gap in doc.get("gap_events", []):
        show(gap["symbol"], gap["session"], "gap open", gap["research_at_open"])
    for report in doc.get("reports", [doc]):
        for row in report.get("rows", []):
            for gap in row.get("gaps", []):
                show(row["symbol"], gap["session"], "gap open", gap["research_at_open"])
            show(row["symbol"], row.get("signal_day", doc.get("session")), "close", row["research"])
        if report.get("research_groups"):
            rules = report["rules"]
            print(f"Closed by signal context | {rules['entry_model']} {rules['valid_days']}d")
            for key, group in report["research_groups"].items():
                print(f"  {key}: {group['closed']} closed | mean {group['mean_net_r']:+.3f}R")
    if not shown:
        print("No matching evidence in this file at the evaluated times.")


def evidence_windows(doc):
    """Use the same scheduled boundaries for SEC events and headlines."""
    def gap_open(symbol, gap):
        day = date.fromisoformat(gap["session"])
        return (symbol, gap["session"], "gap open", close(date.fromisoformat(gap["previous"])),
                datetime.combine(day, time(9, 30), NY))

    for gap in doc.get("gap_events", []):
        yield gap_open(gap["symbol"], gap)
    for report in doc.get("reports", [doc]):
        for row in report.get("rows", []):
            for gap in row.get("gaps", []):
                yield gap_open(row["symbol"], gap)
            day = row.get("signal_day", doc.get("session"))
            session = date.fromisoformat(day)
            cutoff = close(session)
            yield (row["symbol"], day, "signal close" if "signal_day" in row else "close",
                   close(DAYS[DAYS.index(session)-1]), cutoff)
            if row.get("exit_day"):
                yield (row["symbol"], row["exit_day"], "after signal through exit-day close",
                       cutoff, close(date.fromisoformat(row["exit_day"])))
