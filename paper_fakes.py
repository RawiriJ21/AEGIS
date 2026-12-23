"""An invented stock market for testing paper trading. No real company, price or event."""
from datetime import datetime, time
from fractions import Fraction
from functools import cache
import json

from aegis import NY
from sessions import DAYS

COUNT = 520


class Market:
    """Answers price requests in the provider's format and records every one of them."""
    def __init__(self, today):
        self.today = today      # Adjusted prices reflect every event up to this session.
        self.splits = {}        # symbol -> (first session after the split, new shares per old share)
        self.dividends = {}     # symbol -> (first session without the dividend, share of the price paid out)
        self.halted = {}        # symbol -> sessions with no trading
        self.gone = {}          # symbol -> first session it no longer trades
        self.edit = None        # Lets a test damage a response.
        self.log = []

    @staticmethod
    @cache
    def symbol(i):
        return "".join(chr(65+i//26**p % 26) for p in (2, 1, 0))

    @staticmethod
    @cache
    def value(symbol, day):
        """Value of one original share plus reinvested payouts. Each stock has its own steady drift and wobble."""
        n = sum((ord(c)-65)*26**p for c, p in zip(symbol, (2, 1, 0)))
        i = DAYS.index(day)
        return Fraction(20+n % 60)*(1+Fraction((n*37) % 101-40, 100_000)*(i-2300))*(1+Fraction((n*i) % 7-3, 1000))

    def _share(self, symbol, day):
        """How much of `value` one listed share is worth."""
        part = Fraction(1)
        if symbol in self.splits and day >= self.splits[symbol][0]:
            part /= self.splits[symbol][1]
        if symbol in self.dividends and day >= self.dividends[symbol][0]:
            part *= 1-self.dividends[symbol][1]
        return part

    def price(self, symbol, day, adjusted=False):
        """The opening price. The close is always 1% higher."""
        return self.value(symbol, day)*self._share(symbol, self.today if adjusted else day)

    def split_price(self, symbol, day):
        """Past prices restated for splits only."""
        p = self.price(symbol, day)
        if symbol in self.splits and day < self.splits[symbol][0] <= self.today:
            p /= self.splits[symbol][1]
        return p

    def events(self, symbol):
        """The dated records a careful person would find for this stock."""
        found = []
        if symbol in self.splits:
            day, new = self.splits[symbol]
            found.append(dict(kind="split", ex=str(day), ratio=[new, 1], cash=0, into=None, evidence="invented split notice"))
        if symbol in self.dividends:
            day, part = self.dividends[symbol]
            cash = round(self.price(symbol, day)/(1-part)*part*1_000_000)
            found.append(dict(kind="dividend", ex=str(day), ratio=[1, 1], cash=cash, into=None, evidence="invented dividend notice"))
        return found

    def __call__(self, request, symbols, token):
        self.log.append((request, tuple(symbols), token))
        days, bars = [d for d in DAYS if request.first <= d <= request.last], {}
        half = len(symbols)//2 if len(symbols) > 1 else 1
        for s in symbols[half:] if token else symbols[:half]:
            for day in days:
                if day in self.halted.get(s, ()) or (s in self.gone and day >= self.gone[s]):
                    continue
                p = round(float(self.split_price(s, day) if request.adjustment == "split" else self.price(s, day, request.adjustment == "all")), 6)
                stamp = datetime.combine(day, time(), NY).isoformat()
                bars.setdefault(s, []).append(dict(t=stamp, o=p, h=round(1.01*p, 6), l=p, c=round(1.01*p, 6), v=1_000_000+7*sum(map(ord, s))*ord(s[-1])))
        doc = dict(bars=bars, next_page_token=None if token or len(symbols) == 1 else "more")
        if self.edit:
            self.edit(doc)
        return json.dumps(doc).encode()

    def listings(self):
        rows = [dict(id=f"ID{i:04}", symbol=self.symbol(i), issuer=f"C{i:04}", sector=f"Sector {i % 11}", kind="common",
                     listed="2015-01-02", evidence="invented", checked=str(self.today)) for i in range(COUNT)]
        for i, kind in ((3, "fund"), (4, "reit"), (5, "depositary")):
            rows[i]["kind"] = kind
        return [r for r in rows if r["symbol"] not in self.gone or self.today < self.gone[r["symbol"]]]
