"""One read-only page showing an invented paper report. A prototype: it opens no journal, makes no requests and has no controls.

Every figure is worked out and worded here, before the page is written. The page only shows or hides them.
"""
import argparse
from base64 import b64encode
from datetime import date, timedelta
from hashlib import sha256
from html import escape
import json
from math import isfinite
from pathlib import Path
import re
import sys

import forward_paper as v1
import paper_rules as rules
import readiness
from sessions import decide_from

SCHEMA = "aegis.dashboard.v1"
STATES = ("blocked", "empty", "provisional", "reconciled")
LABEL = "SIMULATION · INVENTED DATA"
NAMES = {"momentum": "Top 100", "benchmark": "All 500"}
CASES = {"original": "5 bp a trade, 5% a year to borrow", "doubled": "Both costs doubled", "unborrowed": "5 bp a trade, nothing borrowed"}
KEYS = {"schema", "state", "invented", "made", "rule", "ready", "deadline", "requirements", "blocked", "metrics", "gaps", "path", "stale", "issues", "withheld", "rehearsal"}
METRICS = ("Value of 1.00 invested", "Worst fall, at rebalances only", "Traded at the last rebalance", "Trading fees so far", "In cash", "If old prices are worth nothing")
WITHHELD = ("Range for the difference", "Daily volatility", "Sharpe ratio")
NONE_YET = "No rebalance has been recorded yet"


def report(history, checked):
    """The versioned report the page shows. `checked` comes from readiness.build. Wording matches the terminal reports."""
    if not checked["invented"]:
        raise ValueError("The dashboard is a prototype for invented data only")
    doc, done = rules.report(history) if history else {}, [e for e in history if e["kind"] == "rebalance"]
    state = "blocked" if checked["blocked_names"] else "empty" if not done else "provisional" if checked["stale"] else "reconciled"
    metrics = {}
    for case in CASES:
        for book in NAMES:
            b = doc.get("books", {}).get(f"{book}.{case}")
            metrics[f"{book}.{case}"] = [(name, text, None if text else NONE_YET) for name, text in zip(METRICS, (
                b and f"{b['value']:.4f}", b and f"{b['worst_fall']:.1%}", b and f"{b['traded']:.0%}", b and f"{b['fees']:.5f}",
                b and f"{b['cash']:.1%}".replace("-0.0%", "0.0%"), b and f"{b['if_unpriced_worthless']:.4f}"), strict=True)]
    due = checked["deadline"]
    window = f"{readiness._nz(due['opens'])} to {readiness._nz(due['closes'])} NZ" if "opens" in due else ""
    rehearsal = checked["rehearsal"]
    return dict(
        schema=SCHEMA, state=state, invented=True, made=f"{readiness._nz(checked['now'])} NZ", rule=checked["rule"], ready=checked["ready"],
        deadline=dict(title=f"{due.get('what', 'nothing').capitalize()}"+(f" for {due['month_end']}" if "month_end" in due else ""), state=due["state"], window=window, detail=due["detail"]),
        requirements=[dict(i) for i in checked["requirements"]],
        blocked=[dict(symbol=n["symbol"], reason=n["reason"]+(" · size unknown, so it cannot be called small" if n["size_unknown"] else "")) for n in checked["blocked_names"]],
        metrics=metrics, gaps={c: f"{10000*doc['difference'][c]:+.0f} bp" if done else None for c in CASES},
        path=[dict(day=e["session"], **{f"{b}.{c}": round(e["books"][f"{b}.{c}"]["value"], 6) for b in NAMES for c in CASES}) for e in done],
        stale=[dict(symbol=s["symbol"], since=s["last_price"], **{b: f"{s['weight'][b]:.2%}" for b in NAMES}) for s in checked["stale"]],
        issues=[*doc.get("warnings", ()), *map(rules.missed, doc.get("missed", ()))],
        withheld=list(zip(WITHHELD, (doc["range"]["withheld"] if done else NONE_YET, "Needs daily closing prices, which are not approved",
                                     "Needs Treasury bill returns, which are not approved"), strict=True)),
        rehearsal=rehearsal and f"{rehearsal['passed']} of {rehearsal['total']} rehearsal checks passed in an invented market. This approves nothing.")


def _said(text, form=r".*\S.*"):
    return isinstance(text, str) and re.fullmatch(form, text, re.S) is not None


