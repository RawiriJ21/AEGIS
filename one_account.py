"""One account for momentum, swing trades and cash. Invented prices and money only. It changes no rule of either part.

The core owns the strongest fifth of the shares in equal parts and is set again every month. Swing trades use what is left. See ONE_ACCOUNT.md.
PYTHONPATH=. python3.13 -B one_account.py --demo
PYTHONPATH=. python3.13 -B one_account.py --compare 8
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from datetime import date
from fractions import Fraction as F
from math import exp
from random import Random
from statistics import fmean
import sys

import adaptive_risk as risk
import capital_scan as cs
import capital_use as cu
import risk_rehearsal as rr
import sessions
from steady_brake import votes

VERSION = "generated.one-account.v1"
SWING = tuple(k for k in cs.NAMES if k not in ("IWM", "QQQ", "SPY"))
POOL = tuple(sorted((*SWING, *(f"C{n:03}" for n in range(1, 94)))))      # A hundred shares. The swing part watches seven of them and three funds.
PICKS = 20                                                   # The same fifth as 100 of 500.
WARM = 300                                                   # Sessions before the first one of the account.
UNIT = 1_000_000                                             # The core buys millionths of a share.
WORLDS = {"rising": "An ordinary rising market", "long fall": "A year that loses 3% a month, in the middle", "crash": "Down 30% in a month, and back within four"}


@dataclass(frozen=True)
class Budget:
    """Thena's proposal for the whole account, T90. Not approved, and off unless a plan names it. It limits what is bought and sells nothing by itself."""
    stress: int = 800                                        # bp of the account that may be lost, costs included, if everything falls by 20%.
    breach: str = "reset"                                    # At the monthly trades. "reset" sets the core to what fits. "hold" never makes it smaller than it is because of the budget.
    fall: int | None = None                                  # bp below the highest close from which nothing is increased. None: no such rule.

    def __post_init__(self):
        if type(self.stress) is not int or not 0 < self.stress <= 10000 or self.breach not in ("reset", "hold") or self.fall is not None and (type(self.fall) is not int or not 0 < self.fall < 10000):
            raise ValueError("A budget needs whole basis points and a known answer to a breach")


@dataclass(frozen=True)
class Plan:
    """What Rawiri chooses. `core` is the part of the account that momentum may use, in whole percent."""
    core: int
    swing: bool = True
    pause: str = "swing"                                     # Whose losses stop new swing trades: those of the swing trades, or of the whole account.
    brake: object = None                                     # None, or a function from monthly market returns to the part of `core` that is used.
    costs: int = 1
    budget: Budget | None = None

    def __post_init__(self):
        if type(self.core) is not int or not 0 <= self.core <= 100 or type(self.swing) is not bool or self.pause not in ("swing", "whole") or self.costs not in (1, 2) or type(self.budget) not in (Budget, type(None)):
            raise ValueError("Use a core of 0 to 100% and a known pause")


@dataclass(frozen=True)
class Event:
    """Something that happens to a share at the opening of `day`, for whoever held it the evening before, in either part. All are known in time.

    split: `ratio` new shares for one old. dividend: `money` a share. merger: `money` a share and `ratio` shares of `into`. delisting: `money` a share, also if that is nothing.
    """
    day: date
    name: str
    kind: str
    money: F = F(0)
    pays: date | None = None                                 # Until then the money is owed. It counts and cannot be spent.
    ratio: F = F(0)
    into: str = ""

    def __post_init__(self):
        if (type(self.day) is not date or (self.pays is not None and type(self.pays) is not date)
                or any(type(x) not in (F, int) or x < 0 for x in (self.money, self.ratio))):
            raise ValueError("Require dated, nonnegative exact event terms")
        fits = {"split": self.ratio > 0 and self.ratio != 1 and not self.money and not self.into, "dividend": self.money > 0 and not self.ratio and not self.into,
                "merger": (self.money > 0 or self.ratio > 0) and bool(self.ratio) == bool(self.into) and self.into != self.name, "delisting": self.money >= 0 and not self.ratio and not self.into}
        if not fits.get(self.kind) or bool(self.money) != (self.pays is not None) or self.pays and self.pays < self.day:
            raise ValueError("Unclear event for "+self.name)


