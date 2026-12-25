"""Sort today's US listings into types, using only Nasdaq's public files. Offline. Never guesses in favour of a stock."""
from bisect import bisect_left
from collections import Counter
from datetime import date, datetime, time
import re

from aegis import NY

RECENT = 100   # Days a type's evidence counts on its own.
MAX_AGE = 125  # Days it can still count, but only with proof that nothing about the share has changed since.
SAME = ("ticker", "issuer", "company_id", "security_id", "share_class", "exchange")
UNCHANGED = {"was", "now", "start", "end", "published", "source"}
VENUES = {"XNYS": "NYSE", "XNAS": "Nasdaq", "XASE": "NYSE American", "ARCX": "NYSE Arca", "BATS": "Cboe BZX"}  # ISO 10383 codes. Provisional, by Thena. Any other code stays an unknown type, never a no.
LISTING = {*SAME, "source", "checked"}  # Today's record of one share, from a source other than the continuity record's.
ORDINARY = re.compile(r"COMMON(-[A-Z])?")
NOTE = {"kind", "listed", "evidence", "checked", "name", "id"}
# Names are the only evidence here, so "common" is only ever a guess and any conflict becomes "unknown".
RULES = (
    ("preferred", r"\bpreferred\b|\bpreference\b|\bpfd\b"),
    ("depositary", r"\bdepositary\b|\bdepository\b|\badss?\b|\badrs?\b"),
    ("other", r"\bwarrants?\b|\brights?\b|\bnotes?\b|\bdebentures?\b|\bbonds?\b|\bcontingent\b"),
    ("unit", r"\bunits?\b"),
    ("fund", r"\betf\b|\betn\b|\bfunds?\b"),
)
CERTAIN = (
    ("reit", r"\breit\b|\breal estate investment trust\b"),
    ("foreign", r"\bordinary shares?\b|\bsubordinate voting\b|\bregistered shares?\b|\bnew york registry\b"),
)
# "Class A" alone says nothing about the type. It can be preferred stock, a warrant or a unit.
COMMON = re.compile(r"\bcommon (?:stock|shares?)\b|\bcapital stock\b|\bclass [a-z] (?:(?:non-?)?voting )?stock\b")
# "Common Stock Purchase Warrants" is a warrant. "Common Stock with Preferred Share Purchase Rights" is still common.
ATTACHED = re.compile(r"\W*(?:with|including|and)(?: the)?(?: (?:associated|attached|related|accompanying))?(?: preferred(?: shares?| stock)?)?(?: purchase)?\W*rights?\W*(?:attached)?\W*$")
# "Units, each consisting of one share of common stock" is a unit. "Unit Corporation Common Stock" is not.
JOIN = re.compile(r"\beach\b|\brepresent|\bconsist|\bexercisable\b|\bto purchase\b|\bconvertible\b|\bto receive\b")
# Often a property trust, fund, partnership or foreign company behind an ordinary-looking name.
DOUBT = re.compile(r"\btrust\b|\brealty\b|\bpropert|\bbeneficial interest\b|\bltd\b|\blimited\b|\bcommon shares?\b|\bl\.?p\.?(?=\W|$)"
                   r"|\bplc\b|\bn\.?v\.?(?=\W|$)|\bs\.?a\.?(?=\W|$)|\ba\.?g\.?(?=\W|$)|\bcanada\b")
SYMBOL = re.compile(r"[A-Z]{1,5}(?:\.[A-Z])?")
CLASS = re.compile(r"\s+-\s+.*$|\s+(?:class [a-z]\b.*|common (?:stock|shares?)\b.*|ordinary shares?\b.*|american depositary.*)$", re.I)


def classify(name, fund):
    """(kind, evidence). An ordinary name with a warning sign is unknown, not common."""
    text = " ".join(name.lower().split())
    if fund:
        return "fund", "Nasdaq marks it as an exchange traded fund"
    for kind, pattern in CERTAIN:
        if found := re.search(pattern, text):
            return kind, f"Nasdaq name says '{found[0]}'"
    common = COMMON.search(text)
    hits = [(found, kind) for kind, pattern in RULES if (found := re.search(pattern, text))]
    if common and hits and not ATTACHED.fullmatch(text[common.end():]):
        # The first instrument named is the listing itself, if the words between show how the two are joined.
        hits = [min(hits, key=lambda h: h[0].start())]
        found = hits[0][0]
        if found.start() < common.start():
            joined = JOIN.search(text[found.end():common.start()])
        else:
            joined = re.fullmatch(r"\W*(?:purchase )?", text[common.end():found.start()])
        if not joined:
            return "unknown", ""
    elif common:
        hits = [h for h in hits if h[0].start() < common.start()]
        if hits:
            return "unknown", ""
    if hits:
        return hits[0][1], f"Nasdaq name says '{hits[0][0][0]}'"
    if common and not DOUBT.search(text):
        return "common", "Nasdaq name says common stock. Property trust and foreign status not checked"
    return "unknown", ""


