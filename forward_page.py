"""The daily page of the forward run, in New Zealand time. One file that works offline, asks nobody and has no button that trades.

Python works out every figure here from the journal. The page only shows, hides and sorts.
"""
from datetime import date
from html import escape

from aegis import NY
from dashboard import _digest
import forward_journal as journal
import forward_prices as prices
import forward_report as report
import forward_rules as rules
import forward_settle as settle

SCHEMA = "aegis.forward-page.v1"
PARTS = dict(liquidity="Easy to trade", trend="Trend", momentum="Momentum", structure="Structure", reward_risk="Reward for the risk", market="Market")
SETUPS = dict(pullback="The close is inside the range of the 20 sessions before. The idea is to buy lower, just above support", breakdown_retest="The close is below the lowest price of the 20 sessions before. The idea is to sell short when it comes back up to that price")
MARKET = dict(bullish="SPY is above its averages and higher than 20 sessions ago", bearish="SPY is below its averages and lower than 20 sessions ago", mixed="SPY gives no clear direction", unknown="SPY could not be read")


def _why(p):
    """The reasons in plain words, taken from the frozen tests that passed and failed."""
    passed = [c["test"] for v in p["components"].values() for c in v["checks"] if c["points"]]
    failed = [c["test"] for v in p["components"].values() for c in v["checks"] if not c["points"]]
    return f"{SETUPS.get(p['setup'], p['setup'])}. {MARKET[p['spy']]}.", passed, failed


def _usd(cents):
    return cents/100


def _plan(r):
    side, (text, passed, failed) = r["side"], _why(r)
    cancel = [f"The next session opens outside {_usd(r['entry_low']):.2f} to {_usd(r['entry_high']):.2f}", f"The price reaches {_usd(r['stop']):.2f}, where the idea is wrong", "The fifth session closes. The trade ends there, whatever the result", "A split, takeover or a jump of 25% at an opening. The result is then unknown"]
    return dict(ticker=r["ticker"], company=r["company"], sector=r["sector"], side=side, session=r["session"], score=r["score"], parts=[(PARTS[k], v["points"], v["maximum"]) for k, v in r["components"].items()], low=_usd(r["entry_low"]), high=_usd(r["entry_high"]), stop=_usd(r["stop"]), target=_usd(r["target"]),
                close=_usd(r["close"]), reward_risk=r["reward_risk"], why=text, passed=passed, failed=failed, cancel=cancel, action=r["action"], reason=r["why"], cautions=r["cautions"])


