"""One frozen row per candidate, with outcomes appended later. In memory only. No prices are fetched."""
from datetime import date, datetime, time
from fractions import Fraction
import hashlib
import json
import re

from aegis import NY
import sessions

SCHEMA = "aegis.trade-ledger.v1"
SHADOW_SCHEMA = "aegis.shadow.v1"
STAGES = ("generated", "inspected", "reserve", "forward")
SIDES = ("long", "short")
ACTIONS = ("enter", "abstain", "capacity")
STATES = ("traded", "abstained", "no_entry", "unknown", "capacity")
IDENTITY = ("experiment", "rule", "stage", "security_id", "side", "decided")
OPTIONAL = ("regime_definition", "regime", "score", "score_version")
DECISION = (*IDENTITY, "session", "action", "reason")
PRICE = re.compile(r"\d{1,7}(?:\.\d{1,6})?")
OUTCOMES = {
    "traded": ("entered", "exited", "entry", "exit", "carry"),
    "no_entry": ("reason",),
    "unknown": ("reason", "doubt"),
}
# Only for an unknown outcome whose possible exits are established. All or none.
BOUNDS = ("entry", "exit_low", "exit_high", "carry", "basis")


def _text(value, name):
    if not isinstance(value, str) or not value.strip() or not value.isprintable() or len(value) > 200:
        raise ValueError(f"Expected short text for {name}")
    return value


def stamp(value, name):
    _text(value, name)
    moment = datetime.fromisoformat(value)
    if moment.utcoffset() is None:
        raise ValueError(f"{name} needs a UTC offset")
    return moment


def price(value, name, *, zero=False):
    """Exact USD per share from text, so nothing is rounded to a cent on the way in."""
    if not isinstance(value, str) or not PRICE.fullmatch(value) or (Fraction(value) == 0 and not zero):
        raise ValueError(f"Expected a plain positive price for {name}")
    return Fraction(value)


def _keys(doc, required, optional, name):
    if not isinstance(doc, dict) or not set(required) <= set(doc) <= set(required) | set(optional):
        raise ValueError(f"Unexpected or missing {name} fields")


