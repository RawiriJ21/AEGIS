"""The forward journal: every decision is saved before the next opening, and nothing in it can be changed later.

It keeps the prices and notices themselves, so a decision can only use what was already in the journal. Practice and counted runs live in their
own folders with their own receipts, and no decision or result of one uses the other. Saving, receipts and recovery are those of `shadow_journal`.
"""
from datetime import date, datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

import forward_check
import forward_prices as prices
import forward_rules as rules
import forward_settle
import forward_swing
import forward_universe
import sessions
import shadow_journal
import snapshots

SCHEMA, FOLDER = "aegis.forward-journal.v1", "forward-swing-v1"
PRACTICE, COUNTED = "practice", "counted"
SOURCES = {"prices", "second", "actions", "actions_second"}
SPECIFICATION = rules.HERE/"docs"/"forward"/"SPECIFICATION.md"
Missing, Interrupted = shadow_journal.Missing, shadow_journal.Interrupted


class _Store(shadow_journal.Journal):
    schema = SCHEMA

    def __init__(self, folder, receipts, clock):
        self.folder, self.receipts, self.clock = folder, receipts, clock


def _text(value, name, most=500):
    if not isinstance(value, str) or not value.strip() or not value.isprintable() or len(value) > most:
        raise ValueError(f"Expected short text for {name}")
    return value


def due(history):
    """The next session that needs a record, or None after the last one."""
    if not history:
        raise ValueError("Start the journal first")
    done = [e["session"] for e in history if e["kind"] in ("session", "missed")]
    day, last = rules.after(rules.session(done[-1])) if done else rules.session(history[0]["first"]), history[0]["last"]
    return None if last and str(day) > last else day


def _passed(facts, universe, now):
    """The start of the counted run rests on a practice run that passed. `facts["practice"]` is what `forward_report.practised` found in its journal."""
    p, first = facts["practice"], rules.session(facts["first"])
    if not isinstance(p, dict) or set(p) != {"receipt", "records", "first", "last", "evening", "over", "trades", "same"} or type(p["trades"]) is not int or not shadow_journal.HEX.fullmatch(p["receipt"]):
        raise ValueError("The counted run needs a practice run that has passed")
    if p["same"] != rules.digest([rules.digest(universe), facts["sources"], facts["nature"], facts["code"], facts["specification"]]):
        raise ValueError("Practice had other companies, sources, code or rules. What was not practised cannot be counted")
    if p["trades"] < 1 or rules.session(p["last"]) != rules.after(rules.session(p["first"]), rules.PRACTISED-1) or rules.moment(p["over"]) != rules.window(rules.matures(rules.session(p["last"])))[0] or now < rules.moment(p["over"]):
        raise ValueError(f"Practice needs {rules.PRACTISED} evenings whose trades are all over, and one trade that was filled")
    if first != rules.upcoming(now) or first <= rules.session(p["evening"]):
        raise ValueError(f"Only the next session can be the first one that counts. That is {rules.upcoming(now)}, if practice has not decided it")
    if facts["nature"] == prices.REAL and not rules.moment(p["over"]).astimezone(rules.NZ).date() <= date.fromisoformat(facts["approval"]["on"]) <= now.astimezone(rules.NZ).date():
        raise ValueError("The counted run needs its own approval, given after practice was over. The one for practice is not enough")


