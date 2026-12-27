"""Second momentum paper portfolio, with the brake of S21. PREPARED, NOT SWITCHED ON. Invented prices only, no source, no order. See BRAKE_PAPER.md.

It reads the first paper portfolio and never writes to it: same lists, same openings, same company events, same costs. Only the part in shares differs.
PYTHONPATH=. python3.13 -B brake_paper.py --demo
"""
import argparse
from datetime import date, datetime, timedelta
from fractions import Fraction as F
from math import fsum
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import brake_signal
import forward_paper as v1
import paper_rules as rules
from plain_log import Log, digest_of
from sessions import close
from steady_brake import SPEEDS

ACTIVE = False                                               # Needs Thena's review, Rawiri's approval, and an approved source. There is no switch for it here.
FOLDER = "brake-paper-rehearsal"
FIRST = date(2027, 4, 30)                                    # Earlier decisions would need the month-end of protected April 2026. The first portfolio misses this month for the same reason, so the first trades follow the decision of 28 May.
FIXED = 0.76                                                 # What the brake held on average in S21. Chosen before the first month, so it cannot be fitted later.
BOOKS = ("brake", "full", "fixed")
PROTOCOL = {                                                 # Everything that has to be fixed before the first real number. A change is another portfolio with another name.
    "name": "monthly-252-21-brake.draft2",
    "list": rules.RULE,
    "signal": brake_signal.VERSION,
    "averages": list(SPEEDS),
    "least_in_shares": "1/3",
    "first_decision": str(FIRST),
    "market": "VTI, one US fund of the whole market. It is a stand-in, not the market of S21",
    "level": "daily close with distributions reinvested, in whole millionths",
    "vintage": "all twelve month-ends from one answer of one source, asked for after the last of them has closed",
    "fund_expenses": "already inside the price, not added back",
    "cash_interest": "0. The report shows the part in cash, so any rate can be added later",
    "funding_and_costs": {k: list(v) for k, v in rules.CASES.items()},
    "compared_with": {"full": 1.0, "fixed": FIXED},
    "large_move": "more than 35% in a month needs the same move from a second source, within one point, dated",
    "no_signal": "the part of the month before stays, and it is counted",
}
SOURCE = {"source", "asked", "answered"}
SECOND = {"source", "read", "before", "level"}


def _time(text, name):
    try:
        return v1.check_time(datetime.fromisoformat(text))
    except (TypeError, ValueError):
        raise ValueError(f"{name} needs an exact time with its offset") from None


def _plain(text):
    if not isinstance(text, str) or not any(c.isalnum() for c in text) or len(text) > 200:
        raise ValueError("A source needs a name")
    return "".join(c for c in text.casefold() if c.isalnum())


def _next(events):
    """The month that is due in this log."""
    months = [m for m in rules._months() if m >= FIRST]
    done = [e for e in events if e["kind"] in ("signal", "none")]
    if not events or events[0]["kind"] != "start":
        raise ValueError("Start the second portfolio first")
    if events[0]["protocol"] != PROTOCOL:
        raise ValueError("The rules changed since the start. That is another portfolio and needs another log")
    if len(done) == len(months):
        raise ValueError("Past the supported US calendar")
    return months[len(done)]


