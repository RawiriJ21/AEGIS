"""Local text and self-contained HTML for the intraday comparison."""
from html import escape

from brief_output import STYLE
import execution_costs
import minute_review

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
    next(rows)
    data = [headings, *(tuple(map(str, row)) for row in rows)]
    widths = [max(map(len, column)) for column in zip(*data, strict=True)]
    for row in data:
        print("  ".join(value.rjust(widths[i]) if i else value.ljust(widths[i])
                        for i, value in enumerate(row)))


def compact_period(part):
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
    if "periods" in doc:
        line("div", "All five rules use the same shortlist within each period. The holdout begins on "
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
