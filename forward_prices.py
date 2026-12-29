"""Daily prices and corporate actions for the forward run: saved answers in, one checked view out. It asks nobody.

Prices stay exactly as the provider wrote them, unadjusted. The first saved price stands. A later or second price that differs makes the day
disputed, and a disputed or missing day is never filled in. Real sources are described here and locked by `forward_rules.ACTIVE`.
"""
from collections import defaultdict
from datetime import date, datetime
from fractions import Fraction
import re

import aegis
import forward_rules as rules
import sessions
from swing.levels import cents

INVENTED, REAL = "invented", "real"
PRICES, ACTIONS = "prices", "actions"
OPEN, HIGH, LOW, CLOSE, VOLUME = range(5)
AGREE = Fraction(1, 1000)                                    # Two sources may differ by 0.1%, which is what one trade costs.
SPLIT, DIVIDEND, RENAME, ENDING, HALT, OTHER = "split", "cash dividend", "ticker change", "ending", "halt", "other"
KINDS = (SPLIT, DIVIDEND, RENAME, ENDING, HALT, OTHER)
BLOCKS = (SPLIT, ENDING, OTHER)                              # After these a price is in other shares, or of another company.
NUMBER = re.compile(r"\d{1,7}(?:\.\d{1,8})?")
PRICE_KEYS = {"kind", "nature", "provider", "session", "adjustment", "currency", "published", "received", "rows", "errors"}
ACTION_KEYS = {"kind", "nature", "provider", "first", "last", "received", "securities", "rows"}
ROW_KEYS = {"security_id", "kind", "ex", "published", "ratio", "amount", "ticker", "ref"}

# When each kind of data may be treated as final. A price can be final before the volume is. One file with both waits for the later one.
_price, _volume = (lambda day: sessions.close(day)+sessions.BUFFER), sessions.volume_final
PROVIDERS = {
    "Invented bars": dict(nature=INVENTED, price=_price, volume=_volume), "Invented bars, second": dict(nature=INVENTED, price=_price, volume=_volume),
    "Invented actions": dict(nature=INVENTED, actions=_volume), "Invented actions, second": dict(nature=INVENTED, actions=_volume),
    # Documented in docs/forward/PROVIDERS.md. The volume time of Alpaca is this project's own rule. The times of Tiger are not confirmed.
    "Alpaca SIP daily bars": dict(nature=REAL, price=_price, volume=_volume), "Tiger daily bars": dict(nature=REAL, price=_volume, volume=_volume),
    "Alpaca corporate actions": dict(nature=REAL, actions=_volume)}


def final(provider, kind, day):
    """The first moment at which this provider's `kind` (price, volume or actions) of that session may be used."""
    if provider not in PROVIDERS or kind not in PROVIDERS[provider]:
        raise ValueError(f"No finalisation time is agreed for {kind} from {provider}")
    return PROVIDERS[provider][kind](day)


def ask(source, kind, first, last):
    """The only way to a source. The dates are checked before the switch, and the switch before the source is touched."""
    rules.permitted(first, last)
    if PROVIDERS.get(source.provider, {}).get("nature") != INVENTED and not rules.ACTIVE:
        raise ValueError(f"Locked. {source.provider} may not be asked until Rawiri switches real prices on")
    return getattr(source, kind)(first, last)


def _text(value, name, most=200):
    if not isinstance(value, str) or not value.strip() or not value.isprintable() or len(value) > most:
        raise ValueError(f"Expected short text for {name}")
    return value


def _bar(row):
    """([open, high, low, close in cents, volume], None), or (None, why the row cannot be used)."""
    if row is None:
        return None, "no bar"
    if not isinstance(row, list) or len(row) != 5 or any(not isinstance(x, str) or not NUMBER.fullmatch(x) for x in row[:4]) or type(row[4]) is not int:
        return None, "unusable prices: wrong form"
    values = [cents(x) for x in row[:4]]+[row[4]]
    wrong = aegis.price_error([aegis.Bar(None, *values)])
    return (None, f"unusable prices: {wrong}") if wrong else (values, None)