def parse(raw, *, symbol):
    """Read one file by its column names. Returns (rows, creation time)."""
    try:
        lines = raw.decode("utf-8").splitlines()
    except UnicodeDecodeError:
        raise ValueError("The stock list is not plain text") from None
    if len(lines) < 3:
        raise ValueError("The stock list is empty")
    header = lines[0].split("|")
    needed = (symbol, "Security Name", "Test Issue", "ETF")
    if len(set(header)) != len(header) or not set(needed) <= set(header):
        raise ValueError("The stock list columns have changed · "+", ".join(h for h in header if h.isprintable())[:200])
    stamp = re.match(r"File Creation Time: (\d{8})(\d{2}):?(\d{2})\|", lines[-1])
    if not stamp:
        raise ValueError("The stock list is cut short. It has no creation time")
    created = datetime.strptime("".join(stamp.groups()), "%m%d%Y%H%M").replace(tzinfo=NY)
    rows = []
    for line in lines[1:-1]:
        cells = line.split("|")
        if len(cells) != len(header):
            raise ValueError("The stock list has a damaged row")
        row = dict(zip(header, cells, strict=True))
        if row["Test Issue"] not in ("Y", "N") or not row[symbol].strip():
            raise ValueError("The stock list has a damaged row")
        rows.append((row[symbol].strip(), row["Security Name"].strip(), row["Test Issue"] == "Y",
                     row["ETF"].strip() == "Y" or row.get("NextShares", "").strip() == "Y"))
    return rows, created


def build(nasdaq, other):
    """Combine both files. IDs are only symbols here, so this list is not yet good enough for a real decision."""
    first, made_first = parse(nasdaq, symbol="Symbol")
    second, made_second = parse(other, symbol="ACT Symbol")
    if abs((made_first-made_second).total_seconds()) > 86400:
        raise ValueError("The two stock lists were made on different days")
    listings, tests = [], 0
    for symbol, name, test, fund in first+second:
        if test:
            tests += 1
            continue
        kind, evidence = classify(name, fund)
        if "$" in symbol:
            kind, evidence = "preferred", "Nasdaq writes preferred share symbols with a $"
        elif kind in ("common", "unknown") and not SYMBOL.fullmatch(symbol):
            kind, evidence = "unknown", ""
        likely = kind
        if kind == "common":
            kind, evidence = "unknown", ""  # A name cannot prove it.
        listings.append(dict(id="SYMBOL-"+symbol, symbol=symbol, name=name, likely=likely, checked=str(made_first.date()) if evidence else None, issuer=CLASS.sub("", name).strip() or symbol, sector="Not checked",
                             kind=kind, listed=None, evidence=evidence))
    seen = Counter(r["symbol"] for r in listings)
    if twice := sorted(s for s, n in seen.items() if n > 1):
        raise ValueError("The same symbol appears twice in the stock lists · "+", ".join(twice[:5]))
    return listings, dict(created=min(made_first, made_second), tests=tests)


def moment(text):
    """A plain US date, or an exact time with its offset. Anything else is refused."""
    if len(text) == 10:
        return date.fromisoformat(text)
    when = datetime.fromisoformat(text)
    if when.utcoffset() is None:
        raise ValueError(f"The time {text} needs an offset, such as +13:00")
    return when


def older(a, b):
    """The earlier of two evidence dates. A plain date counts from the start of that US day."""
    start = lambda text: m if isinstance(m := moment(text), datetime) else datetime.combine(m, time(0), NY)
    return min(a, b, key=start)


def fresh(day, as_of, limit=RECENT):
    """Evidence must be no more than `limit` days older than the stock list it is used with, and never from its future.

    A plain date means a US date. New Zealand is often a day ahead, so a check made on that later date needs its exact
    time. The date alone cannot show that it came first.
    """
    if as_of is None:
        return False
    exact = isinstance(as_of, datetime)
    today = as_of.astimezone(NY).date() if exact else as_of
    if isinstance(day, datetime):
        if not exact or day > as_of:
            return False
        day = day.astimezone(NY).date()
    return day <= today and (today-day).days <= limit


