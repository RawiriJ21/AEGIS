"""The real shadow journal and its export feed the account on disk, evening by evening. Generated prices only.

Needs swing_adapter and risk_export (#99, #103, #109) beside this branch: a combined scratch copy.
PYTHONPATH=. python3.13 -B examples/check-paper-account.py
"""
from pathlib import Path
from tempfile import TemporaryDirectory

import capital_recovery as cr
from capital_scan import FIRST, GROUPS, NAMES, generated
import paper_account as pa
import risk_export
import sessions
import swing_adapter


def names_of():
    return {k: [dict(issuer="fixture-"+k, currency="USD", effective="2024-01-02", available="2024-01-03T00:00:00+00:00", source="generated")] for k in NAMES}


def compare(seed, market, count=30):
    """(evenings, setups, reservations). Raises at the first difference between the journal's way and the account's own scan."""
    bars, start = generated(count, seed, settle=True, market=market), sessions.DAYS.index(FIRST)
    facts = [f for f in cr.bars_of(bars) if f.session <= sessions.DAYS[start+count-1]]
    with TemporaryDirectory() as room:
        book = swing_adapter.rehearse(Path(room)/"journal", seed, count=count, bars=bars, labels=dict(zip(NAMES, GROUPS)))
        doc = risk_export.export(book, names_of())
        own, fed = pa.PaperAccount(Path(room)/"own", mode="agree"), pa.PaperAccount(Path(room)/"fed", mode="agree")
        setups = reserved = 0
        for n, day in enumerate(doc["days"]):
            at = sessions.DAYS[start+n]
            new = [f for f in facts if f.session == at or not n and f.session < at]+(pa.roster() if not n else [])
            own.learn(new), fed.learn(new)
            given = pa.agreed(pa.from_export(day, risk_export.evening(doc, day["session"])), fed.account.evidence, cr.decided_at(at), at, NAMES)
            own.evening(at), fed.evening(at, given)
            a, b = own.account.events[-1], fed.account.events[-1]
            assert (a["trend"], a["worlds"], a["openings"], a["doubts"]) == (b["trend"], b["worlds"], b["openings"], b["doubts"]), f"The money differs on {at}"
            mine, theirs = ({r["key"]: (r["security"], r["side"], r["action"], r["score"], r["low"], r["high"], r["stop"], r["target"], r["instruction"], r.get("shares"), r.get("decisions")) for r in e["rows"] if r["action"] in ("enter", "abstain")} for e in (a, b))
            assert mine == theirs, f"The setups differ on {at}"
            setups, reserved = setups+len(mine), reserved+sum(r["instruction"] == "reserve" for r in b["rows"])
        assert own.report()["histories"] == fed.report()["histories"]
        assert pa.PaperAccount(Path(room)/"fed").report() == fed.report(), "Opened again, it differs"
    return count, setups, reserved


if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor
    jobs = [(s, m) for s in (3, 4, 5, 6) for m in ("down", "neutral", "up")]
    with ProcessPoolExecutor(8) as pool:
        found = [f.result() for f in [pool.submit(compare, *j) for j in jobs]]
    print("Journal, export and account agree: {} evenings, {} setups, {} reservations, each account opened again.".format(*map(sum, zip(*found))))