class Signals:
    """The brake decisions, each saved before the opening that it is for."""
    def __init__(self, root, clock):
        self.log = Log(root, FOLDER, clock)

    def start(self):
        def make(events, now):
            if events:
                raise ValueError("The second portfolio has already begun")
            if now >= v1.schedule(FIRST)["opening"]:
                raise ValueError("Too late for the first month")
            return dict(kind="start", protocol=PROTOCOL, fingerprint=digest_of(PROTOCOL))
        return self.log.append(make, deadline=v1.schedule(FIRST)["opening"])

    def decide(self, day, closes, source, second=()):
        """`closes` = {month-end: level}, `source` = {source, asked, answered}, `second` = {month-end: {source, read, before, level}} for large moves."""
        second = dict(second)

        def make(events, now):
            due, w = _next(events), v1.schedule(day)
            if day != due:
                raise ValueError(f"The next month is {due}")
            if not w["ready"] <= now < w["opening"]:
                raise ValueError("A brake decision is made after the month has closed and before the next opening")
            if not isinstance(source, dict) or set(source) != SOURCE:
                raise ValueError("The levels need their source, and when it was asked and answered")
            name, asked, answered = _plain(source["source"]), _time(source["asked"], "asked"), _time(source["answered"], "answered")
            if not w["ready"] <= asked <= answered <= now:
                raise ValueError("All levels must come from one answer, asked for after the month has closed")
            for d, x in second.items():
                if not isinstance(x, dict) or set(x) != SECOND or not all(v1.positive(x[k]) for k in ("before", "level")):
                    raise ValueError("A second source needs its name, the time it was read, and both month-ends")
                other = _plain(x["source"])
                if other in name or name in other:
                    raise ValueError("The second source must be another one")
                if d not in closes or not close(d) <= _time(x["read"], "read") <= now:
                    raise ValueError("A second source must be read after that month has closed, and not in the future")
            got = brake_signal.decide(day, closes, sorted(second))
            days = sorted(closes)
            for d in second:
                i = days.index(d)
                if not i:
                    raise ValueError("The move into the first month-end is not part of this decision")
                mine, theirs = F(closes[d], closes[days[i-1]]), F(second[d]["level"], second[d]["before"])
                if abs(mine-theirs) > F(1, 100):
                    raise ValueError(f"The two sources do not show the same move in the month to {d}")
            old = next((e for e in reversed(events) if e["kind"] == "signal"), None)
            return dict(kind="signal", day=str(day), share=str(got["share"]), above={str(k): v for k, v in got["above"].items()}, closes=got["closes"], source=dict(source),
                        second={str(d): dict(second[d]) for d in sorted(second)}, disputed=disputed(day, closes, second), revised=revised(old, got["closes"]), frozen=now.isoformat())
        return self.log.append(make, deadline=v1.schedule(day)["opening"])

    def none(self, day, reason):
        """No decision was made in time. The part of the month before stays. It can only be said once it is too late."""
        def make(events, now):
            if day != _next(events):
                raise ValueError(f"The next month is {_next(events)}")
            if now < v1.schedule(day)["opening"]:
                raise ValueError("The decision can still be made")
            if not isinstance(reason, str) or not 10 <= len(reason.strip()) <= 500:
                raise ValueError("Say why in 10 to 500 characters")
            return dict(kind="none", day=str(day), reason=reason, logged=now.isoformat())
        return self.log.append(make)


def disputed(day, closes, second):
    """The averages that would vote the other way if a confirmed large move were as large as the second source says. {months: [ours, theirs]}

    Both sources agree within a point, and a level that close to an average can still fall on either side of it. Our one source decides, as fixed at
    the start. The other vote is saved beside it, so nobody can choose the nicer one later.
    """
    days, level, theirs = sorted(closes), {}, None
    for a, d in zip([None, *days], days):
        theirs = F(closes[d]) if a is None else theirs*(F(second[d]["level"], second[d]["before"]) if d in second else F(closes[d], closes[a]))
        level[d] = theirs
    ours, other = ({n: n*x[days[-1]] >= sum(x[d] for d in days[-n:]) for n in SPEEDS} for x in (closes, level))
    return {str(n): [ours[n], other[n]] for n in SPEEDS if ours[n] != other[n]}


def revised(old, closes):
    """Months whose move the source has changed since the decision before, by more than a tenth of a point. New distributions rescale all levels alike, and that is no change."""
    if old is None:
        return []
    days = sorted(set(old["closes"]) & set(closes))
    return [b for a, b in zip(days, days[1:]) if abs(F(closes[b], closes[a])-F(old["closes"][b], old["closes"][a])) > F(1, 1000)]


def rebalance(held, stuck, cash, targets, count, opens, bp, share):
    """`paper_rules._rebalance` with a part in shares. With a part of 1 it is the same, to the last bit."""
    total, idle = fsum((*held.values(), cash)), fsum(stuck.values())
    slots = count-sum(k in stuck for k in targets)
    buyable = [k for k in targets if k in opens and k not in stuck]
    wanted, fee = set(buyable), bp/10_000
    sold = fsum(v for k, v in held.items() if k not in wanted)

    def traded(free):
        return sold+fsum(abs(share*free/slots-held.get(k, 0.0)) for k in buyable)

    low, high = 0.0, total
    if total <= 0 or fee*traded(0) >= total:
        raise ValueError("Not enough capital left to trade")
    for _ in range(80):
        mid = (low+high)/2
        low, high = (low, mid) if mid+fee*traded(mid) > total else (mid, high)
    unit, amount = share*low/slots, traded(low)
    return dict(value=low+idle, traded=amount, fees=fee*amount, cash=low-unit*len(buyable), before=total+idle, holdings={**dict.fromkeys(buyable, unit), **stuck}, stuck=sorted(stuck))