# Invented prices

def world(name, seed, count):
    """(swing bars, {core share: rows}, rows of the market fund, dates). `count` decisions, with warm-up before and five sessions after them."""
    rr.require(name in WORLDS and 21 <= count <= 900, "Unknown world or horizon")
    start = sessions.DAYS.index(cs.FIRST)
    dates = sessions.DAYS[start-WARM:start+count+cs.HOLD]
    rng, market, middle = Random(f"one/{name}/{seed}"), [], WARM+count//3
    for i in range(len(dates)):
        drift = 0.0004
        if name == "long fall" and middle <= i < middle+252:
            drift = -0.00145
        if name == "crash":
            drift = -0.017 if middle <= i < middle+21 else 0.0045 if middle+21 <= i < middle+105 else drift
        market.append(drift+rng.gauss(0, 0.009))
    bars = {}
    for k in dict.fromkeys((*cs.NAMES, *POOL)):
        r, own, rows = Random(f"one/{name}/{seed}/{k}"), 0.0, []
        price, fund = r.randrange(4000, 16000), k in ("IWM", "QQQ", "SPY")
        for day, m in zip(dates, market, strict=True):
            if r.random() < 1/250 and not fund:
                own = r.gauss(0, 0.0008)                     # A share keeps its own direction for about a year. This is why momentum can earn something here. It is invented.
            opening = max(500, round(price*exp(r.gauss(0, 0.005))))
            close = max(500, round(opening*exp(m+own+r.gauss(0, 0.002 if fund else 0.013))))
            high, low = round(max(opening, close)*exp(abs(r.gauss(0, 0.005)))), round(min(opening, close)*exp(-abs(r.gauss(0, 0.005))))
            rows.append([str(day), opening, high, low, close, int(3_000_000*exp(r.gauss(0, 0.5)))])
            price = close
        bars[k] = rows
    return {k: bars[k][WARM-219:] for k in cs.NAMES}, {k: bars[k] for k in POOL}, bars["SPY"], dates


def happen(units, today, opens):
    """The core after the events of one opening. (units, [(day, money owed)], money of parts of a millionth, notes)"""
    units, owed, parts, notes = dict(units), [], F(0), []
    rr.require(len({e.name for e in today}) == len(today) and not {e.into for e in today} & {e.name for e in today}, "Two events for one share on one day")

    def turn(name, count):                                   # Whole millionths stay. What is less is sold at the opening.
        nonlocal parts
        rr.require(opens(name) is not None, "No price for "+name)
        whole = int(count)
        units[name] = units.get(name, 0)+whole
        parts += (count-whole)*F(opens(name), 100*UNIT)

    for e in today:
        rr.require((opens(e.name) is None) == (e.kind in ("merger", "delisting")), "A share that is gone has a price, or the other way round: "+e.name)
        q = units.get(e.name, 0)
        if not q:
            continue
        if e.money:
            owed.append((e.pays, F(q, UNIT)*e.money))
        if e.kind != "dividend":
            del units[e.name]
        if e.ratio:
            turn(e.into or e.name, q*e.ratio)
        notes.append((e.day, e.name, e.kind, F(q, UNIT), F(q, UNIT)*e.money))
    rr.require(all(opens(k) is not None for k in units), "A held share has no price and no event")
    return units, owed, parts, notes


def reframed(s, e):
    """A swing plan in the shares of the day of the event, or None if the event ends it. A dividend lowers zone and stop and leaves the target, as in COMPANY_EVENTS.md of #123."""
    if e.kind == "split":
        return replace(s, low=s.low/e.ratio, high=s.high/e.ratio, stop=s.stop/e.ratio, target=s.target/e.ratio)
    if e.kind == "dividend":
        return replace(s, low=s.low-e.money, high=s.high-e.money, stop=s.stop-e.money)


