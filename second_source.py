"""Can another document help a person settle two notices that contradict each other? Invented notices only. It changes no rule and settles nothing.

A second document supports a review only if it says by itself which security it means, on which day, what happened, and which notice is right.
Two notices against one, or a document that is silent about the conflict, prove nothing. See MARKET_FACTS.md.
"""
from copy import deepcopy
from datetime import datetime
from unicodedata import normalize

import corporate_actions as actions
from risk_export import plain
from sessions import DAY_SET

NEEDED = {"source", "document", "available", "cusip", "kind", "day", "terms", "right", "wrong"}


def _name(text):
    """Letters and digits only, so other spacing, capitals, letter widths or a full stop make no new witness."""
    return "".join(c for c in normalize("NFKC", text).casefold() if c.isalnum())


def review(notices, record, received):
    """{state, reasons, notices, evidence}. `supports` means that a person has something to read. It never means settled.

    notices  the records in conflict, exactly as corporate_actions.parse read them. One is enough if the document says that it never happened
    record   what the second document says: `cusip`, `kind`, `day` and `terms` ({"new_symbol": ...}) in its own words,
             `right` and `wrong` = notice IDs that it confirms and refutes by name. `right` is None if the only notice is refuted
    """
    if not isinstance(record, dict) or set(record) != NEEDED or not notices or len({n["id"] for n in notices}) != len(notices):
        raise ValueError(f"Expected notices, and a document with {', '.join(sorted(NEEDED))}")
    at = datetime.fromisoformat(record["available"])
    if at.utcoffset() is None or received.utcoffset() is None or at > received:
        raise ValueError("The document needs the time at which it was available, before it was read")
    by, reasons = {n["id"]: n for n in notices}, []
    wrong = record["wrong"]
    right = notices[0] if len(notices) == 1 and record["right"] is None else by.get(record["right"])      # What the document must describe by itself.
    if any(type(record[k]) is not str or plain(record[k]) is None or not record[k].isprintable() for k in ("source", "document")):
        reasons.append("It needs a named source and a document")
    elif _name(record["source"]) == _name(actions.SOURCE):
        reasons.append("It comes from the source of the notices, so it is no second witness")
    if not isinstance(record["cusip"], str) or not actions.CUSIP.fullmatch(record["cusip"]):
        reasons.append("It names no security ID of its own. A ticker can belong to another company")
    if not record["day"] or record["day"] not in map(str, DAY_SET):
        reasons.append("It gives no effective date that is a US session")
    if right is None or not isinstance(wrong, list) or not wrong or set(wrong) != set(by)-{record["right"]}:
        reasons.append("It does not say about every notice whether it is right or wrong. Silence settles nothing")
    if right:
        for name, theirs, ours in (("security", record["cusip"], right["cusip"]), ("effective date", record["day"], right["day"]), ("event", record["kind"], right["kind"])):
            if theirs != ours:
                reasons.append(f"Its {name} is not the one of the notice that it names")
        if right["missing"]:
            reasons.append("The notice that it names is itself incomplete")
        named = [k for k in ("new_symbol", "new_cusip", "rate", "old_rate", "new_rate", "acquirer_symbol", "acquirer_rate", "acquiree_rate", "cash_rate", "currency") if right.get(k) is not None]
        if not isinstance(record["terms"], dict) or any(record["terms"].get(k) != right[k] for k in named) or set(record["terms"])-set(named):
            reasons.append("Its terms are not the ones of the notice that it names")
    return dict(state="no support" if reasons else "supports a review", settled=False, reasons=reasons, right=record["right"], notices=deepcopy(notices), document=deepcopy(record), received=received,
                evidence=None if reasons else f"{record['source']}, {record['document']}, available {record['available']}: {record['kind']} of {record['cusip']} on {record['day']}. It confirms {record['right'] or 'nothing'} and refutes {', '.join(sorted(wrong))}")


def replay(found, person, capture, held, until, ids, **more):
    """What today's rules do once a named person has accepted the document. The notices stay in the record, and every rule stays as it is.

    A holding that the rules still withhold stays withheld. The document gives no way around them.
    """
    if found["state"] != "supports a review" or not isinstance(person, str) or not person.strip():
        raise ValueError("A named person must first accept a document that supports the review")
    # Only the finding supported by the original document may reach collect.
    if "document" not in found or "received" not in found or found != review(found["notices"], found["document"], found["received"]):
        raise ValueError("The review no longer matches its evidence")
    here = {r["id"]: r for r in capture["records"]}
    if any(here.get(n["id"]) != n for n in found["notices"]):
        raise ValueError("The notices are not the ones that the document was compared with")
    notes = [dict(id=n["id"], of=actions.stamp(n), finding=actions.LEAVE, evidence=f"{person.strip()} read this. {found['evidence']}") for n in found["notices"] if n["id"] != found["right"]]
    result = actions.collect(capture, held, until, ids, settled=notes, **more)
    return dict(state="still withheld" if result["withheld"] else "goes on", withheld=result["withheld"], notes=notes, result=result)
