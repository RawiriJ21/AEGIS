"""Corrected entry status and a one-cent spread stress, beside the unchanged baseline. No new trades."""
from fractions import Fraction

import setup_study
from study_output import aligned, _signed

MODEL = "aegis.breakout-measure.v1"
RULE = "exit_30"
FLOOR = 1  # Cents. Full spread on each leg.
CANCELLED = "Cancelled before entry in every order"


def classify(row, rule=RULE):
    """Return the baseline execution, or no entry when the break minute alone rules one out.

    The model enters one minute after the break. If the first event is a minute that reaches both the
    level and the stop, either the stop came first and cancelled the idea, or the break came first and
    the stop was reached before the entry. Later double touches follow an entry and stay unknown.
    """
    base = setup_study._execution(row, rule)
    seq = row["outcomes"]["immediate" if rule in setup_study.EXPERIMENTS else rule]["sequence"]
    if (base["status"] != "unresolved" or seq["status"] != "order_unknown"
            or seq["bars"] != seq["expected"] or seq["events"][0]["kind"] != "order_unknown"):
        return base
    return dict(status="no_entry", reason=CANCELLED, baseline=base["status"], minute=seq["events"][0]["minute"])


def one_cent(trade, costs):
    """Charge each leg half of the larger of the assumed spread and one cent, on that leg's own price."""
    entry, exit_price = (round(trade[k]*100) for k in ("entry_reference", "exit_reference"))
    gross = (exit_price-entry) * (1 if trade["side"] == "long" else -1)
    spreads = [max(Fraction(p*costs["full_spread_bps"], 10000), Fraction(FLOOR)) for p in (entry, exit_price)]
    slippage = Fraction((entry+exit_price)*costs["slippage_bps_per_side"], 10000)
    total = sum(spreads)/2+slippage
    risk = abs(entry-round(trade["stop"]*100))
    return dict(legs_raised=sum(p*costs["full_spread_bps"] < FLOOR*10000 for p in (entry, exit_price)),
                spread_usd=float(sum(spreads)/200), costs_usd=float(total/100), net_usd=float((gross-total)/100),
                net_r=float((gross-total)/risk), double_r=float((gross-2*total)/risk),
                net_bp=float(10000*(gross-total)/entry), double_bp=float(10000*(gross-2*total)/entry))


def _mean(values):
    return round(sum(values)/len(values), 6) if values else None


def summarize(days, costs, side=None):
    rows = [r for d in days for r in d["rows"] if side in (None, r["side"])]
    before = [setup_study._execution(r, RULE) for r in rows]
    after = [classify(r) for r in rows]
    trades = [m for m in before if m["status"] == "modelled"]
    if trades != [m for m in after if m["status"] == "modelled"]:
        raise ValueError("The corrected status changed a trade")
    stress = [one_cent(m, costs) for m in trades]
    def count(models):
        return dict(no_entry=sum(m["status"] == "no_entry" for m in models),
                    unknown=sum(m["status"] == "unresolved" for m in models))
    def bp(m, times):
        return 10000*(m["gross_usd"]-times*m["costs_usd"])/m["entry_reference"]
    return dict(candidates=len(rows), trades=len(trades), baseline=count(before), corrected=count(after),
                moved=sum("baseline" in m for m in after), raised=sum(s["legs_raised"] > 0 for s in stress),
                spread_4bp=dict(mean_r=_mean([m["net_r"] for m in trades]), mean_bp=_mean([bp(m, 1) for m in trades]),
                                double_r=_mean([(m["net_usd"]-m["costs_usd"])/m["risk_usd"] for m in trades]),
                                double_bp=_mean([bp(m, 2) for m in trades])),
                spread_one_cent=dict(mean_r=_mean([s["net_r"] for s in stress]), mean_bp=_mean([s["net_bp"] for s in stress]),
                                     double_r=_mean([s["double_r"] for s in stress]),
                                     double_bp=_mean([s["double_bp"] for s in stress])))


def measure(days, costs):
    return dict(model=MODEL, rule=RULE, floor_cents=FLOOR, all=summarize(days, costs),
                **{side: summarize(days, costs, side) for side in ("long", "short")})


def terminal(doc):
    print(f"AEGIS {doc['version']} · Breakout measurement · {doc['totals']['Pooled']['sessions']} discovery sessions")
    print("Pooled shortlist · first break · next open · 30m. Baseline reports are unchanged.")
    blocks = [(w["start"], w["measure"]) for w in doc["windows"]] + [("All", doc["measure"])]
    print("\nEntry status · corrected = no entry when every order inside the break minute rules one out")
    table = [("Window", "Side", "Cands", "Trades", "No entry", "Unknown", "Corrected no entry", "Corrected unknown")]
    for label, block in blocks:
        for side in ("all", "long", "short"):
            v = block[side]
            table.append((label, side, v["candidates"], v["trades"], v["baseline"]["no_entry"], v["baseline"]["unknown"],
                          v["corrected"]["no_entry"], v["corrected"]["unknown"]))
    aligned(table)
    print("\nSpread stress · same trades · raised = trades where one cent exceeds the 4 bp spread on a leg")
    table = [("Window", "Side", "Trades", "Raised", "4 bp R", "1c R", "4 bp, bp", "1c, bp", "2× 4 bp, bp", "2× 1c, bp")]
    for label, block in blocks:
        for side in ("all", "long", "short"):
            v = block[side]
            a, b = v["spread_4bp"], v["spread_one_cent"]
            table.append((label, side, v["trades"], v["raised"], _signed(a["mean_r"]), _signed(b["mean_r"]),
                          *(("—" if x is None else f"{x:+.1f}") for x in
                            (a["mean_bp"], b["mean_bp"], a["double_bp"], b["double_bp"]))))
    aligned(table)
    print("One cent is a stress case. A quoting step does not establish the spread a trade pays.")
    print("Inspected dates only. A dash means no estimate. Windows and sides overlap with All.")
