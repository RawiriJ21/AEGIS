"""Put your own closed trades from the trade journal into the P4 ledger. Reads records you pass in, and changes nothing.

Only what the journal proves is entered. Everything else is counted and named, never guessed.
"""
from datetime import datetime

from aegis import NY
from book_ledger import FILLED, Calculation, question
from sessions import DAYS
from trade_journal import LIVE, Journal, checked_costs
from trade_ledger import price

NAMES = {True: "own", False: "own · logged late"}            # Trades typed in afterwards stay apart, as in the journal.


def _micros(text, name):
    value = price(text, name)*1_000_000
    if value.denominator != 1:
        raise ValueError(f"The {name} has more than six decimals")
    return int(value)


def events(records, money):
    """(ledger events, what was left out). `money` maps True (on time) and False (logged late) to [(session, USD cents)]."""
    details = {r["event"]["id"]: r["details"] for r in records if r["kind"] == "event"}
    log, left = [], dict(open=0, no_shares=0, short=0, unknown=0, skipped=0, no_entry=0, capacity=0)
    used = set()

    def put(kind, day, key, **more):
        log.append(dict(id=f"own-{key}", kind=kind, day=str(day), recorded=str(day), evidence="trade journal", **more))

    rows = Journal.ledger(records).rows()
    for row in rows:
        d, o = row["decision"], row["outcome"]
        if row["state"] != "traded":
            waiting = "open" if o and o.get("reason") == "No outcome recorded" else row["state"]
            left["skipped" if waiting == "abstained" else waiting] += 1
            continue
        shares = details[row["id"]].get("shares")
        if d["side"] != "long" or shares is None:            # The ledger has no short side yet.
            left["short" if d["side"] != "long" else "no_shares"] += 1
            continue
        try:
            n, paid = checked_costs(details[row["id"]], o["carry"])
        except ValueError:                                   # An old record whose costs contradict each other. One of them stops no other trade.
            left["costs"] = left.get("costs", 0)+1
            continue
        name = NAMES[d["stage"] == LIVE]
        used.add(name)
        fees = paid*100
        if fees.denominator != 1:
            raise ValueError("Fees must be whole cents")
        halves = int(fees)//2, int(fees)-int(fees)//2        # The journal has one total for both orders.
        for side, field, when, fee in (("buy", "entry", "entered", halves[0]), ("sell", "exit", "exited", halves[1])):
            at = datetime.fromisoformat(o[when])
            day = at.astimezone(NY).date()
            put("order", day, f"{row['id']}-{side}", strategy=name, security=d["security_id"], side=side, shares=[n.numerator, n.denominator], price=_micros(o[field], field),
                fee=fee, decided=at.isoformat(), settles=str(DAYS[DAYS.index(day)+1]), outcome=FILLED)
    first = min((e["day"] for e in log), default=None)
    for on_time, name in NAMES.items():
        given = money.get(on_time, [])
        if name not in used and not given:
            continue
        start = min([str(day) for day, _ in given]+([first] if first else []))
        put("open", start, f"{on_time}-account", strategy=name, reuse_proceeds=False)
        for n, (day, cents) in enumerate(given):
            put("deposit" if cents > 0 else "withdrawal", day, f"{on_time}-money-{n}", strategy=name, amount=abs(cents))
    return sorted(log, key=lambda e: e["recorded"]), left


def check(log):
    """Real fills happened, so a day with less than no settled cash means the record of deposits is wrong."""
    calc = Calculation(log)
    for day, books in calc.days.items():
        for name in NAMES.values():
            if name in books and books[name]["overdrawn"]:
                raise ValueError(f"Your trades on {day} cost USD {float(-books[name]['spendable']):,.2f} more than the settled cash recorded. A deposit may be missing")
    return calc


def result(calc):
    """Realised result after fees for each of your own books, in USD. None while a price move in it is unexplained."""
    last = calc.days[max(calc.days)] if calc.days else {}
    return {n: None if last[n]["doubts"] else last[n]["realised"]-last[n]["fees"] for n in NAMES.values() if n in last}


def questions(calc):
    """What to check before a withheld result can be shown. A split during a trade looks the same as a crash."""
    last = calc.days[max(calc.days)] if calc.days else {}
    return [f"{n} · {question(d)}. Was there a split? Confirm {d['id']} if the price is right"
            for n in NAMES.values() if n in last for d in last[n]["doubts"]]