def _digest(doc):
    return hashlib.sha256(json.dumps(doc, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def candidate_id(decision):
    """The same candidate always gets the same ID, whatever else is recorded about it."""
    facts = {k: decision[k] for k in IDENTITY}
    facts["decided"] = stamp(facts["decided"], "decided").astimezone(NY).isoformat()
    return _digest(facts)[:20]


def check_decision(d):
    _keys(d, DECISION, OPTIONAL, "decision")
    for key in ("experiment", "rule", "security_id", "reason"):
        _text(d[key], key)
    if d["stage"] not in STAGES or d["side"] not in SIDES or d["action"] not in ACTIONS:
        raise ValueError("Unknown stage, side or action")
    session = date.fromisoformat(d["session"])
    if session not in sessions.DAY_SET or str(session) != d["session"]:
        raise ValueError("Decision session is not a scheduled US session")
    following = sessions.DAYS.index(session)+1
    if following == len(sessions.DAYS):
        raise ValueError("No later session in the calendar")
    decided = stamp(d["decided"], "decided").astimezone(NY)
    # A decision may be logged after its session, but only before the next regular open.
    if not session <= decided.date() or decided >= datetime.combine(sessions.DAYS[following], time(9, 30), NY):
        raise ValueError("Decision time does not belong to its session")
    if ("regime" in d) != ("regime_definition" in d) or ("score" in d) != ("score_version" in d):
        raise ValueError("Name the definition of every regime label and score")
    for key in ("regime", "regime_definition", "score_version"):
        if key in d:
            _text(d[key], key)
    if "score" in d and (type(d["score"]) not in (int, float) or d["score"] != d["score"]
                         or abs(d["score"]) == float("inf")):
        raise ValueError("A score must be a finite number")


def check_outcome(o, decision):
    result = o.get("result") if isinstance(o, dict) else None
    if result not in OUTCOMES:
        raise ValueError("Unknown outcome result")
    _keys(o, ("result", "recorded", *OUTCOMES[result]), BOUNDS if result == "unknown" else (), "outcome")
    decided, recorded = stamp(decision["decided"], "decided"), stamp(o["recorded"], "recorded")
    if recorded < decided:
        raise ValueError("Outcome recorded before its decision")
    if result == "traded":
        entered, exited = stamp(o["entered"], "entered"), stamp(o["exited"], "exited")
        if not decided <= entered <= exited <= recorded:
            raise ValueError("Trade times are out of order")
        price(o["entry"], "entry")
        price(o["exit"], "exit")
        price(o["carry"], "carry", zero=True)
        return
    _text(o["reason"], "reason")
    if result == "unknown":
        # Did it enter at all, or did it enter with an unknown exit?
        if o["doubt"] not in ("participation", "payoff"):
            raise ValueError("State whether the entry or only the payoff is in doubt")
        given = [k for k in BOUNDS if k in o]
        if given and len(given) != len(BOUNDS):
            raise ValueError("Bounds need an entry, both exits, carry and their basis")
        if given:
            _text(o["basis"], "basis")
            price(o["entry"], "entry")
            price(o["carry"], "carry", zero=True)
            if price(o["exit_low"], "exit_low") > price(o["exit_high"], "exit_high"):
                raise ValueError("Exit bounds are reversed")


class Ledger:
    """Append only. A decision never changes. Only an unknown outcome can be settled later."""
    def __init__(self, events=()):
        self._events, self._decisions, self._outcomes, self._shadows = [], {}, {}, {}
        for event in events:
            self._add(event)

    def _add(self, event):
        event = json.loads(json.dumps(event, allow_nan=False))
        kind = event.get("event") if isinstance(event, dict) else None
        _keys(event, ("schema", "event", "id", "body") + (("decision",) if kind in ("outcome", "shadow") else ()), (), "event")
        schema = SHADOW_SCHEMA if kind == "shadow" else SCHEMA
        if event["schema"] != schema or kind not in ("decision", "outcome", "shadow"):
            raise ValueError("Unexpected ledger event")
        key, body = event["id"], event["body"]
        if kind == "decision":
            check_decision(body)
            if key != candidate_id(body):
                raise ValueError("Candidate ID does not match its decision")
            if key in self._decisions:
                same = self._decisions[key] == body
                raise ValueError("Duplicate decision" if same else "Conflicting decision for one candidate")
            self._decisions[key] = body
        else:
            if key not in self._decisions:
                raise ValueError("Outcome without a decision")
            decision = self._decisions[key]
            if event["decision"] != _digest(decision):
                raise ValueError("Outcome refers to a different version of its decision")
            if kind == "shadow":
                if decision["action"] != "abstain":
                    raise ValueError("Shadow results need an abstention")
                outcomes = self._shadows
            else:
                if decision["action"] != "enter":
                    raise ValueError("Only an attempted entry has an outcome. Shadow results use shadow()")
                outcomes = self._outcomes
            check_outcome(body, decision)
            if key in outcomes:
                before = outcomes[key]
                if before["result"] != "unknown":
                    raise ValueError("Final outcome already recorded")
                if stamp(body["recorded"], "recorded") <= stamp(before["recorded"], "recorded"):
                    raise ValueError("A later outcome needs a later record time")
            outcomes[key] = body
        self._events.append(event)
        return key

    def decide(self, **facts):
        return self._add(dict(schema=SCHEMA, event="decision", id=candidate_id(facts), body=facts))

    def resolve(self, key, **facts):
        if key not in self._decisions:
            raise ValueError("Outcome without a decision")
        return self._add(dict(schema=SCHEMA, event="outcome", id=key, decision=_digest(self._decisions[key]), body=facts))

    def shadow(self, key, **facts):
        """Record a hypothetical replay against the original abstain decision."""
        if key not in self._decisions:
            raise ValueError("Shadow without a decision")
        return self._add(dict(schema=SHADOW_SCHEMA, event="shadow", id=key,
                              decision=_digest(self._decisions[key]), body=facts))

    def shadows(self):
        """Separate copy so hypothetical trades never reach rows() or the main result."""
        return json.loads(json.dumps(self._shadows))

    def events(self):
        """A copy of the full history, including outcomes that were settled later."""
        return json.loads(json.dumps(self._events))

    def rows(self):
        """Exactly one row per candidate. An entry without an outcome is unknown, never zero."""
        result = []
        for key, decision in self._decisions.items():
            outcome = self._outcomes.get(key)
            if decision["action"] != "enter":
                state, outcome = {"abstain": "abstained", "capacity": "capacity"}[decision["action"]], None
            else:
                outcome = outcome or dict(result="unknown", reason="No outcome recorded", doubt="participation")
                state = outcome["result"]
            result.append(json.loads(json.dumps(dict(id=key, state=state, decision=decision, outcome=outcome))))
        return result
