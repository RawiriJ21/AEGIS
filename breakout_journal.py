"""Prospective journal of the second breakout engine. PREPARED, NOT SWITCHED ON. Invented prices only, no source, no order. See BREAKOUT_JOURNAL.md.

Every signal of a fixed list of shares is saved at the close, before anyone can know the next opening. Also those that the engine turns down, because only they show what a rule costs.
PYTHONPATH=. python3.13 -B breakout_journal.py --demo
"""
import argparse
from collections import Counter
from dataclasses import asdict, replace
from datetime import date, datetime, time, timedelta
from fractions import Fraction
from functools import cached_property
from math import fsum
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from aegis import NY
import breakout_lab as lab
import breakout_v2 as b2
from plain_log import Log, digest_of
from sessions import BUFFER, DAYS, close

ACTIVE = False                                               # Breakouts stay parked. Needs Thena's review, Rawiri's approval, and an approved source. There is no switch for it here.
FOLDER = "breakout-journal-rehearsal"
WARM = b2.YEAR                                               # Sessions before the first evening. Without them there is no level.
MOVE = 35                                                    # A larger move, in percent between two closes, must be explained before it is saved.
RULES = {"v2": b2.V2, "all": replace(b2.V2, long_in=b2.STATES)}      # The frozen engine, and the same one without its rule for falling markets.
PROTOCOL = {                                                 # A change is another journal with another name.
    "name": "breakout-journal.draft2",
    "engine": b2.VERSION,
    "rule": {k: list(v) if isinstance(v, tuple) else v for k, v in asdict(b2.V2).items()},
    "costs": {"spread": b2.SPREAD, "slip": b2.SLIP, "borrow": b2.BORROW, "cent": b2.CENT},
    "minimum_risk_in_round_trips": b2.MINIMUM,
    "compared_with": "the same engine with longs in falling markets too",
    "account": {"places": lab.SLOTS, "at_risk": lab.RISK, "most": lab.MOST},
    "more_signals_than_places": "the order of the list, fixed at the start",
    "counted_as_result": "only a trade whose whole time has passed, whatever ended it",
    "shorts": "off. A break downwards is saved and followed by nobody",
    "splits": "the ratio with its day and its source carries the year of prices and an open trade. Fractions of a share are kept",
    "recorded_late": "the prices count, the signals of that evening start nothing",
}


def opening(day):
    return datetime.combine(day, time(9, 30), NY)


def _time(text):
    try:
        got = datetime.fromisoformat(text)
        if got.utcoffset() is not None:
            return got
    except (TypeError, ValueError):
        pass
    raise ValueError("The prices need the exact time they were read, with its offset")


def _said(text):
    if not isinstance(text, str) or not 3 <= len(text.strip()) <= 500:
        raise ValueError("A source or a reason needs 3 to 500 characters")
    return text


def _level(value):
    if value is not None and (type(value) is not int or value <= 0):
        raise ValueError("The market needs a whole positive number, or None")
    return value


def _split(given, now):
    """New shares for one old, with the day of the first price after it and where that was read."""
    if not isinstance(given, dict) or set(given) != {"new", "old", "effective", "source", "read"}:
        raise ValueError("A split needs `new`, `old`, `effective`, `source` and `read`")
    if any(type(given[x]) is not int or not 0 < given[x] <= 10000 for x in ("new", "old")) or given["new"] == given["old"]:
        raise ValueError("A split needs two different whole numbers of shares")
    _said(given["source"])
    if _time(given["read"]) > now:
        raise ValueError("A split cannot be read in the future")
    return dict(given)


def _moved(share, old, new, each, confirmed, large):
    """Do two closes compare, with `each` new shares for one old in between? `large` is said of a move that nobody explained."""
    if share in confirmed:
        return
    if 100*abs(new*each-old) > MOVE*old:
        raise ValueError(f"{share} {large}")
    far = lambda x: max(x/old, old/x)
    if each != 1 and far(Fraction(new)) <= far(new*each):       # The day is wrong, or the source has already adjusted its prices.
        raise ValueError(f"The prices of {share} do not show that split. Check its day, and whether the prices are as traded")