def build(book, now, watch=None):
    """The versioned document behind the page. `watch` = {security: text} from the optional delayed monitor. It is shown apart and changes nothing."""
    history, universe, view, batches = book.state()
    start, rows, today = history[0], report.trades(history, universe), rules.nz(now)
    decided = [e for e in history if e["kind"] == "session"]
    latest, due = decided[-1] if decided else None, journal.due(history)
    seen = max((b["session"] for b in batches if b["kind"] == prices.PRICES and b["provider"] == start["sources"]["prices"]), default=None)
    last = rules.session(seen) if seen else None
    asked = {k[1]: when for k, when in view.received.items()}
    begin, end = rules.window(due) if due else (None, None)
    warnings, doing = [], "This run has made its last decision"
    if due:
        doing = f"The decision for {due:%a %-d %b} can be made from {rules.nz(begin)} until {rules.nz(end)}"
        if now >= end:
            warnings.append(f"The decision for {due} was missed. It cannot be added later. Record it as missed")
        elif now >= begin:
            warnings.append(f"The decision for {due} is not saved yet. The time runs out at {rules.nz(end)}")
    if latest and latest["benchmark"]:
        warnings.append(f"SPY has no usable price for {latest['session']}. No setup could be scored")
    unknown = {k: v[1] for k, v in (latest["passed"] if latest else {}).items() if v[0] == "unknown"}
    member = {m["security_id"]: m for m in universe["members"]}
    if unknown:
        warnings.append(f"{len(unknown)} of {universe['size']} companies have no verdict tonight, because something is missing or disputed")
    if latest and latest["one_source"]:
        warnings.append(f"{latest['one_source']} prices come from one source only")
    outcomes = journal.outcomes(history)
    if withheld := sum(o["result"] == "withheld" for o in outcomes.values()):
        warnings.append(f"{withheld} results are withheld, because the two calculations differ")
    if against := book.challenged():
        warnings.append(f"{len(against)} known results rest on prices that were contradicted later. They stay as they were")
    if waiting := book.waiting(now):
        warnings.append(f"The trades of {', '.join(waiting)} are complete and still need their results")
    copies = [r["saved"] for r in book.records() if r["event"]["kind"] == "backup"]
    if not copies:
        warnings.append("There is no checked backup yet")
    fresh, stale = [], []
    for r in rows if latest else ():
        if r["session"] == latest["session"]:
            (fresh if r["action"] == "enter" else stale).append(_plan(r))
    if latest and seen and seen > latest["session"]:         # Setups of an older session are history, not opportunities.
        fresh, stale = [], []
    order = lambda p: (-p["score"], p["ticker"])
    opened = latest and now >= rules.opening(rules.after(rules.session(latest["session"])))
    open_rows, ended = [], []
    for r in report.chosen(rows):
        if (r["outcome"] and r["outcome"]["result"] != settle.UNKNOWN) or last is None:
            continue
        i = rules.index(r["session"])+1
        days = [d for d in rules.sessions.DAYS[i:i+rules.HOLD] if d <= last]
        if not days or r["outcome"]:
            continue
        state, w = settle.open_now(r, view.path(r["security_id"], days))
        ahead = [dict(day=str(d), what=k, amount=None if t[0][1] is None else f"{float(t[0][1]):.2f}", unsure=x) for d, k, t, x in view.actions(r["security_id"], days[0], rules.after(last, 10))]
        base = dict(ticker=r["ticker"], company=r["company"], side=r["side"], session=r["session"], stop=_usd(r["stop"]), target=_usd(r["target"]), left=rules.HOLD-len(days), actions=ahead, watch=(watch or {}).get(r["security_id"]))
        if state == settle.STILL_OPEN:
            at = float(w["at"])
            open_rows.append(dict(base, entry=_usd(float(w["entry"])), now=at/100, day=str(days[-1]), source=start["sources"]["prices"], confirmed=view.confirmed(r["security_id"], days[-1]), age_hours=int((now-rules.sessions.close(days[-1])).total_seconds()//3600), result_pct=float(w["net_bp"])/100, r=float(w["r"]),
                                  to_stop=100*abs(at-r["stop"])/at, to_target=100*abs(at-r["target"])/at))
        elif state == settle.NO_ENTRY:
            ended.append(dict(base, state="Not filled", why=w["reason"]))
        elif state == settle.TRADED:
            m = settle.money(r, w, w["exit"])
            ended.append(dict(base, state=w["how"].capitalize(), why=f"{float(m['net_bp'])/100:+.2f}% after costs. It counts once {rules.matures(rules.session(r['session'])):%a %-d %b} is over"))
        else:
            ended.append(dict(base, state="Unknown", why=w["reason"]))
    done = [dict(ticker=r["ticker"], company=r["company"], side=r["side"], session=r["session"], entry=_usd(r["outcome"]["entry"]), exit=_usd(r["outcome"]["exit"]), how=r["outcome"]["how"].capitalize(), entered=r["outcome"]["entered"], exited=r["outcome"]["exited"], result_pct=r["outcome"]["net_bp"]/100, costs_pct=(r["outcome"]["gross_bp"]-r["outcome"]["net_bp"])/100, r=r["outcome"]["r"],
                 spy_pct=None if r["outcome"]["spy_bp"] is None else r["outcome"]["spy_bp"]/100, beyond_pct=None if r["outcome"]["beyond_spy_bp"] is None else r["outcome"]["beyond_spy_bp"]/100) for r in report.closed(report.chosen(rows))]
    not_closed = [dict(ticker=r["ticker"], company=r["company"], side=r["side"], session=r["session"], state=dict(unknown="Unknown", withheld="Withheld").get(r["outcome"]["result"], "Not filled"), why=r["outcome"]["reason"]) for r in report.chosen(rows) if r["outcome"] and r["outcome"]["result"] != settle.TRADED]
    later = [dict(ticker=r["ticker"], side=r["side"], session=r["session"], why=r["why"], result_pct=r["outcome"]["net_bp"]/100) for r in report.closed(report.chosen(rows, action="abstain"))]
    s = report.summary(book, now)
    return dict(schema=SCHEMA, made=today, version=rules.VERSION, strategy=start["strategy"], run=start["run"], invented=start["nature"] == prices.INVENTED, orders=False, session=latest["session"] if latest else None, nothing="No setup passed every rule. Doing nothing is the answer today." if latest and seen == latest["session"] else "There is no decision for the latest session.", session_ny=f"{now.astimezone(NY):%a %-d %b %H:%M} in New York", doing=doing, warnings=warnings,
                fresh=[dict(source=k, when=rules.nz(v), hours=int((now-v).total_seconds()//3600)) for k, v in sorted(asked.items())], last_price=seen, companies=universe["size"], known=universe["size"]-len(unknown) if latest else 0, spy=latest["spy"] if latest else "unknown", label=latest["label"] if latest else "unknown",
                label_from=str(rules.first_label()), opening=rules.nz(rules.opening(rules.after(rules.session(latest["session"])))) if latest else None, opened=bool(opened), new=sorted(fresh, key=order), skipped=sorted(stale, key=order), open=open_rows, ended=ended, closed=sorted(done, key=lambda r: r["exited"], reverse=True), not_closed=not_closed[::-1],
                later=later[::-1], unknown=[dict(ticker=member[k]["ticker"], company=member[k]["name"], why=v) for k, v in sorted(unknown.items())], missed=[e["session"] for e in history if e["kind"] == "missed"], summary=s, acceptance=report.acceptance(book) if start["run"] == journal.COUNTED else report.readiness(book, now)[0], backup=rules.nz(rules.moment(copies[-1])) if copies else None, watching=watch is not None)


STYLE = """
:root{color-scheme:dark;--bg:#16121b;--lift:#211b28;--line:#3d3446;--ink:#f6f0f4;--soft:#b9adc0;--up:#4fdb93;--down:#ff8b7e;--warn:#ffcf5c;--one:#7fb2ff}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 ui-sans-serif,system-ui,sans-serif}[hidden]{display:none!important}
.label{position:sticky;top:0;z-index:4;background:var(--warn);color:#1d1705;padding:7px 20px;font-weight:700;font-size:14px}
main{max-width:1240px;margin:auto;padding:22px 20px 72px}h1{font-size:30px;line-height:1.15;margin:0 0 6px}h2{font-size:19px;margin:28px 0 8px}h3{font-size:18px;margin:0}p{margin:0 0 10px;max-width:78ch}.soft{color:var(--soft)}
nav{display:flex;flex-wrap:wrap;gap:6px;margin:20px 0 8px}button{font:inherit;color:inherit;background:none;border:0;cursor:pointer}[role=tab]{min-height:44px;padding:0 16px;border-radius:22px;background:var(--lift);color:var(--soft);font-weight:600}[role=tab][aria-selected=true]{background:var(--ink);color:var(--bg)}
button:focus-visible,summary:focus-visible{outline:2px solid var(--one);outline-offset:2px}.facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:18px 28px;margin:16px 0}.facts dt{color:var(--soft);font-size:14px}.facts dd{margin:0;font-size:20px;font-weight:600;font-variant-numeric:tabular-nums}.facts small{display:block;font-size:13px;font-weight:400;color:var(--soft)}
.warn{list-style:none;padding:0;margin:14px 0}.warn li{padding:10px 14px;margin:0 0 6px;background:var(--lift);border-radius:10px}.warn li::before{content:"! ";color:var(--warn);font-weight:800}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%}th,td{text-align:right;padding:9px 10px;border-top:1px solid var(--line);font-variant-numeric:tabular-nums;white-space:nowrap;vertical-align:top}th{color:var(--soft);font-weight:500;border:0}th:first-child,td:first-child{text-align:left;padding-left:0}td.text,th.text{text-align:left;white-space:normal;min-width:200px}td small{display:block;color:var(--soft);font-size:13px}
.up{color:var(--up);font-weight:600}.down{color:var(--down);font-weight:600}.side{display:inline-block;margin-left:8px;padding:0 8px;border:1px solid var(--line);border-radius:10px;font-size:13px;font-weight:500;color:var(--soft)}
.idea{background:var(--lift);border-radius:16px;padding:18px 20px;margin:0 0 12px}.idea .top{display:flex;flex-wrap:wrap;justify-content:space-between;gap:6px 20px;align-items:baseline}.score{font-size:24px;font-weight:700}.parts{display:flex;flex-wrap:wrap;gap:4px 18px;color:var(--soft);font-size:14px;margin:8px 0}summary{cursor:pointer;min-height:32px;color:var(--one)}ul{margin:6px 0 10px;padding-left:20px}.none{color:var(--soft);padding:16px 0}
@media(max-width:640px){main{padding:16px 14px 56px}h1{font-size:25px}[role=tab]{padding:0 12px}th,td{white-space:normal;padding:9px 6px}td.text,th.text{min-width:130px}}
"""
SCRIPT = """
{const tabs=[...document.querySelectorAll('[role=tab]')];
const show=t=>{for(const x of tabs){const on=x===t;x.setAttribute('aria-selected',on);x.tabIndex=on?0:-1;document.getElementById(x.getAttribute('aria-controls')).hidden=!on}};
for(const t of tabs){t.addEventListener('click',()=>show(t));t.addEventListener('keydown',e=>{const n={ArrowRight:1,ArrowLeft:-1}[e.key];if(n){const x=tabs[(tabs.indexOf(t)+n+tabs.length)%tabs.length];show(x);x.focus()}})}}
"""
e = lambda x: escape(str(x))


def _day(iso):
    return f"{date.fromisoformat(iso):%a %-d %b %Y}"


def _num(x, form="+.2f", unit="", none="–"):
    return none if x is None else f"{x:{form}}{unit}".replace("-", "−")


def _tone(x):
    return "up" if x and x > 0 else "down" if x and x < 0 else ""


def _cell(text, small="", kind=""):
    return f'<td{f" class={chr(34)}{kind}{chr(34)}" if kind else ""}>{e(text)}{f"<small>{e(small)}</small>" if small else ""}</td>'


def _table(head, rows, none):
    if not rows:
        return f"<p class=none>{e(none)}</p>"
    words = {"What happened", "Why", "Company actions", "Meaning"}
    return f'<div class=scroll><table><thead><tr>{"".join(f"<th{" class=text" if h in words else ""}>{e(h)}</th>" for h in head)}</tr></thead><tbody>{"".join("<tr>"+"".join(r)+"</tr>" for r in rows)}</tbody></table></div>'


def _who(r):
    return f'<td>{e(r["ticker"])}<span class=side>{e(r["side"].capitalize())}</span><small>{e(r.get("company") or "decided "+_day(r["session"]))}</small></td>'


def _facts(items):
    return "<dl class=facts>"+"".join(f"<div><dt>{e(k)}</dt><dd>{e(v)}{f'<small>{e(s)}</small>' if s else ''}</dd></div>" for k, v, s in items)+"</dl>"


def _idea(p):
    points = "".join(f"<span>{e(k)} {a}/{b}</span>" for k, a, b in p["parts"])
    items = lambda rows: "<ul>"+"".join(f"<li>{e(x)}</li>" for x in rows)+"</ul>"
    return (f'<article class=idea><div class=top><h3>{e(p["ticker"])}<span class=side>{e(p["side"].capitalize())}</span> <span class=soft>{e(p["company"])}</span></h3><span class=score>{p["score"]} of 100</span></div><div class=parts>{points}</div>'
            +_facts([("Enter only between", f"{p['low']:.2f} and {p['high']:.2f}", "at the next opening"), ("Wrong at", f"{p['stop']:.2f}", ""), ("Target", f"{p['target']:.2f}", ""), ("Reward for each 1 at risk", f"{p['reward_risk']:.2f}", "before costs"), ("Last close", f"{p['close']:.2f}", _day(p["session"]))])
            +f'<p>{e(p["why"])}</p>'+"".join(f"<p class=soft>{e(c)}.</p>" for c in p["cautions"])+f'<details><summary>What speaks for it, against it, and what ends it</summary><p class=soft>For it</p>{items(p["passed"])}<p class=soft>Missing</p>{items(p["failed"] or ["Nothing"])}<p class=soft>It ends when</p>{items(p["cancel"])}</details></article>')


def page(doc):
    if doc.get("schema") != SCHEMA or doc.get("orders") is not False or type(doc.get("invented")) is not bool:
        raise ValueError("Only a forward report of this version, without orders, is shown")
    s, both = doc["summary"], doc["summary"]["groups"]
    label = ("INVENTED COMPANIES AND PRICES · " if doc["invented"] else "")+("PRACTICE, DOES NOT COUNT" if doc["run"] == journal.PRACTICE else "COUNTED SIMULATION")+" · ORDERS ARE DISABLED"
    parts = {}
    clock = [("US session", _day(doc["session"]) if doc["session"] else "None yet", "It is "+doc["session_ny"]), ("Strategy", doc["strategy"], doc["version"]), ("Companies with a verdict", f"{doc['known']} of {doc['companies']}", ""), ("Market for the score", doc["spy"].capitalize(), MARKET[doc["spy"]]),
             ("Long-term market label", doc["label"].capitalize(), "" if doc["label"] != rules.UNKNOWN else f"Reports only. It needs {rules.LABEL} closes, so not before {_day(doc['label_from'])}"), ("Last daily price", _day(doc["last_price"]) if doc["last_price"] else "None", ""), ("Last checked backup", doc["backup"] or "None", ""), ("Orders", "Disabled", "This program has no way to send one")]
    parts["Today"] = (_facts(clock)+f"<p>{e(doc['doing'])}.</p>"+("<ul class=warn>"+"".join(f"<li>{e(w)}</li>" for w in doc["warnings"])+"</ul>" if doc["warnings"] else "<p>No warnings.</p>")
        +"<h2>How fresh the data is</h2>"+_table(("Source", "Last answer", "Age"), [(_cell(f["source"]), _cell(f["when"]), _cell(f"{f['hours']} h")) for f in doc["fresh"]], "Nothing has been saved yet.")
        +"<h2>No verdict tonight</h2>"+_table(("Company", "Why"), [(_cell(u["ticker"], u["company"]), _cell(u["why"], "", "text")) for u in doc["unknown"]], "Every company has a verdict."))
    when = f"That opening was {doc['opening']}. What happened is known after tonight's prices." if doc["opened"] else f"They count only at the opening of {doc['opening']}."
    parts["New"] = (f"<p>{e(when)}</p>" if doc["new"] else "")+("".join(map(_idea, doc["new"])) or f"<p class=none>{e(doc['nothing'])}</p>")+"<h2>Skipped by a rule</h2>"+_table(("Company", "Score", "Reward for 1 at risk", "Why"), [(_who(p), _cell(p["score"]), _cell(f"{p['reward_risk']:.2f}"), _cell(p["reason"], "", "text")) for p in doc["skipped"]], "Nothing was skipped.")
    acts = lambda r: "; ".join(f"{a['what']}{' '+a['amount'] if a['amount'] else ''} on {_day(a['day'])}{', sources disagree' if a['unsure'] else ''}" for a in r["actions"]) or "None known"
    parts["Open"] = ("<p>Prices are daily closes. The result takes off the costs so far and those of leaving now.</p>"+_table(("Company", "Entry", "Last price", "Result now", "To the invalidation", "To the target", "Sessions left", "Company actions"),
        [(_who(r), _cell(f"{r['entry']:.2f}", f"decided {_day(r['session'])}"), _cell(f"{r['now']:.2f}", f"close of {_day(r['day'])}, {r['age_hours']} h old, {r['source']}{'' if r['confirmed'] else ', one source'}"), _cell(_num(r["result_pct"], unit="%"), _num(r["r"], unit="R"), _tone(r["result_pct"])), _cell(f"{r['to_stop']:.1f}%", f"{r['stop']:.2f}"), _cell(f"{r['to_target']:.1f}%", f"{r['target']:.2f}"), _cell(r["left"]), _cell(acts(r), r["watch"] or "", "text")) for r in doc["open"]], "No open position.")
        +"<h2>Over, and counted later</h2><p class=soft>A quick exit counts only when every trade of its day is over. Otherwise quick exits would lead the results.</p>"+_table(("Company", "What happened", "Why"), [(_who(r), _cell(r["state"], "", "text"), _cell(r["why"], "", "text")) for r in doc["ended"]], "None."))
    parts["Closed"] = _table(("Company", "Entry", "Exit", "What happened", "After costs", "Costs", "Against the risk", "SPY, same time", "Better than SPY"),
        [(_who(r), _cell(f"{r['entry']:.2f}", _day(r["entered"])), _cell(f"{r['exit']:.2f}", _day(r["exited"])), _cell(r["how"], "", "text"), _cell(_num(r["result_pct"], unit="%"), "", _tone(r["result_pct"])), _cell(_num(r["costs_pct"], ".2f", "%")), _cell(_num(r["r"], unit="R")), _cell(_num(r["spy_pct"], unit="%")), _cell(_num(r["beyond_pct"], unit="%"), "", _tone(r["beyond_pct"]))) for r in doc["closed"]], "No closed trade yet.")
    skipped = [(_cell(k), _cell(v["avoided"], _num(v["avoided_bp"]/100, ".2f", "%")), _cell(v["missed"], _num(v["missed_bp"]/100, ".2f", "%")), _cell(v["never_filled"]), _cell(v["unknown"]), _cell(v["waiting"])) for k, v in sorted(s["skipped"].items())]
    parts["Missed"] = ("<h2>What the rules skipped</h2><p class=soft>Percentages are added up over the trades. They show size and are no return.</p>"+_table(("Rule", "Losses avoided", "Winners missed", "Would not have filled", "Unknown", "Waiting"), skipped, "No skipped setup yet.")
        +"<h2>Each skipped setup that would have filled</h2>"+_table(("Company", "Result after costs", "Why"), [(_who(r), _cell(_num(r["result_pct"], unit="%"), "", _tone(r["result_pct"])), _cell(r["why"], "", "text")) for r in doc["later"]], "None yet.")
        +"<h2>Not filled, unknown or withheld</h2>"+_table(("Company", "What happened", "Why"), [(_who(r), _cell(r["state"], f"decided {_day(r['session'])}", "text"), _cell(r["why"], "", "text")) for r in doc["not_closed"]], "None yet.")
        +(f"<h2>Sessions without a decision</h2><p>{e(', '.join(doc['missed']))}</p>" if doc["missed"] else ""))
    lines = [("Closed trades", lambda g: g["closed"]), ("Setups that passed", lambda g: g["taken"]), ("Mean result for 1 at risk", lambda g: _num(g["expectancy_r"], unit="R")), ("Mean after costs", lambda g: _num(g["net_bp"], "+.1f", " bp")), ("Mean costs", lambda g: _num(g["costs_bp"], ".1f", " bp")), ("Won", lambda g: _num(g["win_rate"] and 100*g["win_rate"], ".0f", "%") if g["win_rate"] is not None else "–"),
             ("Average winner", lambda g: _num(g["average_win_bp"], "+.0f", " bp")), ("Average loser", lambda g: _num(g["average_loss_bp"], "+.0f", " bp")), ("Gains for each 1 lost", lambda g: _num(g["profit_factor"], ".2f")), ("Largest fall, added up in R", lambda g: _num(g["worst_fall_r"], ".2f", "R")), ("Better than SPY", lambda g: _num(g["beyond_spy_bp"], "+.1f", " bp")),
             ("Without the three best", lambda g: _num(g["without_best"], "+.1f", " bp")), ("Without the three worst", lambda g: _num(g["without_worst"], "+.1f", " bp")), ("Unknown results", lambda g: g["unknown"]["count"]), *((name, lambda g, v=v: _num(g["tougher"][v]["net_bp"], "+.1f", " bp")) for v, name in report.VIEWS.items())]
    def span(g):
        # Older v1 reports can contain date-weighted intervals. Regenerate from the journal.
        if "busiest" not in g:
            return "Rebuild the report to check the range"
        return f"{_num(g['low'], '+.0f')} to {_num(g['high'], '+.0f')} bp" if g["low"] is not None else g["withheld"]

    def spread(g):
        effective = g.get("effective_blocks")
        return f"{effective:.2f} of {g['occupied']}" if effective is not None else "–"

    lines += [("95% range, early and too narrow", lambda g: span(g["quick"])),
              ("Approximate 95% range, registered", lambda g: span(g["safe"])),
              (f"Trades in the busiest {report.SAFE}-session block", lambda g: _num(g["safe"].get("busiest") and 100*g["safe"]["busiest"], ".1f", "%")),
              ("Effective blocks out of occupied blocks", lambda g: spread(g["safe"]))]
    marks = [(_cell(side.capitalize() if side != "both" else "Both"), _cell(m["closed"]), _cell(m["reached"] or "Nothing yet. These figures are no evidence", "", "text"), _cell(f"{m['next'][0]} closed trades{f' and {m['next'][1]} months' if m['next'][1] else ''}" if m["next"] else "none")) for side, m in s["milestones"].items()]
    x = s["execution"]
    parts["Evidence"] = ("<h2>What may be said so far</h2>"+_table(("Group", "Closed", "Meaning", "Next step"), marks, "")+"<h2>Long, short and both</h2>"+_table(("", "Both", "Long", "Short"), [(_cell(k), *(_cell(f(both[g])) for g in report.GROUPS)) for k, f in lines], "")
        +"<p class=soft>The registered range can be too narrow when trades bunch together. The effective count shows how many equally busy blocks would give the same concentration. It does not measure independence or change the range.</p>"
        +f"<p class=soft>No short here shows that the share could have been borrowed. {both['short']['borrow_shown']} of {both['short']['closed']} closed shorts have proof. The earlier short study, S08, failed. {e(s['portfolio'])}.</p>"
        +"<h2>Openings</h2>"+_facts([("Setups with a result", x["plans"], ""), ("Filled in the simulation", x["filled"], "assumed at the opening price"), ("Fills proven by an order", x["proven"], ""), ("Opened too high", x["above"], ""), ("Opened too low", x["below"], ""), ("No usable opening", x["no_opening"], ""), ("Both levels touched", x["both_touched"], "order unknown"), ("Usual overnight move", _num(x["median_gap_bp"], ".0f", " bp"), "")])
        +(f"<h2>{'Ready to count? Every line must have passed' if doc['run'] == journal.PRACTICE else f'The first {rules.OPENING} counted sessions'}</h2>"+_table(("Check", "State", "Why"), [(_cell(a, "", "text"), _cell(b, "", "down" if b == "FAILED" else "up" if b == "passed" else ""), _cell(c, "", "text")) for a, b, c in doc["acceptance"]], "") if doc["acceptance"] else ""))
    counts = dict(Today="", New=len(doc["new"]), Open=len(doc["open"]), Closed=len(doc["closed"]), Missed="", Evidence="")
    tabs = "".join(f'<button type=button role=tab id=tab-{k} aria-controls={k} aria-selected={"true" if not n else "false"} tabindex={-1 if n else 0}>{k}{f" ({counts[k]})" if counts[k] != "" else ""}</button>' for n, k in enumerate(parts))
    policy = f"default-src 'none'; style-src {_digest(STYLE)}; script-src {_digest(SCRIPT)}; base-uri 'none'; form-action 'none'"
    return (f'<!DOCTYPE html>\n<html lang=en><head><meta charset=utf-8><meta http-equiv="Content-Security-Policy" content="{policy}"><meta name=viewport content="width=device-width"><title>AEGIS forward swing</title><style>{STYLE}</style></head>'
            f'<body><div class=label>{e(label)}</div><main><h1>Swing trades, looking forward</h1><p class=soft>Made {e(doc["made"])}. Nothing here has been traded.</p><nav role=tablist aria-label=Pages>{tabs}</nav>'
            +"".join(f'<section role=tabpanel id={k} aria-labelledby=tab-{k}{" hidden" if n else ""}>{v}</section>' for n, (k, v) in enumerate(parts.items()))+f"</main><script>{SCRIPT}</script></body></html>\n")
