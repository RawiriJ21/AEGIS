"""What a source says, kept apart from how it says it. Invented answers only. It reads saved answers and has no connection to anyone.

A reader knows one documented form and turns it into facts. Everything after that sees facts only, each with its source, days, currency and gaps.
Facts agree when they state the same. No source is lost when they do, and none is chosen when they do not. See MARKET_FACTS.md.
"""
import argparse
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from fractions import Fraction as F
import re
import sys

import book_statement
import price_sources
from risk_export import plain
import sessions
from study_output import aligned

BASES = ("as traded", "splits", "splits and dividends")      # What a price was already corrected for. Two of them are never compared.
QUESTIONS = ("close", "last trade", "shares", *book_statement.OUTSIDE)
MONEY = re.compile(r"-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?")


def require(ok, message):
    if not ok:
        raise ValueError(message)


@dataclass(frozen=True)
class Listing:
    """Which security and company one source meant by a symbol, from `first` to `last`, and since when we know."""
    source: str
    symbol: str
    security: str
    issuer: str
    first: date
    last: date | None
    available: datetime

    def __post_init__(self):
        require(all(isinstance(x, str) and x == " ".join(x.split()) and plain(x) for x in (self.source, self.symbol, self.security, self.issuer)), "A listing needs a known source, symbol, security and company")
        require(type(self.first) is date and (self.last is None or type(self.last) is date and self.first <= self.last) and _aware(self.available), "A listing needs its days, and when it became known")


class Register:
    """Every listing that is known. A symbol alone proves nothing: it can belong to another company later."""
    def __init__(self, listings):
        self.listings = tuple(listings)
        for i, a in enumerate(self.listings):
            for b in self.listings[i+1:]:
                together = a.first <= (b.last or date.max) and b.first <= (a.last or date.max)
                require(not together or a.security != b.security or plain(a.issuer) == plain(b.issuer), f"{a.security} belongs to two companies on one day")

    def who(self, source, symbol, day, moment):
        """(security, company) or the reason why nobody can say."""
        found = {(x.security, x.issuer) for x in self.listings if (x.source, x.symbol) == (source, symbol) and x.first <= day <= (x.last or date.max) and x.available <= moment}
        if len({security for security, _ in found}) == 1:
            return min(found), None
        return None, f"{source}: {symbol} on {day} is "+("not in the register" if not found else "more than one security: "+", ".join(sorted(s for s, _ in found)))


@dataclass(frozen=True)
class Fact:
    """One statement of one source. `as_of` is what it is about, `available` when the source had it, `received` when we did."""
    source: str
    origin: str                                              # Who measured it. Two sources that pass on the same feed are one witness.
    listing: str
    security: str
    issuer: str
    question: str
    as_of: str
    available: datetime
    received: datetime
    currency: str
    basis: str
    revision: int
    value: F | None
    missing: tuple = ()
    withdrawn: bool = False

    def __post_init__(self):
        require(self.question in QUESTIONS and self.basis in BASES and re.fullmatch("[A-Z]{3}", self.currency), "Unknown question, basis or currency")
        require(_aware(self.available) and _aware(self.received) and self.available <= self.received+price_sources.AHEAD, f"{self.source}: the answer is older than what it says")
        require(type(self.revision) is int and self.revision >= 0 and type(self.missing) is tuple, "A fact needs its revision, and a list of its gaps")
        require(self.value is None if self.withdrawn else type(self.value) is F if not self.missing else type(self.value) in (F, type(None)), "A fact without a value says what is missing")

    @property
    def key(self):
        return self.security, self.question, self.as_of, self.currency, self.basis


def _aware(x):
    return type(x) is datetime and x.utcoffset() is not None


# The documented forms. {field: (check, is it always there)}. A field that is not named here stops the reader, since it can change what the others mean.

def _text(x):
    return isinstance(x, str) and x == x.strip() and x != ""


