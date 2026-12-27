"""Invented years of paper trading where everything goes wrong at once, checked by a separate bookkeeper. No real company, price or event.

  paper_year.py 1 2 3        one year for each number. Prints what happened, and stops at the first difference

The bookkeeper reads the invented market itself, never AEGIS's records or calculations. It must find the same ranking, the same holdings and the
same value for every book, and it must agree when there are too few prices. A simulated person settles records the way PAPER_RULES.md asks.
"""
from collections import Counter
from contextlib import redirect_stdout
from datetime import date, datetime, time, timedelta, timezone
from fractions import Fraction as F
from io import StringIO
import json
from pathlib import Path
import random
from statistics import median
import sys
from tempfile import TemporaryDirectory

from aegis import NY
import corporate_actions as ca
import feeds
import forward_paper as v1
from paper_fakes import Market, Notices
from paper_journal import Journal
import paper_rules as rules
import paper_run as run
from sessions import DAYS, volume_final

AT = {d: i for i, d in enumerate(DAYS)}
BEGIN, END = AT[date(2026, 1, 2)], AT[date(2028, 1, 14)]
COUNT, NEAR = 545, 2e-7  # Companies, and the largest difference allowed. Every payout is rounded to USD 0.000001 a share.


class Crash(BaseException):
    """The program stops in the middle of a request, as in a power cut."""


class Company:
    def __init__(self, n, rnd, first=None):
        self.n, self.key, self.name, self.first, self.gone, self.end = n, f"CIK-{9_000_000+n}-COMMON", f"Invented C{n:04}", first, None, None
        self.names, self.events, self.halted = [(date.min, Market.symbol(n))], [], set()
        p, drift, busy, self.base, self.volume = rnd.uniform(12, 90), rnd.gauss(0.0003, 0.0012), 10**rnd.uniform(5.3, 7), {}, {}
        for d in DAYS[BEGIN:END]:
            p = self.base[d] = max(p*(1+drift+rnd.gauss(0, 0.012)), 7.0)
            self.volume[d] = int(busy*rnd.uniform(.6, 1.5))

    def symbol(self, day):
        return [name for since, name in self.names if since <= day][-1]

    def trades(self, day):
        return (self.first is None or day >= self.first) and (self.gone is None or day < self.gone) and day not in self.halted

    def price(self, day, until=None, kinds=("split", "dividend", "spin")):
        """The open of one listed share. With `until`, restated for later events of these kinds, as an adjusted price is."""
        p = self.base[day]
        for e in self.events:
            if e["day"] <= day or until and day < e["day"] <= until and e["kind"] in kinds:
                p *= float(e["part"])
        return p

    def scale(self, day, price):
        """Make the share cost this much just before `day`."""
        k = price/self.base[DAYS[AT[day]-1]]
        self.base = {d: max(p*k, 5.5) for d, p in self.base.items()}


