"""Frozen shadow decisions as one document for a future risk engine. Generated data only. It sizes nothing, activates nothing and changes no journal.

Every fact carries when it was known. What is missing is named and never guessed. See RISK_EXPORT.md.
"""
import argparse
from datetime import date, datetime
from fractions import Fraction
import json
from math import ceil
from pathlib import Path
from statistics import median, stdev
import sys
from tempfile import TemporaryDirectory
from unicodedata import normalize

import sessions
from shadow_journal import digest_of, encode
from trade_ledger import candidate_id
import shadow_setup as setup

SCHEMA = "aegis.risk-export.v1"
NOBODY = {"", "unknown", "none", "null", "na", "nan", "other", "others", "missing", "notknown", "nobody", "noone", "unnamed", "tbd", "tba", "unclassified", "unassigned", "unspecified", "unavailable", "notavailable", "notapplicable"}
IDENTITY = {"issuer", "currency", "source", "effective", "available"}
LOOK, RETURNS, RANGES = 60, 20, 14                           # Sessions for volume, for volatility and for the true range, as in RISK_REHEARSAL.md.


def _when(text, name):
    at = datetime.fromisoformat(text)
    if at.utcoffset() is None:
        raise ValueError(f"{name} needs a time with a zone")
    return at


def plain(text):
    """One spelling for a name, whatever its capitals, spaces or width. None when it only says that nobody knows."""
    name = " ".join(normalize("NFKC", text).casefold().split()) if isinstance(text, str) else ""
    return None if "".join(c for c in name if c.isalnum()) in NOBODY else name


def _registry(identities):
    """{security: versions, oldest first}. One issuer has one spelling, and one day has one answer."""
    spelled, out = {}, {}
    for name, versions in sorted(identities.items()):
        for v in versions:
            if not isinstance(v, dict) or set(v) != IDENTITY or any(not isinstance(v[k], str) or v[k] != " ".join(v[k].split()) or not v[k] for k in IDENTITY):
                raise ValueError(f"{name}: an identity needs {', '.join(sorted(IDENTITY))}")
            if (one := plain(v["issuer"])) is None:
                raise ValueError(f"{name}: {v['issuer']} is not a company. Leave out what nobody knows")
            if spelled.setdefault(one, v["issuer"]) != v["issuer"]:
                raise ValueError(f"One issuer is spelled in two ways: {v['issuer']} and {spelled[one]}")
            date.fromisoformat(v["effective"]), _when(v["available"], name)
        out[name] = sorted(versions, key=lambda v: (v["effective"], _when(v["available"], name)))
        if len({(v["effective"], _when(v["available"], name)) for v in versions}) != len(versions):
            raise ValueError(f"{name}: two identities for the same day and moment")
    return out


def _identity(versions, session, decided):
    """(what was known at the decision, what was learned later about that same day)."""
    of_day = [v for v in versions if v["effective"] <= session]
    known = [v for v in of_day if _when(v["available"], "identity") <= decided]
    return known[-1] if known else None, [v for v in of_day if v not in known]


def _history(facts, name, session):
    """Volatility, volume and closes from the prices that this very decision had, or the reason why not."""
    record = facts.get("record") if isinstance(facts, dict) else None
    if not isinstance(record, dict) or not isinstance(record.get("bars"), dict):
        return None, "The journal holds no daily prices for this decision"
    i = sessions.DAYS.index(date.fromisoformat(session))
    prices = record["bars"].get(name, [])
    if not isinstance(prices,(list,tuple)) or any(not isinstance(b,(list,tuple)) or not b or
                                                  type(b[0]) is not str for b in prices):
        return None, "A dated price is missing"
    rows = [b for b in prices if b[0] <= session][-LOOK-1:]
    if [b[0] for b in rows] != [str(d) for d in sessions.DAYS[i-LOOK:i+1]]:
        return None, f"Fewer than {LOOK+1} complete sessions before the decision"
    if any(len(b)!=6 or any(type(x) is not int or x<=0 for x in b[1:]) for b in rows):
        return None, "A price or volume is missing"
    if any(not low<=min(o,c)<=max(o,c)<=high for _,o,high,low,c,_ in rows):
        return None, "Contradictory daily prices"
    if any(4*abs(x-a[4]) >= a[4] for a, b in zip(rows, rows[1:]) for x in b[1:5]):
        return None, "A move of 25%. Check for a corporate action"
    moves = [b[4]/a[4]-1 for a, b in zip(rows, rows[1:])]
    ranges = [max(b[2], a[4])-min(b[3], a[4]) for a, b in zip(rows, rows[1:])]
    return dict(vol_bp=ceil(10000*max(stdev(moves[-RETURNS:]), float(Fraction(sum(ranges[-RANGES:]), RANGES*rows[-1][4])))),
                volume=str(median(Fraction(b[4]*b[5], 100) for b in rows[1:])), closes=[[b[0], b[4]] for b in rows]), None