def check(batch, now, nature, known):
    """One saved answer, before it enters the journal. A wrong form is refused. A bad row inside a good form is kept and marked."""
    if not isinstance(batch, dict) or batch.get("kind") not in (PRICES, ACTIONS) or set(batch) != (PRICE_KEYS if batch["kind"] == PRICES else ACTION_KEYS):
        raise ValueError("Expected a complete batch of prices or corporate actions")
    provider, received = batch["provider"], rules.moment(batch["received"], "received")
    if provider not in PROVIDERS or batch["nature"] != PROVIDERS[provider]["nature"]:
        raise ValueError(f"{provider} is not a known source of {batch['nature']} data")
    if batch["nature"] != nature:
        raise ValueError(f"This journal holds {nature} data only")
    if received > now:
        raise ValueError("The answer is from the future. Check the clock")
    if batch["kind"] == PRICES:
        day = rules.session(batch["session"])
        rules.permitted(day, day)
        if batch["adjustment"] != "raw" or batch["currency"] != "USD":
            raise ValueError("Only unadjusted prices in US dollars are used")
        ready = max(final(provider, k, day) for k in ("price", "volume"))
        if received < ready:
            raise ValueError(f"The bars of {day} are final from {ready.isoformat()}. These came earlier")
        if batch["published"] is not None and not sessions.close(day) <= rules.moment(batch["published"], "published") <= received:
            raise ValueError("The provider's own time does not fit the session")
        if not isinstance(batch["rows"], dict) or not isinstance(batch["errors"], dict) or (set(batch["rows"]) | set(batch["errors"]))-known or set(batch["rows"]) & set(batch["errors"]):
            raise ValueError("A batch names a security outside the frozen universe, or gives one both a price and an error")
        for why in batch["errors"].values():
            _text(why, "error")
        return batch
    first, last = date.fromisoformat(batch["first"]), date.fromisoformat(batch["last"])
    rules.permitted(first, last)
    if batch["securities"] != sorted(set(batch["securities"])) or not batch["securities"] or set(batch["securities"])-known:
        raise ValueError("Name the securities that were looked up, in order, all from the frozen universe")
    seen = set()
    for r in batch["rows"]:
        if not isinstance(r, dict) or set(r) != ROW_KEYS or r["kind"] not in KINDS or r["security_id"] not in batch["securities"]:
            raise ValueError("A corporate action has another form than expected")
        ex = date.fromisoformat(r["ex"])
        _text(r["ref"], "ref")
        if not first <= ex <= last or rules.moment(r["published"], "published") > received:
            raise ValueError("A corporate action lies outside the days that were asked for, or was published later")
        if (r["ratio"] is not None) != (r["kind"] == SPLIT) and r["kind"] != OTHER or r["ratio"] is not None and (len(r["ratio"]) != 2 or any(not isinstance(x, str) or not NUMBER.fullmatch(x) or not Fraction(x) for x in r["ratio"])):
            raise ValueError("A split needs its ratio as [new shares, old shares]")
        if (r["amount"] is not None) != (r["kind"] == DIVIDEND) or r["amount"] is not None and not NUMBER.fullmatch(r["amount"]):
            raise ValueError("A cash dividend needs its amount")
        if (r["ticker"] is not None) != (r["kind"] == RENAME):
            raise ValueError("A ticker change needs the new ticker")
        key = r["security_id"], r["kind"], r["ex"], r["ref"]
        if key in seen:
            raise ValueError("The same corporate action is listed twice")
        seen.add(key)
    return batch


def _terms(rows):
    """What several notices of one kind on one day say together. Two dividends on one day are two payments, and 4 for 2 is 2 for 1."""
    return tuple(sorted((Fraction(r["ratio"][0])/Fraction(r["ratio"][1]) if r["ratio"] else None, Fraction(r["amount"]) if r["amount"] else None, r["ticker"]) for r in rows)) if rows else None


def far(a, b):
    """Do two sets of prices differ by more than the limit? The volume is not compared: each provider counts its own venues."""
    return any(abs(x-y) > AGREE*min(x, y) for x, y in zip(a[:4], b[:4]))


