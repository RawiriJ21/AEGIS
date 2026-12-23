"""Step C rehearsal. No feeds, account access, orders or real input CLI."""
import argparse
from contextlib import contextmanager
from datetime import date, datetime, time, timezone
from fractions import Fraction
from hashlib import sha256
import json
from math import fsum, isfinite
import re
from statistics import median
from pathlib import Path
from tempfile import TemporaryDirectory

import snapshots

from aegis import NY, NZ
from sessions import BUFFER, DAYS, close

RULE = "monthly-252-21.draft1"
FIRST = date(2026, 12, 31)
POOL, PICKS = 500, 100
BOOKS = {"momentum": PICKS, "benchmark": POOL}


def schedule(day):
    i = DAYS.index(day)
    if day < FIRST or i + 1 == len(DAYS) or day.month == DAYS[i+1].month:
        raise ValueError("Expected a supported month-end with a known next session")
    return dict(decision=day, start=DAYS[i-252], end=DAYS[i-21], liquid=DAYS[i-59:i+1],
                ready=close(day)+BUFFER, opening=datetime.combine(DAYS[i+1], time(9, 30), NY))


def protected(window):
    # Even daily endpoints in the April reserve require a separate decision.
    return any((day.year, day.month) == (2026, 4)
               for day in (window["start"], window["end"], *window["liquid"]))


def check_time(stamp):
    if not isinstance(stamp, datetime) or stamp.utcoffset() is None:
        raise ValueError("Expected an offset-aware timestamp")
    return stamp.astimezone(timezone.utc)


def positive(value):
    return type(value) is int and value > 0


def rank(window, rows):
    """Raw prices and adjusted endpoints in USD millionths. IDs identify share classes."""
    if protected(window):
        raise ValueError("Protected April input required. No ranking")
    ids, symbols, candidates, exclusions = set(), set(), [], {}
    expected_raw = set(map(str, window["liquid"]))
    expected_adjusted = {str(window["start"]), str(window["end"])}
    for row in rows:
        key, symbol = row["id"], row["symbol"]
        if (not all(isinstance(v, str) and re.fullmatch(r"[A-Z0-9][A-Z0-9.-]{0,63}", v)
                    for v in (key, symbol)) or key in ids or symbol in symbols):
            raise ValueError("Duplicate or invalid identity")
        ids.add(key)
        symbols.add(symbol)
        if set(row) != {"id", "symbol", "raw", "adjusted"}:
            raise ValueError("Unexpected ranking fields")
        raw, adjusted = row["raw"], row["adjusted"]
        if (set(raw) != expected_raw or
                any(len(v) != 2 or not all(map(positive, v)) for v in raw.values())):
            raise ValueError("Need 60 valid raw close and volume pairs per listing")
        if set(adjusted) != expected_adjusted or not all(
                map(positive, adjusted.values())):
            raise ValueError("Need exactly the two valid adjusted closes")
        if raw[str(window["decision"])][0] < 5_000_000:
            exclusions[key] = "close below $5"
            continue
        liquidity = median(Fraction(p*q) for p, q in raw.values())
        ratio = Fraction(adjusted[str(window["end"])], adjusted[str(window["start"])])
        candidates.append((key, liquidity, ratio))
    if len(candidates) < POOL:
        raise ValueError("Fewer than 500 eligible stocks")
    candidates.sort(key=lambda c: (-c[1], c[0]))
    exclusions.update({key: "outside liquid 500" for key, _, _ in candidates[POOL:]})
    ordered = sorted(candidates[:POOL], key=lambda c: (-c[2], c[0]))
    return [key for key, _, _ in ordered], exclusions


def encode(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":"))


def append(db, day, event, body):
    """One insert per event. Never replace the first record."""
    payload = encode(body)
    digest = sha256(payload.encode()).hexdigest()
    with db:
        db.execute("INSERT INTO journal VALUES (?,?,?,?)", (str(day), event, payload, digest))
    return digest


def read(db, day, event):
    record = db.execute("SELECT payload, digest FROM journal WHERE day=? AND event=?",
                        (str(day), event)).fetchone()
    if not record:
        raise ValueError("No frozen " + event)
    payload, digest = record
    if sha256(payload.encode()).hexdigest() != digest:
        raise ValueError("Journal integrity check failed")
    body = json.loads(payload)
    if (body["day"], body["event"], body["rule"]) != (str(day), event, RULE):
        raise ValueError("Wrong decision, event or rule")
    return body, digest