def _begin(run, facts, now):
    """The frozen start. `facts` = {universe, sources, first, last, nature, specification, code, approval, practice}."""
    first, nature, universe = rules.session(facts["first"]), facts["nature"], facts["universe"]
    if nature not in (prices.INVENTED, prices.REAL):
        raise ValueError("Say whether the data is invented or real")
    if nature == prices.REAL and not (isinstance(facts["approval"], dict) and set(facts["approval"]) == {"by", "on", "words"} and all(_text(v, "approval") for v in facts["approval"].values())):
        raise ValueError("Real data needs Rawiri's own approval, with the name, the day and the words")
    if nature == prices.INVENTED and facts["approval"] is not None:
        raise ValueError("An invented run needs no approval")
    if facts["last"] is not None and rules.session(facts["last"]) < first:
        raise ValueError("The last session lies before the first one")
    if now >= sessions.close(first):
        raise ValueError(f"Start before {first} has closed. A session that is over cannot be added")
    forward_universe.check(universe, sessions.close(first))
    s = facts["sources"]
    if not isinstance(s, dict) or set(s) != SOURCES or any(p is not None and (p not in prices.PROVIDERS or prices.PROVIDERS[p]["nature"] != nature) for p in s.values()) or not s["prices"] or not s["actions"] or s["prices"] == s["second"] or s["actions"] == s["actions_second"]:
        raise ValueError(f"Name a source of prices and one of corporate actions, both {nature}")
    if any("price" not in prices.PROVIDERS[s[k]] for k in ("prices", "second") if s[k]) or any("actions" not in prices.PROVIDERS[s[k]] for k in ("actions", "actions_second") if s[k]):
        raise ValueError("That source does not give this kind of data")
    if not all(isinstance(facts[k], str) and shadow_journal.HEX.fullmatch(facts[k]) for k in ("specification", "code")):
        raise ValueError("The start needs the checksums of the specification and the code")
    if run == COUNTED:
        _passed(facts, universe, now)
    elif facts["practice"] is not None:
        raise ValueError("Practice rests on nothing before it")
    elif universe["cutoff"] != str(rules.cutoff(first)):
        raise ValueError(f"The companies of a practice from {first} are chosen from closes up to {rules.cutoff(first)}")
    return dict(kind="start", schema=SCHEMA, version=rules.VERSION, experiment=rules.EXPERIMENT, run=run, nature=nature, first=str(first), last=facts["last"], strategy=rules.RULE, hold=rules.HOLD, costs=rules.COSTS, borrow=rules.BORROW,
                code=facts["code"], specification=facts["specification"], sources=s, approval=facts["approval"], universe=rules.digest(universe), companies=universe["size"], practice=facts["practice"], sizing=None, inputs=rules.digest(facts))


def _known(universe):
    return {rules.BENCHMARK, *(m["security_id"] for m in universe["members"])}


def _batch(history, universe, batch, now):
    prices.check(batch, now, history[0]["nature"], _known(universe))
    if batch["provider"] not in history[0]["sources"].values():
        raise ValueError(f"{batch['provider']} is not one of the frozen sources")
    key = rules.digest(batch)
    if any(e["kind"] == "batch" and e["inputs"] == key for e in history):
        raise ValueError("This very answer is already saved")
    more = dict(session=batch["session"], rows=len(batch["rows"]), errors=len(batch["errors"])) if batch["kind"] == prices.PRICES else dict(first=batch["first"], last=batch["last"], rows=len(batch["rows"]))
    return dict(kind="batch", data=batch["kind"], provider=batch["provider"], received=batch["received"], inputs=key, **more)


def _decide(history, universe, view, now):
    day, start = due(history), history[0]
    if day is None:
        raise ValueError("The last session of this run is over")
    begin, end = rules.window(day)
    if not begin <= now < end:
        raise ValueError(f"{day} can only be decided from {rules.nz(begin)} until {rules.nz(end)}")
    recent = {str(rules.after(day, -n)) for n in range(1, rules.HOLD+1)}
    earlier = [p for e in history if e["kind"] == "session" and e["session"] in recent for p in e["plans"]]
    asked = view.received.get((prices.PRICES, start["sources"]["prices"]), now)
    made = forward_swing.decide(view, universe["members"], day, min(asked, now) if asked >= begin else begin, now, earlier, start["run"])
    names = [p["security_id"] for p in made["plans"]]
    if len(set(names)) != len(names) or set(names) & set(made["passed"]) or set(names) | set(made["passed"]) != {m["security_id"] for m in universe["members"]}:
        raise ValueError("Every company needs exactly one verdict")
    saved = [e for e in history if e["kind"] == "batch"]
    return dict(kind="session", **made, evidence=dict(batches=len(saved), latest=saved[-1]["inputs"] if saved else None), benchmark=view.bar(rules.BENCHMARK, day)[1],
                one_source=sum(not view.confirmed(n, day) for n in _known(universe) if view.bar(n, day)[0]), tickers={m["security_id"]: t for m in universe["members"] if (t := forward_universe.ticker(m, day, view.renames())) != m["ticker"]})


def _missed(history, reason, now):
    day = due(history)
    if day is None or now < rules.window(day)[1]:
        raise ValueError(f"{day or 'Nothing'} can still be decided")
    return dict(kind="missed", session=str(day), reason=_text(reason, "reason"))


def outcomes(history):
    """{plan ID: its result}. A known result stands, and only an unknown or withheld one can be replaced."""
    found = {}
    for e in history:
        if e["kind"] == "results":
            found.update(e["results"])
    return found


