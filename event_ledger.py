"""The money of an account with splits, dividends, mergers and delistings, calculated a second time. Invented USD only, no orders.

It follows each purchase alone and keeps its prices in the shares of the day of purchase, where the account changes every plan into new shares.
It takes the purchases and the facts, and nothing that the account calculated from them. See COMPANY_EVENTS.md.
PYTHONPATH=. python3.13 -B event_ledger.py --accounts 60
"""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from datetime import date, datetime, time, timedelta, timezone
from fractions import Fraction as F
from random import Random
import sys

import capital_scan as cs
import sessions

LEG = F(5, 10_000)                                           # Half of 4 bp spread and 3 bp slippage.
DAYS = sessions.DAYS
following = lambda day: DAYS[DAYS.index(day)+1]


def follow(buy, prices, events, last, costs, ends):
    """One purchase to its end or to the close of `last`: ([(earned on, usable from, money, what)], result or None, shares left at the end).

    buy = dict(key, name, day, shares, stop, target, hold). ends = {setup: "stop" or "target"} where a day touched both.
    """
    name, day, n = buy["name"], buy["day"], buy["shares"]
    first = F(prices[name, day][0], 100)
    flows = [(day, day, -n*first*(1+LEG*costs), "bought")]
    ratio, dropped, i = F(1), F(0), DAYS.index(day)          # Shares of today for one of the first day, and dividends for one of those.
    while DAYS[i] <= last:
        today, age = DAYS[i], i-DAYS.index(day)+1
        kind, value = events.get((name, today), (None, None)) if age > 1 else (None, None)
        price = prices.get((name, today))
        done = lambda what: (flows, sum(x[2] for x in flows), what)
        if kind == "dividend":
            each = F(value[0], 1_000_000)
            dropped += each*ratio
            flows.append((today, max(date.fromisoformat(value[1]), following(today)) if value[1] else date.max, n*each, "dividend"))
        elif kind == "split":
            ratio *= F(*value)
            exact = n*F(*value)
            n = exact.__floor__()
            if exact != n:
                flows.append((today, following(today), (exact-n)*F(price[0], 100), "part of a share"))
            if not n:
                return *done("no share left")[:2], 0
        elif kind in ("merger", "delisting"):
            paid = n*F(value[0], 1_000_000)
            when = value[-1]
            if paid:
                flows.append((today, max(date.fromisoformat(when), following(today)) if when else date.max, paid, kind))
            if kind == "merger" and value[1]:
                worth = n*F(value[2], value[3])*F(prices[value[1], today][0], 100)
                flows.append((today, following(today), worth*(1-LEG*costs), "other share sold"))
            return *done(kind)[:2], 0
        if price is not None:                                # Without a price it was halted, and nothing can be sold.
            o, h, l, c = (F(x, 100)*ratio for x in price[:4])
            stop, target = max(buy["stop"]-dropped, F(1, 1_000_000)*ratio), buy["target"]
            at = (o if o <= stop else target if o >= target else (stop if ends[buy["key"]] == "stop" else target) if l <= stop and h >= target
                  else stop if l <= stop else target if h >= target else c if age >= buy["hold"] else None)
            if at is not None:
                flows.append((today, following(today), n*at/ratio*(1-LEG*costs), "sold"))
                return *done("sold")[:2], 0
        i += 1
    return flows, None, n


def ledger(buys, prices, events, first, last, *, capital=10_000, costs=1, ends=None):
    """{session: (usable money, sold today, still owed, all together)} at every close, and {setup: result} for what has ended."""
    books, results = {}, {}
    each = [(b, *follow(b, prices, events, last, costs, ends or {})) for b in buys]
    for b, _, result, _ in each:
        if result is not None:
            results[b["key"]] = result
    for day in DAYS[DAYS.index(first):DAYS.index(last)+1]:
        usable, sold, owed, stock = F(capital), F(0), F(0), F(0)
        for b, flows, *_ in each:
            if b["day"] > day:
                continue
            for earned, free, money, what in flows:
                if earned <= day:
                    if free <= day:
                        usable += money
                    elif what in ("sold", "other share sold"):
                        sold += money
                    else:
                        owed += money
            _, over, left = follow(b, prices, events, day, costs, ends or {})
            if over is None:
                at = day
                while (b["name"], at) not in prices:
                    at = DAYS[DAYS.index(at)-1]
                k = F(1)
                for (n, d), (kind, value) in events.items():
                    if n == b["name"] and kind == "split" and at < d <= day:
                        k *= F(*value)
                stock += left*F(prices[b["name"], at][3], 100)/k
        books[day] = usable, sold, owed, usable+sold+owed+stock
    return books, results