def changed(item, row, checked, session, as_of):
    """Why this is not proof that a share stayed the same from its type evidence to the decision, or "" if it is.

    `item` holds two dated observations of the six facts in SAME: `was` on `start`, no later than the type evidence, and
    `now` on `end`, no earlier than the decision session. Every fact must match, and the later one must match the listing.
    Two observations cannot show a change that was reversed between them. Nothing here is filled in or guessed.
    """
    if not isinstance(item, dict) or set(item) != UNCHANGED or not isinstance(item["source"], str) or not item["source"].strip():
        return "the continuity record is incomplete"
    was, now = item["was"], item["now"]
    if not all(isinstance(x, dict) and set(x) == set(SAME) and all(isinstance(v, str) and v.strip() == v != "" for v in x.values()) for x in (was, now)):
        return "the continuity record needs "+", ".join(SAME)+" on both dates"
    try:
        start, end, published = date.fromisoformat(item["start"]), date.fromisoformat(item["end"]), datetime.fromisoformat(item["published"])
    except (TypeError, ValueError):
        return "the continuity record needs two dates and the exact time it was published"
    if not isinstance(as_of, datetime) or published.utcoffset() is None or published > as_of:
        return "the continuity record needs the exact time it was published, before the stock list was made"
    evidence = checked.astimezone(NY).date() if isinstance(checked, datetime) else checked
    if start > evidence:
        return f"the continuity record starts on {start}, after the type evidence of {evidence}"
    if end < session or end > published.astimezone(NY).date():
        return f"the continuity record ends on {end}. It must reach {session} and cannot describe days after it was published"
    if moved := [k for k in SAME if was[k] != now[k]]:
        return "changed since the type evidence: "+", ".join(moved)
    wrong = [k for k, known in (("ticker", row["symbol"]), ("issuer", row["issuer"]), ("security_id", row["id"])) if now[k] != known]
    if not re.fullmatch(re.escape(now["company_id"])+r"(?:-.+)?", now["security_id"]):
        wrong.append("company_id")
    if row.get("exchange") and now["exchange"] != row["exchange"]:
        wrong.append("exchange")
    return "the continuity record does not match the listing: "+", ".join(wrong) if wrong else unconfirmed(item, row, session, as_of)


def unconfirmed(item, row, session, as_of):
    """Why the six facts are not confirmed by a second source, or "" if they are.

    The exchange must be one of VENUES. A continuity record that is wrong on both dates agrees with itself. So `row["listing"]` must give the same six facts at the
    decision, from another source. A share ID must also name its own company and class, and a common stock needs a common class.
    """
    listing, plain = row.get("listing"), lambda text: " ".join(text.casefold().split())
    if item["now"]["exchange"] not in VENUES:                # Two sources can repeat the same mistake.
        return f"{item['now']['exchange']} is not an exchange we support: "+", ".join(VENUES)
    if not isinstance(listing, dict) or set(listing) != LISTING or not all(isinstance(v, str) and v.strip() == v != "" for v in listing.values()):
        return "there is no listing record from a second source, with "+", ".join(SAME)
    if plain(listing["source"]) == plain(item["source"]):
        return "the listing record comes from the same source as the continuity record"
    try:
        seen = moment(listing["checked"])
    except ValueError:
        return "the listing record needs the date it was checked"
    if not fresh(seen, as_of) or (seen.astimezone(NY).date() if isinstance(seen, datetime) else seen) < session:
        return f"the listing record must be checked from {session} on, and before the stock list was made"
    if wrong := [k for k in SAME if listing[k] != item["now"][k]]:
        return "the continuity and listing records disagree on "+", ".join(wrong)
    if listing["security_id"] not in (listing["company_id"], f"{listing['company_id']}-{listing['share_class']}"):
        return "the security ID does not name that company and share class"
    if row["kind"] == "common" and not ORDINARY.fullmatch(listing["share_class"]):
        return f"the share class {listing['share_class']} is not common stock"
    return ""