class World:
    """The market and its price provider. Symbols mean what Alpaca documents: the company that used one on the `names` day, or else the text alone."""
    def __init__(self, rnd):
        self.rnd, self.today, self.fail = rnd, None, lambda: None
        self.companies = [Company(n, rnd) for n in range(COUNT)]
        self.funds = set(range(4))

    def find(self, symbol, day):
        return next((c for c in self.companies if c.symbol(day) == symbol and (c.gone is None or day < c.gone)), None)

    def listed(self, day):
        return [c for c in self.companies if (c.first is None or c.first <= day) and (c.gone is None or day < c.gone)]

    def __call__(self, request, symbols, token):
        self.fail()
        half, bars = len(symbols)//2 or 1, {}
        for s in symbols[half:] if token else symbols[:half]:
            owner = self.find(s, request.names or self.today)
            for d in DAYS[AT[request.first]:AT[request.last]+1]:
                c = owner or self.find(s, d)
                if c and c.trades(d):
                    p = round(c.price(d) if request.adjustment == "raw" else c.price(d, self.today, ("split",) if request.adjustment == "split" else ("split", "dividend", "spin")), 6)
                    bars.setdefault(s, []).append(dict(t=datetime.combine(d, time(), NY).isoformat(), o=p, h=round(1.01*p, 6), l=p, c=round(1.01*p, 6), v=c.volume[d]))
        return json.dumps(dict(bars=bars, next_page_token=None if token or len(symbols) == 1 else "more")).encode()

    def files(self, day):
        """The Nasdaq files, the SEC types, the SEC company list, and a note with the first trading day of each new company."""
        on, fund = self.listed(day), lambda c: c.n in self.funds
        end = f"File Creation Time: {day:%m%d%Y}22:01|||||||\n"
        lines = [(c.symbol(day), c.name+(" Fund" if fund(c) else " Common Stock"), "Y" if fund(c) else "N") for c in on]
        listing = [("Symbol|Security Name|Market Category|Test Issue|Financial Status|Round Lot Size|ETF|NextShares\n"+"".join(f"{s}|{n}|Q|N|N|100|{e}|N\n" for s, n, e in lines[:300])+end).encode(),
                   ("ACT Symbol|Security Name|Exchange|CQS Symbol|ETF|Round Lot Size|Test Issue|NASDAQ Symbol\n"+"".join(f"{s}|{n}|N|{s}|{e}|100|N|{s}\n" for s, n, e in lines[300:])+end).encode()]
        companies = json.dumps(dict(fields=["cik", "name", "ticker", "exchange"], data=[[9_000_000+c.n, c.name, c.symbol(day), "NYSE"] for c in on])).encode()
        last = [d for d in DAYS if d <= day][-3:]
        types = {c.symbol(day): {d: ("ETF" if fund(c) else "Stock", 1.0) for d in last} for c in on}, last[-1], "0"*64
        notes = {c.symbol(day): dict(kind="common", listed=str(c.first), evidence="invented listing notice", checked=str(day), name=c.name, id=None) for c in on if c.first}
        return listing, types, companies, notes

    def halts(self, day):
        window = v1.schedule(day)["liquid"]
        found = {c.symbol(day): {str(d): dict(kind="full-day halt", source="invented", published=datetime.combine(d, time(17), NY).isoformat())
                                 for d in c.halted if window[0] <= d <= day and (c.first is None or d >= c.first)} for c in self.listed(day)}
        return {s: days for s, days in found.items() if days}

    def ranking(self, day):
        """The top 500 by median dollar volume, by score. Straight from the invented prices."""
        w, found = v1.schedule(day), []
        close = lambda c, d, until=None: round(round(1.01*round(c.price(d, until), 6), 6)*1e6)
        for c in self.listed(day):
            if c.n not in self.funds and not (c.first and c.first > w["start"]) and c.trades(day) and close(c, day) >= 5_000_000:
                found.append((median(F(close(c, d)*c.volume[d] if c.trades(d) else 0) for d in w["liquid"]), c))
        top = [c for _, c in sorted(found, key=lambda x: (-x[0], x[1].key))[:500]]
        return sorted(top, key=lambda c: (-F(close(c, w["end"], day), close(c, w["start"], day)), c.key))


