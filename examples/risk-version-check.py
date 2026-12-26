"""Controlled USD examples only. Run with PYTHONPATH=. python3.13 -B examples/risk-version-check.py"""
from dataclasses import replace

import adaptive_risk as risk
from risk_comparison import compare_fills
from risk_rehearsal import Bar, Signal, Day, Tape, demo, replay
import sessions


def fixture(event, win):
    """Only the outcome of the second idea changes across the two futures."""
    original = demo(9)
    assets = (original.assets[0], original.assets[-1])
    a, b = [asset.security for asset in assets]
    ordinary = Bar(a,100,101,99,100,10**6)
    days = []
    for i,row in enumerate(original.days):
        close = sessions.close(row.day)
        x, y = ordinary, replace(ordinary,security=b)
        offers = ()
        if i == 60:
            offers = (Signal("first",a,close,100,100,98,105,5,100,"rising"),)
        if event == "carry" and i >= 62:
            x = Bar(a,70,71,69,70,10**6)
        if i == 62:
            offers = (Signal("second",b,close,100,100,95,105,1,100,"rising"),)
        if i == 63:
            y = Bar(b,100,106,99,105,10**6) if win else Bar(b,100,101,94,95,10**6)
        days.append(Day(row.day,(x,y),offers))
    return Tape("controlled decision pair",assets,tuple(days))


if __name__ == "__main__":
    for event in ("drift","carry"):
        before = risk.preset("balanced") if event=="drift" else risk.revised("balanced")
        after = risk.revised("balanced",carry_close=event=="carry")
        for cost in (1,2):
            for win in (False,True):
                tape = fixture(event,win)
                a,b = (replay(tape,p,costs=cost) for p in (before,after))
                diff = compare_fills(a,b)
                q1,q2 = (book["decisions"]["second"]["quantity"] for book in (a,b))
                if (event=="carry") != (q1 > q2) or (diff["delta"] > 0) != (win == (q2>q1)):
                    raise ValueError("Unexpected direction or missing trade-off")
                print(event,cost,"× costs","win" if win else "loss",q1,"to",q2,
                      "shares, net USD change",float(diff["delta"]))