def _settle(history, view, batches, day, now):
    """Every plan of one session, after its longest trade. Nothing is given by hand: all of it comes from the saved batches."""
    event = next((e for e in history if e["kind"] == "session" and e["session"] == day), None)
    if event is None or not event["plans"]:
        raise ValueError(f"{day} has no plans to settle")
    ready = rules.window(rules.matures(rules.session(day)))[0]
    if now < ready:
        raise ValueError(f"The trades of {day} are complete from {rules.nz(ready)}")
    start, known, results = history[0], outcomes(history), {}
    i = rules.index(day)+1
    days = sessions.DAYS[i:i+rules.HOLD]
    spy = view.path(rules.BENCHMARK, days)
    for plan in event["plans"]:
        if known.get(plan["id"], {}).get("result") in (forward_settle.TRADED, forward_settle.NO_ENTRY):
            continue
        path = view.path(plan["security_id"], days)
        one, two = forward_settle.first(plan, path, spy), forward_check.second(plan, batches, start["sources"])
        if wrong := forward_check.differences(one, two):
            one = dict(result="withheld", reason="The two calculations differ", differences=wrong)
        elif one["result"] == forward_settle.TRADED:
            one["tougher"] = forward_settle.tougher(plan, path)
        if known.get(plan["id"]) != one:
            results[plan["id"]] = one
    if not results:
        raise ValueError(f"Nothing new is known about {day}")
    return dict(kind="results", session=day, results=results)


