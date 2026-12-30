"""Dated evidence about companies, morning and evening editions that never change, and a long-term card. Offline and invented data only.

It is for reading. No signal, score, stop or size anywhere in AEGIS reads this module.
"""
import argparse
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from fractions import Fraction as F
from hashlib import sha256
from html import escape
import json
import os
from pathlib import Path
from posixpath import normpath
import re
import sys
import tempfile
from urllib.parse import unquote, urlsplit

import brief
from brief_output import STYLE

NATURES = dict(fact="A number or statement that can be checked", event="Something that happened", tone="How someone sounds. Never a fact", assumption="Someone's guess for a valuation", breaks="What would prove the case wrong")
# {number: unit}. Money that flows needs a period of days, and a balance only its date.
FLOWS = dict(operating_cash="USD", capex="USD", revenue="USD")
BALANCES = dict(debt="USD", cash="USD", shares="shares")
GUESSES = dict(price="USD", multiple="x")
RESULTS = dict(free_cash_flow="USD", net_debt="USD", dilution="%", fcf_yield="%")
YEAR = range(350, 381)                                       # Days that count as one year, for 52-week years too.
OLD = 550                                                    # Days. A yearly number is replaced after about 15 months, so an older one says that something is missing.
JUMP = F(3, 2)                                               # A share count that changes by more is more often a split than new shares.
NEEDED = ("free_cash_flow", "net_debt", "dilution", "price", "contrary evidence", "what would prove it wrong")


@dataclass(frozen=True)
class Item:
    """One statement from one source. A correction is a new item with the same key and origin. Nothing is overwritten."""
    key: str
    company: str
    symbol: str
    nature: str
    text: str
    origin: str                                              # The first publisher. A story that others repeat is still one origin.
    kind: str                                                # primary or report
    url: str
    available: datetime                                      # When anyone could read it.
    received: datetime                                       # When AEGIS had it. Both must be before a cutoff.
    metric: str = None
    value: F = None
    start: date = None
    end: date = None
    stance: str = "supports"
    contrary: bool = False                                   # It speaks against holding this company.
    rule: str = None                                         # For `breaks`: below or above the value.
    withdrawn: bool = False

    def __post_init__(self):
        def need(ok, what):
            if not ok:
                raise ValueError(f"{what} · {self.key}")
        need(all(type(x) is str and x.strip() and x.isprintable() for x in (self.key, self.company, self.symbol, self.text, self.origin, self.url)) and re.fullmatch("[a-z0-9_-]{1,64}", self.key) and re.fullmatch("(?=.*[a-z0-9])[a-z0-9_-]{1,64}", self.origin)
             and re.fullmatch("[A-Z][A-Z0-9.]{0,11}", self.symbol) and len(self.text) <= 240, "Names and words of the evidence are not usable")
        need(self.nature in NATURES and self.kind in ("primary", "report") and self.stance in ("supports", "disputes") and all(type(x) is bool for x in (self.contrary, self.withdrawn)), "Unknown kind of evidence")
        parts = urlsplit(self.url)
        need(self.url.isascii() and " " not in self.url and parts.scheme == "https" and parts.hostname and parts.netloc.lower() == parts.hostname, "A source needs a plain https link")
        need(all(type(t) is datetime and t.utcoffset() is not None for t in (self.available, self.received)) and self.received >= self.available, "Both times need a zone, and nobody has evidence before it exists")
        need((self.metric is None) == (self.value is None) and (self.value is None or type(self.value) is F), "A number needs its name and an exact value")
        need(self.start is None or (self.end and self.start < self.end), "A period needs both ends")
        if self.nature == "breaks":
            need(self.rule in ("below", "above") and self.metric in RESULTS, "Say which result would prove the case wrong, and on which side")
            return
        need(self.rule is None, "Only `breaks` has a rule")
        if self.nature == "tone":
            need(self.value is None, "Tone has no number")
        elif self.nature == "assumption":
            need(self.metric in GUESSES and self.value > 0, "Unknown assumption")
        elif self.metric:
            need(self.nature == "fact" and (self.metric in FLOWS and self.start or self.metric in BALANCES and self.end and not self.start), "This number needs its period or its date")
            need(self.end <= self.available.date(), "A reported number is for a time that is over")
            need(self.metric != "shares" or self.value > 0, "A company has shares")

    @property
    def known(self):
        return max(self.available, self.received)