class Seen:
    """All that a log knows, in the order it became known. Nothing here reads a clock."""
    def __init__(self, events):
        if not events or events[0]["kind"] != "start":
            raise ValueError("Start the journal first")
        self.start, self.evenings = events[0], events[1:]
        if self.start["protocol"] != PROTOCOL:
            raise ValueError("The rules changed since the start. That is another journal and needs another log")
        # Old rehearsals only preserved the order in which keys were decoded.
        self.names = self.start.get("order", list(self.start["bars"]))
        if len(self.names) != len(set(self.names)) or set(self.names) != set(self.start["bars"]):
            raise ValueError("The priority list must contain each share exactly once")
        self.first = DAYS.index(date.fromisoformat(self.start["first"]))
        if self.first < WARM or DAYS[self.first-WARM] < date(2026, 5, 1):
            raise ValueError("A prospective journal must start after the April 2026 reserve and its warm-up")

    @property
    def due(self):
        i = self.first+len(self.evenings)
        if i+1 >= len(DAYS):
            raise ValueError("Past the supported US calendar")
        return DAYS[i]

    @cached_property
    def bars(self):
        return {k: [b and tuple(b) for b in (*self.start["bars"][k], *(e["bars"][k] for e in self.evenings))] for k in self.names}

    @cached_property
    def turns(self):
        """{share: {session: new shares for one old}}"""
        out = {k: {} for k in self.names}
        for k, each in [(k, s) for k, all_ in self.start["splits"].items() for s in all_]+[pair for e in self.evenings for pair in e["splits"].items()]:
            out[k][DAYS.index(date.fromisoformat(each["effective"]))-self.first+WARM] = Fraction(each["new"], each["old"])
        return out

    @cached_property
    def states(self):
        """The market at each close."""
        return b2.market_states([*self.start["market"], *(e["market"] for e in self.evenings)])

    @cached_property
    def usable(self):
        """The same, and None for the year before and for every evening that was saved too late to act on."""
        return [None]*WARM+[s if e["kind"] == "evening" else None for s, e in zip(self.states[WARM:], self.evenings)]

    def trades(self, rule):
        """[(place in the list, trade)] of one engine, from the prices known so far."""
        return [(n, t) for n, k in enumerate(self.names) for t in b2.replay(self.bars[k], self.usable, rule, splits=self.turns[k])]

    def signals(self, last=None):
        """{evening: [what was known at that close about each signal]}. `last` gives only the newest one, faster."""
        wanted = range(WARM, len(self.usable)) if last is None else range(len(self.usable)-1, len(self.usable))
        out = {i: [] for i in wanted}
        for k in self.names:
            bars, held = self.bars[k], set()
            found = b2.signals(bars, b2.V2.lookback, self.turns[k])
            if not any(i in found for i in wanted):
                continue
            for t in b2.replay(bars, self.usable, b2.V2, splits=self.turns[k]):
                if t["status"] != "no entry" and "entry" in t:                # Open from the entry to the evening before the end. A signal at the last close may start the next one.
                    ended = t["last"] if t.get("reason") != "end of data" else len(bars)
                    held |= set(range(t["entry"], ended))
            for i in wanted:
                if i not in found:
                    continue
                sign, level, width, calm = found[i]
                late = self.evenings[i-WARM]["kind"] != "evening"
                what = "too late" if late else "short, off" if sign < 0 else "market unknown" if self.states[i] is None else "position open" if i in held else "falling market" if self.states[i] not in b2.V2.long_in else "eligible"
                out[i].append(dict(share=k, side="long" if sign > 0 else "short", what=what, level=level if type(level) is int else float(round(level, 4)), close=bars[i][3], calm=float(round(calm, 2)),
                                   stop_below_entry_bp=float(round(10000*b2.V2.width*calm/bars[i][3], 1))))
        return out

    def blind(self):
        """Shares without a whole year of prices behind them tonight. They cannot give a signal, and that is not the same as no signal."""
        return [k for k in self.names if any(b is None for b in self.bars[k][-WARM-1:])]