def export(book, identities):
    """The whole journal, checked first. Decisions and results are apart, so that nobody sizes a trade with its own result."""
    book.verify()
    records = book.records()
    if not records or records[0]["event"]["stage"] != "generated":
        raise ValueError("Only a journal with generated data can be exported")
    registry, inputs, start = _registry(identities), book._inputs(), records[0]["event"]
    days, results, corrections, unsupported, settled, weak = [], [], [], [], {}, book.releases()[1]
    late = {s["record"] for s in (json.loads(p.read_text()) for p in sorted(book.receipts.glob("*.json"))) if s["late"]}
    unsupported += [dict(kind="late receipt", record=n, why="The receipt was written after an interruption") for n in sorted(late)]
    for number, r in enumerate(records, 1):
        e, mark = r["event"], dict(record=number, saved=r["saved"], digest=r["digest"])
        if e["kind"] == "missed":
            days.append(dict(mark, session=e["session"], status="missed", reason=e["reason"]))
            unsupported.append(dict(kind="missed session", session=e["session"], why=e["reason"]))
        elif e["kind"] == "session":
            peers, sectors = e.get("peers"), {}
            if peers:
                source = next(a for a in e["available"] if a["source"] == peers["source"])
                sectors = {k: dict(label=v[0], source=source["source"], covers=source["covers"], available=source["available"]) for k, v in peers["labels"].items() if v[0] is not None and plain(v[0])}
            unsupported += [dict(kind="universe changed", session=e["session"], security=k, why=v) for k, v in sorted(e["changes"].items())]
            offers = []
            for p in (setup.Plan(**x) for x in e["plans"]):
                known, later = _identity(registry.get(p.security_id, []), p.session, _when(p.decided, "decided"))
                corrections += [dict(kind="identity learned later", session=p.session, security=p.security_id, **v) for v in later if known is None or v["issuer"] != known["issuer"] or v["currency"] != known["currency"]]
                past, why = _history(inputs[e["facts"]], p.security_id, p.session)
                missing = [text for gone, text in ((known is None, "No issuer was known at the decision"), (known and known["currency"] != "USD", "Not in USD"), (p.security_id not in sectors, "No sector was known at the decision"),
                                                   (past is None, why), (p.entry_low is None, "No entry zone"), (type(p.score) is not int or not 0 <= p.score <= 100, "The score is not a whole number from 0 to 100")) if gone]
                offers.append(dict(candidate=candidate_id(p.decision()), security=p.security_id, verdict=dict(enter="accepted", abstain="rejected", capacity="no place")[p.action], side=p.side, reason=p.reason, identity=known,
                                   sector=sectors.get(p.security_id), history=past, missing=missing, plan=setup.row(p)))
            groups = {}
            for o in offers:
                if o["identity"] and o["sector"]:
                    groups.setdefault(plain(o["identity"]["issuer"]), set()).add(plain(o["sector"]["label"]))
            for o in offers:
                if o["identity"] and len(groups.get(plain(o["identity"]["issuer"]), ())) > 1:
                    o["missing"].append("One company in two sectors")
            days.append(dict(mark, session=e["session"], status="decided", as_of=e["as_of"], decided=e["decided"], regime=e["regime"], available=e["available"], universe=len(e["universe"]), no_trade=not any(o["verdict"] == "accepted" for o in offers),
                             long=[o for o in offers if o["side"] == "long"], short=[o for o in offers if o["side"] == "short"], none=[dict(security=k, verdict=v[0], reason=v[1]) for k, v in sorted(e["passed"].items())]))
        elif e["kind"] == "results":
            found = inputs[e["inputs"]]
            unsupported += [dict(kind="corporate action", session=e["session"], security=a[0], day=a[1], why="A later version must handle it") for a in found["actions"]]
            for taken, group in ((True, e["entered"]), (False, e["hypothetical"])):
                for key, o in sorted(group.items()):
                    if key in settled:
                        corrections.append(dict(mark, kind="result completed", candidate=key, before=settled[key], after=o))
                    settled[key] = o
                    results.append(dict(mark, candidate=key, session=e["session"], hypothetical=not taken, evidence=e["evidence"], outcome=o))
        elif e["kind"] in ("late", "release"):
            corrections.append(dict(mark, kind={"late": "prices added later", "release": "large move released" if e not in weak else "large move release set aside, its sources prove nothing"}[e["kind"]], **{k: v for k, v in e.items() if k not in ("kind", "saved")}))
    seen, unique = set(), []
    for x in unsupported:                                    # The same action is saved again with every later result.
        if (key := encode(x)) not in seen:
            seen.add(key)
            unique.append(x)
    doc = dict(schema=SCHEMA, stage="generated", strategy=start["strategy"], costs=start["costs"], entry=start["entry"], regime_definition=start["regime_definition"], registry=digest_of(registry), journal=records[-1]["digest"], records=len(records),
               days=days, results=results, corrections=corrections, unsupported=unique, supported=not unique, sizing="None. No size, probability or order is in this document")
    return dict(doc, digest=digest_of(doc))