@contextmanager
def journal(folder):
    with snapshots.database(folder, True) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS journal(day TEXT, event TEXT, payload TEXT NOT NULL,
                      digest TEXT NOT NULL, PRIMARY KEY(day,event))""")
        yield db


def previous_day(day):
    return max(d for d in DAYS if (d.year, d.month) < (day.year, day.month))


def freeze(db, day, rows, *, source, captured, now):
    """In the rehearsal, timestamps are injected. A real adapter must own the clock."""
    w = schedule(day)
    if not w["ready"] <= check_time(captured) <= check_time(now) < w["opening"]:
        raise ValueError("Decision outside the buffered pre-open window")
    if not isinstance(source, str) or not source.strip():
        raise ValueError("Missing universe provenance")
    if protected(w):
        raise ValueError("Protected April input required. No ranking")
    if day != FIRST:
        read(db, previous_day(day), "execution")
    ordered, exclusions = rank(w, rows)
    return append(db, day, "decision", dict(
        day=str(day), event="decision", rule=RULE, source=source, captured=captured.isoformat(),
        frozen=now.isoformat(), opening=w["opening"].isoformat(), rows=rows,
        ranking=ordered, exclusions=exclusions,
        targets={book: ordered[:n] for book, n in BOOKS.items()}))


def rebalance(values, targets, fee_bp, carry):
    """Solve post-fee NAV + fee on absolute changes = pre-trade NAV less funding."""
    available = fsum(values.values())-carry if values else 1.0
    if not isfinite(available) or available <= 0:
        raise ValueError("Nonpositive available capital")
    held = set(targets)
    sold = fsum(v for k, v in values.items() if k not in held)
    before = [values.get(k, 0) for k in targets]

    def traded(nav):
        unit = nav/len(targets)
        return sold + fsum(abs(unit-v) for v in before)

    low, high = 0.0, available
    fee = fee_bp/10_000
    if fee*traded(0) >= available:
        raise ValueError("Insufficient capital for costs")
    for _ in range(60):
        mid = (low+high)/2
        if mid+fee*traded(mid) > available:
            high = mid
        else:
            low = mid
    return dict(nav=low, traded=traded(low), fees=fee*traded(low), funding=carry,
                unit=low/len(targets))


def execute(db, day, opens, *, observed, source):
    """Synthetic opening marks only. Block both books if an execution is unresolved."""
    w = schedule(day)
    plan, digest = read(db, day, "decision")
    opening = w["opening"]
    if not opening <= check_time(observed) <= close(opening.date())+BUFFER:
        raise ValueError("Outside opening observation window")
    if not isinstance(source, str) or not source.strip():
        raise ValueError("Missing open provenance")
    previous, prior_digest, elapsed = None, None, 0
    if day != FIRST:
        prior = previous_day(day)
        previous, prior_digest = read(db, prior, "execution")
        elapsed = (opening.date()-schedule(prior)["opening"].date()).days
    required = set(plan["ranking"])
    if previous:
        required.update(previous["targets"]["benchmark"])
    if set(opens) != required or not all(map(positive, opens.values())):
        raise ValueError("Unresolved opening prices or unexpected names. Withhold both books")
    books = {}
    for name, targets in plan["targets"].items():
        for multiple in (1, 2):
            key = f"{name}.{multiple}x"
            values, funding = {}, 0.0
            if previous:
                old = previous["books"][key]
                values = {k: old["unit"]*(opens[k]/previous["opens"][k])
                          for k in previous["targets"][name]}
                funding = old["nav"]*0.05*multiple*elapsed/365
            books[key] = rebalance(values, targets, 5*multiple, funding)
    return append(db, day, "execution", dict(
        event="execution", day=str(day), rule=RULE, decision=digest, prior=prior_digest,
        observed=observed.isoformat(), source=source, opens=opens, targets=plan["targets"], books=books))


def fixtures(day):
    window = schedule(day)
    return [dict(id=f"ID{i:04}", symbol=f"SIM{i:04}",
                 raw={str(d): [10_000_000, 1_000_000+i] for d in window["liquid"]},
                 adjusted={str(window["start"]): 10_000_000,
                           str(window["end"]): 10_000_000+((i+day.day*7) % 509)*1000})
            for i in range(505)]


def demo():
    results = []
    with TemporaryDirectory() as tmp, journal(Path(tmp)/"fictional") as db:
        for day in (FIRST, date(2027, 1, 29)):
            w = schedule(day)
            freeze(db, day, fixtures(day), source="synthetic", captured=w["ready"], now=w["ready"])
            plan, digest = read(db, day, "decision")
            opens = {key: 10_000_000 + (0 if day == FIRST else (int(key[2:]) % 11-5)*10_000)
                     for key in plan["ranking"]}
            execute(db, day, opens, observed=w["opening"], source="synthetic")
            marks, _ = read(db, day, "execution")
            results.append(dict(day=str(day), opening=str(w["opening"].date()), decision=digest,
                                candidates=len(plan["rows"]), excluded=len(plan["exclusions"]),
                                targets={k: len(v) for k, v in plan["targets"].items()}, books=marks["books"]))
    return dict(rule=RULE, synthetic=True, saved=False, results=results)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--schedule", action="store_true")
    mode.add_argument("--demo", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.schedule:
        rows = []
        for i, d in enumerate(DAYS[:-1]):
            if FIRST <= d < date(2027, 12, 1) and d.month != DAYS[i+1].month:
                w = schedule(d)
                rows.append([str(d), w["ready"].astimezone(NZ).isoformat(timespec="minutes"),
                             w["opening"].astimezone(NZ).isoformat(timespec="minutes"),
                             "BLOCKED · April reserve" if protected(w) else "calendar only"])
        if args.json:
            print(encode(dict(rule=RULE, columns=["decision_us", "ready_nz", "open_nz", "status"], rows=rows)))
        else:
            print("US close    NZ earliest decision    NZ opening deadline     Input check")
            for row in rows:
                print("  ".join(row))
        return
    result = demo()
    if args.json:
        print(encode(result))
        return
    print("AEGIS · Step C rehearsal · FICTIONAL PRICES · no orders or files saved")
    for r in result["results"]:
        print(f"\n{r['day']} US · {r['candidates']} fictional listings · {r['excluded']} excluded"
              f" · {PICKS} vs {POOL} · next open {r['opening']}")
        print(f"Decision {r['decision'][:12]} · amounts per $1 starting capital")
        print("Book                 Traded       Fees    Funding        NAV")
        for key, book in r["books"].items():
            print(f"{key:<18} {book['traded']:8.5f} {book['fees']:10.6f} {book['funding']:10.6f} {book['nav']:10.6f}")
        for multiple in (1, 2):
            diff = r["books"][f"momentum.{multiple}x"]["nav"]-r["books"][f"benchmark.{multiple}x"]["nav"]
            print(f"Fictional net difference since start · {multiple}× costs · {10000*diff:+.2f} bp")
    print("\nRehearsal only. No market performance measured.")


if __name__ == "__main__":
    main()
