"""Local text and self-contained HTML for the intraday comparison."""
from datetime import datetime
from html import escape

from brief_output import STYLE
import execution_costs
import minute_review
import setup_study

NAMES = {"immediate": "First break", "confirm_close": "Close confirms",
         "wait_5": "Wait 5 min", "wait_15": "Wait 15 min", "wait_30": "Wait 30 min"}
CSS = """
section{overflow-x:auto;margin:22px 0}table{width:100%;border-collapse:collapse;font-size:14px}
th,td{text-align:right;padding:10px 6px;border-bottom:1px solid #abc1b9;font-variant-numeric:tabular-nums}
th:first-child,td:first-child{text-align:left;white-space:nowrap}thead{background:#d9e8de}
h3{font:normal 26px Georgia,serif;margin:22px 0 8px}article{break-inside:auto}p{overflow-wrap:anywhere}
"""


def table(summary):
    yield ("Entry rule", "Modelled", "Skipped", "Unresolved", "Back inside", "+ / − / flat", "Mean R", "Sum R")
    for r in summary:
        yield (NAMES[r["rule"]], r["modelled"], r["skipped"], r["unresolved"], r["retraced"],
               f"{r['positive']} / {r['negative']} / {r['flat']}",
               *(f"{r[k]:+.3f}" if r[k] is not None else "—" for k in ("mean_net_r", "sum_net_r")))


def show(rows, html):
    if html:
        print("<section><table><thead>")
    for i, row in enumerate(rows):
        if html:
            tag = "td" if i else "th"
            print("<tr>" + "".join(f"<{tag}>{escape(str(v))}</{tag}>" for v in row) + "</tr>")
            if not i:
                print("</thead><tbody>")
        else:
            print(" | ".join(map(str, row)))
    if html:
        print("</tbody></table></section>")


def dependence(part):
    def reduced(stats):
        mean = stats["mean_without_best"]
        return f"{mean:+.3f}" if mean is not None else "—"

    yield ("Entry rule", "Days", "Best date", "Without date", "Stocks", "Best stock", "Without stock")
    for r in part["summary"]:
        dates, stocks = r["dates"], r["symbols"]
        yield (NAMES[r["rule"]], dates["groups"], dates["best"] or "—", reduced(dates),
               stocks["groups"], stocks["best"] or "—", reduced(stocks))


def groups(part):
    def cell(stats):
        if not stats["modelled"]:
            return "0 / —"
        return f"{stats['modelled']} / {stats['mean_net_r']:+.3f}"

    yield ("Group", *(NAMES[r["rule"]] for r in part["summary"]))
    for side, summary in part["sides"].items():
        yield (side.title(), *map(cell, summary))
    for name, group in part["regimes"].items():
        yield (f"SPY {name} · {count(group['sessions'], 'day')}", *map(cell, group["summary"]))


def session_table(part):
    yield ("Entry rule", "Modelled", "Modelled + unknown", "No candidates", "All skipped",
           "Partial, no entry", "Unresolved")
    for rule, stats in part["session_counts"].items():
        yield (NAMES[rule], *(stats[key] for key in ("modelled", "modelled_with_unknown", "empty",
                                                     "skipped", "partial_no_entry", "unresolved")))


def diagnostics(part, line, html):
    if "risk" in part:
        risk_panel(part, line, html)
    if "quant" in part:
        quant_panel(part, line, html)
    if "setups" in part:
        setup_panel(part, line, html)
    line("strong", "When did the rules sit out?")
    line("small", "Strict replay · each session counts once per rule. With complete coverage, a rule can have "
         "no candidates or skip every candidate. Partial days with no entry count separately. "
         "Unresolved means at least one unknown outcome and no modelled entry. "
         "Modelled + unknown means the day had both.")
    show(session_table(part), html)
    if "open_comparison" in part:
        check = part["open_comparison"]
        line("strong", "Opening prices · exploratory comparison")
        line("small", f"{count(check['conflicts'], 'candidate')} withheld over different opens · "
             f"{check['replayed']} replayed separately · {check['withheld']} still withheld at the price checks.")
        if check["replayed"]:
            line("small", "Same shortlist, including unchanged results. A different open must fit the first minute "
                 "and agree at every available level. Full minute coverage and range checks still apply. "
                 "The strict scores above stand. Do not add the two tables together.")
            show(table(check["summary"]), html)


