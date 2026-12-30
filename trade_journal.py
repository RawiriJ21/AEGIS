"""Private journal of your own trades and skips. Reasons first, results later. Places no orders and fetches nothing."""
import argparse
from collections import Counter
from datetime import datetime, time, timezone
from fractions import Fraction
import hashlib
import json
from math import ceil
import re
import sqlite3
import sys

from aegis import NY, NZ
import confidence
import payoffs
import sessions
import snapshots
from study_output import aligned
from trade_ledger import Ledger, price

FOLDER = "trade-journal-v1"
EXPERIMENT, RULE = "OWN-TRADES", "own-judgement.v1"
# A decision typed in after the event may be coloured by hindsight, so it is never mixed with the rest.
LIVE, LATE = "forward", "inspected"
# Real fills already include the spread and slippage. Hypothetical ones need the usual assumption.
FILLED = dict(spread_bps=0, slippage_bps=0)
SYMBOL = re.compile(r"[A-Z]{1,5}(?:[.-][A-Z])?")


def moment(text):
    """New Zealand local time unless an offset is given."""
    try:
        value = datetime.fromisoformat(text)
    except ValueError:
        raise ValueError(f"Write times like 2026-12-23 04:15 · got {text}") from None
    if value.utcoffset() is not None:
        return value
    local = value.replace(tzinfo=NZ)
    if (local.astimezone(timezone.utc).astimezone(NZ).replace(tzinfo=None) != value
            or local.utcoffset() != local.replace(fold=1).utcoffset()):
        raise ValueError("That time is skipped or repeated when the clocks change. Add an offset such as +13:00")
    return local


def session_of(when):
    """The US session a decision belongs to. It runs from one regular open until the next."""
    local = when.astimezone(NY)
    open_days = [d for d in sessions.DAYS if datetime.combine(d, time(9, 30), NY) <= local]
    if not open_days or open_days[-1] == sessions.DAYS[-1]:
        raise ValueError("Outside the supported US calendar")
    return open_days[-1]


def _fee_per_share(fees, shares):
    """Round the combined order fees up to one millionth of a dollar per share."""
    return Fraction(ceil(fees * 1_000_000 / shares), 1_000_000)


def checked_costs(details, carry):
    """Reconcile the page and ledger. A total fee needs a positive quantity."""
    if not isinstance(details, dict):
        raise ValueError("Expected trade details")
    count = details.get("shares")
    per_share = price(carry, "carry", zero=True)
    if count is None:
        # An older per-share-only outcome may have no dollar details at all.
        if "fees_usd" in details and (price(details["fees_usd"], "fees", zero=True) or per_share):
            raise ValueError("Give the number of shares to reconcile total fees")
        return None, Fraction(0)
    shares = price(count, "shares")
    fees = price(details.get("fees_usd"), "fees", zero=True)
    if per_share != _fee_per_share(fees, shares):
        raise ValueError("Cost per share disagrees with total fees")
    return shares, fees