class Year:
    """A world with a plan of events, about half of them in the days around an opening."""
    def __init__(self, seed):
        rnd = self.rnd = random.Random(seed)
        world, self.feed = World(rnd), Notices(page=rnd.choice([7, 40, 1000]))
        self.world, self.count, self.busy = world, Counter(), {}
        self.months = [m for m in rules._months() if v1.schedule(m)["opening"].date() <= DAYS[END-9]]
        self.opens = [v1.schedule(m)["opening"].date() for m in self.months]
        self.paid, self.copies, self.hidden = [], [], []      # (day, company, record), (company, second record of one payout), records that arrive late
        self.deals = []                                        # (company, record, the terms as the company's notice says them)
        self.ends, self.spins = [], []                         # (company, record of its end), (company, record, the event as its notice says it)
        buyers = rnd.sample(world.companies[4:], 40)           # Merger partners and takers of old names, without events of their own.
        rest = [c for c in world.companies[4:] if c not in buyers]
        pool = rnd.sample(rest, len(rest))
        take = lambda n: [pool.pop() for _ in range(n)]
        renamed = take(14)
        for c in renamed:
            d = self.day()
            self.free(c, d)
            self.rename(c, d, f"Z{c.names[0][1][1:]}Q")
        for c in renamed[:5]:                                  # Another company takes the old name, often on the same day.
            d = DAYS[AT[c.names[1][0]]+rnd.choice([0, 0, 1, 2, 9])]
            self.rename(buyers.pop(), d, c.names[0][1])
        pool = rnd.sample(pool+renamed, len(pool)+14)
        for c in take(18):
            self.taken_over(c, None if rnd.random() < .5 else buyers.pop())
        for c in take(9):
            self.spin_off(c)
        splits = take(26)
        for c in splits:
            self.split(c)
        for c in rest:
            if rnd.random() < .45:
                self.dividends(c)
        for x in self.opens:
            for c in rnd.sample(world.companies[4:], rnd.choice([0, 0, 1, 2, 3, 4, 5, 8])):
                first = AT[x]-rnd.choice([0, 0, 3])
                c.halted |= set(DAYS[first:min(first+rnd.choice([1, 1, 1, 2, 30]), END)])
        for m in self.months:                                  # A halt on a day that a score needs stops the ranking for good. See PAPER_RULES.md.
            if not v1.protected(w := v1.schedule(m)):
                for c in world.companies:
                    c.halted -= {w["start"], w["end"]}

    def day(self):
        if self.rnd.random() < .5:
            return DAYS[AT[self.rnd.choice(self.opens[2:])]+self.rnd.randint(-3, 2)]
        return DAYS[self.rnd.randrange(AT[date(2027, 1, 6)], END-15)]

    def free(self, c, d, gap=14):
        fine = all(abs((d-x).days) > gap for x in self.busy.get(c.n, ()))
        if fine:
            self.busy.setdefault(c.n, []).append(d)
        return fine

    def add(self, kind, c, d, **fields):
        """A record under the symbol of the day before, with CUSIPs that belong to the company and not to the symbol."""
        self.count[kind] += 1
        r = self.feed.add(kind, c.symbol(DAYS[AT[d]-1]), str(d), **fields)
        for field in [f for f in r if f.endswith("cusip")]:
            r[field] = f"{c.n:07}00"
        return r

    def rename(self, c, d, name):
        r = self.add("name_change", c, d, new_symbol=name)
        r["id"] = f"{self.rnd.randrange(16**8):08x}{r['id'][8:]}"     # Which record comes first says nothing.
        c.names.append((d, name))

    def rename_picks(self, day, opening, ranked, held, rnd):
        """New picks are renamed between the decision and the open, most often on the opening day itself, and others take their names."""
        busy = {r[f] for _, r in [*self.feed.rows, *((0, r) for _, r in self.hidden)] for f in r if f.endswith("symbol") if max(r.get("ex_date") or "", r.get("effective_date") or "", r["process_date"]) >= str(day-timedelta(days=14))}
        still = lambda c: c.names[-1][0] < day and c.symbol(day) not in busy and not c.first and not c.gone
        new, others = [c for c in ranked if still(c) and not held(c)], [c for c in self.world.companies[4:] if still(c) and c not in ranked]
        for c in rnd.sample(new, min(rnd.choice([0, 1, 2, 3]), len(new))):
            old, d = c.symbol(day), rnd.choice([opening, opening, DAYS[AT[day]+1]])
            self.rename(c, d, Market.symbol(c.n)+"VWXYBCDFGHJK"[len(c.names)])
            if others and rnd.random() < .7:
                self.rename(others.pop(rnd.randrange(len(others))), opening, old)

    def taken_over(self, c, buyer):
        d, rnd = self.day(), self.rnd
        if not self.free(c, d):
            return
        last = c.price(DAYS[AT[d]-1])
        if buyer is None:
            cash = rnd.choice([0, round(last*rnd.uniform(1, 1.3), 6), round(last*rnd.uniform(1, 1.3), 6), round(last*rnd.uniform(1.8, 3), 6)])
            self.ends.append((c, self.add("cash_merger", c, d, rate=cash, currency="USD") if cash else self.add("worthless_removal", c, d)))
            c.gone, c.end = d, (cash, None, None)
            return
        n, m = rnd.randint(1, 5), rnd.choice([1, 1, 1, 2, 3, 7])
        cash = round(last*.2, 6) if m == 1 and rnd.random() < .5 else 0
        buyer.scale(d, (last-cash)*m/n)
        r = self.add("stock_and_cash_merger" if cash else "stock_merger", c, d, acquirer_symbol=buyer.symbol(DAYS[AT[d]-1]), acquirer_rate=n, acquiree_rate=m, **(dict(cash_rate=cash, currency="USD") if cash else {}))
        r["acquirer_cusip"] = f"{buyer.n:07}00"
        c.gone, c.end = d, (cash, buyer, F(n, m))
        self.deals.append((c, r, dict(kind="merger", ex=str(d), ratio=[F(n, m).numerator, F(n, m).denominator], cash=round(cash*1e6), into=buyer.key)))

    def spin_off(self, c):
        d, rnd = self.day(), self.rnd
        if not self.free(c, d):
            return
        n, m, part = rnd.randint(1, 3), rnd.randint(1, 6), rnd.uniform(.08, .3)
        new = Company(len(self.world.companies), rnd, first=DAYS[min(AT[d]+rnd.choice([0, 0, 0, 1, 2, 4, 9, 25, 40]), END-2)])
        worth = c.price(DAYS[AT[d]-1])*part
        m = max(m, int(8*n/worth)+1)                           # A new share costs USD 8 or more, so its price is what the parent lost.
        new.scale(d, worth*m/n)
        if rnd.random() < .3:                                  # Some double or more before we can sell them.
            up, x = DAYS[AT[max(d, new.first)]+rnd.choice([0, 0, 1, 3])], rnd.uniform(2, 4)
            new.base = {t: p*x if t >= up else p for t, p in new.base.items()}
        self.world.companies.append(new)
        r = self.add("spin_off", c, d, new_symbol=new.symbol(d), source_rate=m, new_rate=n)
        r["new_cusip"] = f"{new.n:07}00"
        self.spins.append((c, r, dict(kind="spin", ex=str(d), ratio=[F(n, m).numerator, F(n, m).denominator], cash=0, into=new.key)))
        c.events.append(dict(kind="spin", day=d, part=1-part, new=new, ratio=F(n, m)))

    def split(self, c):
        d, rnd = self.day(), self.rnd
        if not self.free(c, d):
            return
        kind = rnd.choice(["forward_split", "forward_split", "reverse_split", "stock_dividend"])
        x = {"forward_split": rnd.choice([F(2), F(3), F(4), F(3, 2)]), "reverse_split": F(1, rnd.choice([2, 3, 5])), "stock_dividend": F(rnd.choice([103, 105, 110]), 100)}[kind]
        r = self.add(kind, c, d, **(dict(rate=float(x)) if kind == "stock_dividend" else dict(old_rate=x.denominator, new_rate=x.numerator)))
        if kind == "reverse_split":
            r["new_cusip"] = f"{c.n:07}05"
        c.events.append(dict(kind="split", day=d, part=1/x))

    def dividends(self, c):
        rnd, at = self.rnd, AT[date(2027, 1, 6)]+self.rnd.randrange(62)
        days = []
        while at < END-15:
            d = DAYS[at] if rnd.random() < .75 else DAYS[max(AT[rnd.choice(self.opens[1:])]+rnd.randint(-2, 1), AT[date(2027, 1, 6)])]
            at += 62+rnd.randint(-3, 3)
            if not (c.gone and d >= c.gone) and self.free(c, d, 16):
                days.append(d)
        for d in sorted(days):
            c.events.sort(key=lambda e: e["day"])
            before = c.price(DAYS[AT[d]-1])
            cash = max(round(before*rnd.uniform(.002, .012), 4), .01)
            c.events.append(dict(kind="dividend", day=d, part=1-cash/before, cash=cash))
            paid = str(d+timedelta(days=rnd.choice([0, 3, 14, 30, 60])))
            r, luck = self.add("cash_dividend", c, d, rate=cash, process_date=paid, payable_date=paid), rnd.random()
            self.paid.append((d, c, r))
            if luck < .012:                                    # The same payout under a second ID, sometimes dated a few days later.
                self.copies.append((c, d, self.add("cash_dividend", c, d, rate=cash, process_date=paid, ex_date=str(DAYS[AT[d]+rnd.randint(0, 3)]))))
            elif luck < .03:                                   # A record that appears only days later.
                self.feed.drop(r)
                self.hidden.append((datetime.combine(d+timedelta(days=rnd.randint(2, 6)), time(18), NY).astimezone(timezone.utc), r))
        c.events.sort(key=lambda e: e["day"])

    def reveal(self, now):
        self.feed.rows += [("cash_dividend", r) for at, r in self.hidden if at <= now]
        self.hidden = [x for x in self.hidden if x[0] > now]


