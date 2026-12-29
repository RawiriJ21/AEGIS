"""Choose the companies once, by rule, and freeze them. Invented lists only. No list is downloaded and no person picks a share.

Every security that was looked at gets a rank or its reasons for being left out. The same inputs always give the same list.
"""
from datetime import date
from fractions import Fraction
import re
from statistics import median

import forward_rules as rules
import sessions

SCHEMA = "aegis.forward-universe.v1"
LISTING = {"security_id", "issuer_id", "ticker", "name", "exchange", "type", "sector", "tickers", "source", "available", "received"}
KEY, TICKER = re.compile(r"[A-Z][A-Z0-9.]{0,11}"), re.compile(r"[A-Z]{1,5}(?:[.-][A-Z])?")
EXCHANGES, ELIGIBLE = ("NYSE", "Nasdaq"), "common stock"
CRITERIA = dict(version="liquid-us.v1", exchanges=list(EXCHANGES), type=ELIGIBLE, min_price_cents=rules.MIN_PRICE, min_median_turnover_cents=rules.MIN_TURNOVER, turnover_sessions=rules.TURNOVER_DAYS,
                complete_sessions=rules.MIN_DAYS, rank="median daily dollar turnover, highest first", tie="security ID, in order", per_company="the most liquid eligible share class", benchmark=rules.BENCHMARK, size=rules.SIZE, fallback=rules.FALLBACK)


def _text(value, name, most=120):
    if not isinstance(value, str) or not value or value != " ".join(value.split()) or not value.isprintable() or len(value) > most:
        raise ValueError(f"Expected short text for {name}")
    return value


def _listing(x, now):
    """One row of the list, checked. A wrong form stops everything, because then the list itself is not understood."""
    if not isinstance(x, dict) or set(x) != LISTING:
        raise ValueError(f"A listing needs {', '.join(sorted(LISTING))}")
    for k in ("security_id", "issuer_id", "ticker", "name", "exchange", "type", "source"):
        _text(x[k], k)
    if x["sector"] is not None:
        _text(x["sector"], "sector")
    if not KEY.fullmatch(x["security_id"]) or x["security_id"] == rules.BENCHMARK:
        raise ValueError(f"{x['security_id']} cannot be a security ID here")
    if not TICKER.fullmatch(x["ticker"]):
        raise ValueError(f"{x['ticker']} is no US ticker")
    if not isinstance(x["tickers"], list) or not x["tickers"] or any(not isinstance(t, list) or len(t) != 2 for t in x["tickers"]):
        raise ValueError(f"{x['security_id']}: the ticker history needs [ticker, first day] rows")
    days = [date.fromisoformat(d) for _, d in x["tickers"]]
    if days != sorted(set(days)) or x["tickers"][-1][0] != x["ticker"] or any(not TICKER.fullmatch(t) for t, _ in x["tickers"]):
        raise ValueError(f"{x['security_id']}: the ticker history must be in order and end with today's ticker")
    if not rules.moment(x["available"]) <= rules.moment(x["received"]) <= now:
        raise ValueError(f"{x['security_id']}: the list was not known yet")
    return x


def _measure(rows, days):
    """(price, median turnover, what is wrong) from {day: (close in cents, shares)}."""
    recent = days[-rules.TURNOVER_DAYS:]
    missing = [d for d in days if d not in rows]
    bad = [d for d, v in rows.items() if not isinstance(v, (tuple, list)) or len(v) != 2 or any(type(n) is not int or n <= 0 for n in v)]
    if bad:
        return None, None, [f"unusable price or volume on {min(bad)}"]
    turnover = None if any(d not in rows for d in recent) else median(Fraction(rows[d][0]*rows[d][1]) for d in recent)
    last = rows.get(days[-1])
    return last and last[0], turnover, [f"only {len(days)-len(missing)} of {len(days)} complete sessions"] if missing else []