class Journal:
    """Append only. Each record names the one before it, so an edit or a gap is noticed when it is read."""
    def __init__(self, root=snapshots.ROOT, clock=lambda: datetime.now(timezone.utc)):
        self.folder, self.clock = root/FOLDER, clock

    def _read(self, db):
        records, previous = [], ""
        for number, (seq, payload, digest) in enumerate(db.execute("SELECT seq, payload, digest FROM events ORDER BY seq"), 1):
            body = json.loads(payload)
            if (seq != number or hashlib.sha256(payload.encode()).hexdigest() != digest or body["previous"] != previous):
                raise ValueError("The journal has been altered or damaged. Restore a backup before adding to it")
            records.append(body)
            previous = digest
        return records, previous

    def records(self):
        if not (self.folder/"daily.sqlite3").exists():
            raise ValueError("No journal yet. Begin with: trade_journal.py start --longest-hold SESSIONS")
        with snapshots.database(self.folder, False) as db:
            return self._read(db)[0]

    def _append(self, make):
        """Build one record from the current history and save it, with no other writer in between."""
        with snapshots.database(self.folder, True) as db:
            db.isolation_level = None
            db.execute("""CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY, payload TEXT NOT NULL,
                          digest TEXT NOT NULL UNIQUE)""")
            for action in ("UPDATE", "DELETE"):
                db.execute(f"""CREATE TRIGGER IF NOT EXISTS no_{action.lower()} BEFORE {action} ON events
                               BEGIN SELECT RAISE(ABORT, 'The journal is append only'); END""")
            db.execute("BEGIN IMMEDIATE")
            try:
                records, previous = self._read(db)
                body = make(records)
                body.update(previous=previous, saved=self.clock().astimezone(timezone.utc).isoformat())
                payload = json.dumps(body, sort_keys=True, allow_nan=False, separators=(",", ":"))
                db.execute("INSERT INTO events VALUES (?,?,?)",
                           (len(records)+1, payload, hashlib.sha256(payload.encode()).hexdigest()))
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise
        return body

    def start(self, hold):
        def make(records):
            if records:
                raise ValueError("The journal has already started. Its settings are fixed")
            if type(hold) is not int or not 1 <= hold <= 260:
                raise ValueError("Longest hold needs 1 to 260 US sessions")
            return dict(kind="start", hold=hold, block=max(confidence.BLOCK, confidence.PER_HOLD*hold),
                        anchor=str(session_of(self.clock())))
        return self._append(make)

    @staticmethod
    def ledger(records):
        return Ledger(r["event"] for r in records if r["kind"] == "event")

    def _event(self, records, change, details=None):
        if not records:
            raise ValueError("Start the journal first")
        ledger = self.ledger(records)
        change(ledger)
        return dict(kind="event", event=ledger.events()[-1], details=details or {})

    def decide(self, symbol, side, action, reason, decided=None):
        """Without `decided` the computer's clock is used, and that is the only way into the main results."""
        symbol = symbol.upper()
        if not SYMBOL.fullmatch(symbol):
            raise ValueError("Expected a US ticker")
        now = self.clock()
        if decided and decided > now:
            raise ValueError("A decision cannot be in the future")
        when = decided or now
        facts = dict(experiment=EXPERIMENT, rule=RULE, stage=LATE if decided else LIVE, security_id="US:"+symbol, side=side,
                     decided=when.astimezone(timezone.utc).isoformat(), session=str(session_of(when)), action=action, reason=reason)
        body = self._append(lambda records: self._event(records, lambda ledger: ledger.decide(**facts)))
        return body["event"]["id"]

    def find(self, records, short):
        rows = self.ledger(records).rows()
        found = [r for r in rows if r["id"].startswith(short.lower())]
        if len(short) < 4 or len(found) != 1:
            raise ValueError("Use at least four characters of one journal ID. See: trade_journal.py list")
        return found[0]

    def result(self, short, facts, details=None):
        """The real result of a trade, or what a skipped trade would have done."""
        def make(records):
            row = self.find(records, short)
            skipped = row["state"] == "abstained"
            full = dict(facts, recorded=self.clock().astimezone(timezone.utc).isoformat())
            if full["result"] == "traded" and any(
                    datetime.fromisoformat(full[k]).astimezone(NY).date() not in sessions.DAY_SET for k in ("entered", "exited")):
                raise ValueError("Entry and exit must fall on US trading days")
            fill = positions(records).get(row["id"])
            if fill and (full["result"] == "no_entry" or full["result"] == "unknown" and full.get("doubt") != "payoff"):
                raise ValueError(f"You saved an entry for this trade: {fill['shares']} at {fill['entry']}. So it did fill. If that entry was a mistake, save the result as unknown and say why")
            if fill and full["result"] == "traded" and (price(full["entry"], "entry") != price(fill["entry"], "entry") or datetime.fromisoformat(full["entered"]) != datetime.fromisoformat(fill["entered"])
                                                        or not (details or {}).get("shares") or price(details["shares"], "shares") != price(fill["shares"], "shares")):
                raise ValueError(f"The entry differs from the one you saved: {fill['shares']} at {fill['entry']}")
            if full["result"] == "traded":
                _, fees = checked_costs({} if details is None else details, full.get("carry"))
                if fill and fees < price(fill["fees_usd"], "fees", zero=True):
                    raise ValueError("Total fees cannot be below the saved entry fee")
            return self._event(records, lambda ledger: (ledger.shadow if skipped else ledger.resolve)(row["id"], **full), details)
        return self._append(make)

    def _position(self, short, make):
        """A record beside the decision: what was bought or sold, and where the stop is. It changes no result."""
        def build(records):
            row = self.find(records, short)
            if row["state"] != "unknown" or row["outcome"]["reason"] != "No outcome recorded":
                raise ValueError("Only a trade that is still open has an entry and a stop")
            return dict(kind="position", id=row["id"], **make(row["decision"], positions(records).get(row["id"])))
        return self._append(build)

    def opened(self, short, entry, entered, shares, stop, target=None, *, fees_usd="0"):
        """The order filled. `fees_usd` is what this one order cost."""
        def make(decision, before):
            if before:
                raise ValueError("The entry is saved already. It cannot be changed")
            if not datetime.fromisoformat(decision["decided"]) <= entered <= self.clock():
                raise ValueError("The entry must come after the decision, and not lie in the future")
            if entered.astimezone(NY).date() not in sessions.DAY_SET:
                raise ValueError("Entry must fall on a US trading day")
            at, sign = price(entry, "entry"), 1 if decision["side"] == "long" else -1
            price(shares, "shares")
            price(fees_usd, "fees", zero=True)
            if sign*(at-price(stop, "stop")) <= 0 or target is not None and sign*(price(target, "target")-at) <= 0:
                raise ValueError("The stop must be on the losing side of the entry, and the target on the winning side")
            return dict(step="opened", entry=entry, entered=entered.astimezone(timezone.utc).isoformat(), shares=shares, stop=stop, target=target, fees_usd=fees_usd)
        return self._position(short, make)

    def move_stop(self, short, stop):
        """The stop you have now. Every earlier one stays in the journal."""
        def make(decision, before):
            if not before:
                raise ValueError("Save the entry first: trade_journal.py filled")
            sign = 1 if decision["side"] == "long" else -1
            change = sign*(price(stop, "stop")-price(before["stop"], "stop"))
            if not change:
                raise ValueError("That is the stop already")
            if before["target"] and sign*(price(before["target"], "target")-price(stop, "stop")) <= 0:
                raise ValueError("The stop would be past the target")
            return dict(step="stop", stop=stop, wider=change < 0)
        return self._position(short, make)

    def close(self, short, entry, exit_price, entered, exited, *, shares=None, fees_usd="0"):
        """Fees are the total commission for both orders in USD, spread over the shares."""
        records = self.records()
        if before := positions(records).get(self.find(records, short)["id"]):
            if price(entry, "entry") != price(before["entry"], "entry") or entered != datetime.fromisoformat(before["entered"]) or shares is not None and price(shares, "shares") != price(before["shares"], "shares"):
                raise ValueError(f"The entry differs from the one you saved: {before['shares']} at {before['entry']}")
            shares = before["shares"]
            if price(fees_usd, "fees", zero=True) < price(before["fees_usd"], "fees", zero=True):
                raise ValueError(f"Give the fees of both orders together. The entry alone cost {before['fees_usd']}")
        fees, carry = price(fees_usd, "fees", zero=True), Fraction(0)
        if fees:
            if shares is None:
                raise ValueError("Give the number of shares so the fees can be spread over them")
            carry = _fee_per_share(fees, price(shares, "shares"))
        facts = dict(result="traded", entry=entry, exit=exit_price, carry=f"{float(carry):.6f}",
                     entered=entered.astimezone(timezone.utc).isoformat(), exited=exited.astimezone(timezone.utc).isoformat())
        return self.result(short, facts, dict(shares=shares, fees_usd=fees_usd))


