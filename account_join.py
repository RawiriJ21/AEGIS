"""Two calculations of one account, compared evening by evening. Invented USD only. It reads, and repairs nothing.

The saved account (paper_account.py) is the record. one_account.py calculates apart from it, and so does `rebuild` here from the movements alone.
Equal totals are not enough: two mistakes can cancel. So every field is compared, and the first that differs is named. See ACCOUNT_JOIN.md.
"""
import argparse
from dataclasses import dataclass
from datetime import date, datetime
from fractions import Fraction as F
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import adaptive_risk as risk
import capital_recovery as cr
import capital_scan as cs
import capital_use as cu
from cost_parts import PARTS, split
import one_account as oa
import paper_account as pa
import sessions
from study_output import aligned

FIELDS = ("events", "shares", *PARTS, "funding", "cash", "settling", "owed", "nav")      # In this order. The cause usually comes before what it changes.
UNIT = oa.UNIT


@dataclass(frozen=True)
class Evening:
    """One close as one side sees it. Shares are {"core AAPL": n, "swing AAPL": n}, so two share classes and two strategies never blur."""
    session: date
    through: date                                            # The last price that is in it.
    shares: dict
    events: tuple                                            # (("AAPL", "dividend"), ...) that reached a holding today.
    spread: F
    slippage: F
    commission: F
    funding: F
    cash: F                                                  # Settled.
    settling: F                                              # Sold today.
    owed: F                                                  # Dividends, deals and parts of a share.
    nav: F
    questions: tuple = ()                                    # What nobody can answer yet. The figures are then only a guide.
    complete: bool = True                                    # Does it list every holding? If not, an absent one is no sale.


# The three sides

def saved(folder):
    """The evenings of a practice account, from its file alone. Nothing is calculated again except the split of each fee."""
    records = pa.Store(folder).read()
    settings = records[0]["event"]["settings"]
    policy, times = risk.revised(settings["profile"], carry_close=True, minimum=F(settings["minimum"]), commission=settings["commission"]), settings["costs"]
    known, exits, held, out = [], {}, set(), []
    for r in records[1:]:
        e = r["event"]
        if e["kind"] == "facts":
            known += [f for f in e["facts"] if f["kind"] in cr.EVENTS]
            continue
        if e["kind"] == "missed":
            continue
        w, day = e["worlds"][0], date.fromisoformat(e["session"])
        questions = [f"{key}: {why}" for key, why in w["unknown"]]+([f"{len(e['worlds'])} possible histories"] if len(e["worlds"]) > 1 else [])
        exits.update({x["key"]: x for x in w["exits"]})
        for key in {h["key"] for h in w["held"]} | set(w["voided"]):
            exits.pop(key, None)                             # A later fact showed that it is still held, or was never bought.
        fees, parts = F(w["fees"]), dict.fromkeys(PARTS, F(0))
        for fee in [*(F(h["fee"]) for h in w["held"]), *(F(x[k]) for x in exits.values() for k in ("buy_fee", "sell_fee"))]:
            for k, x in _parts(policy, fee, times).items():
                parts[k] += x
        if sum(parts.values()) != fees:
            questions.append("the saved exits do not explain the saved costs")
        newest = {}
        for f in sorted(known, key=lambda f: datetime.fromisoformat(f["available"])):
            if date.fromisoformat(f["session"]) == day:
                newest[f["security"], f["kind"]] = f["value"]
        now = {h["security"] for h in w["held"]}
        reached = tuple(sorted(k for k, v in newest.items() if v != ["withdrawn"] and k[0] in held))
        shares = {"swing "+h["security"]: F(h["shares"]) for h in w["held"]}
        out.append(Evening(day, day, shares, reached, **parts, funding=F(0), cash=F(w["cash"]), settling=F(w["settling"]), owed=sum((F(x[2]) for x in w["owed"]), F(0)), nav=F(w["nav"]), questions=tuple(questions)))
        held = now
    return out


def _parts(policy, fee, times):
    """A fee as its parts. Without a minimum they are always in the same proportion."""
    if policy.minimum:
        raise ValueError("With a minimum commission the parts of a fee need the value of each leg")
    one = split(policy, 1, times)
    whole = sum(one.values())
    return {k: fee*x/whole if whole else F(0) for k, x in one.items()}


