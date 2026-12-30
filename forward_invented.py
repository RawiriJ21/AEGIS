"""Invented companies, prices and notices for the forward rehearsal. No price is real and no edge is built in, so no result means anything."""
from datetime import date, timedelta
from math import exp
import random

import forward_prices as prices
import forward_rules as rules
import forward_universe
import sessions

EXAMPLE = date(2027, 1, 4)                                    # When the invented practice begins. A rehearsal needs some date, and it means nothing for the real start.
SOURCES = dict(prices="Invented bars", second="Invented bars, second", actions="Invented actions", actions_second=None)
SECTORS = ("Chips", "Banks", "Energy", "Health", "Retail", "Software", "Transport", "Metals")


def name(n):
    return f"X{n:04}"


def letters(n):
    """A made-up ticker of five letters that starts with ZZ, so that nobody takes it for a real one."""
    return "ZZ"+"".join(chr(65+n//26**i % 26) for i in (2, 1, 0))


def market(seed=1, companies=250, first=rules.FLOOR, last=date(2027, 2, 26)):
    """{security: {day: [open, high, low, close as text, volume]}} with market moves that last about 25 sessions."""
    rng, days = random.Random(seed), rules.between(first, last)
    drift, moves, out = 0.0, [], {}
    for _ in days:
        drift = rng.gauss(0, .003) if rng.random() < .04 else drift
        moves.append(drift+rng.gauss(0, .008))
    for n in range(companies+1):
        key, own = (rules.BENCHMARK, 0) if not n else (name(n), 1)
        at, shares, rows = rng.uniform(40, 160) if n else 600.0, rng.uniform(2e6, 6e6) if n else 6e7, {}
        for d, move in zip(days, moves):
            o = at*exp(rng.gauss(0, .004)*(1+own))
            c = o*exp(move+own*rng.gauss(0, .013))
            h, l = max(o, c)*exp(abs(rng.gauss(0, .005))), min(o, c)*exp(-abs(rng.gauss(0, .005)))
            rows[d] = [f"{x:.2f}" for x in (o, max(o, h), min(o, l), c)]+[int(shares*exp(rng.gauss(0, .5)))]
            at = float(rows[d][3])
        out[key] = rows
    return out


def listing(n, now, **more):
    return dict(dict(security_id=name(n), issuer_id=f"I{n:04}", ticker=letters(n), name=f"Invented Company {n}", exchange="NYSE" if n % 2 else "Nasdaq", type="common stock", sector=SECTORS[n % len(SECTORS)], tickers=[[letters(n), "2020-01-02"]],
                     source="Invented list", available=now.isoformat(), received=now.isoformat()), **more)


def universe(bars, now, *, cutoff, size=None, extra=(), constraint=None):
    """The real selection, on invented lists. `extra` adds listings that must be left out."""
    keys = [k for k in bars if k != rules.BENCHMARK]
    i = sessions.DAYS.index(cutoff)+1
    days = sessions.DAYS[i-rules.MIN_DAYS:i]
    lists = [listing(int(k[1:]), now) for k in keys if k[0] == "X"]
    size = size or min(rules.SIZE, len(lists))
    facts = {k: {d: (prices.cents(bars[k][d][3]), bars[k][d][4]) for d in days if d in bars[k]} for k in keys}
    return forward_universe.select([*lists, *extra], facts, now, cutoff=cutoff, size=size, constraint=constraint or (None if size == rules.SIZE else "Invented: a smaller run for a quick test"))


def price_batch(bars, day, received, provider="Invented bars", names=None):
    names = names or list(bars)
    return dict(kind=prices.PRICES, nature=prices.INVENTED, provider=provider, session=str(day), adjustment="raw", currency="USD", published=None, received=received.isoformat(),
                rows={k: bars[k][day] for k in names if day in bars[k]}, errors={k: "no bar in the answer" for k in names if day not in bars[k]})


def action(key, kind, ex, published, *, ratio=None, amount=None, ticker=None, ref=None):
    return dict(security_id=key, kind=kind, ex=str(ex), published=published.isoformat(), ratio=ratio, amount=amount, ticker=ticker, ref=ref or f"{key}-{kind}-{ex}")


def action_batch(rows, first, last, received, names, provider="Invented actions"):
    seen = [r for r in rows if str(first) <= r["ex"] <= str(last) and rules.moment(r["published"]) <= received and r["security_id"] in names]
    return dict(kind=prices.ACTIONS, nature=prices.INVENTED, provider=provider, first=str(first), last=str(last), received=received.isoformat(), securities=sorted(names), rows=seen)


class Source:
    """An invented provider behind the same door as a real one, `forward_prices.ask`. A real connection has to offer exactly this and nothing more:

    `provider`, and `prices(first, last)` or `actions(first, last)`, each with a list of complete answers. It decides nothing and saves nothing.
    """
    def __init__(self, provider, data, clock, names=None):
        self.provider, self.data, self.clock, self.names = provider, data, clock, names

    def prices(self, first, last):
        return [price_batch(self.data, d, self.clock[0], self.provider) for d in rules.between(first, last) if d in self.data[rules.BENCHMARK]]

    def actions(self, first, last):
        return [action_batch(self.data, first, last, self.clock[0], self.names, self.provider)]


def events(bars, first):
    """Splits, dividends, a new ticker, a takeover, a halt and a missing day, put into the prices as they would look unadjusted. Changes `bars`."""
    days, keys = [d for d in sessions.DAYS if d >= first], [k for k in bars if k != rules.BENCHMARK]
    if len(keys) < 40:
        raise ValueError("The invented events need 40 companies")
    known, out = rules.opening(days[0])-timedelta(days=20), []
    def scale(key, start, ratio):
        for d in [d for d in bars[key] if d >= start]:
            bars[key][d] = [f"{float(x)/ratio:.2f}" for x in bars[key][d][:4]]+[int(bars[key][d][4]*ratio)]
    for key, day, new, old in ((keys[3], days[6], 4, 1), (keys[4], days[8], 1, 10), (keys[5], days[9], 6, 5)):
        scale(key, day, new/old)
        out.append(action(key, prices.SPLIT, day, known, ratio=[str(new), str(old)]))
    out += [action(key, prices.DIVIDEND, days[2+n % 18], known, amount=f"{0.1+n/50:.2f}") for n, key in enumerate(keys[6:36])]
    out.append(action(keys[36], prices.RENAME, days[7], known, ticker="ZZNEW"))
    out.append(action(keys[37], prices.ENDING, days[11], known))
    out.append(action(keys[38], prices.HALT, days[5], rules.opening(days[5])))
    for d in [d for d in bars[keys[37]] if d >= days[11]]:
        del bars[keys[37]][d]
    del bars[keys[39]][days[10]]
    return out
