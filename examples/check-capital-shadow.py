"""Cross-branch contract check. Requires swing_adapter and risk_export from #99/#103."""
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory

from capital_scan import generated, scan, NAMES, GROUPS
import risk_export
import risk_rehearsal as rr
import swing_adapter


def compare(count=40):
    bars = generated(count,settle=True)
    bundle = scan(bars,count)
    assets, history = rr.validate(bundle.tape)
    with TemporaryDirectory() as folder:
        book = swing_adapter.rehearse(Path(folder),3,count=count,bars=bars,labels=dict(zip(NAMES,GROUPS)))
        ident = {k:[dict(issuer="fixture-"+k,currency="USD",effective="2024-01-02",
                         available="2024-01-03T00:00:00+00:00",source="generated")] for k in bars}
        doc = risk_export.export(book,ident)
    rr.require(doc["supported"] and len(doc["days"])==count,"Incomplete generated export")
    decisions = eligible = 0
    for i,day in enumerate(doc["days"]):
        snapshot = bundle.census[i]
        rr.require(str(snapshot["day"])==day["session"],"Unexpected day")
        ours = {r["key"]:(r["side"],r["action"]) for r in snapshot["rows"] if r["action"] in ("enter","abstain")}
        theirs = day["long"]+day["short"]
        rr.require(len(ours)==len(theirs) and
                   all(ours.get(o["candidate"]) == (o["side"],{"accepted":"enter","rejected":"abstain"}.get(o["verdict"]))
                       for o in theirs) and len({o["candidate"] for o in theirs})==len(ours),
                   "Candidate or action mismatch on "+day["session"])
        decisions += len(ours)
        good, refused = risk_export.offers(doc,day["session"])
        signals = {s.key:s for s in bundle.tape.days[i+60].signals}
        rr.require(not refused and len(signals)==len(good) and set(signals)=={o["key"] for o in good},
                   "Offer mismatch on "+day["session"])
        for o in good:
            s = signals[o["key"]]
            setup = rr.trailing(history,i+60,assets[s.security],s,())
            for field in ("low","high","stop","target","score","hold"):
                rr.require(getattr(s,field)==Fraction(o[field]),"Mismatch in "+field)
            rr.require(s.regime==o["regime"] and s.decided.isoformat()==o["decided"] and
                       setup.sector==o["sector"] and setup.issuer==o["issuer"] and
                       s.security==o["security"] and setup.volume==Fraction(o["volume"]) and
                       setup.vol_bp==o["vol_bp"] and o["closes"]==[
                           [b[0],b[4]] for b in bars[s.security][i+159:i+220]],"Risk input mismatch")
            eligible += 1
    rr.require(decisions and eligible,"Empty comparison")
    print(f"Matched {count} closes, {decisions} decisions and {eligible} eligible long plans.")


if __name__=="__main__":
    compare()