def document(url):
    """(host, path) of a link, the same for every usual way to write it. The query is left out, so two pages that differ only there count as one witness."""
    parts = urlsplit(url)
    return parts.hostname.rstrip(".").removeprefix("www."), normpath("/"+unquote(parts.path).lstrip("/"))


def claims(items, cutoff):
    """Everything known at the cutoff, one entry for each key. Only the newest version of each origin speaks for it. A key with two meanings is an error."""
    said, questions, seen = {}, {}, set()
    for x in sorted((x for x in items if x.known <= cutoff), key=lambda x: (x.available, x.received)):          # An old version that arrives late does not replace a newer one.
        question = (x.company, x.nature, x.metric)
        if questions.setdefault(x.key, question) != question:
            raise ValueError("One key for two different questions · "+x.key)
        if (mark := (x.key, x.origin, x.available, x.received)) in seen:
            raise ValueError("Two answers from one source at one moment · "+x.key)
        seen.add(mark)
        said.setdefault(x.key, {}).setdefault(x.origin, []).append(x)
    return [_weigh(key, versions) for key, versions in sorted(said.items())]


def _weigh(key, said):
    """One entry. said = {origin: its versions, the newest last}

    A document belongs to whoever published it first, and its publisher speaks for it. A copy confirms nothing, and falls when the publisher withdraws it.
    What was said before a publisher changed its words does not confirm the new ones. It is in `outdated`, and in no source.
    """
    now, owner, team = {o: v[-1] for o, v in said.items()}, {}, {o: o for o in said}
    for x in sorted((x for v in said.values() for x in v), key=lambda x: x.available):
        first, moment = owner.setdefault(document(x.url), (x.origin, x.available))
        if moment == x.available:                            # Nobody can tell which one was first, so they count as one publisher.
            a, b = team[first], team[x.origin]
            team = {o: min(a, b) if k in (a, b) else k for o, k in team.items()}
    whose = lambda x: team[owner[document(x.url)][0]]
    states = lambda x: (x.stance, x.value, x.start, x.end)
    words = lambda x: (x.text, *states(x))

    def others(x):
        """The other versions of the publisher of this document, up to the newest."""
        return [v for o, v in said.items() if o != x.origin and team[o] == whose(x) and document(x.url) in map(document, (y.url for y in v))]

    def void(x):
        # A different page from the same publisher cannot revive a withdrawn
        # link. Even a genuine reissue cannot legitimise an intervening copy.
        for versions in others(x):
            last = next((n for n in reversed(range(len(versions))) if versions[n].withdrawn), None)
            if last is None:
                continue
            if x.available <= versions[last].available:
                return True
            if not any(document(y.url) == document(x.url) and y.available <= x.available
                       for y in versions[last+1:]):
                return True
        return False

    def old(x):
        """A copy that says something else than its publisher says now, after the publisher changed its words."""
        return any(words(v[-1]) != words(x) and any(words(w) != words(v[-1]) for w in v) for v in others(x))

    def moved(x):
        """(who, x is from before the change, x repeats what was given up) for every source that changed its words to something else than x says. In one minute counts as before, since nobody knows. Numbers are compared by themselves."""
        if x.value is not None or x.nature == "tone" or x.stance == "disputes":
            return
        for y in alive:
            v = said[y.origin]
            changed = [n for n, w in enumerate(v) if w.text != y.text]
            if y.text != x.text and changed:
                yield y, x.available <= v[changed[-1]+1].available, x.text in {v[n].text for n in changed}

    def outdated(x):
        """Only another primary document can outdate a primary one."""
        return any((before or same) and (y.kind == "primary" or x.kind != "primary") for y, before, same in moved(x))

    def doubted(x):
        """A primary document whose very words a report shared, and later gave up. It stays, but it is not verified."""
        return any(before and same for _, before, same in moved(x))
    alive = [x for x in now.values() if not x.withdrawn and not void(x)]
    if not alive:
        every = sorted(now.values(), key=lambda x: (not x.withdrawn, x.available, x.received, x.origin))
        return dict(key=key, first=every[0], state="withdrawn", sources=every, symbols=[every[0].symbol], outdated=[])
    symbols = sorted({v.symbol for x in alive for v in said[x.origin]})      # Every one that these sources ever gave it.
    # A copy of an earlier version goes. One that states something else than its publisher ever did is kept, as a contradiction.
    stale = [x for x in alive if outdated(x) or old(x) and any(states(w) == states(x) for v in others(x) for w in v)]
    torn = len(stale) == len(alive)                          # Each changed its words after the other, so nobody knows which ones stand.
    stale = [] if torn else stale
    current = [x for x in alive if x not in stale]
    current.sort(key=lambda x: (old(x), x.kind != "primary", x.known, x.origin))
    distinct = {}
    for x in current:
        distinct.setdefault((whose(x), *states(x)), x)
    sources = list(distinct.values())
    first = sources[0]
    state = "disputed" if torn or any(map(doubted, current)) or len({states(x)[1:] for x in sources}) > 1 or len(symbols) > 1 or any(x.stance == "disputes" for x in sources) else "tone" if first.nature == "tone" else "assumed" if first.nature in ("assumption", "breaks") else \
        "verified" if first.kind == "primary" or len(sources) > 1 else "one report"
    return dict(key=key, first=first, state=state, sources=sources, symbols=symbols, outdated=sorted(stale, key=lambda x: (x.known, x.origin)))