class View:
    """What is known at one moment, built from the saved batches in the order in which they came."""
    def __init__(self, sources):
        """`sources` = {prices: first source, second: another or None, actions: source, actions_second: another or None}, fixed at the start."""
        self.sources = sources
        self.first, self.second = defaultdict(dict), defaultdict(dict)        # security: {day: bar}
        self.why, self.disputed = {}, {}                                      # (security, day): reason
        self.looks, self.said, self.withdrawn = defaultdict(list), defaultdict(dict), set()
        self.received = {}                                                    # (kind, provider): last time

    def add(self, batch):
        provider, received = batch["provider"], rules.moment(batch["received"])
        self.received[batch["kind"], provider] = received
        if batch["kind"] == ACTIONS:
            return self._actions(batch, provider, received)
        if provider not in (self.sources["prices"], self.sources["second"]):
            raise ValueError(f"{provider} is not one of the frozen price sources")
        day, mine = date.fromisoformat(batch["session"]), self.first if provider == self.sources["prices"] else self.second
        for name, why in batch["errors"].items():
            if mine is self.first and day not in mine[name]:
                self.why[name, day] = why
        for name, row in batch["rows"].items():
            bar, why = _bar(row)
            if bar is None:
                if mine is self.first and day not in mine[name]:
                    self.why[name, day] = why
                continue
            old, other = mine[name].setdefault(day, bar), (self.second if mine is self.first else self.first)[name].get(day)
            if far(old, bar):
                self.disputed.setdefault((name, day), f"{provider} changed its prices")
            elif other and far(other, bar):
                self.disputed.setdefault((name, day), "the two price sources disagree")

    def _actions(self, batch, provider, received):
        if provider not in (self.sources["actions"], self.sources["actions_second"]):
            raise ValueError(f"{provider} is not one of the frozen action sources")
        first, last = date.fromisoformat(batch["first"]), date.fromisoformat(batch["last"])
        names, new = set(batch["securities"]), defaultdict(list)
        for r in batch["rows"]:
            new[r["security_id"], r["kind"], date.fromisoformat(r["ex"])].append(r)
        said = self.said[provider]
        for key in {k for k in said if k[0] in names and first <= k[2] <= last} | set(new):
            if key in said and _terms(said[key]) != _terms(new.get(key, [])):
                self.withdrawn.add(key)
            said.setdefault(key, new.get(key, []))
        self.looks[provider].append((names, first, last, received))

    def bar(self, name, day):
        """(bar, reason). Exactly one of them is None."""
        if why := self.disputed.get((name, day)):
            return None, f"Disputed: {why}"
        if (bar := self.first[name].get(day)) is None:
            return None, f"Missing: {self.why.get((name, day), 'no answer for this session')}"
        return bar, None

    def confirmed(self, name, day):
        return day in self.second[name] and day in self.first[name] and (name, day) not in self.disputed

    def looked(self, name, day):
        """Was the source of corporate actions asked about this day after its close?"""
        return all(any(name in names and first <= day <= last and received >= sessions.close(day) for names, first, last, received in self.looks[p])
                   for p in (self.sources["actions"], self.sources["actions_second"]) if p)

    def actions(self, name, first, last):
        """[(day, kind, terms, disputed)] in order, from every source."""
        providers = [p for p in (self.sources["actions"], self.sources["actions_second"]) if p]
        keys = {k for p in providers for k in self.said[p] if k[0] == name and first <= k[2] <= last}
        out = []
        for key in sorted(keys, key=lambda k: (k[2], k[1])):
            answers = {_terms(self.said[p].get(key, [])) for p in providers if key in self.said[p] or self.looked(name, key[2])}
            out.append((key[2], key[1], next(a for a in answers if a), key in self.withdrawn or len(answers) > 1))
        return out

    def renames(self):
        return [(k[0], k[2], r[0]["ticker"]) for p in self.said for k, r in self.said[p].items() if k[1] == RENAME and r and k not in self.withdrawn]

    def path(self, name, days):
        """What each of these sessions showed: [{day, bar, why, block, ratio, dividend, halt}]. `why` and `block` are reasons, or None.

        `dividend` is dollars for one share, or None when the notices contradict each other.
        """
        out, found = [], defaultdict(list)
        for day, kind, terms, disputed in self.actions(name, days[0], days[-1]):
            found[day].append((kind, terms, disputed))
        for day in days:
            bar, why = self.bar(name, day)
            row = dict(day=day, bar=bar, why=why, block=None, ratio=None, dividend=Fraction(0), halt=False)
            if not self.looked(name, day):
                row["block"] = "Corporate actions were not checked"
            for kind, terms, disputed in found[day]:
                if kind == DIVIDEND:
                    row["dividend"] = None if disputed else sum(t[1] for t in terms)
                elif kind == HALT:
                    row["halt"] = True
                elif kind in BLOCKS:
                    row["block"] = f"Conflicting notices of a {kind}" if disputed else f"Corporate action: {kind}"
                    row["ratio"] = terms[0][0] if kind == SPLIT and not disputed and len(terms) == 1 else None
            out.append(row)
        return out

    def history(self, name, day, count=rules.HISTORY):
        """(the daily bars that a decision may use, None) or ((), why there are none). Prices from before a split are left out, never converted."""
        i = sessions.DAYS.index(day)+1
        days = [d for d in sessions.DAYS[max(0, i-count):i] if d >= rules.FLOOR]
        if (why := self.bar(name, day)[1]):
            return (), why
        for ex, kind, _, disputed in self.actions(name, days[0], day):
            if kind in BLOCKS:
                if disputed:
                    return (), f"Conflicting notices of a {kind} on {ex}"
                days = [d for d in days if d >= ex]
        if missing := next((d for d in days if not self.looked(name, d)), None):
            return (), f"Corporate actions of {missing} were not checked"
        return tuple(aegis.Bar(d, *bar) for d in days if (bar := self.bar(name, d)[0])), None

    def closes(self, name, day):
        return {d: b[CLOSE] for d, b in self.first[name].items() if d <= day and (name, d) not in self.disputed}