def positions(records):
    """{decision ID: its entry, with the stop of today, the first stop, and how often it moved away from the price}."""
    found = {}
    for r in records:
        if r["kind"] != "position":
            continue
        if r["step"] == "opened":
            found[r["id"]] = dict({k: r[k] for k in ("entry", "entered", "shares", "stop", "target", "fees_usd")}, first_stop=r["stop"], moved=0, wider=0)
        else:
            p = found[r["id"]]
            p.update(stop=r["stop"], moved=p["moved"]+1, wider=p["wider"]+r["wider"])
    return found


def _nets(items, costs):
    """(session, net bp) for each (decision, outcome)."""
    result = []
    for decision, o in items:
        gross, cost = payoffs.split(decision["side"], price(o["entry"], "entry"), price(o["exit"], "exit"),
                                    price(o["carry"], "carry", zero=True), costs, False)
        result.append((decision["session"], gross-cost))
    return result


def report(records):
    """Own trades at their real fills. Skips at assumed costs. Late entries kept apart."""
    if not records:
        raise ValueError("The journal has not started")
    settings, ledger = records[0], Journal.ledger(records)
    rows, shadows = ledger.rows(), ledger.shadows()
    doc = dict(schema="aegis.trade-journal.v1", anchor=settings["anchor"], hold=settings["hold"], block=settings["block"], groups={})
    first = sessions.DAYS.index(datetime.fromisoformat(settings["anchor"]).date())
    for name, stage in (("on_time", LIVE), ("late", LATE)):
        mine = [r for r in rows if r["decision"]["stage"] == stage]
        group = dict(decisions=len(mine), taken={}, skipped=None)
        for side in ("long", "short", "all"):
            some = [r for r in mine if side in ("all", r["decision"]["side"]) and r["decision"]["action"] == "enter"]
            closed = [(r["decision"], r["outcome"]) for r in some if r["state"] == "traded"]
            nets = _nets(closed, FILLED)
            waiting = [r for r in some if r["state"] == "unknown"]
            part = dict(closed=len(closed), no_entry=sum(r["state"] == "no_entry" for r in some),
                        open=sum(r["outcome"]["reason"] == "No outcome recorded" for r in waiting),
                        by_date=payoffs.summary(payoffs.by_date(nets)) if nets else None, dates=len({d for d, _ in nets}))
            part["unknown"] = len(waiting)-part["open"]
            daily = payoffs.daily(nets)
            days = [(sessions.DAYS.index(datetime.fromisoformat(d).date())-first, float(v["gain"]), float(v["loss"])) for d, v in daily.items()]
            if name == "late":
                part["range"] = dict(low=None, high=None, withheld="Logged afterwards")
            elif any(confidence._span(o) > settings["hold"] for _, o in closed):
                part["range"] = dict(low=None, high=None, withheld=f"A trade was held longer than {settings['hold']} sessions")
            else:
                count = max((i for i, _, _ in days), default=0)//settings["block"]+1
                part["range"] = confidence.expectancy(confidence.grouped(days, settings["block"], count))
            group["taken"][side] = part
        passed = [r for r in mine if r["state"] == "abstained"]
        known = [(r["decision"], shadows[r["id"]]) for r in passed if shadows.get(r["id"], {}).get("result") == "traded"]
        nets = _nets(known, payoffs.COSTS)
        results = Counter(shadows.get(r["id"], {}).get("result", "missing") for r in passed)
        if not set(results) <= {"traded", "missing", "unknown", "no_entry"}:
            raise ValueError("A skipped trade has an unexpected result")
        group["skipped"] = dict(total=len(passed), known=results["traded"], missing=results["missing"], unknown=results["unknown"], no_entry=results["no_entry"],
                                avoided=sum(x < 0 for _, x in nets), avoided_bp=-sum(x for _, x in nets if x < 0),
                                missed=sum(x > 0 for _, x in nets), missed_bp=sum(x for _, x in nets if x > 0),
                                value=-payoffs.summary(payoffs.by_date(nets))["expectancy"] if nets else None)
        doc["groups"][name] = group
    return payoffs.plain(doc)