def count(n, noun):
    return f"{n} {noun}" + ("" if n == 1 else "s")


def aligned(rows, *headings):
    """Reuse the full report's cells with shorter headings for Terminal."""
    rows = iter(rows)
    original = next(rows)
    headings = headings or original
    data = [headings, *(tuple(map(str, row)) for row in rows)]
    widths = [max(map(len, column)) for column in zip(*data, strict=True)]
    for row in data:
        print("  ".join(value.rjust(widths[i]) if i else value.ljust(widths[i])
                        for i, value in enumerate(row)))


def _signed(value):
    return "—" if value is None else f"{value:+.3f}"


def _setup_scores(rows):
    yield ("Rule", "Trades", "Skip", "Unknown", "W/L", "Mean R", "Sum R", "Ex-best")
    for row in rows:
        yield (setup_study.NAMES[row["rule"]], row["modelled"], row["skipped"], row["unresolved"],
               f"{row['positive']}/{row['negative']}", _signed(row["mean_net_r"]),
               _signed(row["sum_net_r"]), _signed(row["mean_without_best"]))


def _payoff_scores(rows):
    def percent(x):
        return "—" if x is None else f"{x:.1%}"

    yield ("Rule", "Avg win R", "Avg loss R", "Win %", "Break-even", "2× cost R")
    for r in rows:
        loss = r["mean_loss_magnitude_r"]
        yield (setup_study.NAMES[r["rule"]], _signed(r["mean_win_r"]),
               _signed(-loss if loss is not None else None), percent(r["nonflat_win_rate"]),
               percent(r["breakeven_nonflat_win_rate"]), _signed(r["mean_double_cost_r"]))


def _paired_scores(rows):
    yield ("Rule", "Control", "Both", "Mean ΔR", "Skipped", "Missed R")
    for row in rows:
        if row["control"] == row["rule"]:
            continue
        yield (setup_study.NAMES[row["rule"]], setup_study.NAMES[row["control"]], row["matched"],
               _signed(row["mean_paired_delta_r"]), row["control_only"], _signed(row["mean_control_only_r"]))


def setup_panel(part, line, html):
    info = part["setups"]
    line("strong", "Setup tests · strict opens and complete minutes only" + (" · PARTIAL" if info["partial"] else ""))
    line("small", f"Candidates with price conflicts · {info['price_conflicts']} | "
         f"Missing minutes · {info['incomplete']}")
    for table_fn in (_setup_scores, _payoff_scores, _paired_scores):
        rows = table_fn(info["summary"])
        if html:
            show(rows, True)
        else:
            aligned(rows)
    volume = next(r for r in info["summary"] if r["rule"] == "volume")
    early = volume["reasons"].get("Fewer than five prior minutes", 0)
    line("small", f"Breaks before five prior minutes were available · {early}")


def setup_notes(line):
    line("small", "Retest needs a later touch and close beyond. Reversal trades an inside close.")
    line("small", "Enter at the next minute open. Reversal stop is 1¢ past the break extreme.")
    line("small", "Volume close requires ≥1.5× the prior five-minute median and a close beyond.")
    line("small", "Exit 30m caps the first-break hold. Ex-best is mean net R without the top trade.")
    line("small", "Win rates exclude flats. Break-even uses observed mean net wins and losses.")
    line("small", "2× cost R is mean R with twice the assumed spread and slippage.")
    line("small", "Both counts shared trades. Mean ΔR compares rule minus control on those trades.")
    line("small", "Skipped counts control trades the rule skipped. Missed R is their mean net R.")
    line("small", "Pairs exclude unknowns. Reusing dates makes the results exploratory.")