def check(doc):
    """Only a complete, invented report of this version is ever shown. Every expected figure is there, or says why it is not."""
    if not isinstance(doc, dict) or set(doc) != KEYS or doc["schema"] != SCHEMA or doc["state"] not in STATES:
        raise ValueError("This is not a dashboard report of the expected version")
    if doc["invented"] is not True:
        raise ValueError("The dashboard is a prototype for invented data only")
    books, path, metrics, gaps = {f"{b}.{c}" for b in NAMES for c in CASES}, doc["path"], doc["metrics"], doc["gaps"]
    for title, rows in (("rebalances", path), ("holdings at old prices", doc["stale"]), ("blocked stocks", doc["blocked"]), ("requirements", doc["requirements"])):
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise ValueError(f"The list of {title} is damaged")
    if any(set(p) != books | {"day"} or not all(type(p[k]) in (int, float) and isfinite(p[k]) and p[k] > 0 for k in books) for p in path):
        raise ValueError("A rebalance is missing the value of a book")
    if [p["day"] for p in path] != sorted({str(date.fromisoformat(p["day"])) for p in path}):
        raise ValueError("The rebalances are out of order")
    if not isinstance(metrics, dict) or set(metrics) != books or not isinstance(gaps, dict) or set(gaps) != set(CASES):
        raise ValueError("A figure is missing without a reason")
    for name, rows in metrics.items():
        if not isinstance(rows, (list, tuple)) or any(not isinstance(r, (list, tuple)) or len(r) != 3 for r in rows) or tuple(r[0] for r in rows) != METRICS:
            raise ValueError(f"A figure for {name} is missing without a reason")
        for title, text, why in rows:
            if not (_said(text, r"-?\d+(\.\d+)?%?") and why is None if path else text is None and _said(why)):
                raise ValueError(f"{title} for {name} is missing without a reason, or does not fit the rebalances")
        if path and abs(float(rows[0][1])-path[-1][name]) > .0000511:  # Rounded to four places, from a value rounded to six.
            raise ValueError(f"The value of {name} differs from its last rebalance")
    for case, gap in gaps.items():
        if not (_said(gap, r"[+-]\d+ bp") if path else gap is None):
            raise ValueError(f"The difference for {case} is missing without a reason")
    if [w[0] for w in doc["withheld"]] != list(WITHHELD) or not all(len(w) == 2 and _said(w[1]) for w in doc["withheld"]):
        raise ValueError("A withheld figure is missing, or withheld without a reason")
    if doc["state"] != ("blocked" if doc["blocked"] else "empty" if not path else "provisional" if doc["stale"] else "reconciled"):
        raise ValueError("The state does not fit the rest of the report")
    return doc


