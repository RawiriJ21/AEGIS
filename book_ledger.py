"""P4. Cash, holdings and results for several strategies, recalculated from one list of events. Invented data only.

Every amount is exact. Cash events are whole US cents. Prices and payouts per share are whole USD millionths. A day is
shown only if two separate calculations of its equity agree exactly.
"""
import argparse
from datetime import date, datetime, timezone
from fractions import Fraction
from hashlib import sha256
import json
import re
import sys

from aegis import NY
from sessions import DAY_SET, DAYS
from study_output import aligned

COMMON = {"id", "kind", "day", "recorded", "evidence"}
# What happens first within one day. Shares held overnight receive the day's payouts and splits.
STEPS = (("open",), ("dividend", "split", "spin", "merger", "takeover"), ("payment", "deposit", "withdrawal"), ("order",), ("fee", "funding", "missed"), ("price",), ("confirm",))
PHASE = {kind: n for n, kinds in enumerate(STEPS) for kind in kinds}
FIELDS = {
    "open": {"strategy", "reuse_proceeds"},                # Whether money from a sale can be spent before it settles.
    "deposit": {"strategy", "amount"}, "withdrawal": {"strategy", "amount"}, "fee": {"strategy", "amount"}, "funding": {"strategy", "amount"},
    "missed": {"strategy", "reason"},
    "order": {"strategy", "security", "side", "shares", "price", "fee", "decided", "settles", "outcome"},
    "price": {"security", "price"}, "confirm": {"security", "of"}, "dividend": {"security", "each"}, "payment": {"of", "each"}, "split": {"security", "ratio"},
    "spin": {"security", "ratio", "into"}, "merger": {"security", "ratio", "into", "each"}, "takeover": {"security", "each"}}
FILLED, CAPACITY = "filled", "CAPACITY"
REFERENCE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/#+-]*")  # No spaces. Capitals make no difference, so one payout cannot have two spellings.
REPEAT = 10  # Sessions. Two equal dividends closer than this may be one recorded twice.
DOWN, UP = Fraction(6, 10), Fraction(17, 10)  # A price at or past these, against the last one, needs an explanation. A judgement call.
SMALL, LARGE = Fraction(2, 100), Fraction(5, 100)  # How close to a split ratio a smaller move and a large one must be to be named.
SPLITS = [(3, 2), (4, 3), (5, 4), (5, 3), (5, 2), *((n, 1) for n in (2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 15, 20, 25, 30, 40, 50, 100))]
RATIOS = [(Fraction(b, a), f"{a}-for-{b} split") for a, b in SPLITS]+[(Fraction(a, b), f"{b}-for-{a} reverse split") for a, b in SPLITS]


def _whole(value, zero=False):
    return type(value) is int and value >= (0 if zero else 1)


def _text(value):
    return isinstance(value, str) and value.strip() == value != ""


def _day(value):
    day = date.fromisoformat(value)
    if day not in DAY_SET or value != str(day):
        raise ValueError(f"{value} is not a US session")
    return day


def _ratio(value):
    if not isinstance(value, list) or len(value) != 2 or not all(map(_whole, value)):
        raise ValueError("A ratio is two whole numbers")
    return Fraction(*value)


def _moment(value):
    """An exact time with its offset, as one sortable text."""
    moment = datetime.fromisoformat(value)
    if moment.utcoffset() is None:
        raise ValueError("A decision needs its exact time and time zone")
    return moment.astimezone(timezone.utc).isoformat()