def alpaca_bars(answer, tickers, session, received):
    """One saved answer of /v2/stocks/bars for one session, with timeframe=1Day, adjustment=raw and feed=sip. `tickers` = {ticker: security ID}.

    The request itself does not exist here. A page that is not the last one is refused, because then companies would be missing without a word.
    """
    if not isinstance(answer, dict) or not isinstance(answer.get("bars"), dict) or answer.get("next_page_token") is not None:
        raise ValueError("Alpaca: expected the complete answer, with every page joined")
    rows, errors = {}, {}
    for ticker, name in tickers.items():
        found = answer["bars"].get(ticker) or []
        if len(found) > 1 or any(datetime.fromisoformat(b["t"]).astimezone(aegis.NY).date() != rules.session(session) for b in found):
            raise ValueError(f"Alpaca: {ticker} has another session or two bars")
        if found:
            rows[name] = [format_number(found[0][k]) for k in "ohlc"]+[found[0]["v"]]
        else:
            errors[name] = "no bar in the answer"
    if extra := set(answer["bars"])-set(tickers):
        raise ValueError(f"Alpaca: an answer for {sorted(extra)[0]}, which was not asked for")
    return dict(kind=PRICES, nature=REAL, provider="Alpaca SIP daily bars", session=str(session), adjustment="raw", currency="USD", published=None, received=received, rows=rows, errors=errors)


def format_number(x):
    """A JSON number as plain text. The answer must be read with parse_float=str, so that nothing is rounded."""
    if not isinstance(x, (str, int)) or isinstance(x, bool) or not NUMBER.fullmatch(str(x)):
        raise ValueError("A price is no plain number")
    return str(x)


def alpaca_actions(read, members, securities, renames=()):
    """The saved result of `corporate_actions.read`, as one batch. A record without its day or numbers becomes "other", which blocks. It is never dropped."""
    owner = {t: m["security_id"] for m in members for t in [m["ticker"], *(x[0] for x in m["tickers"])]} | {t: key for key, _, t in renames}
    rows = []
    for r in read["records"]:
        name = owner.get(r["symbol"])
        day = r["day"] or r["process"]
        if name not in securities or day is None:
            if name in securities:
                raise ValueError(f"A notice for {r['symbol']} has no day. A person must look at it")
            continue
        kind = SPLIT if r["kind"] in ("forward_split", "reverse_split") else DIVIDEND if r["kind"] == "cash_dividend" else RENAME if r["kind"] == "name_change" else ENDING if r["kind"] in ("cash_merger", "stock_merger", "stock_and_cash_merger", "worthless_removal", "redemption") else OTHER
        ratio, amount, ticker = [r.get("new_rate"), r.get("old_rate")] if kind == SPLIT else None, r.get("rate") if kind == DIVIDEND else None, r.get("new_symbol") if kind == RENAME else None
        if kind == SPLIT and None in ratio or kind == DIVIDEND and (amount is None or (r["currency"] or "USD") != "USD") or kind == RENAME and ticker is None:
            kind, ratio, amount, ticker = OTHER, None, None, None
        rows.append(dict(security_id=name, kind=kind, ex=day, published=read["started"], ratio=ratio, amount=amount, ticker=ticker, ref=r["id"]))
    return dict(kind=ACTIONS, nature=REAL, provider="Alpaca corporate actions", first=read["first"], last=read["last"], received=read["finished"], securities=sorted(securities), rows=rows)