def check(doc):
    """The document as it was written, complete and unchanged."""
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA or doc.get("stage") != "generated" or digest_of({k: v for k, v in doc.items() if k != "digest"}) != doc.get("digest"):
        raise ValueError("Not a complete, unchanged export")
    return doc


def _complete(past, session):
    """Recheck the entire exported series even when the document has a fresh digest."""
    if not isinstance(past,dict) or type(past.get("vol_bp")) is not int or past["vol_bp"]<=0:
        return False
    rows = past.get("closes")
    if not isinstance(rows,(list,tuple)) or len(rows)!=LOOK+1:
        return False
    try:
        i = sessions.DAYS.index(date.fromisoformat(session))
        if type(past.get("volume")) is not str or Fraction(past["volume"])<=0:
            return False
    except (ValueError,ZeroDivisionError):
        return False
    if i<LOOK or any(not isinstance(b,(list,tuple)) or len(b)!=2 or b[0]!=str(day) or
                     type(b[1]) is not int or b[1]<=0
                     for b,day in zip(rows,sessions.DAYS[i-LOOK:i+1],strict=True)):
        return False
    if any(4*abs(b[1]-a[1]) >= a[1] for a,b in zip(rows,rows[1:])):
        return False
    # The daily ranges are not in the document, so this is only a floor: no series can be calmer than its own closes.
    moves = [b[1]/a[1]-1 for a,b in zip(rows,rows[1:])]
    way = sum(abs(b[1]-a[1]) for a,b in zip(rows[-RANGES-1:],rows[-RANGES:]))
    return past["vol_bp"] >= ceil(10000*max(stdev(moves[-RETURNS:]), float(Fraction(way, RANGES*rows[-1][1]))))


def _whole(o, day):
    """Why an accepted long setup cannot be used after all. The document is checked again here, because anyone can write a new digest."""
    p, who, sector, past = o["plan"], o["identity"], o["sector"], o["history"]
    decided = _when(p["decided"], "decided")
    return [text for bad, text in (
        (o["side"] != "long" or p["side"] != "long" or p["action"] != "enter", "Not an accepted long setup"),
        (p["session"] != day["session"] or p["security_id"] != o["security"] or candidate_id(setup.Plan(**p).decision()) != o["candidate"], "Another plan than its name says"),
        (decided < sessions.close(date.fromisoformat(day["session"])) or decided > _when(day["saved"], "saved"), "Not decided on that evening"),
        (not who or plain(who["issuer"]) is None or who["currency"] != "USD", "No company in USD"),
        (not sector or plain(sector["label"]) is None, "No sector"),
        (any(x and (_when(x["available"], "available") > decided or x[k] > day["session"]) for x, k in ((who, "effective"), (sector, "covers"))), "Company or sector known too late"),
        (not _complete(past, day["session"]), "No complete history"),
        (type(p["score"]) is not int or not 0 <= p["score"] <= 100 or "entry_low" not in p, "No whole score or zone")) if bad]