def setup_details(day, row, line):
    start = datetime.fromisoformat(day["start"])
    for rule in setup_study.EXPERIMENTS:
        m = row["setups"][rule]
        title = setup_study.NAMES[rule]
        if "signal_minute" in m:
            stamp = start + m["signal_minute"] * minute_review.MINUTE
            title += f" · {stamp:%H:%M} ET signal bar · {m['side']} · stop {m['stop']:.2f} · target {m['target']:.2f}"
        if "break_shares" in m:
            title += f" · {m['break_shares']} shares vs median {m['prior_median_shares']}"
        line("strong", title)
        if m["status"] == "modelled":
            line("p", execution_costs.describe(day, m))
        else:
            reason = minute_review.LABELS.get(m["reason"], m["reason"])
            if "ambiguous_minute" in m:
                stamp = start + m["ambiguous_minute"] * minute_review.MINUTE
                reason += f" at {stamp:%H:%M} ET"
            if "next_open" in m:
                reason += f" · {m['next_open']:.2f}"
            line("small", ("Unresolved" if m["status"] == "unresolved" else "Skipped") + " · " + reason)


def risk_notes(line):
    line("small", "Risk audit v1 · first break, next open, 30m cap. Both use original entry risk in R.")
    line("small", "Cap stop distance at one prior ATR14. Keep target and share count fixed.")
    line("small", "ET = break minute · ATR in USD · Fast = ATR5/14 · Range and Stop in ATR units.")
    line("small", "Up/Down = favourable/adverse moves in R, excluding unordered exit wicks.")


def risk_panel(part, line, html):
    r = part["risk"]
    line("strong", f"Exit 30m · {len(r['trades'])} modelled · {r['no_entry']} no entry · "
         f"{r['unresolved']} unresolved · sum {_signed(r['all_r'])}R")
    line("small", f"Price conflicts {part['setups']['price_conflicts']} · "
         f"Missing minutes {part['setups']['incomplete']}")
    line("small", f"09:30 breaks {r['opening']} · sum without 09:30 {_signed(r['without_opening_r'])}R")
    for sym, g in r["stocks"].items():
        line("small", f"{sym} · {count(g['n'], 'trade')} · {_signed(g['sum_r'])}R · "
             f"sum without {sym} {_signed(g['without_r'])}R")
    line("strong", f"{r['pairs']} pairs · {r['tightened']} tightened in pairs · "
         f"{r['unrated']} no ATR · {r['ambiguous']} ambiguous cap exits")
    if r["pairs"]:
        line("small", f"Paired sums · original {_signed(r['base_r'])}R · capped {_signed(r['cap_r'])}R · "
             f"ΔR {_signed(r['delta_r'])} · ΔR at 2× costs {_signed(r['double_delta_r'])}")
        line("small", f"Improved {r['improved']} · worse {r['worse']} · "
             f"unchanged {r['pairs']-r['improved']-r['worse']}")
        if not r["tightened"]:
            line("small", "No paired stop changed. This sample cannot distinguish the rules.")
    else:
        line("small", "No paired estimates.")
    if not r["trades"]:
        return
    rows = [("Date", "Stock", "Side", "ET", "ATR", "Fast", "Range", "Stop", "Up", "Down", "Base R", "Cap R")]
    for t in r["trades"]:
        mins = 570+t["signal_minute"]
        cap = _signed(t["cap_r"]) if t["status"] == "paired" else t["status"]
        rows.append((t["session"], t["symbol"], t["side"], f"{mins//60:02}:{mins%60:02}",
                     *(f"{t[k]:.2f}" if k in t else "—" for k in ("atr_usd", "fast_slow", "range_at_break_atr",
                                                                   "stop_atr", "favourable_r", "adverse_r")),
                     _signed(t["base_r"]), cap))
    if html:
        show(rows, True)
    else:
        aligned(rows)


def risk_details(day, audit, line):
    if audit["status"] != "paired":
        line("small", f"ATR stop · {audit['status']} · {audit['reason']}")
        return
    m = audit["execution"]
    start = datetime.fromisoformat(day["start"])
    stamp = start + m["exit_minute"] * minute_review.MINUTE
    line("small", f"ATR through {audit['as_of']} · stop {audit['cap_stop']:.2f} · "
         f"{stamp:%H:%M} ET {execution_costs.EXITS[m['exit_reason']]} {m['exit_reference']:.2f} · "
         f"net {m['net_usd']:+.4f} USD/share ({audit['cap_r']:+.3f} original R)")