class Journal:
    def __init__(self, root, clock):
        self.log = Log(root, FOLDER, clock)

    def begin(self, first, bars, market, source, confirmed=None, splits=None):
        """`bars` = {share: [(open, high, low, close) or None for each of the 252 sessions before `first`]}. The list and its order stay. `confirmed` = {share: who confirms its large moves}. `splits` = {share: [each split in that year]}. The prices are as traded, never adjusted."""
        splits = splits or {}
        confirmed = {k: _said(v) for k, v in (confirmed or {}).items()}
        i = DAYS.index(first)
        before = DAYS[max(0, i-WARM):i]
        if not before or before[0] < date(2026, 5, 1):
            raise ValueError("The year before would need protected April 2026")
        if len(before) != WARM or len(market) != WARM or not bars or any(len(rows) != WARM for rows in bars.values()) or not all(isinstance(k, str) and k.strip() for k in bars):
            raise ValueError(f"Every share and the market need exactly {WARM} sessions before the first evening")
        if not set(splits) <= set(bars):
            raise ValueError("A split must belong to one share of the list")

        def make(events, now):
            given = {k: [_split(s, now) for s in all_] for k, all_ in splits.items()}
            for k, rows in bars.items():
                b2.check(rows)
                turns = {date.fromisoformat(s["effective"]): Fraction(s["new"], s["old"]) for s in given.get(k, ())}
                if len(turns) != len(given.get(k, ())) or not set(turns) <= set(before[1:]):
                    raise ValueError(f"Each split of {k} needs its own session in the year before")
                for d, a, b in zip(before[1:], rows, rows[1:]):
                    if a and b:
                        _moved(k, a[3], b[3], turns.get(d, 1), confirmed, f"has a move of more than {MOVE}% in the year before. Give its split, say who confirms it, or leave out those sessions")
            if events:
                raise ValueError("The journal has already begun")
            if now < close(before[-1])+BUFFER:
                raise ValueError("The warm-up must have closed before the journal starts")
            if now >= close(first):
                raise ValueError("The first evening must still lie ahead")
            return dict(kind="start", protocol=PROTOCOL, fingerprint=digest_of(PROTOCOL), first=str(first), order=list(bars), bars={k: [b and list(b) for b in rows] for k, rows in bars.items()}, market=[_level(m) for m in market], source=_said(source), confirmed=confirmed, splits=given)
        return self.log.append(make, deadline=close(first))

    def _save(self, day, bars, market, source, read, breaks, confirmed, splits, reason):
        def make(events, now):
            seen = Seen(events)
            if day != seen.due:
                raise ValueError(f"The next evening is {seen.due}")
            ready, end = close(day)+BUFFER, opening(DAYS[DAYS.index(day)+1])
            if reason is None and not ready <= now < end:
                raise ValueError("An evening is saved after its close is final and before the next opening")
            if reason is not None and now < end:
                raise ValueError("The evening can still be saved in time")
            if not ready <= _time(read) <= now:
                raise ValueError("The prices must be read after the close, and not in the future")
            if set(bars) != set(seen.names):
                raise ValueError("Give every share of the list. One without a price is None")
            given = {k: _split(s, now) for k, s in splits.items()}
            if any(s["effective"] != str(day) for s in given.values()):
                raise ValueError("A split is saved with the first prices after it, on its own day")
            if not set(breaks) | set(confirmed) | set(given) <= set(bars) or set(breaks) & (set(confirmed) | set(given)):
                raise ValueError("An explanation must belong to one share of the list")
            b2.check(bars.values())
            for k, b in bars.items():
                i = next((i for i in reversed(range(len(seen.bars[k]))) if seen.bars[k][i]), None)
                if b and i is not None and k not in breaks:
                    each = b2.shares(seen.turns[k], i, len(seen.bars[k]))*(Fraction(given[k]["new"], given[k]["old"]) if k in given else 1)
                    _moved(k, seen.bars[k][i][3], b[3], each, confirmed, f"moved by more than {MOVE}%. Give its split (`splits`), say that its prices no longer compare (`breaks`), or who confirms the move (`confirmed`)")
            event = dict(kind="evening" if reason is None else "late", day=str(day), market=_level(market), source=_said(source), read=read, saved=now.isoformat(),
                         bars={k: None if k in breaks or bars[k] is None else list(bars[k]) for k in seen.names},       # After a spin-off, for example, the old prices do not compare. The year starts again.
                         breaks={k: _said(v) for k, v in breaks.items()}, confirmed={k: _said(v) for k, v in confirmed.items()}, splits=given)
            if reason is not None:
                event["reason"] = _said(reason)
            after = Seen([*events, event])
            return dict(event, state=after.states[-1], signals=next(iter(after.signals(last=True).values())), blind=after.blind())
        return self.log.append(make, deadline=None if reason is not None else opening(DAYS[DAYS.index(day)+1]))

    def evening(self, day, bars, market, source, read, breaks=None, confirmed=None, splits=None):
        return self._save(day, bars, market, source, read, breaks or {}, confirmed or {}, splits or {}, None)

    def late(self, day, bars, market, source, read, reason, breaks=None, confirmed=None, splits=None):
        """The prices of an evening that nobody saved in time. They keep the history whole, and its signals start nothing."""
        return self._save(day, bars, market, source, read, breaks or {}, confirmed or {}, splits or {}, _said(reason))

    def report(self):
        return report(self.log.events())