def _bp(x):
    return "—" if x is None else f"{x:+.1f}"


def terminal(doc):
    print(f"AEGIS · Your trade journal · since {doc['anchor']} · net basis points of entry value")
    for name, title in (("on_time", "Logged before the trade"), ("late", "Logged afterwards · hindsight possible · kept apart")):
        g = doc["groups"][name]
        if name == "late" and not g["decisions"]:
            continue
        print(f"\n{title} · {g['decisions']} decisions")
        rows = [("Taken", "Closed", "Open", "No entry", "Unknown", "Average", "95% range", "Win %", "Break-even", "Avg win", "Avg loss")]
        for side, v in g["taken"].items():
            s, r = v["by_date"], v["range"]
            span = f"{_bp(r['low'])} to {_bp(r['high'])}" if r["low"] is not None else "withheld"
            cells = ("—",)*5 if s is None else (_bp(s["expectancy"]), *(
                "—" if s[k] is None else f"{s[k]:.0%}" for k in ("win_rate", "break_even")), _bp(s["average_win"]),
                _bp(-s["average_loss"] if s["average_loss"] is not None else None))
            rows.append((side.capitalize(), v["closed"], v["open"], v["no_entry"], v["unknown"], cells[0], span, *cells[1:]))
        aligned(rows)
        reason = g["taken"]["all"]["range"]["withheld"]
        if reason:
            print(f"Range withheld · {reason}")
        s = g["skipped"]
        print(f"Skipped {s['total']} · result known {s['known']} · would not have filled {s['no_entry']} · unknown {s['unknown']} · not recorded {s['missing']}")
        if s["known"]:
            print(f"  Losses avoided {s['avoided']} ({_bp(s['avoided_bp'])} bp) · gains missed {s['missed']} ({_bp(s['missed_bp'])} bp) · "
                  f"skipping was worth {_bp(s['value'])} bp on average, by date")
    print("\nTrades use your real fills and fees. Skips assume 10 bp of costs. Conversion to NZD and tax are not included.")
    print("A few trades cannot show skill. No calibrated probability. Not advice.")