def quant_notes(line):
    line("small", "Shadow test v1 · strict first break, next open, 30-minute cap. Research only.")
    line("small", "Skip only if same-clock RVOL < 1 and side-adjusted close vs VWAP ≤ 0.")
    line("small", "RVOL uses five prior sessions. VWAP and turnover ($M) are minute-bar estimates.")
    line("small", "Unrated trades stay in All only. ΔR = losses avoided less wins missed on rated trades.")


def quant_panel(part, line, html):
    q = part["quant"]
    base = part["setups"]
    line("strong", f"Exit 30m · {q['no_entry']} no entry · {q['unresolved']} unresolved · {q['unrated']} unrated")
    line("small", f"Price conflicts {base['price_conflicts']} · Missing minutes {base['incomplete']}")
    rows = [("Sample", "Trades", "Days", "W/L", "Sum R", "Mean R", "2× cost mean R")]
    for key, label in (("baseline", "All"), ("rated", "Rated"), ("kept", "Kept")):
        r = q[key]
        rows.append((label, r["trades"], r["days"], f"{r['wins']}/{r['losses']}",
                     _signed(r["sum_r"]), _signed(r["mean_r"]), _signed(r["mean_double_cost_r"])))
    if html:
        show(rows, True)
    else:
        aligned(rows)
    line("small", f"Skipped {q['removed']} · avoided {q['avoided_losses']} losses ({q['avoided_r']:.3f}R) · "
         f"missed {q['missed_wins']} wins ({q['missed_r']:.3f}R)")
    line("small", f"ΔR {_signed(q['delta_r'])} · ΔR at double costs {_signed(q['double_cost_delta_r'])}")
    if q["uniform_delta_r"] is not None:
        line("small", f"Randomly skipping {q['removed']} · expected ΔR {_signed(q['uniform_delta_r'])} · "
             f"filter advantage {_signed(q['excess_delta_r'])}R")

    def span(pair):
        return "—" if pair is None else " to ".join(map(_signed, pair))
    line("small", f"ΔR omitting one rated date {span(q['without_date_delta_r'])} · "
         f"one stock {span(q['without_stock_delta_r'])}")
    if not q["rated"]["trades"]:
        line("small", "No rated trades. No comparison available.")
    elif not q["kept"]["trades"]:
        line("small", "Every rated trade was skipped. No retained performance estimate.")
    elif not q["removed"]:
        line("small", "No rated trade was filtered out.")
    if not q["trades"]:
        return
    rows = [("Date", "Stock", "Side", "ET", "RVOL", "VWAP bp", "$M", "Shadow", "Base R")]
    for t in q["trades"]:
        mins = 570+t["minute"]
        rows.append((t["session"], t["symbol"], t["side"], f"{mins//60:02}:{mins%60:02}",
                     f"{t['rvol']:.3f}" if "rvol" in t else "—",
                     f"{t['signed_distance_bps']:+.1f}" if "signed_distance_bps" in t else "—",
                     f"{t['turnover_proxy_usd']/1e6:.2f}" if "turnover_proxy_usd" in t else "—",
                     t.get("reason", t["decision"]), _signed(t["net_r"])))
    if html:
        show(rows, True)
    else:
        aligned(rows)


