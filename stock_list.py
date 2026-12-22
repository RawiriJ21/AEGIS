"""Sort today's US listings into types, using only Nasdaq's public files. Offline. Never guesses in favour of a stock."""
from collections import Counter
from datetime import datetime
import re

from aegis import NY

# Names are the only evidence here, so "common" stays provisional and any conflict becomes "unknown".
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
COMMON = re.compile(r"\bcommon (?:stock|shares?)\b|\bclass [a-z]\b.*\b(?:stock|shares)\b|\bcapital stock\b")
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
    for kind, pattern in RULES:
        found = re.search(pattern, text)
        if not found or (common and common.start() < found.start()):
            continue  # "Common Stock with purchase rights" is still common stock.
        if common and not JOIN.search(text[found.end():common.start()]):
            return "unknown", ""
        return kind, f"Nasdaq name says '{found[0]}'"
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
        listings.append(dict(id="SYMBOL-"+symbol, symbol=symbol, name=name, issuer=CLASS.sub("", name).strip() or symbol, sector="Not checked",
                             kind=kind, listed=None, evidence=evidence))
    seen = Counter(r["symbol"] for r in listings)
    if twice := sorted(s for s, n in seen.items() if n > 1):
        raise ValueError("The same symbol appears twice in the stock lists · "+", ".join(twice[:5]))
    return listings, dict(created=min(made_first, made_second), tests=tests)


def settle(listings, midas):
    """Check types against the SEC's quarterly list, which holds US common stocks and funds only.

    It leaves out property trusts, foreign companies and depositary receipts. A missing ticker could also be a new or
    renamed company, so absence alone never decides. It needs a warning sign in the name as well.
    """
    days = {d for seen in midas.values() for d in seen}
    first, last = min(days), max(days)
    period = f"{first} to {last}"
    result = []
    for row in listings:
        row = dict(row)
        found = {kind for kind, _ in midas.get(row["symbol"], {}).values()}
        if row["kind"] in ("common", "unknown", "foreign", "reit") and SYMBOL.fullmatch(row["symbol"]):
            if found == {"Stock"} and row["kind"] in ("common", "unknown"):
                row.update(kind="common", evidence=f"The SEC lists it as a US common stock, {period}")
            elif found == {"ETF"}:
                row.update(kind="fund", evidence=f"The SEC lists it as a fund, {period}")
            elif found:
                row.update(kind="unknown", evidence="")  # The two sources disagree.
            elif row["kind"] == "unknown" and DOUBT.search(row["name"].lower()):
                row.update(kind="other", evidence=f"Not among the SEC's US common stocks, {period}, and the name suggests a trust or foreign company")
            elif row["kind"] == "common":
                row.update(kind="unknown", evidence="")
        result.append(row)
    return result


def apply_notes(listings, notes):
    """Types and first trading dates settled by a person. Each needs evidence."""
    left = dict(notes)
    result = []
    for row in listings:
        note = left.pop(row["symbol"], None)
        if note is not None:
            if set(note) != {"kind", "listed", "evidence"} or not isinstance(note["evidence"], str) or not note["evidence"].strip():
                raise ValueError(f"The note for {row['symbol']} needs kind, listed and evidence")
            if note["listed"]:
                datetime.strptime(note["listed"], "%Y-%m-%d")
            row = dict(row, **note)
        result.append(row)
    if left:
        raise ValueError("Notes for symbols that are not listed · "+", ".join(sorted(left)[:5]))
    return result
