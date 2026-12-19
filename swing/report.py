"""Build a read-only research report from one snapshot and one target session."""
from screening import build_report

from .levels import public_levels, scenario
from .scoring import MODEL, WEIGHTS, regime, score


def evaluate(row, market, budget):
    state = row["state"]
    result = dict(symbol=row["symbol"], kind=row["kind"], screen_state=state,
                  state=state, reasons=row["reasons"], gaps=row["gaps"],
                  score=None, components=None, levels=None, whole_shares=None, cautions=[])
    if state != "qualified":
        return result
    info = row["indicators"]
    if info["periods"] < 34 or any(v is None for v in info["values"].values()):
        result.update(state="insufficient_history",
                      reasons=[f"Need 34 contiguous sessions, have {info['periods']}"])
        return result
    if market == "unknown":
        result.update(state="missing_benchmark", reasons=["Need valid SPY in this snapshot"])
        return result
    plan, reason = scenario(row)
    if plan is None:
        result.update(state="no_setup", reasons=[reason])
        return result
    total, parts = score(row, plan, market)
    if plan["reward"] < plan["risk"]:
        result["cautions"].append("Target 1 offers less than 1R before costs")
    if plan["close"] - plan["entry_high"] > plan["atr"]:
        result["cautions"].append("Close is more than one ATR above the entry zone")
    if market == "bearish":
        result["cautions"].append("SPY trend is bearish")
    result.update(state="ranked", score=total, components=parts, levels=public_levels(plan),
                  whole_shares=budget.shares(plan) if budget is not None else None)
    return result


def build_swing(num, record, now, as_of=None, selection=None, budget=None):
    """A ticker subset can use SPY outside the selection, never outside this run."""
    doc = build_report(num, record, now, as_of, selection, details=True)
    if budget is not None and len(doc["rows"]) != 1:
        raise ValueError("Sizing requires a single symbol")
    spy = next((r for r in doc["rows"] if r["symbol"] == "SPY"), None)
    if spy is None and "SPY" in record["symbols"]:
        spy = build_report(num, record, now, as_of, "SPY")["rows"][0]
    market = regime(spy)
    results = [evaluate(row, market, budget) for row in doc["rows"]]
    # For equal scores, use the ticker without a second volume comparison.
    results.sort(key=lambda r: (-(r["score"] if r["score"] is not None else -1), r["symbol"]))
    ranked = sum(r["state"] == "ranked" for r in results)
    blocked = {"manual_review", "excluded", "insufficient_history", "missing_benchmark"}
    incomplete = sum(r["state"] in blocked for r in results)
    status = "COMPLETE"
    if incomplete:
        status = "UNAVAILABLE" if incomplete == len(results) else "PARTIAL"
    return dict(schema="aegis.swing.v1", version=doc["version"], model=MODEL,
                research_only=True, backtested=False, currency="USD", source=doc["source"],
                session=doc["session"], replay=doc["replay"], run=num, started=doc["started"],
                close_basis=doc["close_basis"], adjusted=False, benchmark="SPY", regime=market,
                weights=dict(WEIGHTS), status=status, screen_status=doc["status"],
                counts=dict(requested=len(results), ranked=ranked, incomplete=incomplete),
                rows=results)