def select(listings, bars, now, *, cutoff=rules.CUTOFF, size=rules.SIZE, constraint=None):
    """The frozen membership. `bars` = {security ID: {day: (close in cents, shares)}}, final and known now.

    A size below 250 needs a written constraint, and never goes under 100. Too few eligible companies is an error, and the limits do not move.
    """
    now, cutoff = rules.moment(now), rules.session(cutoff)
    if type(size) is not int or not rules.FALLBACK <= size <= rules.SIZE or (size < rules.SIZE) != (constraint is not None):
        raise ValueError(f"The size is {rules.SIZE}. Only a written provider or infrastructure constraint allows fewer, down to {rules.FALLBACK}")
    if constraint is not None:
        _text(constraint, "the constraint", 500)
    if now < sessions.volume_final(cutoff):
        raise ValueError(f"The volume of {cutoff} is not final yet")
    i = sessions.DAYS.index(cutoff)+1
    days = sessions.DAYS[i-rules.MIN_DAYS:i]
    rules.permitted(days[0], cutoff)
    found = {}
    for x in listings:
        x = _listing(x, now)
        found.setdefault(x["security_id"], []).append(x)
    if set(bars)-set(found)-{rules.BENCHMARK}:
        raise ValueError("Prices for a security that is not in the list: "+", ".join(sorted(set(bars)-set(found))[:3]))
    for name, rows in bars.items():
        if any(type(d) is not date or not rules.FLOOR <= d <= cutoff for d in rows):
            raise ValueError(f"{name}: a price from outside {rules.FLOOR} to {cutoff}")
    plain = lambda x: {k: v for k, v in x.items() if k not in ("source", "available", "received")}
    reasons, facts, owners = {}, {}, {}
    for key, rows in found.items():
        for x in rows:
            owners.setdefault(x["ticker"], set()).add(key)
    for key, rows in sorted(found.items()):
        x, why = rows[0], []
        if any(plain(y) != plain(x) for y in rows):
            why.append("the lists contradict each other")
        if len(owners[x["ticker"]]) > 1:
            why.append(f"{x['ticker']} belongs to two securities in the list")
        if x["exchange"] not in EXCHANGES:
            why.append(f"listed on {x['exchange']}")
        if x["type"] != ELIGIBLE:
            why.append(f"type is {x['type']}")
        price, turnover, wrong = _measure(bars.get(key, {}), days)
        why += wrong
        if price is None and not (wrong and wrong[0].startswith("unusable")):
            why.append(f"no price on {cutoff}")
        elif price is not None and price < rules.MIN_PRICE:
            why.append(f"price {price/100:.2f} is below {rules.MIN_PRICE/100:.0f}")
        if turnover is not None and turnover < rules.MIN_TURNOVER:
            why.append(f"median turnover {float(turnover)/100/1e6:.1f}M is below {rules.MIN_TURNOVER/100/1e6:.0f}M")
        reasons[key], facts[key] = why, dict(x, price=price, turnover=turnover)
    order = lambda key: (-facts[key]["turnover"], key)
    best = {}
    for key in sorted((k for k, why in reasons.items() if not why), key=order):
        first = best.setdefault(facts[key]["issuer_id"], key)
        if first != key:
            reasons[key].append(f"another share class of the same company is more liquid: {facts[first]['ticker']}")
    ranked = sorted((k for k, why in reasons.items() if not why), key=order)
    if len(ranked) < size:
        raise ValueError(f"Only {len(ranked)} companies are eligible and {size} are needed. The limits do not move. Decide on a constraint first")
    for n, key in enumerate(ranked[size:], size+1):
        reasons[key].append(f"rank {n}, below the last place of {size}")
    members = [dict({k: facts[key][k] for k in ("security_id", "issuer_id", "ticker", "tickers", "name", "exchange", "sector")}, rank=n, price_cents=facts[key]["price"], turnover_cents=str(facts[key]["turnover"]),
                    source=sorted({y["source"] for y in found[key]}), available=max(y["available"] for y in found[key])) for n, key in enumerate(ranked[:size], 1)]
    return dict(schema=SCHEMA, criteria=CRITERIA, size=size, constraint=constraint, cutoff=str(cutoff), first_price=str(days[0]), selected=now.isoformat(), looked_at=len(found), members=members,
                excluded={k: why for k, why in sorted(reasons.items()) if why}, tickers={k: facts[k]["ticker"] for k, why in sorted(reasons.items()) if why},
                inputs=rules.digest(dict(listings=sorted((x for rows in found.values() for x in rows), key=rules.encode), bars={k: sorted([str(d), *v] for d, v in rows.items()) for k, rows in sorted(bars.items())})))


def check(doc, before=None):
    """The list as it may be saved. `before` = the close it had to be ready for. Changing it afterwards makes another experiment."""
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA or doc["criteria"] != CRITERIA:
        raise ValueError("Not a universe of this version")
    members, size = doc["members"], doc["size"]
    keys = [m["security_id"] for m in members]
    if len(members) != size or not rules.FALLBACK <= size <= rules.SIZE or (size < rules.SIZE) != (doc["constraint"] is not None):
        raise ValueError("The number of companies is not the frozen one")
    if len(set(keys)) != size or len({m["issuer_id"] for m in members}) != size or len({m["ticker"] for m in members}) != size or rules.BENCHMARK in keys:
        raise ValueError("A company, share or ticker appears twice, or the benchmark is a candidate")
    if set(keys) & set(doc["excluded"]) or len(keys)+len(doc["excluded"]) != doc["looked_at"] or any(not why for why in doc["excluded"].values()):
        raise ValueError("Every security needs exactly one answer")
    order = [(-Fraction(m["turnover_cents"]), m["security_id"]) for m in members]
    if order != sorted(order) or [m["rank"] for m in members] != list(range(1, size+1)) or any(Fraction(m["turnover_cents"]) < rules.MIN_TURNOVER or m["price_cents"] < rules.MIN_PRICE or m["exchange"] not in EXCHANGES for m in members):
        raise ValueError("The ranks do not follow from the rules")
    rules.permitted(date.fromisoformat(doc["first_price"]), date.fromisoformat(doc["cutoff"]))
    if before is not None and rules.moment(doc["selected"]) >= before:
        raise ValueError("The universe was chosen after the first session had closed")
    return doc


def verify(doc, listings, bars):
    """Choose again from the saved inputs. Every byte must come out the same."""
    again = select(listings, bars, doc["selected"], cutoff=doc["cutoff"], size=doc["size"], constraint=doc["constraint"])
    if rules.encode(again) != rules.encode(doc):
        raise ValueError("The saved universe does not follow from its inputs")
    return again


def ticker(member, day, renames=()):
    """The ticker of this security on a day. `renames` = [(security ID, first day, new ticker)] that became known after the freeze. The security stays the same."""
    rows = [(date.fromisoformat(d), t) for t, d in member["tickers"]]+[(d, t) for key, d, t in renames if key == member["security_id"]]
    return max(((d, t) for d, t in rows if d <= day), default=(None, member["ticker"]))[1]