def usable(items, cutoff):
    """(claims, {key: why it is withheld}) for a report. One bad key is held back whole, and every other one goes on. Nothing says whose claim it is, since nobody knows.

    A withheld key stays so. Withdraw what was said under it, and use a new key for each statement.
    """
    groups, out, held = {}, [], {}
    for x in items:
        if x.known <= cutoff:
            groups.setdefault(x.key, []).append(x)
    for key, mine in sorted(groups.items()):
        try:
            out += claims(mine, cutoff)
        except ValueError as why:
            newest = {x.origin: x for x in sorted(mine, key=lambda x: (x.available, x.received, x.withdrawn))}
            if not all(x.withdrawn for x in newest.values()):
                held[key] = str(why).split(" · ")[0]
    return out, held


def to_research(items, cutoff):
    """Facts and events in the form that research.py checks and the brief already shows. Tone, guesses and withdrawn items stay out, and so does a claim whose symbol was changed or whose key has two meanings."""
    out = []
    # research.evidence_at filters individual links but displays a single
    # claim. Do not let an earlier link expose the result of a later revision,
    # retraction or change of source. Original timestamps stay in the edition.
    items = tuple(items)
    effective = {}
    for item in items:
        if item.known <= cutoff:
            effective[item.key] = max(item.known, effective.get(item.key, item.known))
    for c in usable(items, cutoff)[0]:
        x = c["first"]
        if x.nature not in ("fact", "event") or c["state"] == "withdrawn" or len(c["symbols"]) > 1:
            continue
        contradicts = lambda s: s.stance == "disputes" or (s.value, s.start, s.end) != (x.value, x.start, x.end)
        if c["state"] == "disputed" and not any(map(contradicts, c["sources"])):
            continue                                         # The brief could not show that it is disputed.
        # The strict research reader permits one occurrence of a page. A
        # disagreement on that page must not turn into positive evidence.
        links = {}
        for source in c["sources"]:
            link = document(source.url)
            if link not in links:
                links[link] = dict(origin=source.origin, url=source.url, kind=source.kind,
                                   available_at=effective[x.key].isoformat(),
                                   expires_at=(cutoff+timedelta(days=1)).isoformat(), stance="supports")
            if contradicts(source):
                links[link]["stance"] = "disputes"
        out.append(dict(id=x.key, claim=x.text, symbols=[x.symbol], themes=[], watch=[],
                        reason="Dated evidence. It does not say what the price will do.",
                        sources=list(links.values())))
    return out


# The long-term card

def card(company, items, cutoff):
    """What is known about one company for the long run. A result needs verified numbers of the same time. No score and no advice."""
    mine = [c for c in usable(items, cutoff)[0] if c["first"].company == company]
    return _card(company, mine, cutoff)