def supported(row, session, as_of, item=None):
    """Why the evidence for a type is too weak to use, or "" if it can be used.

    Up to 100 days old it stands alone. From 101 to 125 days it also needs `item` and a listing record from a second source, see
    `changed` and `unconfirmed`. After that it never counts.
    """
    if not row["checked"]:
        return "no dated evidence"
    checked = moment(row["checked"])
    if fresh(checked, as_of):
        return ""
    if not fresh(checked, as_of, MAX_AGE):
        return f"the evidence is more than {MAX_AGE} days old, or later than the stock list"
    if item is None:
        return f"the evidence is more than {RECENT} days old and there is no proof that the share is unchanged"
    return changed(item, row, checked, session, as_of)


def settle(listings, midas, as_of=None, limit=RECENT):
    """Check types against the SEC's quarterly list, which holds US common stocks and funds only.

    The file has tickers but no company names, so it cannot show that a ticker still belongs to the same company.
    It counts as proof only when it is recent, one type throughout, and the ticker traded in it without a break to its
    last day. Anything weaker, and any absence, leaves the type unknown. `likely` keeps the best guess for diagnostics.

    `limit` may be raised to MAX_AGE to keep types that still need a continuity record. `paper_inputs.roster` then
    refuses each one that has none.
    """
    if limit not in (RECENT, MAX_AGE):
        raise ValueError("Unknown evidence limit")
    days = sorted({d for seen in midas.values() for d in seen})
    period, recent, result = f"{days[0]} to {days[-1]}", fresh(days[-1], as_of, limit), []
    for row in listings:
        row, guess = dict(row), row.get("likely", row["kind"])
        seen = midas.get(row["symbol"], {})
        found = {kind for kind, _ in seen.values()}
        named = guess in ("foreign", "reit")  # Today's name says so. Only a contradiction matters.
        if (guess in ("common", "unknown") or (named and found)) and SYMBOL.fullmatch(row["symbol"]):
            unbroken = bool(seen) and sorted(seen) == days[bisect_left(days, min(seen)):]
            proof = recent and unbroken and len(found) == 1
            row.update(kind="unknown", evidence="", checked=None, likely="unknown")
            if found == {"Stock"} and guess in ("common", "unknown"):
                row["likely"] = "common"
                if proof:
                    row.update(kind="common", evidence=f"The SEC lists it as a US common stock, {period}", checked=str(days[-1]))
            elif found == {"ETF"}:
                row["likely"] = "fund"
                if proof:
                    row.update(kind="fund", evidence=f"The SEC lists it as a fund, {period}", checked=str(days[-1]))
            elif not found and guess == "unknown" and DOUBT.search(row["name"].lower()):
                row["likely"] = "other"  # Absent, and named like a trust or foreign company.
        result.append(row)
    return result


def apply_notes(listings, notes, as_of=None):
    """Types, identities and first trading dates settled by a person. Returns (listings, problems).

    `identity` is optional: the evidence for its company ID. A paper decision needs it, see `paper_identity`.
    A note describes one company. If the ticker now belongs to another name, the note is old, or the listing itself says
    it is another type of security, the note is not used and the type is unknown. A company name cannot settle which of
    its securities this is.
    """
    rows, problems = [dict(r) for r in listings], []
    at = {r["symbol"]: r for r in rows}
    for symbol, note in sorted(notes.items()):
        if set(note)-{"identity"} != NOTE or not all(isinstance(note[k], str) and note[k].strip() for k in ("kind", "evidence", "name", "checked")):
            raise ValueError(f"The note for {symbol} needs {', '.join(sorted(NOTE))}")
        checked = moment(note["checked"])
        if note["listed"]:
            date.fromisoformat(note["listed"])
        row = at.get(symbol)
        if row is None:
            problems.append(f"{symbol} is no longer listed")
            continue
        if note["name"].lower() not in row["name"].lower():
            problems.append(f"{symbol} now belongs to another name")
        elif not fresh(checked, as_of):
            problems.append(f"the note for {symbol} is out of date")
        elif against := ({row["kind"]} | ({classify(row["name"], False)[0]}-{"common"}))-{"unknown", note["kind"]}:  # "Common" in a name is a guess.
            problems.append(f"the note for {symbol} says {note['kind']}, but the listing says {', '.join(sorted(against))}")
        elif note["id"] and row["id"].startswith("CIK-") and note["id"] != row["id"]:
            problems.append(f"the note for {symbol} gives {note['id']}, but the company list gives {row['id']}")
        else:
            row.update({k: note[k] for k in ("kind", "listed", "evidence", "checked")}, likely=note["kind"], id=note["id"] or row["id"])
            continue
        row.update(kind="unknown", evidence="", checked=None, likely="unknown")
    return rows, problems