def report(events):
    """What became of the signals, each side beside the other. Reads only the log."""
    seen = Seen(events)
    for (i, again), e in zip(seen.signals().items(), seen.evenings):
        if (again, seen.states[i]) != (e["signals"], e["state"]):
            raise ValueError(f"The signals saved on {e['day']} do not follow from the prices saved until then")
    days, doc = len(seen.usable), dict(evenings=len(seen.evenings), late=sum(e["kind"] == "late" for e in seen.evenings), signals=dict(Counter(s["what"] for e in seen.evenings for s in e["signals"])), splits=sum(len(e["splits"]) for e in seen.evenings), accounts={})
    series, ended, gaps, turns = [seen.bars[k] for k in seen.names], {}, [], {n: seen.turns[k] for n, k in enumerate(seen.names)}
    for name, rule in RULES.items():
        rows = seen.trades(rule)
        done = [(n, t) for n, t in rows if t["status"] == "trade"]
        # Removing a trade after a gap can free a slot retroactively.
        # Keep the observed trade counts but refuse the resulting account path.
        complete = not any(t["status"] == "unknown" for _, t in rows)
        gaps += [t["last"]+("entry" not in t) for _, t in rows if t["status"] == "unknown"]      # The first evening whose price is missing.
        path, used = lab.account(series, done, days, turns) if complete and seen.evenings else ([1.0], 0.0)
        doc["accounts"][name] = dict(complete=complete, value=path[-1] if complete else None,
                                     worst_fall=lab.fall(path) if complete else None, in_use=used if complete else None, trades=len(done), open=sum(t["reason"] == "end of data" for _, t in done),
                                     lost_sight=[(seen.names[n], t["entry"]) for n, t in rows if t["status"] == "unknown" and "entry" in t], no_entry=dict(Counter(t["reason"] for _, t in rows if t["status"] != "trade" and "entry" not in t and t["reason"] != "end of data")))      # The last evening still waits for its opening.
        whole = [(n, t) for n, t in done if t["entry"] <= days-rule.hold]          # Its whole time has passed. To count the others by how they ended would leave out the winners.
        doc["accounts"][name]["results"] = {s: sides(t["net_bp"] for _, t in whole if t["state"] == s) for s in b2.STATES}
        doc["accounts"][name]["too_young"] = len(done)-len(whole)
        ended[name] = {(n, t["entry"]): t for n, t in whole}
    v2, every = ended["v2"], ended["all"]
    # The rule for falling markets, both sides. A long that it turns away also leaves room for a later one in the same share.
    doc["rule"] = dict(turned_away=sides(t["net_bp"] for k, t in every.items() if t["state"] == "falling"), only_because_of_it=sides(t["net_bp"] for k, t in v2.items() if k not in every),
                       account_difference=(doc["accounts"]["v2"]["value"]-doc["accounts"]["all"]["value"]
                                           if all(a["complete"] for a in doc["accounts"].values()) else None))
    # One lost price would hide the account for good. What was known the evening before it cannot change any more, so that is shown, for both accounts at once.
    doc["until_the_gap"] = None
    if gaps and (n := min(gaps)-WARM) > 0:
        before = report(events[:1+n])
        doc["until_the_gap"] = dict(evenings=n, day=seen.evenings[n-1]["day"], account_difference=before["rule"]["account_difference"],
                                    accounts={k: {f: a[f] for f in ("value", "worst_fall", "in_use")} for k, a in before["accounts"].items()})
    return doc


def sides(values):
    values = list(values)
    return dict(trades=len(values), losses_bp=fsum(-v for v in values if v < 0), profits_bp=fsum(v for v in values if v > 0))