def _card(company, mine, cutoff):
    """Build one card from the same resolved claims used to render its page."""
    good = [c["first"] for c in mine if c["state"] == "verified" and c["first"].value is not None]
    of = lambda metric: sorted((x for x in good if x.metric == metric), key=lambda x: x.end)
    for metric in (*FLOWS, *BALANCES):
        spans = [(x.start, x.end, metric == "shares" and x.symbol) for x in of(metric)]      # Two share classes are two questions.
        if len(spans) != len(set(spans)):
            raise ValueError(f"Two verified answers for {metric} of {company}. Use one key for one question")
    results, why = {}, {}

    def put(name, value, *used):
        end = min(max(x.end for x in used if x.end and x.metric == m) for m in {x.metric for x in used if x.end})
        if (cutoff.date()-end).days > OLD:
            why[name] = f"the newest numbers are from {end}"
        else:
            results[name] = dict(value=value, from_=[x.key for x in used], end=end)
    flow = next(((a, b) for a in reversed(of("operating_cash")) for b in of("capex") if (a.start, a.end) == (b.start, b.end) and (a.end-a.start).days+1 in YEAR), None)
    if flow:
        put("free_cash_flow", flow[0].value-flow[1].value, *flow)
    else:
        why["free_cash_flow"] = "no verified operating cash and capital spending for the same full year"
    owed = next(((a, b) for a in reversed(of("debt")) for b in of("cash") if a.end == b.end), None)
    if owed:
        put("net_debt", owed[0].value-owed[1].value, *owed)
    else:
        why["net_debt"] = "no verified debt and cash for the same date"
    guess = {}
    for metric in GUESSES:
        found = [c["first"] for c in mine if c["state"] == "assumed" and c["first"].nature == "assumption" and c["first"].metric == metric]
        if len(found) > 1:
            raise ValueError(f"Two assumptions for {metric} of {company}")
        if found:
            guess[metric] = found[0]
    shares = of("shares")
    standing = [c["first"] for c in mine if c["state"] != "withdrawn"]
    counted, mixed = {x.symbol for x in standing if x.metric == "shares"}, {x.symbol for x in standing}
    pair = next(((a, shares[-1]) for a in shares[:-1] if (shares[-1].end-a.end).days in YEAR), None) if shares else None
    if len(counted) > 1:
        why["dilution"] = f"shares under {' and '.join(sorted(counted))}. They may be two classes, so they are not compared"
    elif pair and not 1/JUMP <= pair[1].value/pair[0].value <= JUMP:
        why["dilution"] = "the number of shares changed by more than half. Check for a split first"
    elif pair:
        put("dilution", pair[1].value/pair[0].value-1, *pair)
    else:
        why["dilution"] = "no verified number of shares today and one year earlier"
    if "price" not in guess:
        why["price"] = "nobody wrote down which price is assumed"
    if "free_cash_flow" in results and shares and "price" in guess and len(mixed) > 1:
        why["fcf_yield"] = f"the company has {' and '.join(sorted(mixed))}. The shares of one class are not the whole company"
    elif "free_cash_flow" in results and shares and "price" in guess:
        put("fcf_yield", results["free_cash_flow"]["value"]/(guess["price"].value*shares[-1].value), *flow, shares[-1], guess["price"])
        if "net_debt" in results and "multiple" in guess:
            put("value_a_share_if", (guess["multiple"].value*results["free_cash_flow"]["value"]-results["net_debt"]["value"])/shares[-1].value, *flow, *owed, shares[-1], guess["multiple"])
    against = [c for c in mine if c["first"].nature in ("fact", "event") and c["first"].contrary and c["state"] != "withdrawn"]
    if not against:
        why["contrary evidence"] = "none recorded. That means nobody looked, not that there is none"
    breaks = []
    for c in (c for c in mine if c["first"].nature == "breaks" and c["state"] == "assumed"):
        x, now = c["first"], results.get(c["first"].metric)
        breaks.append(dict(key=x.key, text=x.text, state="unknown" if now is None else "met" if (now["value"] < x.value if x.rule == "below" else now["value"] > x.value) else "not met"))
    if not breaks:
        why["what would prove it wrong"] = "not written down"
    return dict(company=company, symbols=sorted({c["first"].symbol for c in mine}), cutoff=cutoff, state="not enough evidence" if any(k in why for k in NEEDED) else "enough to read", results=results, missing=why, assumptions=list(guess.values()),
                contrary=against, disputed=[c for c in mine if c["state"] == "disputed"], breaks=breaks)


# Editions

