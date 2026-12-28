"""Rehearse a frozen daily setup on invented bars, independently of monthly paper trading."""
import argparse
from dataclasses import asdict, dataclass
from datetime import date, datetime, time, timezone
import hashlib
import json

from aegis import NY
import abstention
import payoffs
import sessions
from trade_ledger import Ledger, price, stamp


@dataclass(frozen=True)
class Plan:
    """The strategy proposes a decision using facts known by the close. No outcomes here."""
    experiment: str
    rule: str
    security_id: str
    session: str
    as_of: str
    decided: str
    side: str
    action: str
    reason: str
    regime: str
    score: float
    score_version: str
    stop: str
    target: str
    hold: int
    # Only for strategies with an entry zone. Without them a plan enters at any open between its stop and target, as before.
    entry_low: str | None = None
    entry_high: str | None = None
    close: str | None = None                                # The signal close. With it, a gap of 25% or more is unknown.
    note: str | None = None

    def days(self):
        i = sessions.DAYS.index(date.fromisoformat(self.session)) + 1
        return sessions.DAYS[i:i+self.hold]

    def decision(self):
        return dict(experiment=self.experiment, rule=self.rule, stage="generated",
                    security_id=self.security_id, session=self.session, decided=self.decided,
                    side=self.side, action=self.action, reason=self.reason, regime=self.regime,
                    regime_definition=abstention.DEFINITION, score=self.score, score_version=self.score_version)

    def __post_init__(self):
        Ledger().decide(**self.decision())
        if type(self.hold) is not int or not 1 <= self.hold <= 20 or len(self.days()) != self.hold:
            raise ValueError("Need 1 to 20 complete scheduled sessions")
        if self.regime not in abstention.TRENDS:
            raise ValueError("Unknown SPY state")
        close = sessions.close(date.fromisoformat(self.session))
        if stamp(self.as_of, "as_of") != close or stamp(self.decided, "decided") < close:
            raise ValueError("Use close facts and decide from that close to before the next open")
        stop, target = price(self.stop, "stop"), price(self.target, "target")
        if (target - stop) * (1 if self.side == "long" else -1) <= 0:
            raise ValueError("Stop and target are out of order")
        if (zone := (self.entry_low, self.entry_high, self.close)) != (None,)*3:
            low, high, _ = (price(x, "the entry zone and its close") for x in zone)
            if not min(stop, target) < low <= high < max(stop, target):
                raise ValueError("The entry zone must lie between stop and target")
        if self.note is not None and (not isinstance(self.note, str) or not self.note.isprintable() or not 0 < len(self.note) <= 500):
            raise ValueError("Expected a short note")


@dataclass(frozen=True)
class Bar:
    """Invented regular-session OHLC. Carry is a nonnegative incremental USD cost per share."""
    security_id: str
    day: str
    opening: str
    high: str
    low: str
    close: str
    carry: str

    def __post_init__(self):
        o, h, l, c = (price(getattr(self, k), k) for k in ("opening", "high", "low", "close"))
        if not l <= min(o, c) <= max(o, c) <= h:
            raise ValueError("Invalid daily range")
        price(self.carry, "carry", zero=True)


MODEL = "next-open.daily-touch.v2"  # Part of the receipt. Give it a new name whenever `_result` changes.


def row(plan):
    """What is saved of a plan. Fields it does not use are left out."""
    return {k: v for k, v in asdict(plan).items() if v is not None}


def _open(day):
    return datetime.combine(day, time(9, 30), NY).astimezone(timezone.utc).isoformat()


def freeze(plans):
    """Deterministic whole-batch receipt. Caller must retain it before supplying later bars."""
    plans = tuple(plans)
    if not plans or any(type(p) is not Plan for p in plans):
        raise ValueError("Expected a nonempty collection of daily plans")
    if len({(p.experiment, p.rule, p.session, p.as_of, p.regime, p.score_version) for p in plans}) != 1:
        raise ValueError("One experiment, rule, score version and decision session per batch")
    if len({p.security_id for p in plans}) != len(plans):
        raise ValueError("One plan per instrument per batch")
    data = dict(schema="aegis.shadow-setup.v1", model=MODEL, stage="generated", costs=payoffs.COSTS,
                plans=[row(p) for p in sorted(plans, key=lambda p: p.security_id)])
    return hashlib.sha256(json.dumps(data, sort_keys=True, allow_nan=False).encode()).hexdigest()


def _usd(value):
    micros = int(value*1_000_000)
    return f"{micros//1_000_000}.{micros%1_000_000:06d}"


