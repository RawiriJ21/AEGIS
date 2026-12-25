"""Frozen forecasts, each tied to one exact decision. Kept beside the ledger, so its events, IDs and reports stay as they are. Generated data only."""
from datetime import date, datetime, time
import json
import re

from aegis import NY
import sessions
from trade_ledger import _digest, _text, stamp

SCHEMA, EVENT = "aegis.forecast.v1", "net_above_zero"
FIELDS = {"probability", "event", "calibrator", "recorded"}
CARD = {"id", "event", "rule", "score_version", "base", "low", "high", "limits", "trained_to", "expires"}
CHANCE = re.compile(r"0\.\d{1,6}")


def _chance(value, name):
    """Text such as 0.55, strictly between zero and one. So 55, "55%" and a score divided by 100 without saying so are not taken for one."""
    if not isinstance(value, str) or not CHANCE.fullmatch(value) or not 0 < float(value) < 1:
        raise ValueError(f"{name} must be text such as 0.55, between 0 and 1")
    return float(value)


def check_card(card):
    """What was frozen when the calibrator was fitted. `limits` are the group borders of the reliability table, taken from training."""
    if not isinstance(card, dict) or set(card) != CARD:
        raise ValueError(f"A calibrator needs {', '.join(sorted(CARD))}")
    for name in ("id", "rule", "score_version"):
        _text(card[name], name)
    _chance(card["base"], "The base rate")
    limits = [_chance(x, "A limit") for x in card["limits"]]
    if card["event"] != EVENT or len(limits) > 4 or limits != sorted(set(limits)) or not all(type(card[k]) in (int, float) for k in ("low", "high")) or not card["low"] < card["high"]:
        raise ValueError("A calibrator needs our one event, at most four rising limits and the score range of its training")
    if not date.fromisoformat(card["trained_to"]) < date.fromisoformat(card["expires"]):
        raise ValueError("A calibrator must expire after its training ended")
    return card


class Forecasts:
    """At most one forecast per decision and event, saved before the first moment the trade could begin. Never changed."""
    def __init__(self, cards, events=()):
        self.cards = {c["id"]: check_card(c) for c in cards}
        if len(self.cards) != len(cards):
            raise ValueError("Two calibrators with one ID")
        self._events, self._found = [], {}
        self._loading = list(events)

    def add(self, ledger, key, **body):
        """`ledger` must hold the decision, and no outcome yet for it."""
        rows = {r["id"]: r for r in ledger.rows()}
        if key not in rows:
            raise ValueError("A forecast needs its decision")
        row = rows[key]
        if key in ledger.shadows() or row["outcome"] and row["outcome"].get("recorded"):
            raise ValueError("The outcome is already recorded. A forecast cannot follow it")
        event = dict(schema=SCHEMA, event="forecast", id=key, decision=_digest(row["decision"]), body=json.loads(json.dumps(body)))
        self._check(event, row["decision"])
        self._events.append(event)
        self._found[key] = event["body"]
        return key

    def _check(self, event, d):
        body = event["body"]
        if set(event) != {"schema", "event", "id", "decision", "body"} or event["schema"] != SCHEMA or event["event"] != "forecast" or not isinstance(body, dict) or set(body) != FIELDS:
            raise ValueError("Unexpected forecast fields")
        if event["decision"] != _digest(d):
            raise ValueError("The forecast belongs to another version of its decision")
        if event["id"] in self._found:
            raise ValueError("There is already a forecast for this decision. It cannot be replaced")
        card = self.cards.get(body["calibrator"])
        if card is None or body["event"] != EVENT:
            raise ValueError("Unknown calibrator or event")
        _chance(body["probability"], "A probability")
        if d["rule"] != card["rule"] or d.get("score_version") != card["score_version"]:
            raise ValueError("That calibrator was made for another rule or score version")
        if not card["low"] <= d["score"] <= card["high"]:
            raise ValueError("The score is outside everything seen in training")
        session = date.fromisoformat(d["session"])
        if not date.fromisoformat(card["trained_to"]) < session <= date.fromisoformat(card["expires"]):
            raise ValueError("The decision is inside the calibrator's training, or after its last date")
        following = sessions.DAYS[sessions.DAYS.index(session)+1]
        if not stamp(d["decided"], "decided") <= stamp(body["recorded"], "recorded") < datetime.combine(following, time(9, 30), NY):
            raise ValueError("A forecast must be saved after its decision and before the next open")

    def events(self):
        return json.loads(json.dumps(self._events))

    def linked(self, ledger):
        """{candidate ID: forecast}, checked against the finished ledger again: right decision, and saved before the trade began."""
        rows, shadows = {r["id"]: r for r in ledger.rows()}, ledger.shadows()
        for event in [*self._loading]:
            if event.get("id") not in rows:
                raise ValueError("A forecast needs its decision")
            self._check(event, rows[event["id"]]["decision"])
            self._events.append(event)
            self._found[event["id"]] = event["body"]
        self._loading = []
        for event in self._events:
            row = rows.get(event["id"])
            if row is None or event["decision"] != _digest(row["decision"]):
                raise ValueError("The forecast belongs to another version of its decision")
            outcome = shadows.get(event["id"]) or row["outcome"] or {}
            if "entered" in outcome and not stamp(event["body"]["recorded"], "recorded") < stamp(outcome["entered"], "entered"):
                raise ValueError("The forecast was saved at or after the entry")
        return json.loads(json.dumps(self._found))