def edition(day, which, items, now, *, brief_doc=None):
    """What was known at one cutoff, from evidence and a saved brief. The same inputs give the same edition at any later time."""
    _, after, cutoff = brief._window(day, which, now)
    if now < cutoff:
        raise ValueError("The cutoff of this edition is still to come")
    if brief_doc is not None and (brief_doc["session"], brief_doc["edition"], brief_doc["cutoff"]) != (str(day), which, cutoff.isoformat()):
        raise ValueError("Use the brief of the same session and edition")
    items = tuple(items)
    (known, held), before = usable(items, cutoff), {c["key"]: c for c in usable(items, after)[0]}
    warnings = [dict(key=k, state="withheld", why=why) for k, why in held.items()]
    told = lambda c: (c["state"], c["first"].text, c["first"].value, c["first"].start, c["first"].end)
    companies, grouped = {}, {}
    for c in known:
        x, old = c["first"], before.get(c["key"])
        grouped.setdefault(x.company, []).append(c)
        page = companies.setdefault(x.company, dict(symbol=x.symbol, facts=[], tone=[], unsettled=[], contrary=[], corrections=[]))
        if old and told(old) != told(c):
            page["corrections"].append(dict(_line(c), before=_line(old)))
            continue
        if old and {(s.origin, s.known) for s in old["sources"]} == {(s.origin, s.known) for s in c["sources"]} or c["state"] in ("withdrawn", "assumed"):
            continue
        page["tone" if c["state"] == "tone" else "contrary" if x.contrary else "facts" if c["state"] == "verified" else "unsettled"].append(_line(c))
    cards = {}
    for k in sorted(companies):
        try:
            cards[k] = _plain(_card(k, grouped[k], cutoff))
        except ValueError as why:                            # Its own numbers contradict each other. That is no reason to stop the other companies.
            cards[k] = dict(company=k, symbols=[companies[k]["symbol"]], cutoff=cutoff.isoformat(), state="not enough evidence", results={}, missing={"card": str(why)}, assumptions=[], contrary=[], disputed=[], breaks=[])
            warnings.append(dict(company=k, state="no card", why=str(why)))
    body = dict(schema="aegis.edition.v1", session=str(day), edition=which, after=after.isoformat(), cutoff=cutoff.isoformat(), companies={k: dict(v, card=cards[k]) for k, v in sorted(companies.items())}, warnings=warnings, brief=brief_doc)
    return dict(body, digest=_digest(body))


def _line(c):
    x = c["first"]
    return dict({} if not c.get("outdated") else dict(outdated=[dict(origin=s.origin, url=s.url, known=s.known.isoformat()) for s in c["outdated"]]), key=c["key"], text=x.text, state=c["state"], value=None if x.value is None else str(x.value), through=str(x.end) if x.end else None,
                sources=[dict(origin=s.origin, kind=s.kind, url=s.url, known=s.known.isoformat(), stance=s.stance) for s in c["sources"]])