def listing(records):
    ledger = Journal.ledger(records)
    shadows = ledger.shadows()
    rows = [("ID", "Decided, NZ", "Ticker", "Side", "State", "Reason")]
    for r in ledger.rows():
        d = r["decision"]
        state = r["state"]
        if state == "abstained":
            state = "skipped, " + ("result added" if r["id"] in shadows else "result missing")
        elif state == "unknown" and r["outcome"]["reason"] == "No outcome recorded":
            state = "open"
        if d["stage"] == LATE:
            state += " (late)"
        rows.append((r["id"][:8], f"{datetime.fromisoformat(d['decided']).astimezone(NZ):%d %b %Y %H:%M}", d["security_id"][3:], d["side"], state, d["reason"]))
    widths = [max(len(r[i]) for r in rows) for i in range(5)]
    for r in rows:
        print("  ".join((*(r[i].ljust(widths[i]) for i in range(5)), r[5])))


def main(argv=None, journal=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("start", help="Create the journal once")
    p.add_argument("--longest-hold", type=int, required=True, help="Most US sessions you expect to hold a trade. Fixed from then on")
    for name, text in (("enter", "Log a trade before you place it"), ("skip", "Log a trade you decided against")):
        p = commands.add_parser(name, help=text)
        p.add_argument("symbol")
        p.add_argument("--side", choices=("long", "short"), default="long")
        p.add_argument("--reason", required=True)
        p.add_argument("--late", metavar="TIME", help="When you decided, if you are logging it afterwards. NZ time")
    p = commands.add_parser("filled", help="Your order filled. Save the entry, the stop and the target")
    p.add_argument("id")
    for name in ("entry", "shares", "stop"):
        p.add_argument("--"+name, required=True)
    p.add_argument("--entered", required=True, help="NZ time, such as 2026-12-23 04:15")
    p.add_argument("--target")
    p.add_argument("--fees-usd", default="0", help="Commission for this order")
    p = commands.add_parser("stop", help="You moved your stop at the broker. Save the new one")
    p.add_argument("id")
    p.add_argument("stop", help="USD per share")
    p = commands.add_parser("result", help="Add the fills of a trade, or what a skipped one would have done")
    p.add_argument("id")
    for name in ("entry", "exit"):
        p.add_argument("--"+name, required=True, help="USD per share")
    for name in ("entered", "exited"):
        p.add_argument("--"+name, required=True, help="NZ time, such as 2026-12-23 04:15")
    p.add_argument("--shares")
    p.add_argument("--fees-usd", default="0", help="Total commission for both orders")
    for name, text in (("no-entry", "The order never filled"), ("unknown", "The result cannot be established")):
        p = commands.add_parser(name, help=text)
        p.add_argument("id")
        p.add_argument("--reason", required=True)
    commands.add_parser("list", help="Every decision and its ID")
    p = commands.add_parser("report", help="How your trades and skips have done")
    p.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args(argv)
    journal = journal or Journal()
    try:
        if args.command == "start":
            body = journal.start(args.longest_hold)
            print(f"Journal started from {body['anchor']} · longest hold {body['hold']} sessions · stored privately on this Mac")
        elif args.command in ("enter", "skip"):
            key = journal.decide(args.symbol, args.side, "enter" if args.command == "enter" else "abstain", args.reason,
                                 moment(args.late) if args.late else None)
            print(f"Saved {key[:8]} · {args.symbol.upper()} {args.side} · {'late, kept apart' if args.late else 'logged now'}. No order was placed.")
        elif args.command == "filled":
            journal.opened(args.id, args.entry, moment(args.entered), args.shares, args.stop, args.target, fees_usd=args.fees_usd)
            print("Entry saved. The stop here is only a note. The order itself is at your broker.")
        elif args.command == "stop":
            wider = journal.move_stop(args.id, args.stop)["wider"]
            print("Stop saved. Nothing was changed at your broker."+(" It is further from the price than before, so you can lose more." if wider else ""))
        elif args.command == "result":
            journal.close(args.id, args.entry, args.exit, moment(args.entered), moment(args.exited), shares=args.shares, fees_usd=args.fees_usd)
            print("Result saved. It cannot be changed.")
        elif args.command == "no-entry":
            journal.result(args.id, dict(result="no_entry", reason=args.reason))
            print("Saved as no entry.")
        elif args.command == "unknown":
            journal.result(args.id, dict(result="unknown", reason=args.reason, doubt="payoff"))
            print("Saved as unknown. You can add the result later.")
        elif args.command == "list":
            listing(journal.records())
        else:
            doc = report(journal.records())
            print(json.dumps(doc, allow_nan=False, separators=(",", ":"))) if args.format == "json" else terminal(doc)
    except (ValueError, OSError, sqlite3.Error) as exc:
        print(f"Journal command stopped · {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