class Book:
    """Shares and cash of one book, from the invented market alone. Fees are found by putting the answer back in until it stays the same."""
    def __init__(self, count, bp, yearly):
        self.count, self.fee, self.yearly, self.cash, self.value, self.lots, self.last = count, bp/10_000, yearly, 1.0, 1.0, {}, None

    @staticmethod
    def became(c, shares, since, until):
        """What shares of one company held since one day are by another: ({company: shares}, cash)."""
        found, cash = {}, 0.0
        for e in c.events:
            if since < e["day"] <= until and not (c.gone and e["day"] >= c.gone):
                if e["kind"] == "split":
                    shares /= float(e["part"])
                elif e["kind"] == "dividend":
                    cash += shares*e["cash"]
                else:
                    found[e["new"]] = found.get(e["new"], 0)+shares*float(e["ratio"])
        if not (c.gone and since < c.gone <= until):
            return {**found, c: shares}, cash
        each, buyer, ratio = c.end
        if buyer:
            found[buyer] = found.get(buyer, 0)+shares*float(ratio)
        return found, cash+shares*each

    def waiting(self, day):
        """Holdings whose new shares have no price yet. They wait as a whole."""
        return {c for c, (n, since, _) in self.lots.items() for found in [self.became(c, n, since, day)[0]] if set(found) != {c} and not all(x.trades(day) for x in found)}

    def rebalance(self, day, ranked, waiting):
        cash = self.cash-(self.value*self.yearly*(day-self.last).days/365 if self.last else 0)
        have, stuck, picks = {}, {}, ranked[:self.count]
        for c, (n, since, mark) in self.lots.items():
            found, paid = self.became(c, n, since, day)
            if all(x.trades(day) for x in found):
                cash += paid
                for x, k in found.items():
                    have[x] = have.get(x, 0)+k*round(x.price(day), 6)
            else:
                stuck[c] = n, since, mark
        idle, buy = sum(n*mark for n, _, mark in stuck.values()), {c for c in picks if c.trades(day) and c not in stuck and c not in waiting}
        slots, total = self.count-sum(c in stuck for c in picks), sum(have.values())+cash
        each, sold = total/slots, sum(v for c, v in have.items() if c not in buy)
        for _ in range(60):
            each = (total-self.fee*(sold+sum(abs(each-have.get(c, 0)) for c in buy)))/slots
        value = each*slots+idle
        blank = idle/value+sum(c not in buy and c not in stuck for c in picks)/self.count
        return blank, dict(value=value, cash=each*(slots-len(buy)), last=day, lots={**{c: (each/round(c.price(day), 6), day, round(c.price(day), 6)) for c in buy}, **stuck})