def evening(doc, session):
    """Only what that evening knew: its decisions and the results saved by then. Later corrections and gaps are not in it, whatever the document holds."""
    day = next((d for d in check(doc)["days"] if d["session"] == session and d["status"] == "decided"), None)
    if day is None:
        raise ValueError(f"The journal has no decision for {session}")
    ready, refused = _split(day)
    moments = {}
    for o in ready:
        moments.setdefault(o["decided"], []).append(o["key"])
    return dict(session=session, decided=day["decided"], regime=day["regime"], ready=ready, refused=refused, shorts=day["short"], none=day["none"], no_trade=day["no_trade"],
                ties=[k for k in moments.values() if len(k) > 1], results=known_results(doc, day["decided"]))


def offers(doc, session):
    """What a long account may look at for one evening: accepted long setups with every fact, and why the others cannot be sized.

    Only (inputs, reasons). Nothing from `results` is passed on, and shorts are never among them.
    """
    if not check(doc)["supported"]:
        raise ValueError("Not supported yet: "+"; ".join(dict.fromkeys(x["kind"] for x in doc["unsupported"])))
    day = next((d for d in doc["days"] if d["session"] == session), None)
    if day is None:
        raise ValueError(f"The journal has no {session}")
    return _split(day)


def _split(day):
    ready, refused = [], []
    for o in day["long"]:
        if o["verdict"] != "accepted":
            continue
        if missing := o["missing"] or _whole(o, day):
            refused.append(dict(candidate=o["candidate"], missing=missing))
            continue
        p = o["plan"]
        ready.append(dict(key=o["candidate"], security=o["security"], issuer=o["identity"]["issuer"], sector=o["sector"]["label"], decided=p["decided"], low=p["entry_low"], high=p["entry_high"], stop=p["stop"], target=p["target"], hold=p["hold"],
                          score=p["score"], regime=p["regime"], volume=o["history"]["volume"], vol_bp=o["history"]["vol_bp"], closes=o["history"]["closes"],
                          lot=digest_of(["aegis.tie.v1", o["candidate"]])))
    return ready, refused


def known_results(doc, moment):
    """Results of accepted trades that the journal had already saved at `moment`, the latest version of each at that time."""
    at, out = _when(moment, "moment"), {}
    for r in check(doc)["results"]:
        if not r["hypothetical"] and _when(r["saved"], "saved") <= at:
            out[r["candidate"]] = r["outcome"]
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--demo", action="store_true", required=True, help="Sixty invented sessions in a temporary folder")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    import swing_adapter
    with TemporaryDirectory() as folder:
        prices = swing_adapter.invented(3, "2025-02-03", 60)
        book = swing_adapter.rehearse(Path(folder), 3, bars=prices, labels={k: "Invented sector" for k in prices})
        doc = export(book, {k: [dict(issuer=f"{k} invented", currency="USD", source="Invented register", effective="2024-01-02", available="2024-01-03T00:00:00+00:00")] for k in prices})
    if args.json:
        print(json.dumps(doc, indent=1, allow_nan=False))
        return 0
    decided = [d for d in doc["days"] if d["status"] == "decided"]
    count = lambda side, verdict: sum(o["verdict"] == verdict for d in decided for o in d[side])
    print(f"AEGIS · Export for the risk engine · INVENTED DATA · {len(decided)} sessions, {sum(d['no_trade'] for d in decided)} without an accepted setup\n")
    for side in ("long", "short"):
        print(f"{side.capitalize():6} accepted {count(side, 'accepted')} · rejected {count(side, 'rejected')} · no place {count(side, 'no place')}")
    print(f"Results {len(doc['results'])} · corrections {len(doc['corrections'])} · not supported {len(doc['unsupported'])}\n{doc['sizing']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