class Journal:
    """One run. `receipts` should lie on another drive. The clock is the journal's own, never the caller's word."""
    def __init__(self, root, run, receipts=None, clock=lambda: datetime.now(timezone.utc), nature=prices.INVENTED):
        root = Path(root).resolve()
        if run not in (PRACTICE, COUNTED):
            raise ValueError("Choose the practice run or the counted run")
        private, inside = snapshots.ROOT.resolve(), False
        inside = root == private or private in root.parents
        if nature == prices.REAL and not rules.ACTIVE:
            raise ValueError("Locked. Rawiri has not switched the forward run on")
        if inside != (nature == prices.REAL):
            raise ValueError("Invented runs stay out of the private data folder, and real ones stay in it")
        if any((p/".git").exists() for p in (root, *root.parents)):
            raise ValueError("A journal may not lie in a Git repository")
        self.root, self.run, self.nature = root, run, nature
        self.slips = (Path(receipts).resolve() if receipts else root/"forward-receipts")/run
        self.store = _Store(root/FOLDER/run, self.slips, clock)
        self._view = self._done = self._names = None

    def records(self):
        return self.store.records()

    def history(self):
        events = [r["event"] for r in self.records()]
        if events and (events[0]["run"], events[0]["nature"]) != (self.run, self.nature):
            raise ValueError(f"This is the {events[0]['run']} journal with {events[0]['nature']} data, in the wrong place")
        return events

    def _saved(self, history, inputs):
        """(universe, view, batches) as of the end of this history."""
        keys = [e["inputs"] for e in history if e["kind"] == "batch"]
        if self._done is None or keys[:len(self._done)] != self._done:
            self._view, self._done = prices.View(history[0]["sources"]), []
        for key in keys[len(self._done):]:
            self._view.add(inputs[key])
        self._done = keys
        return inputs[history[0]["inputs"]]["universe"], self._view, [inputs[k] for k in keys]

    def _frozen(self, history):
        if history[0]["code"] != rules.code():
            raise ValueError("The code has changed since the start. That is another experiment, with a journal of its own")

    def start(self, universe, sources, first, last=None, *, approval=None, practice=None):
        """`practice` = the journal of the practice run, for the counted run only. It is read once, here, and no price or result is taken over."""
        if practice is not None:
            import forward_report                            # It imports this module.
            practice = forward_report.practised(practice, self.store._now())
        facts = json.loads(rules.encode(dict(universe=universe, sources=sources, first=str(first), last=None if last is None else str(last), nature=self.nature, approval=approval, practice=practice, code=rules.code(), specification=sha256(SPECIFICATION.read_bytes()).hexdigest())))
        def make(history, now):
            if history:
                raise ValueError("This run has already started")
            return _begin(self.run, facts, now)
        return self.store._append(make, facts, lambda e: sessions.close(date.fromisoformat(e["first"])))

    def _with(self, make):
        """`make(history, universe, view, batches, now)` on everything saved, under the lock of the store."""
        inputs = self.store._inputs()
        def build(history, now):
            if not history or (history[0]["run"], history[0]["nature"]) != (self.run, self.nature):
                raise ValueError("Start the journal first")
            self._frozen(history)
            return make(history, *self._saved(history, inputs), now)
        return build

    def add(self, batch):
        """Save one answer with prices or corporate actions, exactly as it came."""
        batch = json.loads(rules.encode(batch))
        if self._names is None:                              # The universe never changes after the start.
            if not (history := self.history()):
                raise ValueError("Start the journal first")
            self._names = self.store._inputs()[history[0]["inputs"]]["universe"]
        universe = self._names
        return self.store._append(lambda h, now: _batch(h, universe, batch, now), batch)

    def decide(self):
        """The next session, from the saved prices alone. It must be saved before the next opening."""
        return self.store._append(self._with(lambda h, universe, view, batches, now: _decide(h, universe, view, now)), until=lambda e: rules.opening(rules.after(rules.session(e["session"]))))

    def miss(self, reason):
        return self.store._append(lambda h, now: _missed(h, reason, now))

    def settle(self, day):
        return self.store._append(self._with(lambda h, universe, view, batches, now: _settle(h, view, batches, str(day), now)))

    def recover(self):
        return self.store.recover()

    def backup(self, target):
        """A complete copy, opened again and worked out again, before the journal says that it exists."""
        copy = Journal(target, self.run, self.slips.parent, self.store.clock, self.nature)
        if copy.store.folder.exists():
            raise ValueError("There is already a journal in that folder. Nothing was replaced")
        records = self.records()
        with snapshots.database(self.store.folder, False) as db, snapshots.database(copy.store.folder, True) as new:
            db.backup(new)
        if [r["digest"] for r in copy.records()] != [r["digest"] for r in records]:
            raise ValueError("The copy differs from the journal")
        copy.verify()
        return self.store._append(lambda h, now: dict(kind="backup", records=len(records), receipt=records[-1]["digest"], checked=True))

    def verify(self):
        """Work every record out again from the saved batches, with the time at which it was saved."""
        records, history = self.records(), []
        inputs = self.store._inputs() if records else {}
        fresh = Journal.__new__(Journal)
        fresh._view = fresh._done = None
        for r in records:
            e, now = r["event"], datetime.fromisoformat(r["saved"])
            if e["kind"] == "start":
                self._frozen([e])
                again = _begin(self.run, inputs[e["inputs"]], now)
            elif e["kind"] == "missed":
                again = _missed(history, e["reason"], now)
            elif e["kind"] == "backup":
                again = dict(e, records=len(history), receipt=records[len(history)-1]["digest"], checked=True)
            else:
                universe, view, batches = fresh._saved(history, inputs)
                again = _batch(history, universe, inputs[e["inputs"]], now) if e["kind"] == "batch" else _decide(history, universe, view, now) if e["kind"] == "session" else _settle(history, view, batches, e["session"], now)
            if rules.encode(again) != rules.encode(e):
                raise ValueError(f"The {e['kind']} record of {e.get('session', self.run)} does not follow from what was saved")
            history.append(e)
        return dict(records=len(records), sessions=sum(e["kind"] == "session" for e in history), receipt=records[-1]["digest"] if records else None, without_receipt=len(records)-len(self.store._slips()))

    def state(self):
        """Everything the reports and the page read: (history, universe, view, batches)."""
        history = self.history()
        if not history:
            raise ValueError("This run has not started")
        return history, *self._saved(history, self.store._inputs())

    def waiting(self, now):
        """The sessions whose trades are complete and still without a result."""
        history = self.history()
        done = {e["session"] for e in history if e["kind"] == "results"}
        return [e["session"] for e in history if e["kind"] == "session" and e["plans"] and e["session"] not in done and rules.window(rules.matures(rules.session(e["session"])))[0] <= now]

    def challenged(self):
        """Known results whose saved prices or notices were contradicted later. The result stays as it was, and this names it."""
        history, _, view, batches = self.state()
        plans, out = {p["id"]: p for e in history if e["kind"] == "session" for p in e["plans"]}, []
        for key, old in outcomes(history).items():
            if old["result"] in (forward_settle.TRADED, forward_settle.NO_ENTRY):
                again = forward_check.second(plans[key], batches, history[0]["sources"])
                if any(old.get(k) != again.get(k) for k in forward_check.FACTS):
                    out.append(dict(id=key, security_id=plans[key]["security_id"], session=plans[key]["session"], was=old["result"], now=again["result"]))
        return out
