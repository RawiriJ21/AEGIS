"""Verify the cash ledger from tape bars and fills without calling the policy fee functions."""
from dataclasses import replace
from fractions import Fraction as F

from adaptive_risk import revised
from capital_scan import generated, scan
from risk_rehearsal import at_close, replay, require


def check(tape, profile):
    policy = revised(profile,carry_close=True)
    full = replay(tape,policy)
    cash = F(10000)
    holdings = {}
    # Default cost = 2 bp half spread and 3 bp slippage on each leg.
    for day, row in zip(tape.days[60:],full["days"],strict=True):
        marks = {b.security:b for b in day.bars}
        for key in row["fills"]:
            decision = full["decisions"][key]
            outcome = full["outcomes"][key]
            security = decision["security"]
            quantity = outcome["shares"]
            require(0 < quantity == decision["quantity"] <= decision["plan"]["shares"],"Invalid size")
            require(outcome["entry"]==marks[security].opening,"Wrong opening price")
            cash -= quantity*marks[security].opening*F(2001,2000)
            holdings[key] = quantity,security
        require(cash == row["cash"] >= 0,"Cash or settlement error")
        proceeds = F()
        for key in row["exits"]:
            quantity, _ = holdings.pop(key)
            proceeds += quantity*full["outcomes"][key]["exit"]*F(1999,2000)
        require(row["settling"]==proceeds,"Sale mismatch")
        cash += proceeds
        require(cash+sum(q*marks[s].close for q,s in holdings.values())==row["nav"],"Equity mismatch")
    require(not holdings,"Unclosed lot")
    for n in (1,5,40,90):
        snapshot = at_close(replace(tape,days=tape.days[:60+n]),policy)
        require(snapshot["receipt"]==full["days"][n-1]["receipt"],"Future changed the past")
    return len(full["days"])


if __name__=="__main__":
    total = 0
    for market in ("neutral","up","down"):
        tape = scan(generated(90,market=market,settle=True),90,settle=True).tape
        for profile in ("balanced","conservative","dynamic","aggressive"):
            total += check(tape,profile)
    print(f"{total} generated account days reconciled. All 48 earlier receipts match.")