def check(e):
    """One event on its own. Facts that depend on other events are checked when it is applied."""
    if not isinstance(e, dict) or e.get("kind") not in FIELDS or set(e)-{"replaces"}-({"ref"} if e["kind"] == "dividend" else set()) != COMMON | FIELDS[e["kind"]]:
        raise ValueError("Unexpected event fields")
    if not all(_text(e[k]) for k in ("id", "evidence", *({"strategy", "security", "into", "of", "reason", "ref"} & set(e)))):
        raise ValueError(f"Event {e['id']} is missing a name or its evidence")
    if _day(e["day"]) > date.fromisoformat(e["recorded"]):
        raise ValueError(f"Event {e['id']} was recorded before it happened")
    if not all(_whole(e[k]) for k in {"amount", "price"} & set(e)) or ("each" in e and not _whole(e["each"], zero=e["kind"] in ("merger", "takeover"))):
        raise ValueError(f"Event {e['id']} needs whole, positive amounts")
    if "ref" in e and not REFERENCE.fullmatch(e["ref"]):
        raise ValueError(f"Dividend {e['id']} needs a reference of letters, digits and . _ : / # + - with no spaces")
    if "ratio" in e:
        _ratio(e["ratio"])
    if e.get("into") is not None and e["into"] == e["security"]:
        raise ValueError(f"Event {e['id']} turns a share into itself")
    if e["kind"] == "open" and type(e["reuse_proceeds"]) is not bool:
        raise ValueError("reuse_proceeds must be true or false")
    if e["kind"] == "order":
        _ratio(e["shares"])
        if e["side"] not in ("buy", "sell") or not _whole(e["fee"], zero=True) or e["outcome"] not in (None, FILLED, CAPACITY):
            raise ValueError(f"Order {e['id']} is incomplete")
        if _day(e["settles"]) < _day(e["day"]):
            raise ValueError(f"Order {e['id']} settles before it trades")
        if str(datetime.fromisoformat(_moment(e["decided"])).astimezone(NY).date()) > e["day"]:   # An evening trade is already tomorrow in UTC.
            raise ValueError(f"Order {e['id']} was decided after it traded")
    return e


def restated(each, amount):
    """Whether `each`, a payout in whole USD millionths, could be `amount` written in today's share units. A notice may round it, to whole cents at most."""
    unit = next(u for u in (10_000, 1000, 100, 10, 1) if each % u == 0)
    return abs(each-amount) <= Fraction(unit, 2)


def like_split(change, within):
    """The nearest common split, either way, if `change` (new price over old) is close to it. Only ever words for a person."""
    if Fraction(85, 100) < change < Fraction(120, 100):      # No common split is this small.
        return None
    off, name = min((abs(change/ratio-1), name) for ratio, name in RATIOS)
    return name if off <= within else None


def _place(e):
    """Where an event belongs in the calculation. Orders go by decision time, then by security ID."""
    return e["day"], PHASE[e["kind"]], _moment(e["decided"]) if "decided" in e else "", e.get("security", ""), e["id"]


def arrange(log, known_by=None):
    """Check the record and put it in the order things happened. A correction takes the place of what it replaces."""
    seen, root, current, last = {}, {}, {}, ""
    for e in log:
        check(e)
        if e["id"] in seen:
            raise ValueError(f"Event {e['id']} appears twice")
        if e["recorded"] < last:
            raise ValueError(f"Event {e['id']} is out of order. Records are only ever added at the end")
        seen[e["id"]], last = e, e["recorded"]
        if known_by is not None and e["recorded"] > str(known_by):
            continue
        first = e["id"]
        if "replaces" in e:
            old = seen.get(e["replaces"])
            if old is None or old is e or old["kind"] != e["kind"] or current.get(root[old["id"]]) is not old:
                raise ValueError(f"Correction {e['id']} must replace the latest version of an earlier {e['kind']}")
            first = root[old["id"]]
        root[e["id"]], current[first] = first, e
    return sorted(((first, e) for first, e in current.items()), key=lambda pair: _place(pair[1])), root