def turned(lot, extra, e, price, fee):
    """One swing position after its event: (position or None, extra result while it is open, [(day, money owed)], USD from sales at this opening, fee, final result or None).

    `price` = opening of the share that is received, or of the share itself. Merger shares are sold at once, since the plan was made for another company.
    """
    s, q, entry, cost, first = lot
    owed = [(e.pays, q*e.money)] if e.money else []
    if e.kind == "dividend":
        s = reframed(s, e)
        return (replace(s, stop=max(s.stop, F(1, 10**6))), q, entry, cost, first), extra+q*e.money, owed, F(0), F(0), None
    if e.kind == "split":
        total, entry = q*e.ratio, entry/e.ratio
        whole = int(total)
        part = (total-whole)*price                           # No broker keeps a part of a share. It is sold at this opening.
        extra += part-(total-whole)*entry
        return ((reframed(s, e), whole, entry, cost, first), extra, owed, part, F(0), None) if whole else (None, F(0), owed, part, F(0), extra-cost)
    got = q*e.ratio*price if e.into else F(0)
    out = fee(got)
    return None, F(0), owed, got-out, out, q*e.money+got-out-q*entry-cost+extra


def complete(tape, core, dates, events, *, both=False):
    """The tape with a flat bar for shares that are gone, for the engine's own check only. Nobody can hold or plan them then."""
    names, gone = {a.security for a in tape.assets}, {e.name: e.day for e in events if e.kind in ("merger", "delisting")}
    at, touched, last, days = {d: j for j, d in enumerate(dates)}, names & {n for e in events for n in (e.name, e.into)}, {}, []
    if both:
        touched.update(names.intersection(core))
    for d in tape.days:
        here = {b.security: b for b in d.bars}
        left = {k for k in names if k in gone and d.day >= gone[k]}
        rr.require(not left & here.keys() and not any(s.security in left for s in d.signals), "A share that is gone has a price or a plan")
        for k in touched-left:
            row = core[k][at[d.day]]
            bar = here.get(k)
            rr.require(bar and row and (bar.opening, bar.high, bar.low, bar.close) == tuple(F(v, 100) for v in row[1:5]),
                       f"Both parts must see the same prices of {k} on {d.day}")
        rr.require(left <= last.keys(), "Gone before the first day")
        last.update(here)
        days.append(replace(d, bars=d.bars+tuple(last[k] for k in sorted(left))))
    return replace(tape, days=tuple(days))


# The two parts decide on their own

def month_end(dates, i):
    """True if session i is the last of its month. The calendar is known in advance."""
    following = sessions.DAYS[sessions.DAYS.index(dates[i])+1]
    return following.month != dates[i].month


def picks(prices, i, dates=None, events=()):
    """The strongest fifth after the close of session i: growth from 252 to 21 sessions ago. Ties by name. Splits and dividends in between are no loss."""
    growth = {k: F(rows[i-21][4], rows[i-252][4]) for k, rows in prices.items() if rows[i] and rows[i-252]}
    at = {d: j for j, d in enumerate(dates or ())}
    for e in events:
        j = at[e.day]
        if e.name in growth and i-252 < j <= i-21:
            if e.kind == "split":
                growth[e.name] *= e.ratio
            elif e.kind == "dividend":
                before = F(prices[e.name][j-1][4], 100)
                rr.require(before > e.money, "Dividend adjustment needs a positive remaining price")
                growth[e.name] *= before/(before-e.money)
    rr.require(len(growth) >= PICKS, "Too few shares to choose from")
    return tuple(sorted(growth, key=lambda k: (-growth[k], k))[:PICKS])


def part(plan, market, dates, i):
    """Part of the account for the core from the next opening on. A brake sees whole months that are over, and nothing else."""
    if plan.brake is None:
        return F(plan.core, 100)
    ends = [market[j][4] for j in range(i+1) if month_end(dates, j)]
    share = plan.brake([b/a-1 for a, b in zip(ends, ends[1:])]+[0.0])[-1]
    rr.require(0 <= share <= 1, "A brake can only lower the core")
    return F(plan.core, 100)*F(round(share*10**6), 10**6)