def _day(x):
    try:
        return isinstance(x, str) and str(date.fromisoformat(x)) == x
    except ValueError:
        return False


def _time(x):
    try:
        return isinstance(x, str) and datetime.fromisoformat(x).utcoffset() is not None
    except ValueError:
        return False


def _digits(x):
    return isinstance(x, str) and bool(re.fullmatch(r"\d{1,9}(?:\.\d{1,6})?", x)) and F(x) > 0


def _whole(x):
    return type(x) is int and x >= 0


def _money(x):
    return isinstance(x, str) and bool(MONEY.fullmatch(x))


NORTH, SOUTH, STATEMENT = "North (invented)", "South (invented)", "Statement (invented)"
FORMS = {
    NORTH: {"ticker": (_text, True), "day": (_day, True), "close": (lambda x: x is None or _digits(x), True), "ccy": (_text, True), "adjusted": (lambda x: x in ("none", "splits", "all"), True),
            "rev": (_whole, True), "published": (_time, True), "withdrawn": (lambda x: type(x) is bool, False)},
    SOUTH: {"code": (_text, True), "session": (lambda x: type(x) is int and 19000101 <= x <= 99991231, True), "px": (lambda x: x is None or type(x) is int and x > 0, True), "per_unit": (lambda x: type(x) is int and x in (1, 100, 10000), True),
            "cur": (_text, True), "adj": (lambda x: type(x) is int and x in (0, 1, 2), True), "version": (lambda x: type(x) is int and x >= 1, True), "ms": (lambda x: type(x) is int and 10**12 <= x < 10**13, True),
            "void": (lambda x: type(x) is int and x in (0, 1), False)},
    STATEMENT: {"account": (_text, True), "as_of": (_day, True), "made": (_time, True), "currency": (_text, True), "complete": (lambda x: type(x) is bool, True), "cash": (_money, True), "unsettled_sales": (_money, True),
                "receivable": (_money, True), "owing": (_money, True), "total": (_money, True), "positions": (lambda x: isinstance(x, list) and all(isinstance(p, dict) and set(p) == {"symbol", "quantity"} and _text(p["symbol"]) and _digits(p["quantity"]) for p in x), True)},
}
ORIGIN = {NORTH: "North tape", SOUTH: "South tape"}


def form(source, rows):
    """How saved rows differ from the documents, by names of fields only. Never a value, so the answer can be shown to anyone."""
    require(source in FORMS, f"Unknown source {source}")
    require(isinstance(rows, list) and rows and all(isinstance(r, dict) for r in rows), f"{source}: expected a list of rows")
    want = FORMS[source]
    return dict(missing=sorted({k for r in rows for k, (_, always) in want.items() if always and k not in r}), extra=sorted({str(k) for r in rows for k in r if k not in want}),
                wrong=sorted({k for r in rows for k, (good, _) in want.items() if k in r and not good(r[k])}))


def _checked(source, rows):
    found = form(source, rows)
    require(not any(found.values()), f"{source}: the answer has another form than documented · "+" · ".join(f"{k}: {', '.join(v)}" for k, v in found.items() if v))
    return rows


def _north(answer):
    require(isinstance(answer, dict) and set(answer) == {"rows"}, f"{NORTH}: expected rows")
    for r in _checked(NORTH, answer["rows"]):
        yield r["ticker"], r["day"], r["close"] and F(r["close"]), r["ccy"], {"none": 0, "splits": 1, "all": 2}[r["adjusted"]], r["rev"], datetime.fromisoformat(r["published"]), r.get("withdrawn", False)


