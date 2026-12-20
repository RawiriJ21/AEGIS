"""Offline context after all trade decisions. Never promote a headline to verified evidence."""
from datetime import date, datetime, time
from urllib.parse import urlsplit

from aegis import NY
from news import UTC, stamp
from sessions import DAYS, close
from news_relevance import classify, priority


def lookup(snapshot, symbol, after, cutoff, limit=3, *, details=False):
    """Select revisions before deduplication. Timestamp overlap alone cannot establish causation."""
    start, end = stamp(snapshot["start"]), stamp(snapshot["end"])
    if symbol not in snapshot["symbols"] or start > cutoff or end <= after:
        return dict(coverage="outside_query", count=0, stories=[])
    partial = start > after or end < cutoff or snapshot["skipped"]
    lower, upper = (dt.astimezone(UTC).isoformat(timespec="microseconds") for dt in (after, cutoff))
    latest = {}
    for item in snapshot["articles"]:
        if symbol not in item["symbols"]:
            continue
        updated = item["updated_at"]
        if lower < updated <= upper:
            previous = latest.get(item["id"])
            if not previous or updated > previous["updated_at"]:
                latest[item["id"]] = item
    stories, withheld, urls, titles = [], [], set(), set()
    for item in sorted(latest.values(), key=lambda x: (x["updated_at"], x["id"]), reverse=True):
        url = urlsplit(item["url"])
        path = url.hostname, url.path.rstrip("/")
        title = item["headline"].casefold()
        duplicate = path in urls or title in titles
        urls.add(path)
        titles.add(title)
        if duplicate:
            continue
        timing = "observed" if stamp(item["first_seen"]) <= cutoff else "retrospective"
        relevance, topic = classify(symbol, item["headline"])
        group = stories if relevance in ("named", "index_context") else withheld
        group.append(dict(item, timing=timing, revision=stamp(item["created_at"]) <= after,
                          relevance=relevance, topic=topic))
    stories.sort(key=priority, reverse=True)
    result = dict(coverage="partial" if partial else "queried", count=len(stories),
                  stories=stories if details else stories[:limit])
    if withheld:
        result["withheld_count"] = len(withheld)
        result["conflicts"] = sum(s["relevance"] == "symbol_conflict" for s in withheld)
        if details:
            result["withheld"] = withheld
    return result


def attach_news(doc, snapshot, *, details=False):
    # Keep all retrospective material out of the signal rows and curated research groups.
    windows = {}
    def add(symbol, day, kind, after, cutoff):
        key = symbol, day, kind, after
        if key not in windows:
            result = lookup(snapshot, symbol, after, cutoff, details=details)
            windows[key] = dict(symbol=symbol, day=day, kind=kind, after=after.isoformat(),
                                cutoff=cutoff.isoformat(), **result)

    def gap_open(symbol, gap):
        day = date.fromisoformat(gap["session"])
        add(symbol, gap["session"], "gap open", close(date.fromisoformat(gap["previous"])),
            datetime.combine(day, time(9, 30), NY))

    for gap in doc.get("gap_events", []):
        gap_open(gap["symbol"], gap)
    for report in doc.get("reports", [doc]):
        for row in report.get("rows", []):
            for gap in row.get("gaps", []):
                gap_open(row["symbol"], gap)
            day = row.get("signal_day", doc.get("session"))
            session = date.fromisoformat(day)
            cutoff = close(session)
            add(row["symbol"], day, "signal close" if "signal_day" in row else "close",
                close(DAYS[DAYS.index(session)-1]), cutoff)
            if row.get("exit_day"):
                add(row["symbol"], row["exit_day"], "after signal through exit-day close",
                    cutoff, close(date.fromisoformat(row["exit_day"])))
    doc["news"] = {k: v for k, v in snapshot.items() if k != "articles"}
    doc["news"]["windows"] = list(windows.values())


def render_news(doc, details):
    meta = doc["news"]
    print(f"\nAlpaca news run {meta['run']} | {meta['start']} to {meta['end']} | skipped {meta['skipped']}")
    print("Headline mentions and index context. Retrospective stories arrived after the cutoff. Cause unverified.")
    outside = 0
    for event in meta["windows"]:
        if event["coverage"] == "outside_query" and not details:
            outside += 1
            continue
        if event["kind"].startswith("after signal"):
            print(f"  Signal cutoff {event['after']}")
        total = event["count"]
        shown = len(event["stories"])
        matches = f"{total} match" if total == 1 else f"{total} matches"
        if shown < total:
            matches += f" (showing {shown})"
        print(f"{event['symbol']} {event['day']} {event['kind']} | {event['coverage']} | {matches}")
        if event.get("withheld_count"):
            print(f"  Held for review: {event['withheld_count']} | symbol conflicts {event['conflicts']}")
        for story in event["stories"] + event.get("withheld", []):
            label = "revision" if story["revision"] else "story"
            link = story["relevance"]
            if link in ("tag_only", "symbol_conflict"):
                link = "withheld " + link
            print(f"  {link} | {story['timing']} {label} #{story['id']} | {story['source']} | updated {story['updated_at']}")
            print(f"  {story['headline']}")
            if details:
                print(f"  Published {story['created_at']} | first seen {story['first_seen']} | {story['url']}")
    if outside:
        print(f"{outside} window(s) outside this query. Use --details for dates.")