def play(history, signals):
    """All books of the second portfolio, from the records of the first one and the saved brake decisions. [{day, session, share, kept, books}]

    `signals` = {decision day: part in shares, or None}. It begins with the first month that has one, in cash and with the full costs of buying, for all three books alike.
    """
    decisions, out, last = {e["day"]: e for e in history if e["kind"] == "decision"}, [], None
    for event in (e for e in history if e["kind"] == "rebalance"):
        known = max((d for d, v in signals.items() if v is not None and d <= event["day"]), default=None)     # Of this month, or of the last one that has any.
        if known is None:
            last = event
            continue
        kept, share = known != event["day"], float(F(signals[known]))
        if not 0 < share <= 1:
            raise ValueError("The part in shares lies above 0 and not above 1")
        begun, day = bool(out), date.fromisoformat(event["session"])
        elapsed = (day-date.fromisoformat(out[-1]["session"])).days if begun else 0
        opens = {k: p for k, p in event["marks"].items() if event["marked"][k] == event["session"]}
        changes = {k: rules._action(a) for k, a in event["actions"].items()}
        picks, books = [k for k, _ in decisions[event["day"]]["ranking"][:rules.PICKS]], {}
        for name, part in (("brake", share), ("full", 1.0), ("fixed", FIXED)):
            for case, (bp, yearly) in rules.CASES.items():
                held, stuck, cash = {}, {}, 1.0
                if begun:
                    book = out[-1]["books"][f"{name}.{case}"]
                    cash = book["cash"]-(book["value"]*yearly*elapsed/365)
                    for key, value in book["holdings"].items():
                        into, ratio, paid, spun = changes.get(key, (key, 1.0, 0, {}))
                        if key in event["carried"]:
                            stuck[key] = value
                            continue
                        cash += value*paid/last["marks"][key]
                        if into is not None:
                            held[into] = held.get(into, 0.0)+value*ratio*opens[into]/last["marks"][key]
                        for new, each in spun.items():
                            held[new] = held.get(new, 0.0)+value*each*opens[new]/last["marks"][key]
                books[f"{name}.{case}"] = rebalance(held, stuck, cash, picks, rules.PICKS, opens, bp, part)
        out.append(dict(day=event["day"], session=event["session"], share=share, kept=kept, books=books))
        last = event
    return out


def report(played, case=rules.MAIN):
    """Both sides, month by month. Falls are seen at the monthly trades only. Nothing here is a forecast."""
    if not played:
        return dict(months=0)
    doc = dict(months=len(played)-1, shares=[p["share"] for p in played], kept=[p["day"] for p in played if p["kept"]], books={}, against={})
    paths = {n: [p["books"][f"{n}.{case}"]["value"] for p in played] for n in BOOKS}
    for n, path in paths.items():
        peak, worst, under, run, longest = 1.0, 0.0, 0, 0, 0
        for v in path:
            peak = max(peak, v)
            run = run+1 if v < peak else 0
            worst, under, longest = min(worst, v/peak-1), under+(v < peak), max(longest, run)
        each = [p["books"][f"{n}.{case}"] for p in played]
        doc["books"][n] = dict(value=path[-1], worst_fall=worst, below_peak=under, longest_below=longest, fees=fsum(b["fees"] for b in each), traded=fsum(b["traded"] for b in each), in_cash=fsum(b["cash"]/b["value"] for b in each)/len(each))
    grown = {n: [b/a-1 for a, b in zip(path, path[1:])] for n, path in paths.items()}
    for n in ("full", "fixed"):
        # Keep the setup gap separate. The monthly changes are simple returns,
        # whereas difference includes compounding and the initial purchases.
        changes = list(zip(grown["brake"], grown[n]))
        gap = [a-b for a, b in changes]
        loss = [min(a, 0)-min(b, 0) for a, b in changes]
        profit = [max(a, 0)-max(b, 0) for a, b in changes]
        doc["against"][n] = dict(losses_avoided=fsum(max(0, g) for g in loss), profits_missed=fsum(max(0, -g) for g in profit),
                               extra_losses=fsum(max(0, -g) for g in loss), extra_profits=fsum(max(0, g) for g in profit),
                               simple_gap=fsum(gap), opening_gap=paths["brake"][0]-paths[n][0], difference=paths["brake"][-1]-paths[n][-1])
    return doc