def _result(p, bars, recorded, actions=frozenset()):
    sign = 1 if p.side == "long" else -1
    stop, target = sign*price(p.stop, "stop"), sign*price(p.target, "target")
    carry, before = 0, p.close
    for i, day in enumerate(p.days()):
        b = bars.get((p.security_id, str(day)))
        if b is None:
            return "missing session", dict(result="unknown", recorded=recorded, reason=f"Missing {day}",
                                           doubt="payoff" if i else "participation")
        if (p.security_id, str(day)) in actions:
            # The levels and the entry are in old shares. A 2 for 1 split would look like a 50% fall, and a profit for a short.
            return "corporate action", dict(result="unknown", recorded=recorded, reason=f"Corporate action on {day}",
                                            doubt="payoff" if i else "participation")
        opening = sign*price(b.opening, "open")
        if p.close is not None and 4*abs(price(b.opening, "open")-price(before, "close")) >= price(before, "close"):
            return "gap review", dict(result="unknown", recorded=recorded, reason=f"Open moved at least 25% on {day}. Check for a corporate action",
                                      doubt="payoff" if i else "participation")
        before = b.close
        if not i:
            if p.entry_low is not None and not price(p.entry_low, "zone") <= price(b.opening, "open") <= price(p.entry_high, "zone"):
                return "outside zone", dict(result="no_entry", recorded=recorded, reason="Open outside the entry zone")
            if not stop < opening < target:
                return "gap veto", dict(result="no_entry", recorded=recorded, reason="Open outside planned interval")
            entry = b.opening
        carry += price(b.carry, "carry", zero=True)
        end = sessions.close(day).isoformat()
        if opening <= stop:
            why, value, end = "gap stop", b.opening, _open(day)
        elif opening >= target:
            # Cap the favourable fill at the resting limit. No assumed improvement.
            why, value, end = "gap target", p.target, _open(day)
        else:
            lo, hi = sorted([sign*price(b.low, "low"), sign*price(b.high, "high")])
            if lo <= stop and hi >= target:
                low, high = sorted((p.stop, p.target), key=lambda x: price(x, "level"))
                return "order unknown", dict(result="unknown", recorded=recorded, reason="Both levels touched", doubt="payoff",
                                             entry=entry, exit_low=low, exit_high=high, carry=_usd(carry),
                                             basis="One of the two frozen levels was filled first")
            if lo <= stop:
                why, value = "stop", p.stop
            elif hi >= target:
                why, value = "target", p.target
            elif i+1 == p.hold:
                why, value = "time exit", b.close
            else:
                continue
        # Times for intraday touches are upper bounds, never observed fill times.
        return why, dict(result="traded", entered=_open(p.days()[0]), exited=end,
                         entry=entry, exit=value, carry=_usd(carry), recorded=recorded)


def replay(plans, receipt, bars, *, recorded, actions=()):
    """Settle one batch after its longest horizon. Missing bars never imply a zero return.

    `actions` lists every (security ID, day) with a split, payout or other corporate action. A trade still open then has an unknown
    payoff. The bars cannot show this themselves, so the caller must have looked.
    """
    plans = tuple(plans)
    if freeze(plans) != receipt:
        raise ValueError("Plans or costs changed after freeze")
    now = stamp(recorded, "recorded")
    if now < max(sessions.close(p.days()[-1]) for p in plans):
        raise ValueError("Wait for the complete observation window")
    ledger, keys, index, reasons = Ledger(), {}, {}, {}
    allowed = {(p.security_id, str(day)) for p in plans if p.action != "capacity" for day in p.days()}
    for p in plans:
        keys[p.security_id] = ledger.decide(**p.decision())
    for b in bars:
        if type(b) is not Bar:
            raise ValueError("Expected a daily bar")
        key = b.security_id, b.day
        if key in index or key not in allowed:
            raise ValueError("Duplicate or unexpected instrument/session")
        index[key] = b
    actions = frozenset(actions)
    if odd := actions - allowed:
        raise ValueError(f"Corporate action for an unexpected instrument/session: {sorted(odd)[0]}")
    for p in plans:
        key = keys[p.security_id]
        if p.action == "capacity":
            reasons[key] = "capacity"
            continue
        reasons[key], result = _result(p, index, recorded, actions)
        settle = ledger.shadow if p.action == "abstain" else ledger.resolve
        settle(key, **result)
    return ledger, reasons


def demo():
    batch = [Plan("fixture", "demo.v1", name, "2025-03-07", "2025-03-07T21:00:00Z",
                  "2025-03-07T21:01:00Z", side, action, "Invented example", "mixed", score,
                  "demo.score.v1", stop, target, 2)
             for name, side, action, score, stop, target in (
                 ("SIM-A", "long", "enter", 8, "95", "110"),
                 ("SIM-B", "short", "abstain", 3, "105", "90"),
                 ("SIM-C", "long", "enter", 7, "95", "110"))]
    receipt = freeze(batch)
    bars = [Bar("SIM-A", "2025-03-10", "100", "102", "96", "101", "0"),
            Bar("SIM-A", "2025-03-11", "91", "100", "90", "99", "0.01"),
            Bar("SIM-B", "2025-03-10", "100", "101", "88", "91", "0.01"),
            Bar("SIM-C", "2025-03-10", "100", "111", "90", "108", "0")]
    ledger, reasons = replay(batch, receipt, bars, recorded="2025-03-11T20:01:00Z")
    return dict(receipt=receipt, plans=[asdict(p) for p in batch], reasons=reasons,
                events=ledger.events(), costs=payoffs.COSTS.copy(), probability="No calibrated probability")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", required=True, action="store_true")
    parser.parse_args()
    print(json.dumps(demo(), indent=2, allow_nan=False))
