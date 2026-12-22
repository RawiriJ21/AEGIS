"""Explicit Alpaca news import. An immutable run represents one bounded query."""
from datetime import datetime, time, timedelta, timezone
import hashlib
import json
import re
from urllib.parse import urlencode, urlsplit

from aegis import NY
import feeds
import snapshots

UTC = timezone.utc
MAX_PAGES = 40
MAX_BYTES = 4 * 1024 * 1024
SOURCE = "alpaca-news"


def interval(first, last, now):
    if not first or not last or not 0 <= (last - first).days <= 30:
        raise ValueError("Use --start and --end for 1 to 31 New York calendar days")
    if last > now.astimezone(NY).date():
        raise ValueError("Future news dates are unavailable")
    start = datetime.combine(first, time.min, NY).astimezone(UTC)
    end = datetime.combine(last, time.max, NY).astimezone(UTC)
    end = min(end, now.astimezone(UTC) - timedelta(minutes=16))
    if end <= start:
        raise ValueError("Wait for the news delay buffer")
    return start, end


def stamp(value):
    if not isinstance(value, str) or not re.fullmatch(
            r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,9})?(?:Z|[+-]\d\d:\d\d)", value):
        raise ValueError
    # Round excess precision upwards. Never move a post-cutoff update into a signal.
    dt = datetime.fromisoformat(value).astimezone(UTC)
    if re.search(r"\.\d{6}\d*[1-9]\d*(?:Z|[+-])", value):
        dt += timedelta(microseconds=1)
    return dt


def clean(value, limit):
    if not isinstance(value, str) or not 0 < len(value) <= limit:
        raise ValueError
    value = " ".join(value.split())
    if not value or not value.isprintable():
        raise ValueError
    return value


def article(row, symbols, *, summaries=False):
    """Keep only the fields we display or use for matching, never HTML or full text."""
    key, tags = row["id"], row["symbols"]
    if type(key) is not int or not 0 < key < 2**63 or not isinstance(tags, list):
        raise ValueError
    if not all(isinstance(tag, str) for tag in tags):
        raise ValueError
    created, updated = stamp(row["created_at"]), stamp(row["updated_at"])
    if updated < created:
        raise ValueError
    url = clean(row["url"], 2048)
    parsed = urlsplit(url)
    if (not url.isascii() or " " in url or "\\" in url or parsed.scheme != "https"
            or not parsed.hostname or parsed.netloc.lower() != parsed.hostname
            or not re.fullmatch("[a-z0-9.-]+", parsed.hostname)):
        raise ValueError
    extra = {}
    if summaries and row.get("summary"):
        try:
            summary = clean(row["summary"], 1600)
            if "<" not in summary and ">" not in summary:
                extra["summary"] = summary
        except ValueError:
            pass  # Keep a usable headline if the optional abstract is unsuitable.
    return dict(extra, id=key, symbols=sorted(set(tags).intersection(symbols)),
                source=clean(row["source"], 120), headline=clean(row["headline"], 1200),
                url=url, created_at=created.isoformat(),
                updated_at=updated.isoformat(timespec="microseconds"))


def collect(symbols, start, end, paper, *, summaries=False):
    if (not symbols or not set(symbols) <= feeds.UNIVERSE.keys() or not paper
            or not start < end <= start + timedelta(days=32)):
        raise ValueError("Expected approved tickers, paper access and a bounded news window")
    query = dict(symbols=",".join(symbols), start=start.isoformat(), end=end.isoformat(),
                 limit=50, sort="asc", include_content="false")
    versions, tokens, skipped = {}, set(), 0
    for page in range(1, MAX_PAGES + 1):
        raw = feeds.download(feeds.ALPACA_HOST, "/v1beta1/news?" + urlencode(query), paper=paper)
        try:
            obj = feeds.decode(raw)
            rows = obj["news"]
            if not isinstance(rows, list) or len(rows) > 50:
                raise ValueError
            for row in rows:
                try:
                    item = article(row, symbols, summaries=summaries)
                except (TypeError, ValueError, KeyError, OverflowError):
                    skipped += 1
                    continue
                if not item["symbols"] or not start <= stamp(item["updated_at"]) <= end:
                    skipped += 1
                    continue
                key = item["id"], item["updated_at"]
                if key in versions and versions[key] != item:
                    raise ValueError
                versions[key] = item
            token = obj.get("next_page_token")
            if token is None:
                break
            if not isinstance(token, str) or not 0 < len(token) <= 2048 or not token.isprintable() or token in tokens:
                raise ValueError
            tokens.add(token)
            query["page_token"] = token
        except (TypeError, ValueError, KeyError, RecursionError, OverflowError):
            raise feeds.FeedError("Invalid news response or repeated page token. No news run saved.") from None
    else:
        raise feeds.FeedError("News page limit reached. Retry a smaller window. No news run saved.")
    if skipped and not versions:
        raise feeds.FeedError("No usable news records. Check provider format or date range. No news run saved.")
    return dict(schema=1, source=SOURCE, symbols=symbols, start=start.isoformat(), end=end.isoformat(),
                pages=page, skipped=skipped, articles=list(versions.values()))


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


def save(record, root, observed):
    """Commit all pages together. Remember when this exact revision first reached the Mac."""
    captured = observed.astimezone(UTC).isoformat()
    with snapshots.database(root, True, news=True) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS observed (version TEXT PRIMARY KEY, first_seen TEXT NOT NULL)")
        items = []
        for item in record["articles"]:
            version = hashlib.sha256(encode(item)).hexdigest()
            db.execute("INSERT OR IGNORE INTO observed VALUES (?, ?)", (version, captured))
            seen, = db.execute("SELECT first_seen FROM observed WHERE version=?", (version,)).fetchone()
            items.append(dict(item, first_seen=seen))
        raw = encode(dict(record, captured=captured, articles=items))
        if len(raw) > MAX_BYTES:
            raise ValueError("News snapshot too large. Retry a smaller window.")
        return db.execute("INSERT INTO runs(source,payload,digest) VALUES (?,?,?)",
                          (SOURCE, raw, hashlib.sha256(raw).hexdigest())).lastrowid


def load(root, run, now):
    num = None if run == "latest" else int(run)
    try:
        with snapshots.database(root, False, news=True) as db:
            row = db.execute("""SELECT id, substr(payload,1,?), digest FROM runs WHERE source=?
                              AND (? IS NULL OR id=?) ORDER BY id DESC LIMIT 1""",
                             (MAX_BYTES + 1, SOURCE, num, num)).fetchone()
        number, raw, digest = row
        if not isinstance(raw, bytes) or len(raw) > MAX_BYTES or hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError
        record = feeds.decode(raw)
        captured = stamp(record["captured"])
        if (captured > now or record["schema"] != 1 or record["source"] != SOURCE
                or not stamp(record["start"]) < stamp(record["end"]) <= captured
                or not record["symbols"] or not set(record["symbols"]) <= feeds.UNIVERSE.keys()
                or type(record["skipped"]) is not int or type(record["pages"]) is not int):
            raise ValueError
        for item in record["articles"]:
            if (dict(article(item, record["symbols"], summaries=True), first_seen=item["first_seen"]) != item
                    or not stamp(item["updated_at"]) <= stamp(item["first_seen"]) <= captured):
                raise ValueError
        return dict(record, run=number)
    except (TypeError, ValueError, KeyError, OverflowError, RecursionError):
        raise ValueError("Missing or invalid private news snapshot. Check --news ID or run news-refresh.") from None