def _south(answer):
    require(isinstance(answer, dict) and set(answer) == {"columns", "values"} and isinstance(answer["columns"], list) and len(set(map(str, answer["columns"]))) == len(answer["columns"]), f"{SOUTH}: expected columns and values")
    require(isinstance(answer["values"], list) and all(isinstance(v, list) and len(v) == len(answer["columns"]) for v in answer["values"]), f"{SOUTH}: a row is longer or shorter than its columns")
    for r in _checked(SOUTH, [dict(zip(map(str, answer["columns"]), v)) for v in answer["values"]]):
        text = str(r["session"])
        yield r["code"], f"{text[:4]}-{text[4:6]}-{text[6:]}", r["px"] and F(r["px"], r["per_unit"]), r["cur"].upper(), r["adj"], r["version"]-1, datetime.fromtimestamp(r["ms"]/1000, timezone.utc), bool(r.get("void", 0))


READERS = {NORTH: _north, SOUTH: _south}


def closes(source, answer, received, register):
    """(facts, [reason for each row that nobody can place]). An unexpected form refuses the whole answer. Nothing is guessed."""
    require(source not in price_sources.REFUSED, f"{source} cannot be used. {price_sources.REFUSED.get(source)}")
    require(source in READERS, f"No reader for {source}")
    require(_aware(received), "The time of the answer needs a zone")
    facts, refused, seen = [], [], set()
    for symbol, day, value, currency, basis, revision, at, withdrawn in READERS[source](answer):
        require(_day(day) and date.fromisoformat(day) in sessions.DAY_SET, f"{source}: {day} is not a US session")
        require(at >= sessions.close(date.fromisoformat(day)), f"{source}: the close of {day} was published before the session ended")
        require((symbol, day, currency, basis, revision) not in seen, f"{source} gave {symbol} on {day} twice")
        seen.add((symbol, day, currency, basis, revision))
        who, why = register.who(source, symbol, date.fromisoformat(day), received)
        if why:
            refused.append(why)
            continue
        facts.append(Fact(source, ORIGIN[source], symbol, *who, "close", day, at, received, currency, BASES[basis], revision, None if withdrawn else value, () if withdrawn or value else ("close",), withdrawn))
    return facts, refused


def trades(quotes, register):
    """Facts from the prices that price_sources.read gave. That reader stays the only one that knows the forms of Alpaca, Tiger and IBKR."""
    facts, refused = [], []
    for q in quotes:
        who, why = register.who(q["source"], q["share"], q["at"].astimezone(price_sources.NY).date(), q["got"])
        if why:
            refused.append(why)
            continue
        gaps = (() if q["exact"] else ("time of the trade",))+(("a normal market",) if q["halted"] else ())
        facts.append(Fact(q["source"], q["source"], q["share"], *who, "last trade", q["at"].isoformat(), q["at"], q["got"], "USD", BASES[0], 0, q["price"], gaps))
    return facts, refused


# What the facts say together

def _gap(f):
    return "withdrawn" if f.withdrawn else "no "+", ".join(f.missing)


def _latest(mine):
    """(newest version of one source, or None, and why not)."""
    by = defaultdict(set)
    for f in mine:
        by[f.revision].add((f.value, f.missing, f.withdrawn, f.issuer, f.origin, f.available))
    if any(len(x) > 1 for x in by.values()):
        return None, "gave two answers under one revision"
    if len({plain(f.issuer) for f in mine}) > 1:
        return None, "named another company in a later revision"
    order = sorted(mine, key=lambda f: f.revision)
    if any(b.available < a.available for a, b in zip(order, order[1:])):
        return None, "has a newer revision with an older time"
    # A later receipt of the same revision cannot undo the original receipt. Two symbols that the register gives to one security are one statement.
    return min((f for f in order if f.revision == order[-1].revision), key=lambda f: (f.received, f.listing)), None


