"""An invented stock market for testing paper trading. No real company, price or event."""
from datetime import datetime, time, timedelta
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


class Notices:
    """Invented corporate action records in Alpaca's format. `log` keeps every request."""
    GROUPS = dict(cash_dividend="cash_dividends", forward_split="forward_splits", reverse_split="reverse_splits", stock_dividend="stock_dividends", spin_off="spin_offs",
                  cash_merger="cash_mergers", stock_merger="stock_mergers", stock_and_cash_merger="stock_and_cash_mergers", name_change="name_changes",
                  unit_split="unit_splits", redemption="redemptions", worthless_removal="worthless_removals", rights_distribution="rights_distributions",
                  partial_call="partial_calls", reorganization="reorganizations", capital_gains_distribution="capital_gains_distributions")

    def __init__(self, page=1000):
        self.rows, self.page, self.log, self.edit = [], page, [], None

    @staticmethod
    def cusip(symbol):
        return ("0"*9+symbol.replace(".", "").replace("-", ""))[-9:]

    def add(self, kind, symbol, day, **fields):
        """`day` is the day that decides who receives it. Returns the record, so a test can change or remove it."""
        owner = {"spin_off": "source_", "rights_distribution": "source_", "name_change": "old_", "unit_split": "old_"}.get(kind, "acquiree_" if "merger" in kind else "")
        row = dict(id=f"00000000-0000-4000-8000-{self._next():012}", process_date=day)
        row[owner+"symbol"], row["old_cusip" if kind == "reverse_split" else owner+"cusip"] = symbol, self.cusip(symbol)
        if kind == "reverse_split":
            row["new_cusip"] = self.cusip(symbol)[:-1]+"9"
        if day_field := {"redemption": None, "worthless_removal": None, "partial_call": None, "name_change": None, "reorganization": "effective_date", "unit_split": "effective_date"}.get(
                kind, "effective_date" if "merger" in kind else "ex_date"):
            row[day_field] = day
        if kind == "cash_dividend":
            row.update(special=False, foreign=False)
        for other in ("new_symbol", "acquirer_symbol"):
            if other in fields and kind != "reverse_split":
                row[other.replace("symbol", "cusip")] = self.cusip(fields[other])
        row.update(fields)
        self.rows.append((kind, row))
        return row

    def _next(self):
        self.count = getattr(self, "count", 0)+1
        return self.count

    def follow(self, market, paid_after=14):
        """The splits and dividends of an invented market, filed as Alpaca files them: a dividend under its payment day."""
        for symbol, (day, new) in market.splits.items():
            self.add("forward_split", symbol, str(day), old_rate=1, new_rate=new)
        for symbol, (day, _) in market.dividends.items():
            cash = next(e["cash"] for e in market.events(symbol) if e["kind"] == "dividend")
            later = str(day+timedelta(days=paid_after))
            self.add("cash_dividend", symbol, str(day), rate=cash/1e6, process_date=later, payable_date=later)

    def drop(self, row):
        self.rows = [(k, r) for k, r in self.rows if r is not row]

    def __call__(self, query, token):
        self.log.append((dict(query), token))
        wanted, at = set(query["symbols"].split(",")), int(token or 0)
        found = [(k, r) for k, r in self.rows if wanted & {v for f, v in r.items() if f.endswith("symbol")} and query["start"] <= (r.get("process_date") or query["start"]) <= query["end"]]
        found.sort(key=lambda x: x[1].get("process_date") or "")
        groups = {}
        for kind, r in found[at:at+self.page]:
            groups.setdefault(self.GROUPS[kind], []).append(dict(r))
        doc = dict(corporate_actions=groups, next_page_token=str(at+self.page) if len(found) > at+self.page else None)
        if self.edit:
            self.edit(doc)
        return json.dumps(doc).encode()


class Files:
    """The public files behind one month's stock list, for the invented market. Company names and IDs match across them."""
    def __init__(self, market, day):
        rows = market.listings()
        name = lambda r: "Invented "+r["issuer"]
        said = dict(common=" Common Stock", fund=" Fund", reit=" REIT Common Stock", depositary=" American Depositary Shares")
        line = {r["symbol"]: name(r)+said[r["kind"]] for r in rows}
        end = f"File Creation Time: {day:%m%d%Y}22:01|||||||\n"
        head = "Symbol|Security Name|Market Category|Test Issue|Financial Status|Round Lot Size|ETF|NextShares\n"
        other = "ACT Symbol|Security Name|Exchange|CQS Symbol|ETF|Round Lot Size|Test Issue|NASDAQ Symbol\n"
        etf = {r["symbol"]: "Y" if r["kind"] == "fund" else "N" for r in rows}
        self.listing = [(head+"".join(f"{s}|{n}|Q|N|N|100|{etf[s]}|N\n" for s, n in list(line.items())[:300])+end).encode(),
                        (other+"".join(f"{s}|{n}|N|{s}|{etf[s]}|100|N|{s}\n" for s, n in list(line.items())[300:])+end).encode()]
        self.companies = json.dumps(dict(fields=["cik", "name", "ticker", "exchange"], data=[[9_000_000+int(r["issuer"][1:]), name(r), r["symbol"], "NYSE"] for r in rows])).encode()
        last = [d for d in DAYS if d <= day][-3:]
        self.types = {r["symbol"]: "ETF" if r["kind"] == "fund" else "Stock" for r in rows if r["kind"] in ("common", "fund")}
        self.midas = ({s: {d: (kind, 1.0) for d in last} for s, kind in self.types.items()}, last[-1], "0"*64)