def independent(x, policy, times=1):
    """The evenings of one_account.py, as it calculated them itself."""
    reached = {}
    for day, name, kind, *_ in x["notes"]:
        reached.setdefault(day, set()).add((name, kind.removeprefix("swing ")))
    out = []
    for e in x["evenings"]:
        shares = {"core "+k: F(q, UNIT) for k, q in e["core"].items()}
        for name, q in e["swing"]:
            shares["swing "+name] = shares.get("swing "+name, F(0))+q
        out.append(Evening(e["session"], e["session"], shares, tuple(sorted(reached.get(e["session"], ()))), **_parts(policy, e["fees"], times), funding=F(0), cash=e["cash"], settling=e["settling"], owed=e["owed"], nav=e["nav"]))
    return out


def rebuild(fills, events, price, days, policy, *, times=1, capital=10000, interest=()):
    """The evenings again from purchases, sales and events. It sees no plan, no signal and no result of either account.

    fills = [(day, "core" or "swing", share, signed shares, price, anything)] · price(share, day) = (opening, close) in USD, or None · interest = [(day, USD)]
    A cost in a fill is not read. It is worked out from the value, so a wrong one shows as a difference.
    """
    cash, settling, owed, own, costs, paid, out = F(capital), F(0), [], {}, dict.fromkeys(PARTS, F(0)), F(0), []

    fills, events, days, interest = map(tuple, (fills, events, days, interest))      # Each is read more than once below.
    if list(days) != sorted(set(days)) or not set(days) <= sessions.DAY_SET:
        raise ValueError("The evenings must be US sessions in order, each once")
    if len({d for d, _ in interest}) != len(interest) or any(type(x) not in (F, int) or x < 0 for _, x in interest):
        raise ValueError("Supply one nonnegative funding total per day")
    lost = sorted({d for d in (*(d for d, _ in interest), *(f[0] for f in fills)) if days and d <= days[-1]}-set(days))
    if lost:
        raise ValueError(f"Money moved on {lost[0]}, which is none of these evenings")
    skipped = [e for e in events if days and days[0] < e.day < days[-1] and e.day not in days]      # Before the first evening nothing was held.
    if skipped:
        raise ValueError(f"{skipped[0].name} has an event on {skipped[0].day}, which is none of these evenings")
    named = {(e.day, e.name) for e in events}
    if len(named) != len(events) or any((e.day, e.into) in named for e in events):      # The rule of one_account.py. Their order would decide the result.
        raise ValueError("Two events for one share on one day")

    def opening_price(name, day):
        quote = price(name, day)
        if not quote or quote[0] is None or quote[0] <= 0:
            raise ValueError(f"{name} on {day} needs an opening price to settle")
        return quote[0]

    def cost(value):
        each = split(policy, value, times)
        for k, x in each.items():
            costs[k] += x
        return sum(each.values())
    for n, day in enumerate(days):
        cash, settling = cash+settling+sum((x for d, x in owed if d <= day), F(0)), F(0)
        owed, reached, before = [(d, x) for d, x in owed if d > day], set(), dict(own)
        for e in (e for e in events if e.day == day):
            for part in ("core", "swing"):
                q = before.get((part, e.name), F(0))
                if not q:
                    continue
                reached.add((e.name, e.kind))
                if e.money and e.pays <= day:
                    cash += q*e.money
                elif e.money:
                    owed.append((e.pays, q*e.money))
                if e.kind == "dividend":
                    continue
                own[part, e.name] -= q
                if e.ratio:
                    into, count = e.into or e.name, q*e.ratio
                    if part == "swing" and e.kind == "merger":
                        opening = opening_price(into, day)
                        settling += count*opening-cost(count*opening)
                        continue
                    grain = 1 if part == "swing" else UNIT
                    whole = F(int(count*grain), grain)
                    own[part, into] = own.get((part, into), F(0))+whole
                    if count != whole:
                        owed.append((day, (count-whole)*opening_price(into, day)))      # What came due today was paid above, so this arrives at the next session.
        for _, part, name, count, at, *_ in (f for f in fills if f[0] == day):
            value = -count*at-cost(abs(count)*at)
            if part == "swing" and count < 0:
                settling += value                            # Sold during the day. It buys nothing before tomorrow.
            else:
                cash += value
            own[part, name] = own.get((part, name), F(0))+count
        for d, x in interest:
            if d == day:
                cash, paid = cash-x, paid+x
        own = {k: q for k, q in own.items() if q}
        marks = {name: price(name, day) for name in sorted({name for _, name in own})}
        lost = [name for name, pair in marks.items() if not pair or pair[1] is None or pair[1] <= 0]
        stock = sum((q*marks[name][1] for (_, name), q in own.items() if name not in lost), F(0))
        owes = sum((x for _, x in owed), F(0))
        out.append(Evening(day, day, {" ".join(k): q for k, q in own.items()}, tuple(sorted(reached)), **costs, funding=paid, cash=cash, settling=settling, owed=owes, nav=cash+settling+owes+stock, questions=tuple(f"{k} has no close" for k in lost)))
    return out