def settle(facts, moment, asked=()):
    """One result for each question, from what was available at `moment`. `asked` = keys that must have an answer, so that silence is seen.

    agreed      two independent witnesses state the same
    one source  one witness only, or several that pass on one feed
    disagree    no value. Every statement is listed
    unclear     no value. One source contradicts itself
    missing     no value. Nobody gave one, or it was withdrawn
    """
    require(_aware(moment), "Say at which moment, with its zone")
    groups, out = defaultdict(lambda: defaultdict(list)), {}
    for f in facts:
        if f.available <= moment:
            groups[f.key][f.source].append(f)
    for key in sorted({*groups, *asked}):
        last, broken = [], []
        for source, mine in sorted(groups.get(key, {}).items()):
            newest, why = _latest(mine)
            last += [newest] if newest else []
            broken += [f"{source} {why}"] if why else []
        full = [f for f in last if f.value is not None and not f.missing]
        said = {f.value for f in last if f.value is not None}      # Also of a source that cannot confirm. It can still contradict.
        issuers = {plain(f.issuer) for f in last}
        if broken:
            state, says = "unclear", "; ".join(broken)
        elif len(issuers) > 1:
            state, says = "unclear", "The sources name two companies"
        elif len(said) > 1:
            state, says = "disagree", ", ".join(f"{f.source} {float(f.value):,.4f}" for f in last if f.value is not None)
        elif not full:
            state, says = "missing", "; ".join(f"{f.source}: {_gap(f)}" for f in last) or "Nobody gave it"
        else:
            state, says = ("agreed" if len({f.origin for f in full}) > 1 else "one source"), " and ".join(f.source for f in full)
            says += "".join(f". {f.source}: {_gap(f)}" for f in last if f not in full)
        out[key] = dict(state=state, says=says, value=full[0].value if state in ("agreed", "one source") else None, witnesses=tuple(last), timing="retrospective" if any(f.received > moment for f in last) else "live")
    return out


def value(results, security, question, as_of, *, currency="USD", basis="as traded", agreed=False, retrospective=False):
    """The one value for exactly this use, or an error. A price in another currency, or corrected in another way, is never taken instead."""
    x = results.get((security, question, as_of, currency, basis))
    if x is None:
        other = sorted({f"{k[3]}, {k[4]}" for k in results if k[:3] == (security, question, as_of)})
        raise ValueError(f"No {question} of {security} on {as_of} in {currency}, {basis}"+(f". There is one in {'; '.join(other)}, which is something else" if other else ""))
    require(x["value"] is not None and (x["state"] == "agreed" or not agreed), f"{security} on {as_of}: {x['state']}. {x['says']}")
    require(x["timing"] == "live" or retrospective is True, "A retrospective answer requires explicit opt-in")
    return x["value"]


# A statement from outside

def statement(doc, received, register):
    """(figures as book_statement.reconcile wants them, facts). A gap is an error here and never a zero."""
    _checked(STATEMENT, [doc] if isinstance(doc, dict) else doc)
    require(_aware(received), "The time of the answer needs a zone")
    require(doc["currency"] == "USD", "Only a statement in USD can be compared")
    day, made = date.fromisoformat(doc["as_of"]), datetime.fromisoformat(doc["made"])
    require(day in sessions.DAY_SET and made >= sessions.close(day), "The statement was made before its session ended")
    who, facts = {}, []

    def cents(name):
        try:
            exact = Decimal(doc[name].replace(",", ""))*100
        except InvalidOperation:
            raise ValueError(f"{name} is not an amount") from None
        require(exact == int(exact), f"{name} has a part of a cent")
        return int(exact)

    def add(symbol, security, issuer, question, x):
        facts.append(Fact(STATEMENT, STATEMENT, symbol, security, issuer, question, doc["as_of"], made, received, "USD", BASES[0], 0, x))
    figures = {k: cents(name) for k, name in zip(book_statement.OUTSIDE, ("cash", "unsettled_sales", "receivable", "owing", "total"), strict=True)}
    for k, x in figures.items():
        add(doc["account"], doc["account"], doc["account"], k, F(x, 100))
    for p in doc["positions"]:
        found, why = register.who(STATEMENT, p["symbol"], day, received)
        require(not why, why)
        require(found[0] not in who, f"{found[0]} is listed twice. Nobody knows if the two lines belong together")
        who[found[0]] = F(p["quantity"])
        add(p["symbol"], *found, "shares", who[found[0]])
    return dict(figures, shares={k: [q.numerator, q.denominator] for k, q in who.items()}), facts