def saved(signals):
    """{decision day: part} from a log, checked again from the levels it was made of."""
    found = {}
    events = signals.log.events()
    if events and (events[0].get("protocol") != PROTOCOL or events[0].get("fingerprint") != digest_of(PROTOCOL)):
        raise ValueError("The saved decisions belong to another protocol")
    for e in events:
        if e["kind"] == "signal":
            closes = {date.fromisoformat(d): v for d, v in e["closes"].items()}
            if e.get("disputed", {}) != disputed(date.fromisoformat(e["day"]), closes, {date.fromisoformat(d): x for d, x in e["second"].items()}):
                raise ValueError(f"The disputed votes of {e['day']} do not follow from the levels saved with it")
            if str(brake_signal.decide(date.fromisoformat(e["day"]), closes, map(date.fromisoformat, e["second"]))["share"]) != e["share"]:
                raise ValueError(f"The brake decision of {e['day']} does not follow from its levels")
            found[e["day"]] = F(e["share"])
    return found


# An invented year

def invented(months=14):
    """(history of the first portfolio, {month-end: level of the market fund}) with a fall from July to November 2027 and a rise after it. All of it is made up."""
    history, level, levels, prices = [], 100_000_000, {}, {}
    moves = {(2027, 7): -6, (2027, 8): -8, (2027, 9): -5, (2027, 10): -9, (2027, 11): -4}
    for day in brake_signal.month_ends(rules._months()[months-1], months+7):
        if (day.year, day.month) != (2026, 4):               # The invented series leaves it out too. Nothing may ever ask for it.
            level = level*(100+moves.get((day.year, day.month), 2))//100
            levels[day] = level
    for n, day in enumerate(rules._months()[:months]):
        w = v1.schedule(day)
        if v1.protected(w):
            history.append(rules.miss(history, day, "", w["ready"]))
            continue
        history.append(rules.decide(history, day, rules.fixtures(day), source="invented", captured=w["ready"], now=w["ready"]))
        last = rules._state(history)[2]
        names = {k for k, _ in history[-1]["ranking"]} | ({k for b in last["books"].values() for k in b["holdings"]} if last else set())
        opens = {k: levels[day]*(1000+(int(k[2:])*(n+3) % 41-20))//10_000 for k in names}
        history.append(rules.execute(history, day, opens, {}, observed=rules.marks_window(w)[0], source="invented"))
    return history, levels


def demo(months=14):
    clock = {}
    history, levels = invented(months)
    with TemporaryDirectory() as folder:
        signals = Signals(Path(folder)/"AEGIS", lambda: clock["now"])
        clock["now"] = v1.schedule(FIRST)["ready"]-timedelta(days=9)
        signals.start()
        for day in [m for m in rules._months()[:months] if m >= FIRST]:
            clock["now"] = v1.schedule(day)["ready"]+timedelta(minutes=5)
            stamp = clock["now"].isoformat()
            signals.decide(day, {d: levels[d] for d in brake_signal.month_ends(day)}, dict(source="invented fund", asked=stamp, answered=stamp))
        played = play(history, saved(signals))
    doc = report(played)
    print(f"AEGIS · {PROTOCOL['name']} · PREPARED, NOT SWITCHED ON\nInvented prices. The returns mean nothing. No order, nothing saved.\n")
    print("Decision     In shares   Brake    Full   Fixed")
    for p in played:
        print(f"{p['day']}   {p['share']*100:6.0f}%  "+"  ".join(f"{p['books'][n+'.'+rules.MAIN]['value']:6.4f}" for n in BOOKS))
    print(f"\n{'':8}{'worst fall':>12}{'months below peak':>19}{'costs':>9}{'in cash':>9}")
    for n, b in doc["books"].items():
        print(f"{n:8}{b['worst_fall']*100:11.1f}%{b['below_peak']:19}{b['fees']*100:8.2f}%{b['in_cash']*100:8.0f}%")
    for n, a in doc["against"].items():
        print(f"Brake against {n:6} losses avoided {a['losses_avoided']*100:5.1f} points · profits missed {a['profits_missed']*100:5.1f}"
              f" · extra losses {a['extra_losses']*100:5.1f} · extra profits {a['extra_profits']*100:5.1f}"
              f" · final value gap {a['difference']*100:+.2f} points")
    return played, doc


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--demo", action="store_true", help="An invented year")
    mode.add_argument("--protocol", action="store_true", help="What is fixed before the first real number")
    args = parser.parse_args(argv)
    if args.protocol:
        for k, v in PROTOCOL.items():
            print(f"{k:20}{v}")
        print(f"\nFingerprint {digest_of(PROTOCOL)}\nNot approved. No source is connected.")
    else:
        demo()
    return 0


if __name__ == "__main__":
    sys.exit(main())