def compact_period(part):
    if "risk" in part:
        risk_panel(part, lambda tag, value: print(value), False)
        return
    if "quant" in part:
        quant_panel(part, lambda tag, value: print(value), False)
        return
    if "setups" in part:
        setup_panel(part, lambda tag, value: print(value), False)
        if "open_comparison" not in part:
            return
        print("Original five rules · separate opening comparison")
    scores = ("Rule", "Trades", "Skip", "Unknown", "Inside", "+ / − / 0", "Mean R", "Sum R")
    print("Strict · net results")
    aligned(table(part["summary"]), *scores)
    if "sides" in part:
        print("Mean net R without the best day or stock, removed separately")
        aligned(dependence(part), "Rule", "Days", "Best date", "Ex-date R", "Stocks", "Best", "Ex-stock R")
        print("Direction and prior SPY trend · trades / mean net R")
        labels = (NAMES[r["rule"]].replace("Close confirms", "Confirm").replace(" min", "m")
                  for r in part["summary"])
        aligned(groups(part), "Group", *labels)
    print("Strict sessions · mixed = modelled + unknown, partial = partial with no entry")
    aligned(session_table(part), "Rule", "Modelled", "Mixed", "Empty", "All skipped", "Partial", "Unknown")
    if "open_comparison" in part:
        check = part["open_comparison"]
        print(f"Opening checks · {count(check['conflicts'], 'conflict')} · {check['replayed']} replayed · "
              f"{check['withheld']} withheld")
        if check["replayed"]:
            print("Exploratory · same shortlist including unchanged results. Do not add to strict.")
            aligned(table(check["summary"]), *scores)


def compact(doc):
    costs = doc["costs"]
    print(f"Simulated · {costs['full_spread_bps']} bps full spread · "
          f"{costs['slippage_bps_per_side']} bps slippage per side")
    if "risk_model" in doc:
        risk_notes(lambda tag, value: print(value))
    elif "quant_model" in doc:
        quant_notes(lambda tag, value: print(value))
    elif "setup_model" in doc:
        setup_notes(lambda tag, value: print(value))
    else:
        print("Inside = entry on or inside trigger. Skips and unknowns have no return.")
    if "periods" in doc:
        for key, label in (("in_sample", "Development"), ("holdout", "Holdout")):
            part = doc["periods"][key]
            print(f"\n{label} · {part['start']} to {part['end']}")
            print(f"{count(part['sessions'], 'session')} · {count(part['candidates'], 'candidate')} · "
                  f"{part['empty_sessions']} without candidates · {part['partial_sessions']} partial")
            compact_period(part)
    else:
        compact_period(doc)
    print("\nRetrospective simulation. Summed R ignores overlap and capital limits.")
    if doc["status"] == "PARTIAL":
        print("Partial coverage · use --details for exclusions and unresolved cases.")