STYLE = """
:root{color-scheme:light dark;--bg:light-dark(#fff,#191919);--soft:light-dark(#f4f4f3,#232323);--line:light-dark(#dededb,#3a3a3a);--ink:light-dark(#191919,#efefef);--dim:light-dark(#5c5c5c,#a8a8a8);
--one:light-dark(#257de0,#338ced);--two:light-dark(#f47230,#e76624);--mark:light-dark(#191919,#efefef);--on:light-dark(#fff,#191919)}
*{box-sizing:border-box;min-width:0}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 ui-sans-serif,system-ui,sans-serif}
.label{position:sticky;top:0;z-index:1;background:var(--mark);color:var(--on);padding:8px 20px;font-weight:700}
main{max-width:1080px;margin:auto;padding:24px 20px 64px}h1{font-size:34px;line-height:1.1;margin:8px 0 24px}section:first-child{border:0;padding-top:0}h2{font-size:21px;margin:0 0 10px}p{margin:0 0 10px;max-width:70ch}
section{border-top:1px solid var(--line);padding:24px 0}.dim{color:var(--dim)}.pair{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:24px}
.big{font-size:24px;line-height:1.25;font-weight:600}ul{margin:0;padding:0;list-style:none}li{padding:8px 0;border-top:1px solid var(--line)}li:first-child{border:0}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%}th,td{text-align:right;padding:7px 10px;border-top:1px solid var(--line);font-variant-numeric:tabular-nums}th:first-child,td:first-child{text-align:left;padding-left:0}thead th{border:0;color:var(--dim);font-weight:500}
fieldset{border:0;margin:0 0 16px;padding:0;display:flex;flex-wrap:wrap;gap:4px 18px}legend{font-weight:600;padding:0}label{display:flex;align-items:center;gap:8px;min-height:44px;cursor:pointer}input{width:18px;height:18px;accent-color:var(--one)}
summary{cursor:pointer;min-height:44px;display:flex;align-items:center;font-weight:600}summary::before{content:"+";width:1.2em}[open]>summary::before{content:"–"}
figure{margin:0 0 20px}.text td{text-align:left}.text th{text-align:left}svg{display:block;width:100%;height:auto;min-width:560px;max-width:760px}svg text{fill:var(--dim);font-size:13px}svg .end{fill:var(--ink);font-weight:600}.grid{stroke:var(--line)}.start{stroke:var(--dim);stroke-width:1.5;stroke-dasharray:6 4}
.momentum{stroke:var(--one);fill:var(--one)}.benchmark{stroke:var(--two);fill:var(--two)}polyline{fill:none!important;stroke-width:2;stroke-linejoin:round;stroke-linecap:round}circle{stroke:var(--bg)!important;stroke-width:2}.hit{fill:transparent}.hit:hover{fill:var(--ink);fill-opacity:.06}
.key{display:flex;flex-wrap:wrap;gap:4px 18px}.key span::before{content:"";display:inline-block;width:14px;height:3px;margin-right:7px;vertical-align:middle;background:currentColor}.key b{font-weight:400;color:var(--ink)}.key .momentum{color:var(--one)}.key .benchmark{color:var(--two)}
.read{min-height:1.5em}[hidden]{display:none!important}@media(max-width:640px){.pair{grid-template-columns:minmax(0,1fr)}h1{font-size:28px}th,td{padding:7px 6px;font-size:14px}}
"""
# It shows and hides what is already on the page, and copies one label. It never calculates.
SCRIPT = """
{const pick=()=>{const v=Object.fromEntries([...document.querySelectorAll('input:checked')].map(i=>[i.name,i.value]));
for(const el of document.querySelectorAll('[data-case]'))el.hidden=el.dataset.case!==v.case;
for(const el of document.querySelectorAll('[data-book]'))el.toggleAttribute('hidden',v.book!=='both'&&el.dataset.book!==v.book);
for(const el of document.querySelectorAll('.hit'))el.dataset.say=el.dataset[v.book];
for(const el of document.querySelectorAll('.read'))el.textContent='Point at a rebalance to read its values.'};
for(const i of document.querySelectorAll('input'))i.addEventListener('change',pick);
for(const h of document.querySelectorAll('.hit'))h.addEventListener('pointerenter',()=>{h.closest('figure').querySelector('.read').textContent=h.dataset.say});
pick()}
"""


def _digest(text):
    return "'sha256-"+b64encode(sha256(text.encode()).digest()).decode()+"'"