class Book:
    """One strategy's own cash and holdings."""
    def __init__(self, reuse):
        self.reuse, self.settled, self.pending, self.owed = reuse, Fraction(0), {}, {}   # `pending` is [paid out, coming in] by settlement day.
        self.shares, self.cost, self.part = {}, {}, {}       # `part` is new shares still waiting for their cost.
        self.deposits = self.realised = self.dividends = self.fees = self.funding = Fraction(0)
        self.capacity, self.missed = [], []

    def spendable(self):
        return self.settled+sum(out+(into if self.reuse else 0) for out, into in self.pending.values())

    def add(self, security, shares, cost):
        self.shares[security] = self.shares.get(security, 0)+shares
        self.cost[security] = self.cost.get(security, Fraction(0))+cost

    def drop(self, security):
        return self.shares.pop(security), self.cost.pop(security)


class Calculation:
    def __init__(self, log, known_by=None, *, replay=False):
        """`replay` is for `_checked` alone. It works out each sum without asking whether anyone confirmed it."""
        self.events, self.root = arrange(log, known_by)
        self.books, self.last, self.closed, self.waiting = {}, {}, {}, {}
        self.days, self.each = {}, {}                        # `each` is what one share is owed, to check payments.
        self.acted, self.paid = set(), {}                    # (share, day) pairs that already had a company event, and payouts by share.
        self.refs = {}                                       # Each payout reference, whichever share it was for. A merger does not make it new.
        self.base, self.doubts = {}, {}                      # The price each share should be near, and moves nobody has explained.
        self.terms = []                                      # What one old share turned into, until all of it has a real price. See `_carry`.
        self.checks = {}                                     # Smaller moves that look like a split. Their prices count.
        self.log, self.sums = log, {}                        # `sums` has the facts behind each comparison.
        self.confirmed = {} if replay else self._confirmations(log)
        self.source = {}                                     # The facts behind each entry in `base`: a price, then the splits and dividends since.
        self.gone = {}                                       # Shares that were replaced or bought out, and when.
        today = None
        for first, e in self.events:
            if today is not None and e["day"] != today:
                self._end(today)
            if e["day"] != today:
                today = e["day"]
                self._settle(today)
            self._apply(first, e)
        if today is not None:
            self._end(today)

    def _confirmations(self, log):
        """{ID of a price or company event a person has checked: [place in the record of each check]}. Each covers only what was known by then."""
        prices, added, found = {e["id"]: e for e in log if e["kind"] in ("price", "order", "merger", "takeover", "spin")}, {e["id"]: n for n, e in enumerate(log)}, {}
        for _, e in self.events:
            if e["kind"] == "confirm":
                if e["of"] not in prices or prices[e["of"]]["security"] != e["security"]:
                    raise ValueError(f"Event {e['id']} confirms a price or company event that is not in the record")
                found.setdefault(e["of"], []).append(added[e["id"]])
        return found

    def _checked(self, about, facts):
        """Whether a person confirmed this comparison as it is now, made of exactly these prices and company events.

        The record is worked out again as it stood at each confirmation. Comparing the two lists also notices an event that was
        moved to another day or share since, which leaves the sum without a trace in it. A correction always has a new ID.
        """
        return any(Calculation([dict(e) for e in self.log[:n]], replay=True).sums.get(about) == facts for n in self.confirmed.get(about, ()))

    # ---- prices
    def _near(self, e, price):
        """A split nobody recorded looks like a huge loss. Such a move stays in doubt until it is confirmed or the event is added.

        Everyone who held the share is affected, even after selling. A smaller move close to a split ratio, such as -33% for
        3-for-2, is only pointed out. Real moves of that size are far more common than those splits. Dividends can still slip through.
        """
        self._compare(e, self.base.get(e["security"]), price, self._names(e["security"]), e["day"], (e["security"],), (e["id"], *self.source.get(e["security"], ())))
        self.base[e["security"]], self.source[e["security"]] = price, (e["id"],)

    def _names(self, security):
        return [n for n, b in self.books.items() if b.shares.get(security)]

    def _compare(self, e, base, worth, books, day, now, facts):
        """What one share was worth against all it is worth now, for the strategies that held it.

        `e` is the price, or the company event behind the move, and it is what a person confirms. `now` is every share the old one became.
        `facts` are the prices and events the sum came from. If they are not the ones that were confirmed, it needs a new check.
        """
        self.sums[e["id"]] = facts = frozenset(facts)
        if base and books and e["id"] not in self.doubts and not self._checked(e["id"], facts):
            found = dict(security=e["security"], into=e.get("into") if e["kind"] == "merger" else None, day=day, before=base, after=worth, books=books, move=worth/base-1, kind=e["kind"], now=now)
            if not base*DOWN < worth < base*UP:
                self.doubts[e["id"]] = dict(found, hint=like_split(worth/base, LARGE))
            elif hint := like_split(worth/base, SMALL):
                self.checks[e["id"]] = dict(found, hint=hint)

    def price(self, security):
        """(price, date it was real). A spin-off and its parent keep their joint value until both have traded since."""
        if security in self.waiting:
            parent, before, ratio, day, _ = self.waiting[security]
            return max(Fraction(0), before-self.last[parent][0])/ratio, day
        return self.last[security]

    def _traded(self, security, since):
        return self.closed.get(security, "") >= since

    def _holders(self, security):
        return [b for b in self.books.values() if b.shares.get(security)]

    def _share_cost(self, new):
        """Once both shares have traded, split the old cost by value."""
        parent = self.waiting.pop(new)[0]
        for b in self.books.values():
            if part := b.part.pop(new, 0):
                a, z = part*self.last[new][0], b.shares[parent]*self.last[parent][0]
                moved = b.cost[parent]*a/(a+z) if a+z else Fraction(0)
                b.cost[parent] -= moved
                b.cost[new] += moved

    def _free(self, security):
        if security in self.waiting or security in {w[0] for w in self.waiting.values()}:
            raise ValueError(f"{security} is part of a spin-off without real prices for both shares. Nothing can be done with it until there are")

    # ---- events
    def _settle(self, today):
        for b in self.books.values():
            for d in [d for d in b.pending if d <= today]:
                b.settled += sum(b.pending.pop(d))

    def _apply(self, first, e):
        kind, book = e["kind"], None
        for s in (e.get("security"), e.get("into")):
            if s in self.gone and kind != "confirm":         # Merger terms are confirmed after the old share has gone.
                raise ValueError(f"{s} stopped existing on {self.gone[s]}. Event {e['id']} cannot use it")
        if PHASE[kind] == PHASE["dividend"]:
            touched = {(s, e["day"]) for s in (e["security"], e.get("into")) if s}
            if kind == "dividend":
                self._distinct(e)
            elif touched & self.acted:
                raise ValueError(f"Event {e['id']} is a second company event for the same share on {e['day']}. Their order would change the result")
            self.acted |= touched
            if kind == "dividend":
                self.paid.setdefault(e["security"], []).append((e, (Fraction(e["each"]),)))
        if kind in ("merger", "takeover"):
            self._free(e["security"])
            self.gone[e["security"]] = e["day"]
        if kind == "open":
            if e["strategy"] in self.books:
                raise ValueError(f"Strategy {e['strategy']} is already open")
            self.books[e["strategy"]] = Book(e["reuse_proceeds"])
            return
        if "strategy" in e:
            book = self.books.get(e["strategy"])
            if book is None:
                raise ValueError(f"Strategy {e['strategy']} is not open")
        amount = Fraction(e.get("amount", 0), 100)
        if kind == "deposit":
            book.settled += amount
            book.deposits += amount
        elif kind == "withdrawal":
            if amount > book.spendable():
                raise ValueError(f"Withdrawal {e['id']} is more than the cash that can be spent")
            book.settled -= amount
            book.deposits -= amount
        elif kind in ("fee", "funding"):
            book.settled -= amount
            setattr(book, "fees" if kind == "fee" else kind, getattr(book, "fees" if kind == "fee" else kind)+amount)
        elif kind == "missed":
            book.missed.append(e["day"])
        elif kind == "order":
            self._order(book, e)
        elif kind == "price":
            self._near(e, Fraction(e["price"], 1_000_000))
            self.last[e["security"]] = (Fraction(e["price"], 1_000_000), e["day"])
            self.closed[e["security"]] = e["day"]
        elif kind == "confirm":
            pass                                             # Already used where the price was applied.
        elif kind == "payment":
            source = self.root.get(e["of"])
            paid = [b for b in self.books.values() if source in b.owed]
            if not paid or e["each"] != self.each[source]:
                raise ValueError(f"Payment {e['id']} does not match what is owed. Correct the earlier record if the amount changed")
            for b in paid:
                b.settled += b.owed.pop(source)
        else:
            self._action(first, e)

    def _distinct(self, e):
        """A regular and a special dividend can share a day. Both count only with separate references and evidence."""
        security, day, earlier = e["security"], e["day"], self.paid.get(e["security"], [])
        twins = [old for old, _ in earlier if old["day"] == day]
        if (security, day) in self.acted and not twins:
            raise ValueError(f"Event {e['id']} is a second company event for the same share on {day}. Their order would change the result")
        if "ref" in e and (old := self.refs.setdefault(e["ref"].upper(), e)) is not e:
            raise ValueError(f"Dividend {e['id']} repeats the reference {old['ref']}, already used for {old['security']} on {old['day']}. Correct the earlier record, or use the reference for this share's own payout")
        near = [old for old, (first, *later) in earlier if (first == e["each"] or any(restated(e["each"], x) for x in later))
                and DAYS.index(date.fromisoformat(day))-DAYS.index(date.fromisoformat(old["day"])) < REPEAT]
        if any("ref" not in e or "ref" not in old or old["evidence"] == e["evidence"] for old in twins+near):
            raise ValueError(f"Dividend {e['id']} may be the same payout recorded twice. Give each its own reference and evidence")

    def _carry(self, e, each):
        """Carry what is known about the old share through a company event: past payouts per share, and terms still to be checked.

        10 shares paid $1 each and 20 shares paid $0.50 each are the same money, so a payout is remembered in the new share units too.

        A merger, takeover or spin-off turns one old share into cash and shares. `terms` follows all of it through every later event, for the
        strategies that held the old share that day. `_value` judges it once each part has a real price, in whatever order they trade.
        """
        kind, old, into = e["kind"], e["security"], e.get("into")
        ratio = _ratio(e["ratio"]) if "ratio" in e else Fraction(1)
        if kind in ("split", "merger"):
            moved = [(past, (*amounts, amounts[-1]/ratio)) for past, amounts in self.paid.get(old, ())]
            self.paid[into or old] = moved+(self.paid.get(into, []) if into else [])
        if kind in ("merger", "takeover", "spin") and self.base.get(old):
            self.terms.append(dict(event=e, base=self.base[old], cash=Fraction(0), now={old: Fraction(1)}, books=self._names(old), facts=[*self.source[old]]))
        for t in self.terms:
            if held := t["now"].get(old):
                t["cash"] += held*each
                t["facts"].append(e["id"])
                if kind in ("split", "merger", "takeover"):
                    del t["now"][old]
                if into or kind == "split":
                    t["now"][into or old] = t["now"].get(into or old, 0)+held*ratio

    def _value(self, today):
        """Judge the terms whose every share has a real price by now. The others wait."""
        ready = [t for t in self.terms if all(self.base.get(s) for s in t["now"])]
        self.terms = [t for t in self.terms if t not in ready]
        for t in ready:
            self._compare(t["event"], t["base"], t["cash"]+sum(n*self.base[s] for s, n in t["now"].items()), t["books"], today, tuple(sorted(t["now"])),
                          (*t["facts"], *(f for s in t["now"] for f in self.source[s])))

    def _order(self, book, e):
        security, shares = e["security"], Fraction(*e["shares"])
        price, fee = Fraction(e["price"], 1_000_000), Fraction(e["fee"], 100)
        self._free(security)
        if e["side"] == "sell" and shares > book.shares.get(security, 0):
            raise ValueError(f"Order {e['id']} sells more than the strategy holds")
        fits = e["side"] == "sell" or shares*price+fee <= book.spendable()
        if e["outcome"] is None:
            e["outcome"] = FILLED if fits else CAPACITY
        if e["outcome"] == CAPACITY:
            book.capacity.append(e["id"])
            return
        self._near(e, price)
        self.last[security] = (price, e["day"])              # A real price, but not a close.
        if e["side"] == "buy":
            book.add(security, shares, shares*price)
            cash = -shares*price-fee
        else:
            held = book.shares[security]
            cost = book.cost[security]*shares/held
            book.realised += shares*price-cost
            book.cost[security] -= cost
            book.shares[security] -= shares
            if not book.shares[security]:
                book.drop(security)
            cash = shares*price-fee
        book.fees += fee
        book.pending.setdefault(e["settles"], [Fraction(0), Fraction(0)])[cash > 0] += cash
        self._settle(e["day"])

    def _action(self, first, e):
        """Applied to every strategy that held the share overnight."""
        kind, old, each = e["kind"], e["security"], Fraction(e.get("each", 0), 1_000_000)
        self._carry(e, each)
        if self.base.get(old):                               # What the event itself does to the price is expected.
            self.base[old] = self.base[old]/_ratio(e["ratio"]) if kind == "split" else max(self.base[old]-each, Fraction(0)) if kind == "dividend" else None
            self.source[old] = (*self.source[old], e["id"])
        ratio, holders = _ratio(e["ratio"]) if "ratio" in e else None, self._holders(old)
        if not holders:
            return
        self.each[first] = e.get("each", 0)
        if kind == "dividend":
            for b in holders:
                b.owed[first] = each*b.shares[old]
                b.dividends += b.owed[first]
            return
        if kind == "split":
            if old in self.last:
                self.last[old] = (self.last[old][0]/ratio, self.last[old][1])
            for new, (parent, before, part, *dates) in list(self.waiting.items()):
                if parent == old:
                    self.waiting[new] = (parent, before/ratio, part/ratio, *dates)
                elif new == old:
                    self.waiting[new] = (parent, before, part*ratio, *dates)
            for b in holders:
                b.shares[old] *= ratio
                if old in b.part:
                    b.part[old] *= ratio
            return
        if kind == "spin":
            self._free(old)
            self._free(e["into"])
            if e["into"] in self.last:                       # An implied price would replace the real one for everyone who holds it.
                raise ValueError(f"{e['into']} already has a price. Shares handed out in a company that already trades are not supported")
            self.waiting[e["into"]] = (old, self.last[old][0], ratio, self.last[old][1], e["day"])
            for b in holders:
                b.part[e["into"]] = b.shares[old]*ratio
                b.add(e["into"], b.part[e["into"]], Fraction(0))
            return
        if kind == "merger":
            self._free(e["into"])
        price, day = self.last[old]
        for b in holders:
            shares, cost = b.drop(old)
            cash, value = each*shares, price*shares
            out = cost if kind == "takeover" or cash >= value else cost*cash/value
            if cash:
                b.owed[first] = cash
            b.realised += cash-out
            if kind == "merger":
                b.add(e["into"], shares*ratio, cost-out)
        if kind == "merger" and e["into"] not in self.last:
            self.last[e["into"]] = (max(Fraction(0), price-each)/ratio, day)   # The old value, with its old date.

    # ---- statements
    def _end(self, day):
        for new in [n for n, (parent, *_, ex) in self.waiting.items() if self._traded(n, ex) and self._traded(parent, ex)]:
            self._share_cost(new)
        self._value(day)
        self.days[day] = {name: self._statement(name, b, day) for name, b in self.books.items()}

    def _statement(self, name, b, day):
        holdings, paired = {}, {s for new, (parent, *_) in self.waiting.items() for s in (new, parent)}
        for s, shares in sorted(b.shares.items()):
            price, dated = self.price(s)
            fresh = self.closed.get(s) == day and s not in paired
            real = fresh and s not in {x for d in self.doubts.values() if name in d["books"] for x in d["now"]}
            holdings[s] = dict(shares=shares, cost=b.cost[s], price=price, dated=dated, value=shares*price, provisional=not real, fresh=fresh)
        value = sum((h["value"] for h in holdings.values()), Fraction(0))
        stale = sum((h["value"] for h in holdings.values() if h["provisional"]), Fraction(0))
        due, incoming = (sum((pair[n] for pair in b.pending.values()), Fraction(0)) for n in (0, 1))
        unsettled, owed = due+incoming, sum(b.owed.values(), Fraction(0))
        cash, liabilities = max(b.settled, Fraction(0)), -due+max(-b.settled, Fraction(0))   # Purchases not yet paid for, and any overdraft.
        doc = dict(cash=cash, incoming=incoming, liabilities=liabilities, settled=b.settled, unsettled=unsettled, owed=owed, market=value-stale, provisional=stale,
                   equity=b.settled+unsettled+owed+value, spendable=b.spendable(), overdrawn=b.spendable() < 0, deposits=b.deposits, realised=b.realised,
                   unrealised=value-sum(b.cost.values(), Fraction(0)), dividends=b.dividends, fees=b.fees, funding=b.funding,
                   holdings=holdings, complete=not any(h["provisional"] for h in holdings.values()), capacity=tuple(b.capacity), missed=tuple(b.missed))
        doc["doubts"] = tuple(dict(d, id=k) for k, d in self.doubts.items() if name in d["books"])
        doc["checks"] = tuple(dict(c, id=k) for k, c in self.checks.items() if name in c["books"] and c["day"] == day)
        doc["complete"] = doc["complete"] and not doc["doubts"]
        doc["if_worthless"] = doc["equity"]-stale
        earned = doc["realised"]+doc["unrealised"]+doc["dividends"]-doc["fees"]-doc["funding"]
        if not doc["equity"] == doc["deposits"]+earned == cash+incoming+owed+value-liabilities:
            raise ArithmeticError(f"The {name} book does not balance on {day}. Nothing is shown")
        return doc