def settle(held, cash, worth, share, chosen, opens, fee, *, ceilings=None):
    """{share: units} after the monthly trades at the opening. Equal targets after costs. Leave any amount above an issuer ceiling in cash."""
    value = lambda k, q: F(q*opens[k], 100*UNIT)

    def after(part):
        new = {k: int(F(part, 10000)*100*UNIT//opens[k]) for k in chosen} if part else {}
        if ceilings:
            for k in new.keys() & ceilings.keys():
                new[k] = min(new[k], ceilings[k])
        moved = [(k, new.get(k, 0)-held.get(k, 0)) for k in sorted(held.keys() | new.keys())]
        fees = sum((fee(value(k, abs(n))) for k, n in moved), F(0))
        left = cash-sum((value(k, n) for k, n in moved), F(0))-fees
        return new, moved, fees, left

    low, high = 0, int(worth*share*10000/PICKS)+1
    while high-low > 1:
        mid = (low+high)//2
        new, _, fees, left = after(mid)
        good = left >= 0 and sum((value(k, n) for k, n in new.items()), F(0)) <= share*(worth-fees)
        low, high = (mid, high) if good else (low, mid)
    return after(low)


def stressed(policy, held, pending=0):
    """What a fall of 20% in everything costs, in USD: the loss, selling the rest at doubled costs, and buying first what is only planned. The measure of the swing limit."""
    every = F(held)+pending
    return every/5+policy.fee(every*F(4, 5), 2)+policy.fee(F(pending), 2)


def spare(policy, plan, equity, core, lots):
    """USD of new purchases for which the budget still has room beside the core and every swing position, each counted once."""
    used = stressed(policy, core)+sum((stressed(policy, *((0, x.mark*x.quantity) if x.pending else (x.mark*x.quantity, 0))) for x in lots), F(0))
    return max(F(0), equity*plan.budget.stress*risk.BP-used)/stressed(policy, 0, 1)


def allowed(policy, plan, share, equity, worth, core, lots, below):
    """The part of the account that the core may have after its monthly trades. Swing positions that exist count first."""
    now, fits = core/worth, spare(policy, plan, equity, F(0), lots)/worth      # As if all of the core were bought anew, which counts its costs a little too high.
    if below:
        fits = min(fits, now)
    return min(share, max(fits, now) if plan.budget.breach == "hold" else fits)


def validate_series(core, market, dates, events):
    """Generated universe with one continuous listing per security until a documented exit."""
    at = {day: i for i, day in enumerate(dates)}
    removed, seen = {}, set()
    for e in events:
        rr.require(e.day in at and e.name in core and (not e.into or e.into in core), "Event outside the prices")
        rr.require((e.day, e.name) not in seen, "Two events for one share on one day")
        seen.add((e.day, e.name))
        if e.kind in ("merger", "delisting"):
            rr.require(e.name not in removed, "Repeated removal")
            removed[e.name] = at[e.day]
    for e in events:
        rr.require(not e.into or (e.day, e.into) not in seen, "Two events for one share on one day")
        rr.require(at[e.day] <= removed.get(e.name, len(dates)), "Event after removal")
        rr.require(at[e.day] < removed.get(e.into, len(dates)), "No price for "+e.into)
    expected = list(map(str, dates))
    def check(name, rows):
        rr.require(len(rows) == len(dates), "Incomplete series")
        end = removed.get(name, len(dates))
        for i, (r, day) in enumerate(zip(rows, expected)):
            if i >= end:
                rr.require(r is None, "A share that is gone has a price")
            else:
                rr.require(r is not None, "A share has no price and no event")
                rr.require(len(r) == 6 and r[0] == day and all(type(x) is int and x > 0 for x in r[1:5]),
                           "Expected positive opens and closes on the correct sessions")
    for name, rows in core.items():
        check(name, rows)
    if market is not None:
        check(None, market)


def run(tape, core, market, dates, policy, plan, capital=10000, events=()):
    """The account, day by day. {navs, core, swing, fees, fills, trades, ...}. `levels` is what the loss pause watches. With a core of 0 it is the swing account of capital_use.py."""
    rr.require(policy.method == "fixed", "Only the fixed size rule")
    rr.require(plan.budget is None or not policy.minimum, "The budget needs costs in proportion to the money")
    events = tuple(events)
    shift = dates.index(tape.days[0].day)                    # Session i of the tape is session i+shift of the core.
    if plan.core or events:
        rr.require(shift + 59 >= 252 and list(dates[shift:]) == [d.day for d in tape.days],
                   "The core and swing calendars must agree")
        start = sessions.DAYS.index(dates[0])
        rr.require(list(dates) == list(sessions.DAYS[start:start+len(dates)]), "Core calendar gap")
        validate_series(core, market if plan.brake is not None else None, dates, events)
    if events or (plan.core and plan.swing):
        tape = complete(tape, core, dates, events, both=bool(plan.core and plan.swing))
    assets, bars = rr.validate(tape)
    # The simulated swing roster is the only source of issuer evidence.
    # The generated core outside that roster has one security per issuer.
    assets = {k: replace(a, issuer=risk.canonical(a.issuer), sector=risk.canonical(a.sector))
              for k, a in assets.items()}
    sectors = {}
    for a in assets.values():
        rr.require(sectors.setdefault(a.issuer, a.sector) == a.sector, "Conflicting sectors for one issuer")
    issuers = {k: a.issuer for k, a in assets.items()}
    fee = lambda x: policy.fee(x, plan.costs)
    circuit, cash = risk.Circuit.start(capital), F(capital)
    units, chosen, share, held, waiting = {}, None, F(0), {}, []
    last, paid, realised, spent, before, stopping = F(capital), F(0), F(0), F(0), F(0), 0
    navs, levels, fills, trades, use, joint, shares = [F(capital)], [F(capital)], [], {}, [], [], []
    extra = {}                                               # {open swing position: what it earned beside its price}
    peak, below, blocked, cut, strain, evenings = F(capital), False, [], [], [], []
    owed, notes, by_day = [], [], {}
    for e in events:
        rr.require(e.day in dates and e.name in core, "Event outside the prices")
        by_day.setdefault(e.day, []).append(e)
    if plan.core:
        chosen, share = picks(core, shift+59, dates, events), part(plan, market, dates, shift+59)
        rr.require(month_end(dates, shift+59), "The account begins after a month-end")
    for i in range(60, len(tape.days)):
        day, today, now = tape.days[i].day, bars[i], {k: core[k][shift+i] for k in (core if plan.core else ())}
        stock = lambda field: sum((F(q*now[k][field], 100*UNIT) for k, q in units.items()), F(0))
        lots = lambda field: tuple(risk.Lot(assets[s.security].issuer, assets[s.security].sector, q, getattr(today[s.security], field), s.stop) for s, q, *_ in held.values())
        open_result = lambda field: realised+sum((q*(getattr(today[s.security], field)-entry)-cost+extra.get(s.key, 0) for s, q, entry, cost, _ in held.values()), F(0))
        cash += sum((v for d, v in owed if d <= day), F(0))
        owed = [(d, v) for d, v in owed if d > day]
        small, more, pieces = F(0), [], F(0)
        if plan.core:
            units, more, small, told = happen(units, by_day.get(day, ()), lambda k: now[k] and now[k][1])
            notes, pieces = notes+told, small
        for e in by_day.get(day, ()):
            for key in [k for k, v in held.items() if v[0].security == e.name]:
                q = held[key][1]
                lot, extra[key], pay, got, out, final = turned(held[key], extra.get(key, F(0)), e, F(core[e.into or e.name][shift+i][1], 100) if e.ratio else None, fee)
                more, small, spent, pieces = more+pay, small+got, spent+out, pieces+(got if e.kind == "split" else 0)
                notes.append((day, e.name, "swing "+e.kind, F(q), q*e.money))
                held[key] = lot
                if lot is None:
                    trades[key], realised = (q, final), realised+final
                    del held[key], extra[key]
            waiting = [(reframed(s, e) if s.security == e.name else s, v, int(limit*e.ratio) if s.security == e.name and e.kind == "split" else limit) for s, v, limit in waiting]
            waiting = [w for w in waiting if w[0] is not None and w[0].stop > 0]
        cash += sum((v for d, v in more if d <= day), F(0))
        owed += [(d, v) for d, v in more if d > day]
        due = sum((v for _, v in owed), F(0))+small
        opening = lots("opening")
        worth = cash+due+stock(1)+sum((x.mark*x.quantity for x in opening), F(0))
        grown = lambda result: F(round(circuit.close*(1+(result-before)/last)*10**9), 10**9)
        level = grown(open_result("opening")) if plan.pause == "swing" else worth
        circuit = circuit.mark(policy, day, "open", level)
        if plan.budget and plan.budget.fall:                 # Last evening or at this opening. It ends by itself when the account is back.
            below = min(last, worth) <= peak*(1-plan.budget.fall*risk.BP)
        blocked.append(below)
        if chosen is not None:                               # The core goes first. It is the part with evidence.
            if plan.budget:
                fits = allowed(policy, plan, share, min(last, worth), worth, stock(1), opening, below)
                cut, share = cut+[(day, share, fits)], fits
            # Existing swing lots are still held at this opening, even if a stop is hit later today.
            limits, groups, occupied = {}, {}, {}
            for lot in opening:
                occupied[lot.issuer] = occupied.get(lot.issuer, 0)+lot.quantity*lot.mark
            for k in chosen:
                if now[k] and k in issuers:
                    groups.setdefault(issuers[k], []).append(k)
            for issuer, names in groups.items():
                if issuer not in occupied and len(names) == 1:
                    continue
                available = min(last, worth)*policy.caps[2]*risk.BP - occupied.get(issuer, 0)
                # Equal-dollar targets share the remaining room. No class
                # gets priority by ticker, price, or position in the roster.
                per_name = max(F(0), available)/len(names)
                for k in names:
                    limits[k] = int(per_name*100*UNIT//now[k][1])
            units, moved, fees, cash = settle(units, cash, worth, share, [k for k in chosen if now[k]],
                                             {k: v[1] for k, v in now.items() if v}, fee, ceilings=limits)
            units = {k: q for k, q in units.items() if q}
            fills += [(day, "core", k, F(n, UNIT), F(now[k][1], 100), fee(F(abs(n)*now[k][1], 100*UNIT))) for k, n in moved if n]
            paid, chosen = paid+fees, None
        equity, budget, book = min(last, worth), cash, opening
        stopped = circuit.reasons() or any(x.mark <= x.stop for x in opening)
        for s, volume, limit in waiting:
            price, who = today[s.security].opening, assets[s.security]
            q = 0
            if limit and s.low <= price <= s.high and not stopped and not below:
                most = min(limit, room(policy, equity, units, now, 1, s.security, price, issuers=issuers))
                if plan.budget:
                    most = min(most, int(spare(policy, plan, equity, stock(1), book)//price))
                q = cu.largest(policy, equity, budget, book, s, who.issuer, who.sector, volume, price, price, frozenset(), most)[0]
            if limit:
                book += (risk.Lot(who.issuer, who.sector, limit, s.high, s.stop, True),)
            if q:
                cost = fee(q*price)
                cash, spent = cash-q*price-cost, spent+cost
                held[s.key] = s, q, price, cost, i
                fills.append((day, "swing", s.security, F(q), price, cost))
        rr.require(cash >= 0, "Money that is not there was spent")
        full = stock(1)+sum((q*today[s.security].opening for s, q, *_ in held.values()), F(0))
        use.append(full/worth)
        joint.append(full/5/worth)
        strain.append(stressed(policy, full)/worth)
        sold = F(0)
        for key, (s, q, entry, cost, first) in list(held.items()):
            end = rr.exit_at(s, today[s.security], i-first+1, policy.ambiguity)
            if end:
                out = fee(q*end[0])
                sold, spent = sold+q*end[0]-out, spent+out
                trades[key] = q, q*(end[0]-entry)-cost-out+extra.pop(key, F(0))
                realised += trades[key][1]
                fills.append((day, "swing", s.security, F(-q), end[0], out))
                del held[key]
        closing = lots("close")
        nav = cash+due+sold+stock(4)+sum((x.mark*x.quantity for x in closing), F(0))
        rr.require(nav > 0, "Nothing left")
        result = open_result("close")
        level = grown(result) if plan.pause == "swing" else nav
        hits = level <= circuit.close*(1-policy.caps[4]*risk.BP) or level <= circuit.week*(1-policy.caps[5]*risk.BP)
        circuit = circuit.mark(policy, day, "close", level)
        following = sessions.DAYS[sessions.DAYS.index(day)+1]
        paused = bool(circuit.locked or circuit.weekly and following.isocalendar()[:2] == day.isocalendar()[:2] or policy.carry_close and hits)
        stopping += paused
        navs.append(nav)
        levels.append(level)
        # The evening as it is, for account_join.py: a part of a share is owed until tomorrow, and a sale has not settled.
        evenings.append(dict(session=day, cash=cash, settling=sold+small-pieces, owed=sum((v for _, v in owed), F(0))+pieces, core=dict(units), swing=[(s.security, q) for s, q, *_ in held.values()], fees=paid+spent, nav=nav))
        last, before, cash, peak = nav, result, cash+sold+small, max(peak, nav)
        shares.append(dict(units))
        waiting, book = [], closing
        for s in sorted(tape.days[i].signals if plan.swing else (), key=lambda s: (s.decided, s.security, s.key)):
            who, q, volume = assets[s.security], 0, rr.trailing(bars, i, assets[s.security], s, ()).volume
            if not paused and not any(x.mark <= x.stop for x in book) and not any(x.issuer == who.issuer for x in book):
                most = room(policy, nav, units, now, 4, s.security, s.high, issuers=issuers)
                if plan.budget:
                    most = min(most, int(spare(policy, plan, nav, stock(4), book)//s.high))
                q = cu.largest(policy, nav, cash, book, s, who.issuer, who.sector, volume, s.high, s.low, frozenset(), most)[0]
            waiting.append((s, volume, q))
            if q:
                book += (risk.Lot(who.issuer, who.sector, q, s.high, s.stop, True),)
        if plan.core and i+1 < len(tape.days) and month_end(dates, shift+i):
            chosen, share = picks(core, shift+i, dates, events), part(plan, market, dates, shift+i)
    swing = realised+sum((q*(getattr(bars[-1][s.security], "close")-entry)-cost+extra.get(s.key, 0) for s, q, entry, cost, _ in held.values()), F(0))
    return dict(navs=navs, levels=levels, days=[d.day for d in tape.days[60:]], fills=fills, trades=trades, swing=swing, core=navs[-1]-capital-swing, fees=paid+spent, use=use, joint=joint, units=shares, cash=cash, owed=owed, notes=notes, paused=stopping, locked=circuit.locked, blocked=blocked, cut=cut, strain=strain, evenings=evenings)


def room(policy, equity, units, now, field, name, price, *, issuers=None):
    """Whole shares that a swing trade may buy, since both parts together hold at most the company limit."""
    already = sum((F(q*now[k][field], 100*UNIT) for k, q in units.items()
                   if k == name or (issuers and name in issuers and issuers.get(k) == issuers[name])), F(0))
    return max(0, int((policy.caps[2]*risk.BP*equity-already)//price)) if already else 10**9


# Reports

def summary(x):
    navs = [float(v) for v in x["navs"]]
    peak, fall = navs[0], 0.0
    for v in navs:
        peak = max(peak, v)
        fall = max(fall, 1-v/peak)
    span = len(navs)-1
    return dict(year=(navs[-1]/navs[0])**(252/span)-1, worst=fall, use=fmean(map(float, x["use"])), core=float(x["core"])/navs[0], swing=float(x["swing"])/navs[0], fees=float(x["fees"])/navs[0], trades=len(x["trades"]),
                joint=max(map(float, x["joint"])), paused=x["paused"]/span, end=navs[-1]/navs[0]-1)


def prepare(name, seed, count):
    bars, core, market, dates = world(name, seed, count)
    return cu.signals(bars, cu.raw(bars, count))[0], core, market, dates


CHOICES = {
    "Swing alone": Plan(0),
    "Momentum 50%": Plan(50), "Momentum 70%": Plan(70), "Momentum 100%": Plan(100),
    "50% with brake": Plan(50, brake=votes), "70% with brake": Plan(70, brake=votes), "100% with brake": Plan(100, brake=votes),
    "70%, no swing": Plan(70, swing=False), "70%, pause by all": Plan(70, pause="whole"),
}


def one(job):
    name, seed, count = job
    data, policy = prepare(name, seed, count), risk.revised("balanced", carry_close=True)
    return name, {k: summary(run(*data, policy, plan)) for k, plan in CHOICES.items()}


def compare(seeds, count, first=0):
    found = {}
    with ProcessPoolExecutor(8) as pool:
        for name, x in pool.map(one, [(w, s, count) for w in WORLDS for s in range(first, first+seeds)]):
            found.setdefault(name, []).append(x)
    print(f"AEGIS · one account · {VERSION} · {seeds} invented markets of {count} sessions for each world, seeds from {first}\nInvented prices, in which momentum was given something to earn. The profits say nothing about real ones. Only the differences between the rows do.")
    for name, rows in found.items():
        print(f"\n{name} · {WORLDS[name]}\n{'':20}{'a year':>9}{'worst fall':>12}{'deepest':>9}{'in shares':>11}{'core':>9}{'swing':>8}{'fees':>7}{'trades':>8}{'paused':>8}{'if all fall 20%':>17}")
        for k in CHOICES:
            mean = lambda f: fmean(x[k][f] for x in rows)
            print(f"{k:20}{mean('year')*100:+8.1f}%{mean('worst')*100:11.1f}%{max(x[k]['worst'] for x in rows)*100:8.1f}%{mean('use')*100:10.1f}%{mean('core')*100:+8.1f}%{mean('swing')*100:+7.2f}%{mean('fees')*100:6.2f}%{mean('trades'):8.1f}{mean('paused')*100:7.1f}%{-mean('joint')*100:16.1f}%")
        for a, b, text in (("Momentum 70%", "70% with brake", "The brake at 70%"), ("70%, no swing", "Momentum 70%", "Swing beside 70%"), ("Momentum 70%", "70%, pause by all", "Pause by the whole account")):
            gap = [x[b]["end"]-x[a]["end"] for x in rows]
            print(f"  {text}: losses avoided {fmean(max(0, g) for g in gap)*100:.2f}, profits missed {fmean(max(0, -g) for g in gap)*100:.2f} points of the starting money")
    return found


def demo():
    data, policy, plan = prepare("rising", 1, 260), risk.revised("balanced", carry_close=True), Plan(70, brake=votes)
    x, start = run(*data, policy, plan), 10000
    s = summary(x)
    print(f"AEGIS · one account · {VERSION} · an invented year\nInvented shares and money. No order, no broker, no real price.\n")
    print(f"Chosen part for momentum  {plan.core}%, with the steadier brake\nStarting money            USD {start:>10,.2f}\nMomentum earned           USD {float(x['core']):>+10,.2f}\nSwing trades earned       USD {float(x['swing']):>+10,.2f}   {s['trades']} closed\nAccount at the end        USD {float(x['navs'][-1]):>10,.2f}   costs of USD {float(x['fees']):,.2f} are already taken off")
    print(f"Worst fall                {s['worst']*100:.1f}%\nIn shares, on average     {s['use']*100:.0f}%\nCash at the end           USD {float(x['cash']):>10,.2f}\n\nLast five movements")
    for day, who, name, count, price, cost in x["fills"][-5:]:
        print(f"  {day}  {who:6} {'bought' if count > 0 else 'sold':7}{name:6}{abs(float(count)):10.3f} at USD {float(price):8.2f}")
    return x


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--demo", action="store_true", help="One invented year")
    parser.add_argument("--compare", type=int, choices=range(1, 65), metavar="1-64", help="Invented markets for each world")
    parser.add_argument("--sessions", type=int, default=756, choices=range(63, 901), metavar="63-900")
    parser.add_argument("--first", type=int, default=0, help="First seed")
    args = parser.parse_args(argv)
    if args.compare:
        compare(args.compare, args.sessions, args.first)
    else:
        demo()
    return 0


if __name__ == "__main__":
    sys.exit(main())
