"""Run from the repository root with PYTHONPATH=. python3.13 -B examples/check-risk-cash.py"""
from dataclasses import replace
from fractions import Fraction as F

import risk_rehearsal as rr
from risk_comparison import compare


def reconcile(tape, account, times):
    def fee(value):
        return times * (max(1, F(value, 2000)) + F(value, 2000))

    cash, positions = F(8700), {}
    for day, raw in zip(account["days"], tape.days[60:], strict=True):
        prices = {bar.security: bar for bar in raw.bars}
        for key in day["fills"]:
            d = account["decisions"][key]
            value = prices[d["security"]].opening * d["quantity"]
            cash -= value + fee(value)
            assert cash >= 0 and key not in positions
            positions[key] = d
        for key in day["exits"]:
            out = account["outcomes"][key]
            d = positions.pop(key)
            assert d["quantity"] == out["shares"]
            value = out["exit"] * out["shares"]
            cash += value - fee(value)
        assert day["nav"] == cash + sum(d["quantity"] * prices[d["security"]].close
                                        for d in positions.values())
    assert not positions
    return cash - 8700


def winners():
    """Single isolated opportunity. Every entry reaches its target in one session."""
    tape = rr.demo(10)
    asset = tape.assets[0]
    days = []
    for i, row in enumerate(tape.days):
        signal = rr.Signal(str(i),asset.security,rr.sessions.close(row.day),
                           100,100,95,105,1,80,"rising")
        days.append(rr.Day(row.day,(rr.Bar(asset.security,100,105,99,100,10**6),),
                           (signal,) if 60 <= i < 69 else ()))
    return replace(tape,assets=(asset,),days=tuple(days))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions are required")
    tape = rr.demo(42)
    checks = 0
    for name in ("conservative","balanced","aggressive","dynamic"):
        p = rr.risk.preset(name, minimum=1, commission=5)
        result = compare(tape,p,8700)
        for times, group in result["cases"].items():
            for record in group.values():
                assert reconcile(tape,record["account"],times) == record["metrics"]["net"]
                checks += len(record["account"]["days"])
    print(checks, "reconciled account-days, 40 paths")
    for times, group in compare(winners(),rr.risk.preset("dynamic"))["cases"].items():
        difference = group["adaptive"]["difference"]
        assert difference["missed"] > 0 and difference["avoided"] == 0
        assert difference["delta"] == -difference["missed"]
        print(times, "× costs · all-winner fixture · USD missed", float(difference["missed"]))