MONEY = ("cash", "incoming", "liabilities", "settled", "unsettled", "owed", "market", "provisional", "equity", "if_worthless", "deposits", "realised", "unrealised", "dividends", "fees", "funding")


def question(d):
    """One unexplained move in plain words."""
    what = f"{d['security']} became {' and '.join(d['now']) or 'cash'} and" if d["into"] else f"{d['security']} was bought for cash and" if d["kind"] == "takeover" else f"{d['security']} with its spin-off" if d["kind"] == "spin" else d["security"]
    return f"{what} went from {float(d['before']):,.2f} to {float(d['after']):,.2f} on {d['day']} ({float(d['move']):+.1%})"+(f". That is close to a {d['hint']}" if d["hint"] else "")


def account(books):
    """The sum of the strategy books. Cash is never moved between them."""
    total = {k: sum((b[k] for b in books.values()), Fraction(0)) for k in MONEY}
    return dict(total, complete=all(b["complete"] for b in books.values()))


def exposure(books, labels):
    """Money in each group over account equity, and separately over each strategy's own equity.

    `labels` maps a security to its company or sector. A missing label is its own group.
    """
    whole, money, own = account(books)["equity"], {}, {}
    if whole <= 0:
        raise ValueError("Exposure needs positive account equity")
    for name, b in books.items():
        for s, h in b["holdings"].items():
            group = labels.get(s) or f"Unknown · {s}"
            money[group] = money.get(group, 0)+h["value"]
            own.setdefault(name, {})[group] = own.get(name, {}).get(group, 0)+h["value"]
    return dict(of_account={g: v/whole for g, v in money.items()},
                of_strategy={n: {g: v/books[n]["equity"] for g, v in groups.items()} for n, groups in own.items() if books[n]["equity"] > 0})