def eventful(days, seed):
    """(prices, events) of ten invented shares where splits, dividends, mergers and delistings really move the prices. {(share, session): ...}"""
    r, bars, start = Random(f"events/{seed}"), cs.generated(days, seed, settle=True), DAYS.index(cs.FIRST)
    prices = {(k, date.fromisoformat(row[0])): row[1:] for k, rows in bars.items() for row in rows}
    ahead, events, ended = DAYS[start+2:start+days+cs.HOLD], {}, {}
    names = [k for k in cs.NAMES if k != "SPY"]
    r.shuffle(names)
    final = names[:3]                                        # These three end. The others go on, so that a merger finds a partner with a price.
    for k in names:
        for day in sorted(r.sample(ahead, 5)):
            if k in final and day == max(ahead[-20:]):
                continue
            kind = r.choice(("split", "dividend", "dividend"))
            later = [d for d in DAYS[start-219:start+days+cs.HOLD] if d >= day]
            if kind == "split":
                new, old = r.choice(((2, 1), (3, 1), (3, 2), (1, 5), (1, 40), (7, 5)))
                if prices[k, day][0]*old/new < 200:
                    continue
                events[k, day] = "split", (new, old)
                for d in later:
                    o, h, l, c, v = prices[k, d]
                    prices[k, d] = [*(max(1, round(x*old/new)) for x in (o, h, l, c)), max(1, round(v*new/old))]
            else:
                cents = r.choice((1, 20, 75, max(1, prices[k, day][0]//20)))
                if min(prices[k, d][2] for d in later) <= 4*cents:
                    continue
                pay = r.choice(("", str(day), str(DAYS[DAYS.index(day)+r.randrange(1, 12)])))
                events[k, day] = "dividend", (cents*10_000+r.randrange(0, 10_000, 100), pay)
                for d in later:
                    prices[k, d] = [*(x-cents for x in prices[k, d][:4]), prices[k, d][4]]
    for k in final:
        day = r.choice(ahead[3:])
        close, pay = prices[k, DAYS[DAYS.index(day)-1]][3], str(DAYS[DAYS.index(day)+r.randrange(0, 9)])
        other = r.choice([x for x in names[3:] if (x, day) not in events])
        fair = lambda part: max(1, round(1000*part*r.uniform(0.9, 1.2)*close/prices[other, day][0]))        # New shares for 1,000 old ones, near the value of the share.
        events[k, day] = r.choice((("merger", (close*r.randrange(9000, 12000), "", 0, 0, pay)), ("merger", (0, other, fair(1), 1000, "")), ("merger", (close*5000, other, fair(0.5), 1000, pay)),
                                   ("delisting", (0, "")), ("delisting", (close*1000, pay))))
        for key in [x for x in prices if x[0] == k and x[1] >= day]:
            del prices[key]
        for key in [x for x in events if x[0] == k and x[1] > day]:
            del events[key]
    return prices, events


def facts(prices, events, names=cs.NAMES, notice=2):
    """The same as dated evidence. Events are announced `notice` sessions before."""
    import capital_recovery as cr
    noon = lambda day: datetime.combine(day, time(12), timezone.utc)
    return ([cr.Fact("bar", k, d, tuple(v), "invented", sessions.close(d)+sessions.BUFFER) for (k, d), v in prices.items()]
            + [cr.Fact(kind, k, d, value, "invented notice", noon(DAYS[DAYS.index(d)-notice])+timedelta(hours=11)) for (k, d), (kind, value) in events.items()]
            + [cr.Fact("identity", k, DAYS[DAYS.index(cs.FIRST)-219], ("fixture-"+k, g), "invented roster", noon(DAYS[DAYS.index(cs.FIRST)-219])) for k, g in zip(cs.NAMES, cs.GROUPS) if k in names])


def offers(prices, day, r):
    """A plan for every share that still trades, around its close. Not a strategy: it only has to buy often."""
    rows = []
    for k in cs.NAMES:
        if (k, day) not in prices:
            rows.append(dict(security=k, action="filtered", reasons=["not traded"]))
            continue
        c, gap = F(prices[k, day][3], 100), F(r.randrange(2, 9), 100)
        rows.append(dict(security=k, action="enter", reasons=[], side="long", key=f"{k}-{day}", decided=sessions.close(day)+sessions.BUFFER+timedelta(minutes=5), hold=5, score=80, regime="mixed",
                         low=c*F(97, 100), high=c*F(103, 100), stop=c*(F(97, 100)-gap), target=c*(F(103, 100)+gap)))
    return "mixed", rows


def run(seed, days=40, costs=1, *, late=None, prices=None, events=None):
    """An account that lives through an invented market with events. (account, prices, events)"""
    import capital_recovery as cr
    if prices is None:
        prices, events = eventful(days, seed)
    known, r, a = sorted(late(facts(prices, events)) if late else facts(prices, events), key=lambda f: f.available), Random(f"offers/{seed}"), cr.Account(costs=costs, mode="agree")
    start = DAYS.index(cs.FIRST)
    for n in range(days):
        day = DAYS[start+n]
        now = cr.decided_at(day)
        if new := [f for f in known if f.available <= now and (a.moment is None or f.available > a.moment)]:
            a.learn(new)
        a.evening(day, offers(prices, day, r))
    return a, prices, events


def compare(a, prices, events, costs=1):
    """Every difference between the account and this calculation, for each possible history. Empty when they agree to the last fraction."""
    evenings, out = [e for e in a.events if e["kind"] == "evening"], []
    buys = [dict(key=s.key, name=s.security, day=d, shares=q, stop=s.stop, target=s.target, hold=s.hold) for d, found in a.fills.items() for s, q in found]
    first, last = evenings[0]["session"], evenings[-1]["session"]
    for w in evenings[-1]["worlds"]:
        books, results = ledger(buys, prices, events, first, last, costs=costs, ends=dict(w.choices))
        mine = (w.cash, w.settling, sum((x[2] for x in w.owed), F(0)), w.nav)
        out += [("money", last, mine, books[last])] if mine != books[last] else []
        theirs = {o["key"]: o["net"] for o in w.outcomes}
        out += [("result", k, theirs.get(k), results.get(k)) for k in theirs.keys() | results.keys() if theirs.get(k) != results.get(k)]
        for e in evenings:                                   # Earlier evenings, where they had only one history.
            if len(e["worlds"]) == 1 and not e["worlds"][0].unknown:
                x = e["worlds"][0]
                seen = (x.cash, x.settling, sum((y[2] for y in x.owed), F(0)), x.nav)
                out += [("evening", e["session"], seen, books[e["session"]])] if seen != books[e["session"]] else []
    return out


def job(seed):
    a, prices, events = run(seed, costs=1+seed % 2)
    held = Counter()
    evenings = [e for e in a.events if e["kind"] == "evening"]
    for w in evenings[-1]["worlds"][:1]:
        held.update(o["reason"] for o in w.outcomes)
        held["with income beside the price"] += sum("income" in o for o in w.outcomes)
    return len(compare(a, prices, events, 1+seed % 2)), len(evenings), held, Counter(o["status"] for e in evenings for o in e["openings"]), Counter(k for k, _ in events.values())


def delayed(sessions_late):
    """The same facts, but every event arrives only that many sessions after its own day."""
    import capital_recovery as cr
    return lambda facts: [cr.Fact(f.kind, f.security, f.session, f.value, f.source, cr.decided_at(cr.after(f.session, sessions_late))-timedelta(hours=1)) if f.kind in cr.EVENTS else f for f in facts]


def price_of_waiting(job):
    """One account with every event known in time, and again with every event late: what was not bought, and what was bought in its place."""
    seed, n = job
    ends = []
    for late in (None, delayed(n)):
        a, *_ = run(seed, late=late)
        evenings = [e for e in a.events if e["kind"] == "evening"]
        ends.append(({o["key"]: o["net"] for o in evenings[-1]["worlds"][0].outcomes}, sum(o["status"] == "entered" for e in evenings for o in e["openings"]), evenings))
    (on_time, bought, _), (waited, fewer, evenings) = ends
    gone = [x for k, x in on_time.items() if k not in waited]
    new = [x for k, x in waited.items() if k not in on_time]
    whole = sum(waited.values())-sum(on_time.values())
    return [*map(float, (-sum(x for x in gone if x < 0), sum(x for x in gone if x > 0), sum(new), whole-sum(new)+sum(gone), whole)), sum(bool(e["doubts"]) for e in evenings), len(evenings), bought, fewer]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--accounts", type=int, choices=range(1, 1001), default=60, metavar="1-1000")
    parser.add_argument("--late", type=int, choices=(1, 2, 3, 5), help="Instead measure what it costs when every event becomes known only so many sessions later")
    given = parser.parse_args(argv)
    if given.late:
        with ProcessPoolExecutor(6) as pool:
            rows = list(pool.map(price_of_waiting, [(s, given.late) for s in range(given.accounts)]))
        avoided, missed, new, other, whole, stopped, nights, bought, fewer = map(sum, zip(*rows))
        k, mean = len(rows), whole/len(rows)
        error = (sum((x[4]-mean)**2 for x in rows)/max(1, k-1)/k)**0.5
        print(f"AEGIS · every event known {given.late} sessions late · {k} accounts of 10,000 invented USD, 40 evenings\n\nEvenings without new purchases: {stopped} of {nights}\nPurchases: {fewer} instead of {bought}\n"
              f"USD for each account: losses avoided {avoided/k:.2f}, profits missed {missed/k:.2f}, bought instead {new/k:+.2f}, same purchases {other/k:+.2f}, together {mean:+.2f} ± {error:.2f}")
        return 0
    n, wrong, nights, ends, at, kinds = given.accounts, 0, 0, Counter(), Counter(), Counter()
    with ProcessPoolExecutor(6) as pool:
        for bad, evenings, held, status, found in pool.map(job, range(n)):
            wrong, nights = wrong+bad, nights+evenings
            ends, at, kinds = ends+held, at+status, kinds+found
    show = lambda c: ", ".join(f"{k} {v}" for k, v in c.most_common())
    print(f"AEGIS · two calculations of accounts with company events · invented prices, no orders\n\n{n} accounts, {nights} evenings. Events: {show(kinds)}\nOpenings: {show(at)}\nPositions ended: {show(ends)}\n\n{'NO DIFFERENCE' if not wrong else f'{wrong} DIFFERENCES'}")
    return int(bool(wrong))


if __name__ == "__main__":
    sys.exit(main())