def chart(path, case):
    """Both books over the same dates, on one scale shared by every cost case."""
    if len(path) < 2:
        return f"<p class=dim>{escape('The chart needs two rebalances')}</p>"
    left, right, top, bottom, width, height = 52, 116, 14, 34, 760, 280
    every = [v for p in path for k, v in p.items() if k != "day"]+[1.0]
    spread = max(every)-min(every)
    step = next((s for s in (.001, .002, .005, .01, .02, .05, .1, .2, .5) if spread/s <= 5), 1)
    low, high = step*int(min(every)/step), step*(int(max(every)/step)+1)
    days = [date.fromisoformat(p["day"]).toordinal() for p in path]
    x = lambda d: left+(width-left-right)*(d-days[0])/(days[-1]-days[0])
    y = lambda v: top+(height-top-bottom)*(high-v)/(high-low)
    out = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="Value of 1.00 invested in each book at every rebalance. The table below has the same figures">']
    places = 3 if step < .01 else 2
    for n in range(round((high-low)/step)+1):
        v = low+n*step
        out.append(f'<line class="grid" x1="{left}" x2="{width-right}" y1="{y(v):.1f}" y2="{y(v):.1f}"/><text x="{left-8}" y="{y(v)+4:.1f}" text-anchor="end">{v:.{places}f}</text>')
    out.append(f'<line class="start" x1="{left}" x2="{width-right}" y1="{y(1):.1f}" y2="{y(1):.1f}"/>')
    shown = -100
    for d, p in zip(days, path):
        if x(d)-shown >= 78:
            out.append(f'<text x="{x(d):.1f}" y="{height-10}" text-anchor="middle">{date.fromordinal(d):%d %b %y}</text>')
            shown = x(d)
    ends = {b: y(path[-1][f"{b}.{case}"]) for b in NAMES}
    first, second = sorted(ends, key=ends.get)
    if ends[second]-ends[first] < 17:                          # Keep the two end labels apart.
        middle = (ends[first]+ends[second])/2
        ends[first], ends[second] = middle-8.5, middle+8.5
    for b, name in NAMES.items():
        points = [(x(d), y(p[f"{b}.{case}"])) for d, p in zip(days, path)]
        dots = "".join(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4.5"/>' for px, py in points)
        out.append(f'<g data-book="{b}"><g class="{b}"><polyline points="{" ".join(f"{px:.1f},{py:.1f}" for px, py in points)}"/>{dots}</g>'
                   f'<text class="end" x="{width-right+12}" y="{ends[b]+4:.1f}">{name} {path[-1][f"{b}.{case}"]:.4f}</text></g>')
    edges = [left, *((x(a)+x(b))/2 for a, b in zip(days, days[1:])), width-right]
    for p, a, b in zip(path, edges, edges[1:]):
        say = {book: f"{p['day']} · {name} {p[f'{book}.{case}']:.4f}" for book, name in NAMES.items()}
        both = " · ".join((p["day"], *(f"{name} {p[f'{book}.{case}']:.4f}" for book, name in NAMES.items())))
        out.append(f'<rect class="hit" x="{a:.1f}" y="{top}" width="{b-a:.1f}" height="{height-top-bottom}" data-both="{escape(both)}" data-momentum="{escape(say["momentum"])}" data-benchmark="{escape(say["benchmark"])}"/>')
    key = "".join(f'<span class="{b}" data-book="{b}"><b>{n}</b></span>' for b, n in NAMES.items())
    return f'<figure><div class="key">{key}</div><div class="scroll">{"".join(out)}</svg></div><p class="read dim"></p></figure>'


def _rows(rows, kinds=()):
    """A table. `kinds` names the book each column belongs to, so a filter can hide it."""
    tag = lambda n: f' data-book="{kinds[n]}"' if n < len(kinds) and kinds[n] else ""
    head, *body = rows
    line = lambda cell, row: "<tr>"+"".join(f"<{cell}{tag(n)}>{escape(str(v))}</{cell}>" for n, v in enumerate(row))+"</tr>"
    return f'<div class="scroll"><table><thead>{line("th", head)}</thead><tbody>{"".join(line("td", r) for r in body)}</tbody></table></div>'


def page(doc):
    doc, e = check(doc), lambda v: escape(str(v))
    left = [i for i in doc["requirements"] if i["state"] != readiness.READY]
    titles = dict(blocked="The next ranking is blocked", empty="Nothing has been recorded yet", provisional="Some holdings have only an old price", reconciled="Every holding has a real price")
    status = "Ready" if doc["ready"] else f"Not ready · {len(left)} of {len(doc['requirements'])} open"
    due, books = doc["deadline"], (None, "momentum", "benchmark")
    parts = [f"<section><p class=dim>Made {e(doc['made'])} · rule {e(doc['rule'])}</p><h1>{titles[doc['state']]}</h1><div class=pair><div><h2>Readiness</h2><p class=big>"
             f"{status}</p><p class=dim>{e(doc['rehearsal'] or 'No rehearsal was run for this report.')}</p></div>"
             f"<div><h2>Next deadline</h2><p class=big>{e(due['title'])} · {e(due['state'])}</p><p>{e(due['window'])}</p><p class=dim>{e(due['detail'])}</p></div></div>"]
    parts.append("<details><summary>What is still open</summary><ul>"+"".join(f"<li><strong>{e(i['name'])}</strong> · {e(i['state'])}<br>{e(i['reason'])}"+(f"<br><span class=dim>Next · {e(i['action'])}</span>" if i["action"] else "")+"</li>" for i in left)+"</ul></details></section>")
    parts.append("<section><h2>Why the ranking is blocked</h2>"+(_rows([("Stock", "Reason"), *((b["symbol"], b["reason"]) for b in doc["blocked"])]).replace("<table>", '<table class="text">') if doc["blocked"] else "<p>No listing is blocking it in this report.</p>")+"</section>")
    radios = lambda name, options: "".join(f'<label><input type="radio" name="{name}" id="{name}-{k}" value="{k}"{" checked" if n == 0 else ""}>{e(v)}</label>' for n, (k, v) in enumerate(options.items()))
    parts.append(f"<section><h2>Top 100 against all 500</h2><fieldset><legend>Show</legend>{radios('book', {'both': 'Both', **NAMES})}</fieldset><fieldset><legend>Costs</legend>{radios('case', CASES)}</fieldset>")
    for n, case in enumerate(CASES):
        one, two = (doc["metrics"][f"{b}.{case}"] for b in NAMES)
        gap = doc["gaps"][case]
        if not doc["path"]:                                    # One reason, not the same one in every cell.
            parts.append(f'<div data-case="{case}"{" hidden" if n else ""}><p class=big>No figures yet</p><p>{e(NONE_YET)}. Withheld until then: {e(", ".join(["difference between the books", *(a[0].lower() for a in one)]))}.</p></div>')
            continue
        parts.append(f'<div data-case="{case}"{" hidden" if n else ""}><p class=big>Top 100 less all 500 · {e(gap)}</p>'
                     +chart(doc["path"], case)+_rows([("", *NAMES.values()), *((a[0], a[1] or a[2], b[1] or b[2]) for a, b in zip(one, two))], books)
                     +"<details><summary>Every rebalance as a table</summary>"+_rows([("Rebalance", *NAMES.values()), *((p["day"], *(f"{p[f'{b}.{case}']:.4f}" for b in NAMES)) for p in doc["path"])], books)+"</details></div>")
    parts.append("<ul>"+"".join(f"<li>{e(name)} · withheld<br><span class=dim>{e(why)}</span></li>" for name, why in doc["withheld"])+"</ul></section>")
    parts.append("<section><h2>Holdings at old prices</h2>"+(_rows([("Stock", "Last real price", *(f"Part of {n}" for n in NAMES.values())), *((s["symbol"], s["since"], *(s[b] for b in NAMES)) for s in doc["stale"])], (None, *books))
                 if doc["stale"] else "<p>None in this report.</p>")+"</section>")
    parts.append("<section><h2>Latest issues</h2>"+("<ul>"+"".join(f"<li>{e(i)}</li>" for i in doc["issues"])+"</ul>" if doc["issues"] else "<p>None in this report.</p>")+"</section>")
    policy = f"default-src 'none'; style-src {_digest(STYLE)}; script-src {_digest(SCRIPT)}; base-uri 'none'; form-action 'none'"
    return (f'<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="{policy}"><meta name="viewport" content="width=device-width"><title>AEGIS paper test</title><style>{STYLE}</style></head>'
            f'<body><div class="label">{LABEL}</div><main>{"".join(parts)}</main><script>{SCRIPT}</script></body></html>\n')


def through_halt(history):
    """The rehearsal up to its second rebalance, where a stock is halted."""
    return history[:[n for n, e in enumerate(history) if e["kind"] == "rebalance"][1]+1]


def fixtures():
    """{state: report} from the invented rehearsal and the invented stock list."""
    import identity_coverage
    import paper_journal
    checks, history = paper_journal.rehearse()
    window, rows, records, as_of = identity_coverage.example()
    coverage, _ = identity_coverage.coverage(window, rows, records, as_of)
    saved = readiness._item("Backup", readiness.UNKNOWN, "The invented journal is not backed up")
    def make(past, now, found=None):
        facts = dict(records=[None]*len(past), history=past, error=None, receipt="invented" if past else None, unaudited=0, compared="invented" if past else None)
        return report(past, readiness.build(facts, now, saved=saved, coverage=found, rehearsal=checks, invented=True))
    after = lambda past: rules.marks_window(v1.schedule(date.fromisoformat(past[-1]["day"])))[0]+timedelta(hours=1)
    early = through_halt(history)
    return dict(blocked=make([], decide_from(window["decision"]), coverage), empty=make([], as_of-timedelta(days=3)), provisional=make(early, after(early)), reconciled=make(history, after(history)))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--demo", metavar="FOLDER", required=True, help="Write one page and one report for each invented state into a new folder")
    args = parser.parse_args(argv)
    folder = Path(args.demo).expanduser()
    try:
        folder.mkdir()
        for state, doc in fixtures().items():
            (folder/f"{state}.json").write_text(json.dumps(doc, indent=1, allow_nan=False))
            (folder/f"{state}.html").write_text(page(json.loads((folder/f"{state}.json").read_text())))
            print(folder/f"{state}.html")
    except (OSError, ValueError) as exc:
        print(f"Nothing shown · {exc}", file=sys.stderr)
        return 1
    print("Invented data only. Open a page in your browser. It works offline and cannot change anything.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