def add(log, event):
    """Add one event at the end and recalculate everything. An order's outcome is fixed here and never changes later."""
    event = dict(event)
    if event.get("kind") == "order":
        if event.setdefault("outcome", None) is not None:
            raise ValueError("The ledger decides whether an order fits")
        later = [e["id"] for e in log if e["kind"] == "order" and e["strategy"] == event["strategy"] and _place(e) > _place(event) and "replaces" not in event]
        if later:
            raise ValueError(f"Order {event['id']} was decided before {later[0]}. Record orders in the order they were decided")
    new = [*log, event]
    Calculation(new)
    return new


def seal(log):
    """The record with a checksum, for saving."""
    body = json.dumps(log, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return dict(schema="aegis.book.v1", log=json.loads(body), digest=sha256(body.encode()).hexdigest())


def unseal(doc):
    if set(doc) != {"schema", "log", "digest"} or doc["schema"] != "aegis.book.v1" or seal(doc["log"])["digest"] != doc["digest"]:
        raise ValueError("The book record is damaged or edited. Nothing is shown")
    if any(e["kind"] == "order" and e["outcome"] is None for e in doc["log"]):
        raise ValueError("An order has no outcome. Nothing is shown")
    Calculation(doc["log"])
    return doc["log"]


def example():
    """The first four acceptance tests in BOOK_DESIGN.md, then a payment."""
    base = lambda n, kind, day, **more: dict(id=f"E{n}", kind=kind, day=day, recorded=day, evidence="invented", **more)
    log = []
    for e in (base(1, "open", "2025-03-03", strategy="demo", reuse_proceeds=False), base(2, "deposit", "2025-03-03", strategy="demo", amount=1_000_000),
              base(3, "order", "2025-03-03", strategy="demo", security="X", side="buy", shares=[50, 1], price=100_000_000, fee=100, decided="2025-03-03T09:00-05:00", settles="2025-03-04"),
              base(4, "price", "2025-03-03", security="X", price=100_000_000), base(5, "price", "2025-03-04", security="X", price=104_000_000),
              base(6, "order", "2025-03-05", strategy="demo", security="X", side="sell", shares=[20, 1], price=104_000_000, fee=100, decided="2025-03-05T09:00-05:00", settles="2025-03-06"),
              base(7, "price", "2025-03-05", security="X", price=104_000_000), base(8, "dividend", "2025-03-06", security="X", each=1_000_000),
              base(9, "price", "2025-03-06", security="X", price=103_000_000), base(10, "split", "2025-03-07", security="X", ratio=[2, 1]),
              base(11, "price", "2025-03-07", security="X", price=51_500_000), base(12, "payment", "2025-03-10", of="E8", each=1_000_000),
              base(13, "price", "2025-03-10", security="X", price=51_500_000)):
        log = add(log, e)
    return log


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--demo", action="store_true", required=True, help="One invented week. Offline")
    parser.parse_args(argv)
    rows = [("Day", "Settled", "Unsettled", "Owed", "Shares", "Equity", "Realised", "Unrealised", "Dividends", "Fees")]
    for day, books in Calculation(example()).days.items():
        b = books["demo"]
        rows.append((day, *(f"{float(b[k]):,.2f}" for k in ("settled", "unsettled", "owed", "market", "equity", "realised", "unrealised", "dividends", "fees"))))
    print("INVENTED BOOK · USD · offline\n")
    aligned(rows)
    print("\nEvery line balances exactly in two separate calculations. A dividend is owed first and becomes cash when it is paid.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