def _plain(value):
    if isinstance(value, dict):
        return _line(value) if "first" in value else {k.rstrip("_"): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if isinstance(value, Item):
        return dict(key=value.key, metric=value.metric, value=str(value.value), text=value.text, origin=value.origin, url=value.url, known=value.known.isoformat())
    return value if value is None or type(value) in (str, bool, int, float) else value.isoformat() if isinstance(value, (date, datetime)) else str(value)


def _digest(body):
    return sha256(json.dumps(body, sort_keys=True, allow_nan=False).encode()).hexdigest()


class Shelf:
    """Published editions in one private folder. Each is written once. A correction goes into the next edition."""
    def __init__(self, folder):
        self.folder = Path(folder)
        self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)

    def _file(self, day, which):
        if which not in ("morning", "evening") or type(day) is not date:
            raise ValueError("Unknown edition")
        return self.folder/f"{day}-{which}.json"

    def publish(self, doc):
        """True if it is new, False if exactly this one was published before. Anything else is refused."""
        body = {k: v for k, v in doc.items() if k != "digest"}
        if doc.get("digest") != _digest(body):
            raise ValueError("This edition was changed after it was made")
        file = self._file(date.fromisoformat(doc["session"]), doc["edition"])
        handle, draft = tempfile.mkstemp(dir=self.folder, prefix=".draft-")
        try:
            with os.fdopen(handle, "w") as f:
                json.dump(doc, f, sort_keys=True, allow_nan=False)
                f.flush()
                os.fsync(f.fileno())
            os.link(draft, file)                             # All of it or nothing, and never over an existing one.
        except FileExistsError:
            if self.read(date.fromisoformat(doc["session"]), doc["edition"])["digest"] == doc["digest"]:
                return False
            raise ValueError("This edition is published and stays as it is. A correction belongs in the next one") from None
        finally:
            os.unlink(draft)
        return True

    def read(self, day, which):
        doc = json.loads(self._file(day, which).read_text())
        if doc.get("digest") != _digest({k: v for k, v in doc.items() if k != "digest"}) or (doc["session"], doc["edition"]) != (str(day), which):
            raise ValueError("A published edition was changed")
        return doc

    def since(self, day, which, items, moment):
        """What is known now about the statements of a published edition. The edition itself is only read."""
        rows, held = usable(items, moment)
        now, out = {c["key"]: _line(c) for c in rows}, []
        now.update({k: dict(key=k, text="Withheld. "+why, state="withheld", value=None, through=None, sources=[]) for k, why in held.items()})
        for page in self.read(day, which)["companies"].values():
            for line in {x["key"]: x for part in ("facts", "tone", "unsettled", "contrary", "corrections") for x in page[part]}.values():
                new = now.get(line["key"])
                if new is None or any(new[k] != line[k] for k in ("text", "state", "value", "through")):
                    out.append((line, new))
        return out


def _money(value, unit):
    x = float(F(value))
    return f"{x:+.1%}" if unit == "%" else f"{x/1e6:,.1f}M USD" if unit == "USD" and abs(x) >= 1e6 else f"{x:,.2f} {unit}"


def lines(doc):
    """(kind, text, link or None) for text and HTML alike."""
    yield "h1", f"{doc['edition'].capitalize()} edition · {doc['session']}", None
    yield "p", f"Everything known by {doc['cutoff']}. New since {doc['after']}. Digest {doc['digest'][:12]}", None
    for w in doc.get("warnings", ()):                        # An edition from before T118 has none.
        if "key" in w:
            yield "p", f"Withheld · {w['key']} · {w['why']}. It is in no part of this edition, and nobody knows whose it is. It needs a new key", None
    for name, page in doc["companies"].items():
        yield "h2", f"{page['symbol']} · {name}", None
        for part, title in (("corrections", "Corrected"), ("facts", "Fact"), ("contrary", "Against it"), ("unsettled", "Not settled"), ("tone", "Tone, not a fact")):
            for x in page[part]:
                yield "p", f"{title} · {x['text']}"+(f" · before: {x['before']['text']} ({x['before']['state']}), now {x['state']}" if part == "corrections" else f" · {x['state']}" if part in ("contrary", "unsettled") else ""), None
                for s in x["sources"]:
                    yield "a", f"{s['origin']}, {s['kind']}{', disputes it' if s['stance'] == 'disputes' else ''}, known {s['known']}", s["url"]
                for s in x.get("outdated", ()):
                    yield "a", f"Not counted, may repeat an earlier version · {s['origin']}, known {s['known']}", s["url"]
        if not any(page[k] for k in ("corrections", "facts", "contrary", "unsettled", "tone")):
            yield "p", "Nothing new", None
        c = page["card"]
        yield "h3", f"Long term · {c['state']}", None
        for k, r in c["results"].items():
            unit = RESULTS.get(k, "USD")
            yield "p", (f"If the assumptions hold, one share is worth {_money(r['value'], unit)}" if k == "value_a_share_if" else f"{'At the assumed price, ' if k == 'fcf_yield' else ''}{k.replace('_', ' ').replace('fcf', 'free cash flow')} · {_money(r['value'], unit)}")+f" · from {', '.join(r['from'])}", None
        for k, why in c["missing"].items():
            yield "p", f"Unknown · {k.replace('_', ' ')}: {why}", None
        for x in c["assumptions"]:
            yield "p", f"Assumed · {x['text']} · {x['origin']}", x["url"]
        for x in c["contrary"]:
            yield "p", f"Against holding it · {x['text']} · {x['state']}", None
        for x in c["breaks"]:
            yield "p", f"Would prove it wrong · {x['text']} · {x['state']}"+(". Look at the case again. Nothing is sold by this" if x["state"] == "met" else ""), None
    yield "p", "Evidence to read. No forecast, no advice, no orders. It changes no signal, stop or size.", None


