"""The recovering account, kept on disk. Every opportunity, refusal, reservation, entry, exit and cost is one saved record. Invented USD only.

Opening the folder calculates every evening again from its saved inputs and compares it with what was saved. It cannot send an order,
and it accepts no real price: the only sources are generated prices and a generated journal export. See PAPER_ACCOUNT.md.
"""
import argparse
from collections import Counter
from contextlib import contextmanager
from dataclasses import asdict, replace
from datetime import date, datetime, timedelta
import fcntl
from fractions import Fraction as F
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import adaptive_risk as risk
import capital_recovery as cr
from capital_scan import FIRST, GROUPS, NAMES, generated
import risk_rehearsal as rr
import sessions

SCHEMA, HERE = "aegis.paper-account.v1", Path(__file__).resolve().parent
RULES = ("capital_recovery.py", "capital_scan.py", "adaptive_risk.py", "risk_rehearsal.py", "paper_account.py")
PRICES = ("low", "high", "stop", "target")


class Interrupted(ValueError):
    """A crash cut the last record short. Everything before it is whole."""


def code():
    return sha256("".join(sha256((HERE/name).read_bytes()).hexdigest() for name in RULES).encode()).hexdigest()


def encode(value):
    def plain(x):
        if isinstance(x, F):
            return str(x)
        if isinstance(x, (date, datetime)):
            return x.isoformat()
        raise TypeError(type(x))
    return json.dumps(value, default=plain, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return sha256(encode(value).encode()).hexdigest()


class Store:
    """One line for each record, chained by checksums, and one receipt file for each line. Nothing is ever changed or removed.

    Every step works in the folder that was opened for it, never by its name again. Whoever swaps the folder meanwhile cannot get a record written into another account.
    """
    def __init__(self, folder):
        self.folder = Path(folder)
        self.file, self.receipts = self.folder/"account.jsonl", self.folder/"receipts"
        self.receipts.mkdir(parents=True, exist_ok=True)
        self.late, self.pending = [], None

    @contextmanager
    def _inside(self):
        """(folder, receipts) as open directories."""
        home = os.open(self.folder, os.O_RDONLY | os.O_DIRECTORY)
        try:
            slips = os.open("receipts", os.O_RDONLY | os.O_DIRECTORY, dir_fd=home)
            try:
                yield home, slips
            finally:
                os.close(slips)
        finally:
            os.close(home)

    @contextmanager
    def _alone(self):
        with self._inside() as (home, slips), open("lock", "a", opener=self._at(home)) as handle:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise ValueError("Another program is writing to this account") from None
            yield home, slips

    @staticmethod
    def _at(directory):
        return lambda name, flags: os.open(name, flags, 0o666, dir_fd=directory)

    def _bytes(self, directory, name):
        try:
            with open(name, "rb", opener=self._at(directory)) as handle:
                return handle.read()
        except FileNotFoundError:
            return b""

    def read(self):
        with self._inside() as (home, slips):
            return self._read(home, slips)

    def _read(self, home, slips):
        raw, out, before = self._bytes(home, "account.jsonl"), [], None
        if raw and not raw.endswith(b"\n"):
            raise Interrupted("The last record is cut short. recover() sets it aside")
        for n, line in enumerate(raw.splitlines(), 1):
            record = json.loads(line)
            if set(record) != {"schema", "number", "before", "event", "digest"} or record["schema"] != SCHEMA or record["number"] != n or record["before"] != before or digest({k: v for k, v in record.items() if k != "digest"}) != record["digest"]:
                raise ValueError(f"Record {n} was changed or is out of order")
            before = record["digest"]
            out.append(record)
        names = sorted(os.listdir(slips))
        want = [f"{r['number']:06}.txt" for r in out]
        texts = {n: self._bytes(slips, n) for n in names}
        if names and names == want and self._cut(texts[names[-1]], out[-1]["digest"]):
            raise Interrupted("The last receipt is cut short. recover() sets it aside")
        if len(names) > len(want) or names != want[:len(names)] or len(want)-len(names) > 1 or any(texts[n] not in (r["digest"].encode(), b"late "+r["digest"].encode()) for n, r in zip(names, out)):
            raise ValueError("The records and their receipts disagree. Something is missing or was replaced")
        self.pending = len(out) if len(names) < len(want) else None
        self.late = [int(n[:6]) for n in names if texts[n].startswith(b"late ")]
        return out

    @staticmethod
    def _cut(text, digest):
        """A receipt that only lacks its end. It says no less than a missing one, and nothing false."""
        return any(len(text) < len(full) and full.startswith(text) for full in (digest.encode(), b"late "+digest.encode()))

    def _keep(self, directory, name, data):
        """A new file that is whole and safe, or no file. It gets its name only when its content is on the disk."""
        home, slips = directory
        part = f"part-{os.getpid()}"
        with open(part, "wb", opener=self._at(home)) as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(part, name, src_dir_fd=home, dst_dir_fd=slips if name[0].isdigit() else home)
        finally:
            os.unlink(part, dir_fd=home)
        for d in directory:
            os.fsync(d)

    @staticmethod
    def current(records, expected, tip):
        if len(records) != expected or (records[-1]["digest"] if records else None) != tip:
            raise ValueError("The account changed since it was opened")

    def append(self, event, expected, tip=None):
        """Verify the exact history again while holding the writer lock."""
        with self._alone() as inside:
            home, _ = inside
            records = self._read(*inside)
            self.current(records, expected, tip)
            self._catch_up(inside, records)
            body = dict(schema=SCHEMA, number=len(records)+1, before=records[-1]["digest"] if records else None, event=json.loads(encode(event)))
            record = dict(body, digest=digest(body))
            with open("account.jsonl", "ab", opener=self._at(home)) as handle:
                handle.write((encode(record)+"\n").encode())
                handle.flush()
                os.fsync(handle.fileno())
            self._keep(inside, f"{record['number']:06}.txt", record["digest"].encode())
        return record

    def _catch_up(self, inside, records):
        """A crash between a record and its receipt. The receipt is written now, and says that it is late."""
        if len(records) > len(os.listdir(inside[1])):
            self._keep(inside, f"{records[-1]['number']:06}.txt", b"late "+records[-1]["digest"].encode())

    def recover(self):
        """Set a torn last line, or a torn last receipt, aside in its own file. A whole record is never touched."""
        with self._alone() as inside:
            home, slips = inside
            raw = self._bytes(home, "account.jsonl")
            whole = raw.rfind(b"\n")+1
            if whole == len(raw):
                return self._recover_receipt(inside, raw)
            if len(raw[:whole].splitlines()) < len(os.listdir(slips)):
                raise ValueError("The torn record already has a receipt. Restore a copy instead")
            aside = self._aside(inside, raw[whole:])
            with open("account.jsonl", "r+b", opener=lambda name, flags: os.open(name, flags, dir_fd=home)) as handle:
                handle.truncate(whole)
                handle.flush()
                os.fsync(handle.fileno())
        return aside

    def _recover_receipt(self, inside, raw):
        """Only the last receipt, only when its record is whole. The next save writes it again and calls it late."""
        lines, names = raw.splitlines(), sorted(os.listdir(inside[1]))
        if not lines or not names or len(names) != len(lines) or names[-1] != f"{len(lines):06}.txt" or not self._cut(text := self._bytes(inside[1], names[-1]), json.loads(lines[-1])["digest"]):
            raise ValueError("Nothing to recover")
        aside = self._aside(inside, text)
        os.unlink(names[-1], dir_fd=inside[1])
        os.fsync(inside[1])
        return aside

    def _aside(self, inside, data):
        name = f"torn-{sha256(data).hexdigest()[:12]}.bin"
        if name not in os.listdir(inside[0]):
            self._keep(inside, name, data)
        if self._bytes(inside[0], name) != data:
            raise ValueError("The torn record was not fully preserved. Restore a copy instead")
        return self.folder/name


def pack_fact(f):
    return dict(asdict(f), value=list(f.value))


def unpack_fact(d):
    return cr.Fact(d["kind"], d["security"], date.fromisoformat(d["session"]), tuple(d["value"]), d["source"], datetime.fromisoformat(d["available"]))


def unpack_row(r):
    out = dict(r, **{k: F(r[k]) for k in PRICES if k in r})
    return dict(out, decided=datetime.fromisoformat(r["decided"])) if "decided" in r else out


def pack_evening(e, seen):
    """What one evening leaves behind. `seen` = setups whose exit was already saved, for each possible history."""
    worlds = []
    for w in e["worlds"]:
        worlds.append(dict(nav=w.nav, cash=w.cash, settling=w.settling, exposure=w.exposure, fees=w.fees, paused=w.paused, choices=w.choices, unknown=w.unknown, voided=w.voided, owed=w.owed, income=w.income,
                           held=[dict(key=s.key, security=s.security, shares=q, entry=entry, entered=first, fee=paid, stop=s.stop, target=s.target) for s, q, entry, paid, first in w.held],
                           exits=[o for o in w.outcomes if (o["key"], str(o["day"]), str(o["exit"])) not in seen], digest=digest([o for o in w.outcomes])))
    rows = [{k: asdict(v) if k == "setup" and not isinstance(v, str) else v for k, v in r.items()} for r in e["rows"]]
    return dict(e, worlds=worlds, rows=rows)


class PaperAccount:
    def __init__(self, folder, *, capital=10000, profile="balanced", costs=1, mode="hold", names=NAMES, minimum=0, commission=0):
        self.store = Store(folder)
        records = self.store.read()
        if records:
            settings = records[0]["event"]["settings"]
        else:
            settings = dict(capital=capital, profile=profile, costs=costs, mode=mode, names=list(names), minimum=str(minimum), commission=commission, code=code())
        self.settings, self.count, self._seen, self.lost = settings, len(records), set(), False
        if settings["code"] != code():
            raise ValueError("This account was kept with other rules. Open it with that version")
        policy = risk.revised(settings["profile"], carry_close=True, minimum=F(settings["minimum"]), commission=settings["commission"])
        self.account = cr.Account(settings["capital"], policy, settings["costs"], settings["mode"], settings["names"])
        self.tip = records[-1]["digest"] if records else None
        start = dict(kind="start", settings=settings, policy=policy.identity, orders_enabled=False)
        if not records:
            self._save(start)
        elif encode(records[0]["event"]) != encode(start):
            raise ValueError("The start record does not match this simulated account")
        for r in records[1:]:
            self._again(r)

    def _again(self, record):
        """Calculate one saved record from its inputs. It must give the same record."""
        e = record["event"]
        if e["kind"] == "facts":
            made = self._facts([unpack_fact(f) for f in e["facts"]])
        elif e["kind"] == "missed":
            made = self._missed(date.fromisoformat(e["session"]), e["reason"])
        else:
            made = self._evening(date.fromisoformat(e["session"]), e["given"] and (e["given"][0], [unpack_row(r) for r in e["given"][1]]))
        if json.loads(encode(made)) != e:
            raise ValueError(f"Record {record['number']} is not what these rules give for its inputs")

    def _save(self, event):
        record = self.store.append(event, self.count, self.tip)
        self.tip = record["digest"]
        self.count += 1
        return event

    def _facts(self, facts):
        self.account.learn(facts)
        return dict(kind="facts", facts=[pack_fact(f) for f in facts])

    def _missed(self, day, reason):
        self.account.miss(day, reason)
        return dict(kind="missed", session=day, reason=reason)

    def _evening(self, day, given=None):
        e = self.account.evening(day, given)
        out = dict(pack_evening(e, self._seen), given=given and [given[0], given[1]], orders_enabled=False)
        self._seen |= {(o["key"], str(o["day"]), str(o["exit"])) for w in e["worlds"] for o in w.outcomes}
        return out

    def _records(self):
        """The records on the disk, if they are the ones that this object calculated."""
        if self.lost:
            raise ValueError("This account lost its history. Open the folder again and look at it first")
        records = self.store.read()
        self.store.current(records, self.count, self.tip)
        return records

    def _do(self, make, *args):
        """Calculate, then save. A save that fails must not leave this object ahead of the file."""
        self._records()
        try:
            return self._save(make(*args))
        except BaseException:
            self._again_from_file()
            raise

    def _again_from_file(self):
        """After a failed save, back to what is on the disk. Only if that still begins with the history that was opened, and never as a new account."""
        count, tip, self.lost = self.count, self.tip, True
        try:
            records = self.store.read()
            if len(records) >= count and records[count-1]["digest"] == tip:
                self.__init__(self.store.folder)
        except (ValueError, OSError):
            self.lost = True                                 # What went wrong first is the message that counts. The next use says that the history is lost.

    def learn(self, facts):
        return self._do(self._facts, list(facts))

    def miss(self, day, reason):
        return self._do(self._missed, day, reason)

    def evening(self, day, given=None):
        return self._do(self._evening, day, given)

    def report(self):
        """Where every opportunity ended, and the money explained to the last cent. One column for each possible history."""
        records = self._records()
        events = [r["event"] for r in records if r["event"]["kind"] == "evening"]
        rows = [r for e in events for r in e["rows"]]
        openings = {o["key"]: o for e in events for o in e["openings"]}
        found = [e for e in self.account.events if e["kind"] == "evening"]
        if not found:
            return dict(evenings=0, pending_receipt=self.store.pending, late_receipts=self.store.late, orders_enabled=False)
        last, view = found[-1], cr.View(self.account.evidence, self.account.moment, self.account.last, self.settings["names"])
        books = []
        for w in last["worlds"]:
            realised = sum((o["net"] for o in w.outcomes), F(0))
            open_ = sum((q*(view.close_before(s.security, last["session"])-entry)-paid for s, q, entry, paid, _ in w.held), F(0))+sum((x for _, x in w.income), F(0))
            complete = not w.unknown
            if complete and self.settings["capital"]+realised+open_ != w.nav:
                raise ValueError("The trades do not explain the money")
            books.append(dict(equity=w.nav, cash=w.cash, settling=w.settling, owed=sum((x[2] for x in w.owed), F(0)), realised=realised, open=open_, fees=w.fees, trades=len(w.outcomes), held=len(w.held), complete=complete, choices=w.choices))
        waiting = [r["key"] for r in rows if r["instruction"] == "reserve" and r["key"] not in openings]
        constraints = Counter(reason for r in rows for d in r.get("decisions", ())[:1] for reason in d["reasons"])
        return dict(evenings=len(events), missed=sum(e["kind"] == "missed" for e in self.account.events), instructions=dict(Counter(r["instruction"] for r in rows)), reasons=dict(Counter(x for r in rows if r["instruction"] == "pass" for x in (r["reasons"] or [r["action"]]))),
                    constraints=dict(constraints), openings=dict(Counter(o["status"] for o in openings.values())), waiting=waiting, stopped=[dict(session=e["session"], why=e["doubts"]) for e in events if e["doubts"]],
                    corrected=[e["restated"] for e in events if e["restated"]], histories=books, exposure=[float(sum(w.exposure for w in e["worlds"])/len(e["worlds"])) for e in found], late_receipts=self.store.late, pending_receipt=self.store.pending, orders_enabled=False)


def from_export(day, evening):
    """One evening of the journal's export as (trend, rows) for the account. `day` = that day in the document, `evening` = risk_export.evening for it.

    Nothing that the journal learned later is in either. The account checks prices with its own evidence.
    """
    rr.require(day["session"] == evening["session"] and day["status"] == "decided", "Two different evenings")
    ready = {o["key"]: o for o in evening["ready"]}
    refused = {o["candidate"]: o["missing"] for o in evening["refused"]}
    rows = [dict(security=x["security"], action={"no setup": "no setup", "not eligible": "filtered", "unknown": "unknown"}[x["verdict"]], reasons=[x["reason"]]) for x in evening["none"]]
    for o in (*day["long"], *day["short"]):
        p = o["plan"]
        row = dict(security=o["security"], key=o["candidate"], side=o["side"], reasons=[] if o["verdict"] == "accepted" else [o["reason"]],
                   action={"accepted": "enter", "rejected": "abstain", "no place": "occupied"}[o["verdict"]], decided=datetime.fromisoformat(p["decided"]), hold=p["hold"], score=p["score"], regime=p["regime"],
                   low=F(p["entry_low"]), high=F(p["entry_high"]), stop=F(p["stop"]), target=F(p["target"]))
        if o["candidate"] in refused:
            row = dict(security=o["security"], key=o["candidate"], action="unknown", reasons=refused[o["candidate"]])
        elif o["side"] == "long" and o["verdict"] == "accepted":
            rr.require(o["candidate"] in ready, "An accepted setup is neither ready nor refused")
            row["journal"] = {k: ready[o["candidate"]][k] for k in ("volume", "vol_bp", "closes", "issuer", "sector")}
        rows.append(row)
    return day["regime"], rows


def agreed(given, evidence, moment, day, names):
    """The rows again, with every setup set to unknown whose prices or company the account knows otherwise."""
    trend, rows = given
    view, out = cr.View(evidence, moment, day, names), []
    i = sessions.DAYS.index(day)
    window = sessions.DAYS[i-cr.SIZING+1:i+1]
    for r in rows:
        if saw := r.get("journal"):
            k, why = r["security"], None
            who = view.who(k)
            if view.hole(k, day, cr.SIZING):
                why = "the account has no complete history"
            elif who is None or [risk.canonical(x) for x in who] != [risk.canonical(saw["issuer"]), risk.canonical(saw["sector"])]:
                why = "another company or sector than the journal"
            elif [[str(d), view.bars[k, d][3]] for d in window] != [list(x) for x in saw["closes"]]:
                why = "other closes than the journal"
            else:
                bars = [{k: view.bar(k, d)} for d in window]
                signal = rr.Signal(r["key"], k, r["decided"], r["low"], r["high"], r["stop"], r["target"], r["hold"], r["score"], r["regime"])
                s = rr.trailing(bars, cr.SIZING-1, rr.Asset(k, *who, window[0], moment, "evidence"), signal, ())
                if (s.volume, s.vol_bp) != (F(saw["volume"]), saw["vol_bp"]):
                    why = "another volume or volatility than the journal"
            if why:
                r = dict(security=k, key=r["key"], action="unknown", reasons=[why])
        out.append(r)
    return trend, out


def roster(first=FIRST):
    day = sessions.DAYS[sessions.DAYS.index(first)-219]
    return [cr.Fact("identity", k, day, ("fixture-"+k, g), "invented roster", sessions.close(day)) for k, g in zip(NAMES, GROUPS)]


def rehearse(folder, days=40, market="neutral", mode="hold", seed=3, restart=7):
    """Invented evenings in a folder that is closed and opened again on the way."""
    facts, start = cr.bars_of(generated(days, seed, market=market)), sessions.DAYS.index(FIRST)
    book = PaperAccount(folder, mode=mode)
    for n in range(days):
        day = sessions.DAYS[start+n]
        book.learn([f for f in facts if f.session == day or not n and f.session < day]+(roster() if not n else []))
        book.evening(day)
        if n == days//2 or restart and n % restart == restart-1 and n < 3*restart:
            book = PaperAccount(folder)
    return book


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--demo", action="store_true", required=True, help="Invented evenings in a temporary folder")
    parser.add_argument("--days", type=int, choices=range(1, 61), default=30, metavar="1-60")
    parser.add_argument("--market", choices=("neutral", "up", "down"), default="neutral")
    parser.add_argument("--mode", choices=cr.MODES, default="hold")
    parser.add_argument("--json", action="store_true")
    a = parser.parse_args(argv)
    with TemporaryDirectory() as folder:
        out = rehearse(folder, a.days, a.market, a.mode).report()
    if a.json:
        print(encode(out))
        return 0
    b = out["histories"][0]
    show = lambda d: ", ".join(f"{k} {v}" for k, v in sorted(d.items(), key=lambda x: -x[1])) or "none"
    print(f"AEGIS · practice account on invented prices · {out['evenings']} evenings, saved, closed and opened again · no orders\n")
    print(f"Every share, every evening: {show(out['instructions'])}\nWhy passed: {show(out['reasons'])}\nWhat limited the size: {show(out['constraints'])}\nAt the opening: {show(out['openings'])}, waiting {len(out['waiting'])}")
    print(f"Equity {float(b['equity']):,.2f} = 10,000 {float(b['realised']):+,.2f} from {b['trades']} closed trades {float(b['open']):+,.2f} from {b['held']} open. Costs {float(b['fees']):,.2f}\n"
          f"Money in shares at the opening: {sum(out['exposure'])/len(out['exposure']):.2%} on average, {max(out['exposure']):.2%} at most\nEvenings without new money: {len(out['stopped'])} · corrections: {len(out['corrected'])} · possible histories: {len(out['histories'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