def compare(books, name, doc, received, register):
    """(state, differences) of one strategy's book and an outside statement, by the existing check. A list that is not complete proves no sale."""
    reported, _ = statement(doc, received, register)
    absent = sorted(set(books[name]["holdings"])-set(reported["shares"])) if name in books else []
    ours = {k: v for k, v in books.items() if k == name}
    if doc["complete"]:
        return book_statement.reconcile(ours, {name: reported})
    # What it does state can still contradict the book. An absent holding is taken as unchanged here, so only stated figures can differ.
    shares = {k: [q.numerator, q.denominator] for k in absent for q in (F(books[name]["holdings"][k]["shares"]),)}
    state, found = book_statement.reconcile(ours, {name: dict(reported, shares={**reported["shares"], **shares})})
    found = found if state == "blocked" else []
    if absent:
        return "not compared", [f"{name} · {', '.join(absent)} · the statement does not say that it lists every holding. This is no sale", *found]
    return ("blocked", found) if found else ("not compared", [f"{name} · incomplete statement even though no known holding is absent"])


# Reports

def example():
    """Two invented answers in different forms, and the register that says what their symbols mean."""
    known = datetime(2025, 1, 2, tzinfo=timezone.utc)
    rows = [("AAA", "S-A", "Alder invented"), ("BBB", "S-B", "Birch invented"), ("CCC", "S-C", "Cedar invented"), ("DDD", "S-D", "Dogwood invented")]
    register = Register([Listing(source, name(symbol), security, issuer, date(2024, 1, 2), None, known) for symbol, security, issuer in rows for source, name in ((NORTH, str), (SOUTH, lambda s: s+".US"), (STATEMENT, str))])
    late = "2025-03-03T16:20:00-05:00"
    north = dict(rows=[dict(ticker=t, day="2025-03-03", close=c, ccy="USD", adjusted="none", rev=0, published=late) for t, c in (("AAA", "100.12"), ("BBB", "50.00"), ("CCC", None), ("DDD", "20.00"))])
    ms = int(datetime(2025, 3, 3, 21, 30, tzinfo=timezone.utc).timestamp()*1000)
    south = dict(columns=["ms", "code", "session", "px", "per_unit", "cur", "adj", "version"], values=[[ms, c, 20250303, p, 100, "usd", a, 1] for c, p, a in (("AAA.US", 10012, 0), ("BBB.US", 5001, 0), ("CCC.US", 7000, 0), ("DDD.US", 1000, 1))])
    return north, south, register, datetime(2025, 3, 3, 23, tzinfo=timezone.utc)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False, formatter_class=argparse.RawDescriptionHelpFormatter)
    chosen = parser.add_mutually_exclusive_group(required=True)
    chosen.add_argument("--demo", action="store_true", help="Two invented answers about four shares")
    chosen.add_argument("--forms", action="store_true", help="The documented fields of every reader here")
    args = parser.parse_args(argv)
    if args.forms:
        for source, want in FORMS.items():
            print(f"{source}\n  always     {', '.join(k for k, v in want.items() if v[1])}\n  sometimes  {', '.join(k for k, v in want.items() if not v[1]) or 'nothing'}")
        return 0
    north, south, register, now = example()
    facts = [f for source, answer in ((NORTH, north), (SOUTH, south)) for f in closes(source, answer, now, register)[0]]
    print("AEGIS · What two sources say · INVENTED ANSWERS · offline\n")
    aligned([("Security", "Basis", "State", "Value", "Who says what"), *((k[0], k[4], x["state"], "" if x["value"] is None else f"{float(x['value']):,.2f}", x["says"]) for k, x in settle(facts, now).items())])
    return 0


if __name__ == "__main__":
    sys.exit(main())