def demo(sessions=420, shares=40, seed=5):
    """An invented market with falling times. The list, the prices and the result mean nothing."""
    first = DAYS.index(date(2027, 5, 4))
    sessions = min(sessions, len(DAYS)-first-1)
    series, market, _ = lab.invented("late buyers", seed, shares, 4)
    skip = 252                                               # The invented market needs a year of its own before it plants anything.
    names, level = [f"S{n:02}" for n in range(shares)], [round(1000*m) for m in market]
    clock, moved = {}, lambda span: {names[n]: "invented" for n, rows in enumerate(series) for i in span if 100*abs(rows[i][3]-rows[i-1][3]) > MOVE*rows[i-1][3]}
    with TemporaryDirectory() as folder:
        journal = Journal(Path(folder)/"AEGIS", lambda: clock["now"])
        clock["now"] = close(DAYS[first])-timedelta(hours=5)
        journal.begin(DAYS[first], {k: series[n][skip:skip+WARM] for n, k in enumerate(names)}, level[skip:skip+WARM], "invented", moved(range(skip+1, skip+WARM)))
        events = journal.log.events()
        # One real log for the start and two evenings. The rest runs in memory, because each saved evening checks the whole chain again.
        for j in range(sessions):
            day, i = DAYS[first+j], skip+WARM+j
            clock["now"] = close(day)+BUFFER+timedelta(minutes=5)
            args = (day, {k: series[n][i] for n, k in enumerate(names)}, level[i], "invented", clock["now"].isoformat())
            if j < 2:
                journal.evening(*args, confirmed=moved([i]))
                events = journal.log.events()
            else:
                memory = Journal(Path(folder)/"AEGIS", None)
                memory.log.append = lambda make, now=clock["now"], **kwargs: make(events, now)
                events.append(memory.evening(*args, confirmed=moved([i])))
        doc = report(events)
    show(doc)
    return events, doc


def show(doc):
    print(f"AEGIS · {PROTOCOL['name']} · PREPARED, NOT SWITCHED ON\nInvented prices. The results mean nothing. No order, nothing saved.\n")
    print(f"{doc['evenings']} evenings, {doc['late']} saved late, {doc['splits']} splits carried. Signals: "+", ".join(f"{k} {v}" for k, v in sorted(doc["signals"].items())))
    for name, title in (("v2", "The frozen engine"), ("all", "The same with longs in falling markets")):
        a = doc["accounts"][name]
        if not a["complete"]:
            print(f"\n{title} · incomplete · account withheld because a trade has missing prices")
            if doc["until_the_gap"]:
                b = doc["until_the_gap"]["accounts"][name]
                print(f"  until {doc['until_the_gap']['day']}, the evening before the first gap: account {(b['value']-1)*100:+.1f}% · worst fall {b['worst_fall']*100:.1f}%")
            continue
        print(f"\n{title}\n  account {(a['value']-1)*100:+.1f}% · worst fall {a['worst_fall']*100:.1f}% · {a['trades']} trades, {a['open']} still open, {a['too_young']} too young to count")
        for state, r in a["results"].items():
            print(f"  started in {state:8} {r['trades']:4} trades · losses {r['losses_bp']/100:7.0f}% · profits {r['profits_bp']/100:7.0f}% of one position")
    r = doc["rule"]
    if r["account_difference"] is None:
        print("Comparison withheld. At least one account has missing prices.")
        return
    print(f"\nThe rule for falling markets turned away {r['turned_away']['trades']} trades: losses avoided {r['turned_away']['losses_bp']/100:.0f}%, profits missed {r['turned_away']['profits_bp']/100:.0f}%."
          f"\nIt made room for {r['only_because_of_it']['trades']} others: losses {r['only_because_of_it']['losses_bp']/100:.0f}%, profits {r['only_because_of_it']['profits_bp']/100:.0f}%. Account {r['account_difference']*100:+.1f} points.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--demo", action="store_true", help="An invented market")
    mode.add_argument("--protocol", action="store_true", help="What is fixed before the first evening")
    args = parser.parse_args(argv)
    if args.protocol:
        for k, v in PROTOCOL.items():
            print(f"{k:28}{v}")
        print(f"\nFingerprint {digest_of(PROTOCOL)}\nNot approved. No source is connected.")
    else:
        demo()
    return 0


if __name__ == "__main__":
    sys.exit(main())