# The comparison

def differences(a, b):
    """[(field, a, b)] in the order of FIELDS. An absent holding is `not stated` where a side does not list all."""
    out = []
    for field in FIELDS:
        x, y = getattr(a, field), getattr(b, field)
        if field != "shares":
            out += [(field, x, y)] if x != y else []
            continue
        for k in sorted(set(x) | set(y)):
            p, q = (s.get(k, F(0) if side.complete else None) for s, side in ((x, a), (y, b)))
            if p != q:
                out.append(("shares of "+k, *("not stated" if v is None else v for v in (p, q))))
    return out


def compare(ours, theirs, *, start=None, through=None):
    """One line for each evening of either side. {session, state, first, all, totals_agree, questions}

    Supply both dates from the expected calendar to catch a missing first or
    last session on both sides. Without bounds only the observed span is known.

    agrees        every field is the same
    differs       at least one is not, also when the totals are equal
    open          one side has a question. What differs is listed, and nothing is confirmed
    not compared  one side has no such evening, or its prices end on another day
    """
    ours, theirs = tuple(ours), tuple(theirs)
    left, right, out = {e.session: e for e in ours}, {e.session: e for e in theirs}, []
    if len(left) != len(ours) or len(right) != len(theirs):
        raise ValueError("Two records of one evening")
    known = {*left, *right}
    if not known <= sessions.DAY_SET:
        raise ValueError("Account records must be regular US sessions")
    if start is None and through is None:
        if not known:
            return []
        start, through = min(known), max(known)
    if start not in sessions.DAY_SET or through not in sessions.DAY_SET or start > through:
        raise ValueError("Supply a first and last regular session in order")
    if any(day < start or day > through for day in known):
        raise ValueError("An account record is outside the requested comparison")
    for day in sessions.DAYS[sessions.DAYS.index(start):sessions.DAYS.index(through)+1]:
        a, b = left.get(day), right.get(day)
        if a is None or b is None or a.through != day or b.through != day:
            why = "neither side has this evening" if a is b is None else "only one side has this evening" if a is None or b is None else f"prices through {a.through} and {b.through}, expected {day}"
            out.append(dict(session=day, state="not compared", first=("through", a and a.through, b and b.through), all=[], totals_agree=False, questions=(why,)))
            continue
        found, asked = differences(a, b), (*a.questions, *b.questions)
        if a.complete is not True or b.complete is not True:
            asked += ("At least one list of holdings is incomplete",)
        state = "open" if asked or any("not stated" in d for d in found) else "differs" if found else "agrees"
        out.append(dict(session=day, state=state, first=found[0] if found else None, all=found, totals_agree=a.nav == b.nav, questions=asked))
    return out


def verdict(rows):
    """(state, first line that is not `agrees`). One open or differing evening is enough, and an empty comparison confirms nothing."""
    rows = tuple(rows)
    if not rows:
        return "not compared", None
    order = ("differs", "not compared", "open")
    if any(r["state"] not in (*order, "agrees") for r in rows):
        raise ValueError("Unknown comparison state")
    worst = next((s for s in order if any(r["state"] == s for r in rows)), "agrees")
    return worst, next((r for r in rows if r["state"] == worst), None) if worst != "agrees" else None


# The account of both strategies on disk

def pack(e):
    return json.loads(pa.encode(dict(kind="evening", **{k: getattr(e, k) for k in Evening.__dataclass_fields__})))


def unpack(d):
    exact = {k: F(d[k]) for k in (*PARTS, "funding", "cash", "settling", "owed", "nav")}
    return Evening(date.fromisoformat(d["session"]), date.fromisoformat(d["through"]), {k: F(q) for k, q in d["shares"].items()}, tuple(map(tuple, d["events"])), **exact, questions=tuple(d["questions"]), complete=d["complete"])


