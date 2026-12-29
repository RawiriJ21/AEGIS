"""What the independent review found in the risk engine: input, expected, observed. Invented numbers. Run: PYTHONPATH=. python3.13 -B examples/risk-counterexamples.py"""
from dataclasses import replace
from fractions import Fraction as F
from statistics import mean, stdev

import adaptive_risk as risk
import risk_comparison as comparison
import risk_rehearsal as rr
import risk_second as second


def setup(name, **more):
    return risk.Setup(**dict(dict(key=name, issuer=name, sector="Sector "+name, low=F(100), high=F(100), stop=F(98), volume=F(10**9), score=100, regime="rising", vol_bp=100), **more))


def show(title, *lines):
    print(f"\n{title}\n  "+"\n  ".join(lines))


def main():
    usd, balanced, dynamic = (lambda x: f"{float(x):,.2f}"), risk.preset("balanced"), risk.preset("dynamic")

    first, _ = risk.reserve(balanced, risk.Budget(F(10000), F(10000)), setup("A"), peak=F(10000))
    lines = [f"A gets {first['shares']} shares at 100, exactly its 10%. Buying costs 0.50, so equity is 9,999.50."]
    for mark in (99, 100, 101):
        equity = F("8999.5")+10*mark
        d, _ = risk.reserve(balanced, risk.Budget(equity, F("8999.5"), (risk.Lot("A", "Sector A", 10, F(mark), F(98)),)), setup("B"), peak=max(F(10000), equity))
        lines.append(f"A at {mark}: B, another issuer in another sector, gets {d['shares']} shares {d['reasons']}")
    show("1. A full position blocks the whole account, unless it falls", *lines)

    c = risk.Circuit.start(10000)
    day = second.sessions.DAYS[second.sessions.DAYS.index(second.date(2025, 1, 21))]
    c = c.mark(balanced, day, "open", F(10000)).mark(balanced, day, "close", F(9750))
    after = second.sessions.DAYS[second.sessions.DAYS.index(day)+1]
    show("2. A loss of 2.5% by the close pauses nothing", f"{day} close: {c.reasons()}", f"{after} opening at the same value: {c.mark(balanced, after, 'open', F(9750)).reasons() or 'no pause'}",
         "Buys happen only at openings, and replay ignores the daily pause when it reserves in the evening. So only a fall between two bars can use it.")

    losses = (F(-500),)+(F(21),)*19
    book = risk.Budget(F(10000), F(10000))
    lines = []
    for title, seen in (("20 dates, sum -101 bp", losses), ("then one more LOSING date of -1 bp", losses+(F(-1),))):
        d, _ = risk.reserve(risk.preset("dynamic", "evidence"), book, setup("B", stop=F(95)), peak=F(10000), evidence=seen)
        lines.append(f"{title}: budget {usd(d['budget'])}, {d['shares']} shares")
    show("3. One more loss doubles the budget", *lines, "The old large loss leaves the window of 20 dates.")

    held = risk.Budget(F(10000), F(9500), (risk.Lot("Alphabet", "Tech", 5, F(100), F(98)),))
    show("4. Unknown sectors and other spellings pass", *(f"issuer {i!r}, sector {s!r}: {risk.reserve(balanced, held, setup('B', issuer=i, sector=s, correlation_bp=0), peak=F(10000))[0]['shares']} shares" for i, s in (("Alphabet", "Tech"), ("alphabet", "Tech"), ("Other", "Unknown"))))

    fee = risk.preset("dynamic", minimum=F(1)).fee
    show("5. The one-share control can turn a missed winner into a loss avoided", f"+1% on 100 shares at 100, ticket minimum 1: {usd(100-fee(F(10000))-fee(F(10100)))}", f"the same trade with one share: {usd(1-fee(F(100))-fee(F(101)))}",
         "Without a minimum, a share at 300 that falls 1% still outweighs a share at 10 that gains 10%.")

    tape = rr.demo()
    book = rr.replay(tape, replace(dynamic, method="fixed"))
    key = next(k for k, o in book["outcomes"].items() if o["reason"] == "stop")
    signal, end = next(s for d in tape.days for s in d.signals if s.key == key), book["outcomes"][key]["day"]
    wide = replace(tape, days=tuple(replace(d, bars=tuple(replace(b, high=max(b.high, signal.target)) if b.security == signal.security else b for b in d.bars)) if d.day == end else d for d in tape.days))
    try:
        said = "accepted" if comparison.compare(wide, dynamic) else ""
    except ValueError as exc:
        said = str(exc)
    show("6. One day that touches both levels ends the comparison of all five methods", said, "Leaving such paths out of a study would leave out the wildest days.")

    lines = []
    for drift, name in ((-0.003, "falling"), (0, "flat"), (0.003, "rising")):
        fixed, same = [], []
        for seed in range(12):
            tape = second.market(seed, 45, drift)
            mine, full = (comparison.metrics(rr.replay(tape, replace(dynamic, method=m))) for m in ("adaptive", "fixed"))
            low, high = F(1, 100), F(1)
            for _ in range(9):                                 # One constant smaller size with the same average exposure.
                middle = (low+high)/2
                small = comparison.metrics(rr.replay(tape, replace(dynamic, method="fixed", scale=middle)))
                low, high = (middle, high) if small["mean_exposure"] < mine["mean_exposure"] else (low, middle)
            fixed.append(float(mine["net"]-full["net"]))
            same.append(float(mine["net"]-small["net"]))
        lines.append(f"{name:8} adaptive minus fixed {mean(fixed):+7.0f} · minus a plain smaller size {mean(same):+5.0f} (standard error {stdev(same)/12**.5:.0f})")
    show("7. Against the same exposure the advantage is gone (12 invented markets each, no study)", *lines)


if __name__ == "__main__":
    main()