def render(doc, *, html=False):
    if not html:
        return "\n".join({"h1": "", "h2": "\n", "h3": "  ", "p": "  ", "a": "      "}[tag]+text+(f" · {url}" if url else "") for tag, text, url in lines(doc))
    out = ['<!doctype html><html lang="en"><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">', f"<title>AEGIS {escape(doc['session'])}</title><style>{STYLE}</style><body><main>"]
    for tag, text, url in lines(doc):
        body = f'<a rel="noreferrer noopener" href="{escape(url, quote=True)}">{escape(text)}</a>' if url else escape(text)
        out.append(f"<p>{body}</p>" if tag == "a" else f"<{tag}>{body}</{tag}>")
    return "\n".join([*out, "</main></body></html>"])


def example():
    """One invented company, with a number that is corrected after the evening edition."""
    at = lambda text: datetime.fromisoformat(text+"-05:00")
    def item(key, nature, text, when, origin="company-filing", kind="primary", **more):
        return Item(key, "Invented Tools", "ZZTL", nature, text, origin, kind, f"https://example.com/{origin}/{key}", at(when), more.pop("received", at(when)), **more)
    year = dict(start=date(2025, 1, 1), end=date(2025, 12, 31))
    return [item("zztl-ocf-2025", "fact", "Operating cash of 420M USD in 2025", "2026-02-17T16:30", metric="operating_cash", value=F(420_000_000), **year), item("zztl-capex-2025", "fact", "Capital spending of 150M USD in 2025", "2026-02-17T16:30", metric="capex", value=F(150_000_000), **year),
            item("zztl-debt", "fact", "Debt of 900M USD at the end of 2025", "2026-02-17T16:30", metric="debt", value=F(900_000_000), end=date(2025, 12, 31)), item("zztl-cash", "fact", "Cash of 200M USD at the end of 2025", "2026-02-17T16:30", metric="cash", value=F(200_000_000), end=date(2025, 12, 31)),
            item("zztl-shares-24", "fact", "100M shares at the end of 2024", "2025-02-18T16:30", metric="shares", value=F(100_000_000), end=date(2024, 12, 31)), item("zztl-shares-25", "fact", "106M shares at the end of 2025", "2026-02-17T16:30", metric="shares", value=F(106_000_000), end=date(2025, 12, 31), contrary=True),
            item("zztl-price", "assumption", "A price of 40 USD a share", "2026-02-18T08:00", "own-notes", "report", metric="price", value=F(40)), item("zztl-multiple", "assumption", "A buyer pays 18 times free cash flow", "2026-02-18T08:00", "own-notes", "report", metric="multiple", value=F(18)),
            item("zztl-breaks", "breaks", "Free cash flow below 250M USD in a year", "2026-02-18T08:00", "own-notes", "report", metric="free_cash_flow", value=F(250_000_000), rule="below"),
            item("zztl-order", "event", "A large customer ended its contract", "2026-02-18T07:10", "wire-a", "report", contrary=True), item("zztl-tone", "tone", "Management sounded very confident about next year", "2026-02-18T07:40", "wire-a", "report"),
            item("zztl-ocf-2025", "fact", "Operating cash of 380M USD in 2025, corrected", "2026-02-18T18:00", metric="operating_cash", value=F(380_000_000), **year)]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--demo", action="store_true", required=True, help="One invented company. Nothing is kept")
    parser.parse_args(argv)
    items, now = example(), datetime.fromisoformat("2026-02-20T09:00:00-05:00")
    with tempfile.TemporaryDirectory() as folder:
        shelf = Shelf(folder)
        for day, which in ((date(2026, 2, 18), "morning"), (date(2026, 2, 18), "evening"), (date(2026, 2, 19), "morning")):
            doc = edition(day, which, items, now)
            shelf.publish(doc)
            print("INVENTED · "+render(doc)+"\n")
        print("Since the first edition · "+"; ".join(f"{a['text']} → {b['text'] if b else 'gone'}" for a, b in shelf.since(date(2026, 2, 18), "morning", items, now)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