class Joint:
    """The evenings of core and swing together, in the same kind of file as the practice account: chained lines with a receipt each. Nothing is changed or removed.

    It is a record, not an account that decides. one_account.py still calculates every evening from its inputs. `inputs` = a digest of those, so another market cannot go on in this file.
    """
    def __init__(self, folder, inputs):
        self.store = pa.Store(folder)
        records, start = self.store.read(), dict(kind="start", what="core and swing together", inputs=inputs, orders_enabled=False)
        if not records:
            records = [self.store.append(start, 0)]
        if records[0]["event"] != start:
            raise ValueError("This file belongs to another account or other inputs")
        self.evenings, self.count, self.tip = [unpack(r["event"]) for r in records[1:]], len(records), records[-1]["digest"]

    def keep(self, evenings):
        """Save what is not saved yet. What is saved must be exactly what the calculation gives again, or nothing is written."""
        evenings = tuple(evenings)
        for a, b in zip(self.evenings, evenings):
            if a != b:
                found = differences(a, b)
                raise ValueError(f"The calculation no longer gives the saved evening of {a.session}"+(f": {found[0][0]}" if found else ""))
        if len(evenings) < len(self.evenings):
            raise ValueError("The calculation ends before the saved evenings do")
        # Preflight the whole extension before the first append. A real interruption
        # between valid records still uses the existing receipt/recovery protocol.
        if not evenings:
            return
        first = evenings[0].session
        if first not in sessions.DAY_SET:
            raise ValueError("The first evening must be a regular session")
        offset = sessions.DAYS.index(first)
        if tuple(e.session for e in evenings) != sessions.DAYS[offset:offset+len(evenings)]:
            raise ValueError("Every session needs its own record, in order")
        pending = []
        for e in evenings[len(self.evenings):]:
            event = pack(e)
            if unpack(event) != e:
                raise ValueError("An evening cannot be stored exactly")
            pending.append(event)
        for event in pending:
            record = self.store.append(event, self.count, self.tip)
            self.evenings.append(unpack(record["event"]))
            self.count, self.tip = self.count+1, record["digest"]


# Reports

def price_of(core, tape, dates):
    """price(share, day) from the inputs of one_account.run."""
    at = {d: j for j, d in enumerate(dates)}
    funds = {(b.security, d.day): (b.opening, b.close) for d in tape.days for b in d.bars}

    def price(name, day):
        if name in core:
            row = core[name][at[day]]
            return row and (F(row[1], 100), F(row[4], 100))
        return funds.get((name, day))
    return price


def pair(folder, days=30, seed=3, market="neutral"):
    """(saved evenings, independent evenings) of the swing account on one invented market."""
    bars = cs.generated(days, seed, settle=True, market=market)
    pa.rehearse(folder, days, market, seed=seed)
    policy = risk.revised("balanced", carry_close=True)
    tape = cu.signals(bars, cu.raw(bars, days))[0]
    x = oa.run(tape, {}, None, tuple(d.day for d in tape.days), policy, oa.Plan(0))
    return saved(folder), independent(x, policy)[:days], (x, tape, policy)


def show(value):
    return f"{float(value):,.6g}" if isinstance(value, (int, F)) else str(value)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--demo", action="store_true", required=True, help="Thirty invented evenings of both calculations, then two mistakes that cancel")
    parser.parse_args(argv)
    with TemporaryDirectory() as folder:
        ours, theirs, _ = pair(Path(folder)/"account")
    rows = compare(ours, theirs)
    print(f"AEGIS · two calculations of one account · INVENTED PRICES · {len(rows)} evenings · no orders\n")
    print(f"Saved account and one_account.py: {verdict(rows)[0]} on {sum(r['state'] == 'agrees' for r in rows)} of {len(rows)} evenings, "
          f"{sum(bool(e.shares) for e in ours)} of them with a holding\n\nThe same with a dollar moved from cash to money owed on the last evening. The total is still right:\n")
    e = ours[-1]
    wrong = [*ours[:-1], Evening(**{**{k: getattr(e, k) for k in Evening.__dataclass_fields__}, "cash": e.cash-1, "owed": e.owed+1})]
    state, first = verdict(compare(wrong, theirs))
    aligned([("Evening", "State", "Totals agree", "First difference", "Saved", "Calculated"), (first["session"], state, "yes" if first["totals_agree"] else "no", first["first"][0], *map(show, first["first"][1:]))])
    return 0


if __name__ == "__main__":
    sys.exit(main())