def render(doc, details, html, *, summary_only=False):
    def line(tag, value):
        print(f"<{tag}>{escape(value)}</{tag}>" if html else value)

    if html:
        print('<!doctype html><html lang="en"><meta charset="utf-8">'
              '<meta name="viewport" content="width=device-width,initial-scale=1">'
              f'<title>AEGIS · Intraday comparison</title><style>{STYLE}{CSS}</style><body><main>')
    days = doc["days"]
    line("header", f"AEGIS {doc['version']} · {days[0]['session']} to {days[-1]['session']} US · {doc['status']}")
    line("h1", "How did the entry rules compare?")
    line("p", f"{count(len(days), 'session')} · {count(sum(len(d['rows']) for d in days), 'morning candidate')} · "
         f"archive {doc['archive']} · raw {doc['feed'].upper()} · split run {doc['splits'] or 'not supplied'}")
    line("small", "Selected stocks · " + ", ".join(doc["symbols"]))
    if doc["excluded"]:
        line("small", "Excluded before ranking · " + ", ".join(doc["excluded"]))
    if summary_only:
        compact(doc)
        return
    if "risk_model" in doc:
        risk_notes(line)
    if "quant_model" in doc:
        quant_notes(line)
    if "setup_model" in doc:
        setup_notes(line)
    if "periods" in doc:
        line("div", "All rules use the same shortlist within each period. The holdout begins on "
             + doc["holdout"] + ". Reusing these dates to tune an entry rule makes them exploratory.")
        for key, label in (("in_sample", "Development"), ("holdout", "Holdout")):
            part = doc["periods"][key]
            line("h3", f"{label} · {part['start']} to {part['end']}")
            line("small", f"{part['sessions']} sessions · {part['candidates']} candidates · "
                 f"{part['empty_sessions']} sessions without candidates · {part['partial_sessions']} partial")
            show(table(part["summary"]), html)
            line("strong", "How much depends on one day or stock?")
            line("small", "Mean net R after removing the highest total net R date or stock separately. "
                 "A dash means no modelled trades remain. Counts include only dates and stocks with estimates.")
            show(dependence(part), html)
            line("strong", "Direction and prior SPY trend")
            line("small", "Each cell shows modelled trades and mean net R. SPY uses the previous session’s close.")
            show(groups(part), html)
            diagnostics(part, line, html)
    else:
        show(table(doc["summary"]), html)
        diagnostics(doc, line, html)
    line("small", "Back inside counts modelled entries on or inside the trigger. Signs and R use net results. "
         "Skipped and unresolved cases have no return. Each rule can model a different sample.")
    line("div", "First break uses the next minute’s open. Close confirms also requires the break minute to close "
         "strictly beyond the trigger. Waiting starts at 09:30 ET. A target or invalidation during the wait "
         "cancels the idea. Each rule allows one attempt.")
    line("small", execution_costs.header(doc["costs"]))
    line("small", "Retrospective research using current rules and possibly revised data. Summed R ignores "
         "overlapping positions and capital limits. These simulations cannot establish fills or portfolio returns.")
    if doc["status"] == "PARTIAL":
        line("em", "Partial coverage · check the exclusions, minute counts and unresolved cases below.")
    for day in days:
        line("h3", f"{day['session']} · {count(len(day['rows']), 'candidate')}" + (" · partial" if day["partial"] else ""))
        line("small", f"Premarket {day['premarket']} · intraday {day['intraday']} · {day['expected']} scheduled minutes · "
             f"SPY {day['spy_regime']} on {day['spy_as_of']}")
        chosen = {r["symbol"] for r in day["rows"]}
        excluded = [f"{s} ({status if status != 'watch' else 'outside top three'})"
                    for s, status in day["coverage"].items() if s not in chosen]
        if excluded:
            line("small", "Outside watch · " + ", ".join(excluded))
        if not day["rows"]:
            line("small", "No candidates with the available data. Coverage was partial." if day["partial"]
                 else "No qualifying setup across the selected stocks. Coverage was complete.")
        for row in day["rows"]:
            seq = row["outcomes"]["immediate"]["sequence"]
            target = f"{row['target']:.2f}" if row["target"] is not None else "unavailable"
            line("p", f"{row['symbol']} · {row['side']} · {seq['bars']}/{seq['expected']} bars · "
                 f"trigger {row['trigger']:.2f} · invalidation {row['invalidation']:.2f} · "
                 f"target {target}")
            if not details:
                unknown = [NAMES[k] for k, v in row["outcomes"].items() if v["execution"]["status"] == "unresolved"]
                if unknown:
                    line("small", "Unresolved · " + ", ".join(unknown) + ". Use --details for reasons.")
                continue
            if "setups" in row:
                line("strong", "Setup tests · strict")
                setup_details(day, row, line)
                if "risk" in row:
                    risk_details(day, row["risk"], line)
                line("strong", "Original five rules")
            outcomes = row["outcomes"]
            if seq["status"] == "price_conflict":
                line("strong", "Strict replay · all five rules unresolved")
                line("small", minute_review.describe(day, seq))
                check = row.get("open_check")
                if not check:
                    continue
                if check["status"] == "withheld":
                    line("small", "Opening comparison withheld · " + check["reason"])
                    continue
                line("em", "Exploratory replay only · both opens give the same level checks.")
                outcomes = check["outcomes"]
            for rule, out in outcomes.items():
                sequence = out["sequence"]
                if sequence["status"] == "withheld":
                    line("small", "Daily prices withheld for all rules.")
                    break
                line("strong", NAMES[rule])
                first = next(iter(sequence["events"]), None)
                note = f" Break bar closed at {first['close']:.2f}." if first and first["kind"] == "break" else ""
                line("small", minute_review.describe(day, sequence) + note)
                if out["execution"]["status"] != "no_entry":
                    line("p", execution_costs.describe(day, out["execution"]))
    if html:
        print("</main></body></html>")