def failures(rnd):
    """At most one failure of one try, at a random request."""
    kind, at, sent = rnd.random(), rnd.randint(1, 20), [0]

    def fail():
        sent[0] += 1
        if sent[0] == at and kind < .26:
            raise feeds.FeedError("HTTP 503") if kind < .12 else TimeoutError("timed out") if kind < .2 else Crash
    return fail


def journal_records(journal, feed, settled, new):
    """The corporate action records as the person sees them."""
    return run.actions(journal, feed, list(settled.values()), new)[1]["capture"]["records"]


def expect(fine, *said):
    if not fine:
        raise AssertionError(" · ".join(map(str, said)))


def play(seed, months=11):
    """One invented year. Returns what happened. Any difference with the bookkeeper stops it."""
    year, now, seen = Year(seed), {}, Counter()
    rnd, world, feed, names = year.rnd, year.world, year.feed, random.Random(f"names {seed}")
    books = {f"{name}.{case}": Book(count, *rules.CASES[case]) for name, count in rules.BOOKS.items() for case in rules.CASES}
    settled, corrected, worst = {}, [], 0.0
    held = lambda c: next((b.lots[c][1] for b in books.values() if c in b.lots), None)
    ending = lambda r, c: dict(id=r["id"], of=ca.stamp(r), finding=ca.REPLACE, evidence=f"Invented notice of the company: {c.end[0]:,.2f} a share",
                               event=dict(kind="takeover", ex=str(c.gone), ratio=[0, 1], cash=round(c.end[0]*1e6), into=None))
    note = lambda r, why: dict(id=r["id"], of=ca.stamp(r), finding=ca.LEAVE, evidence=why)
    with TemporaryDirectory() as folder:
        journal, first = Journal(Path(folder).resolve()/"AEGIS", lambda: now["is"]), rnd.choice(year.months[1:3])
        now["is"] = v1.schedule(first)["ready"]-timedelta(days=5)
        journal.start(first)
        for day in year.months[year.months.index(first):][:months]:
            w, world.fail = v1.schedule(day), lambda: None
            opening, (start, stop) = w["opening"].date(), rules.marks_window(w)
            if v1.protected(w):
                now["is"] = w["ready"]
                journal.miss(day, "")
                seen["planned miss"] += 1
                continue
            if rnd.random() < .07:
                now["is"] = w["opening"]+timedelta(hours=1)
                journal.miss(day, "deadline passed")
                seen["missed"] += 1
                continue
            world.today, now["is"] = day, volume_final(day)+(w["opening"]-volume_final(day))*rnd.random()*.95
            year.reveal(now["is"])
            for key in rules.overdue(journal.history(), day):
                journal.review(key, "Still without a price, invented", "Invented notice read today")
                seen["review"] += 1
            listing, types, companies, notes = world.files(day)
            doc, problems = run.stocks(day, listing, types, companies, now["is"], now["is"], notes)
            expect(not problems, day, problems)
            run.decide(journal, doc, world, world.halts(day))
            ranked = world.ranking(day)
            expect([c.key for c in ranked] == [k for k, _ in journal.history()[-1]["ranking"]], day, "the rankings differ")

            year.rename_picks(day, opening, ranked, held, names)
            waiting = set().union(*(b.waiting(opening) for b in books.values()))
            wanted = {name: b.rebalance(opening, ranked, waiting) for name, b in books.items()}
            for c in ranked:
                if not held(c) and c.symbol(day) != c.symbol(opening):
                    seen["bought under a new name"] += 1
                    seen["bought while another took its name"] += world.find(c.symbol(day), opening) is not None
            needed = set(ranked).union(*(b.became(c, n, since, opening)[0] for b in books.values() for c, (n, since, _) in b.lots.items()))
            short = sum(not c.trades(opening) for c in needed) > rules.GAPS or any(blank > rules.WEIGHT for blank, _ in wanted.values())
            known, done, forgotten = {r["id"] for r in doc["rows"]}, False, rnd.random() < .05
            new = {e["new"].symbol(opening): dict(id=e["new"].key, source="invented spin-off notice", effective=str(e["day"]), available=datetime.combine(e["day"], time(8), NY).isoformat())
                   for c in world.companies for e in c.events if e["kind"] == "spin" and e["new"].key not in known and e["day"] <= opening}
            now["is"] = start
            while now["is"] < stop and not forgotten and not done:
                year.reveal(now["is"])
                world.today, world.fail = max(d for d in DAYS if d <= now["is"].astimezone(NY).date()), failures(rnd)
                late = {r["id"] for _, r in year.hidden}
                # Known limit: when one of two payouts since the last price is missing, nothing shows it. The person waits for it here.
                if any(r["id"] in late and d <= opening and held(c) and held(c) < d and any(e["day"] != d and held(c) < e["day"] <= opening for e in c.events) for d, c, r in year.paid):
                    seen["one of two payouts missing"] += 1
                    now["is"] += timedelta(hours=24)
                    continue
                try:
                    digest, _, _ = run.record(journal, world, feed, list(settled.values()), new)
                    done = True
                except Crash:
                    seen["crash"] += 1
                    journal.recover()
                except (ValueError, OSError) as exc:
                    text = str(exc)
                    seen["refused"] += 1
                    if text.startswith("Settled notes for records"):
                        settled = {k: n for k, n in settled.items() if k not in text}
                        continue
                    if "records are not enough" in text:       # The person compares with the company's own notice.
                        world.fail = lambda: None
                        result, trail = run.actions(journal, feed, list(settled.values()), new)
                        records = {r["id"]: r for r in trail["capture"]["records"]}
                        fresh = {r["id"]: note(records[r["id"]], "The company's notice shows one payout only") for c, _, r in year.copies if c.key in result["withheld"] and r["id"] in records}
                        fresh |= {r["id"]: note(records[r["id"]], "Already in the books with the older amount") for c, d, r in corrected if r["id"] in records and not (held(c) and held(c) < d)}
                        fresh |= {k: dict(note(b["record"], "The source gave it another ID and amount"), id=k) for k, b in trail["booked"].items() if k not in records and b["holding"] in result["withheld"]}
                        fresh |= {r["id"]: ending(records[r["id"]], c) for c, r in year.ends if c.gone <= opening and r["id"] in records and c.key in result["withheld"]}
                        # The buyer was renamed since, so its symbol in the terms is nobody's or another company's by now.
                        moved = [k for k, why in result["withheld"].items() if "disagree about the opening symbol" in str(why) or "is not in the stock list" in str(why)]
                        fresh |= {r["id"]: dict(id=r["id"], of=ca.stamp(records[r["id"]]), finding=ca.REPLACE, event=e, evidence="Invented notice: {} new shares for {}, cash {:.6f}".format(*e["ratio"], e["cash"]/1e6))
                                  for c, r, e in year.deals if c.key in moved and r["id"] in records and c.gone <= opening}
                        if moved:
                            seen["deal entered by a person"] += 1
                        # An old symbol of a stranger, whose rename is no longer among the notices asked for. Only the security ID on the notice tells.
                        for key in result["withheld"]:
                            own, said = next(c for c in world.companies if c.key == key), {s for reason in result["withheld"][key] for s in reason.split()}
                            strange = [r for r in records.values() if r["symbol"] in said and r["day"] and r["cusip"] and r["cusip"][:7] != f"{own.n:07}" and "arrived after its month was saved" in str(result["withheld"][key])]
                            fresh |= {r["id"]: note(r, "The security ID on the notice belongs to another company") for r in strange if r["kind"] == "cash_dividend"}
                            if strange:
                                seen["dividend of a stranger"] += 1
                        expect(any(settled.get(k) != n for k, n in fresh.items()), day, "nobody can settle this", result["withheld"])
                        settled |= fresh
                        seen["settled by a person"] += 1
                        continue
                    if "need dated evidence" in text:
                        world.fail = lambda: None
                        records = {r["id"]: r for r in journal_records(journal, feed, settled, new)}
                        fresh = {r["id"]: dict(id=r["id"], of=ca.stamp(records[r["id"]]), finding=ca.REPLACE, event=e, evidence="Invented notice: new shares {} for {}".format(*e["ratio"]))
                                 for c, r, e in year.spins if f"spin-off for {c.key} does not fit" in text and r["id"] in records}
                        if any(settled.get(k) != n for k, n in fresh.items()):
                            settled |= fresh
                            seen["settled by a person"] += 1
                            continue
                        expect(any(r["id"] in late and d <= opening and held(c) and held(c) < d for d, c, r in year.paid), day, "nobody can settle this", text)
                    if isinstance(exc, rules.Withheld):
                        expect(short, day, "withheld, but the bookkeeper sees enough prices", text)
                if not done:
                    now["is"] += timedelta(hours=rnd.choice([1, 7, 24]))
            world.fail = lambda: None
            if not done:
                now["is"] = stop+timedelta(hours=1)
                try:
                    journal.miss(day, rules.WITHHELD)
                    seen["withheld"] += 1
                except ValueError:
                    journal.miss(day, rules.DISCRETIONARY)
                    seen["missed"] += 1
                continue
            expect(not short, day, "recorded with too few prices")
            event = journal.history()[-1]
            for name, (_, mine) in wanted.items():
                book, lots = event["books"][name], {c.key: n*mark for c, (n, _, mark) in mine["lots"].items()}
                expect(set(book["holdings"]) == set(lots), day, name, "the holdings differ", set(book["holdings"]) ^ set(lots))
                gap = max(abs(book["value"]/mine["value"]-1), abs(book["cash"]-mine["cash"]), *(abs(book["holdings"][k]-v) for k, v in lots.items()))
                worst = max(worst, gap)
                expect(gap < NEAR, day, name, "the books differ by", gap)
                vars(books[name]).update(mine)
            seen["recorded"] += 1
            seen["held at an old price"] += len(event["carried"])
            past = [(c, d, r) for d, c, r in year.paid if d <= opening and any(r is x for _, x in feed.rows)]
            for c, d, r in rnd.sample(past, min(2, len(past))):      # Afterwards the source changes an ID or an amount.
                if rnd.random() < .5:
                    r["id"] = f"11111111-0000-4000-8000-{rnd.randrange(10**12):012}"
                    seen["given a new ID"] += 1
                elif not any(r is x for *_, x in corrected):
                    r["rate"] = round(r["rate"]*1.01+.0001, 6)
                    corrected.append((c, d, r))
                    seen["corrected later"] += 1
        checked = journal.verify()
        expect(checked["unaudited"] == 0, "a record has no audit trail")
        with redirect_stdout(StringIO()):
            rules.terminal(journal.history())
    return dict(seen, events=sum(year.count.values()), records=checked["records"], difference=worst)


def main(argv=None):
    try:
        seeds = [int(x) for x in (sys.argv[1:] if argv is None else argv)]
    except ValueError:
        seeds = []
    if not seeds:
        print(__doc__)
        return 1
    print("INVENTED YEARS · nothing requested, saved or ordered")
    for seed in seeds:
        try:
            print(f"{seed} · AGREES · "+" · ".join(f"{k} {v:.1e}" if isinstance(v, float) else f"{k} {v}" for k, v in sorted(play(seed).items())))
        except (AssertionError, ValueError) as exc:
            print(f"{seed} · DIFFERENT · {str(exc)[:1500]}")
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
