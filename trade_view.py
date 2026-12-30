"""The trade table: active, completed and possible trades in one place, and a journal by date.

It shows the engine's invented trades, or your own from the private trade journal. The two are never on one page together.
Every figure is worked out here, with the fill rules and costs of the engine. The page only shows, hides and sorts. It opens no account,
makes no request and has no button that trades.
"""
import argparse
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from fractions import Fraction
from html import escape
import json
import os
from pathlib import Path
import random
import sqlite3
import sys
from tempfile import TemporaryDirectory

from aegis import NZ
from dashboard import _digest
import payoffs
import sessions
import shadow_journal as journal
import shadow_setup as setup
import price_sources
import trade_journal
from trade_ledger import candidate_id, price

UTC = timezone.utc
SCHEMA, LABEL = "aegis.trade-view.v1", "SIMULATION · INVENTED DATA · NOTHING HERE WAS TRADED"
MINE = "YOUR OWN TRADES · PRIVATE · KEPT ON THIS MAC"
SIZE = 1000                                                  # USD in each trade. An example until Rawiri sets a real size.
GAP = Fraction(1, 4)                                         # The overnight jump shown for a short, which has no largest loss.
HOW = {"stop": "Stop", "gap stop": "Opened past the stop", "target": "Target", "gap target": "Opened past the target", "time exit": "Time limit"}
UNPROVEN = "Not shown. Our forecasts have not passed their test, so an average profit would be a guess"


def _net(side, entry, at, carry):
    """Net result in bp of the entry value, after the standard costs."""
    gross, cost = payoffs.split(side, entry, at, carry, payoffs.COSTS, False)
    return gross-cost


def _usd(bp, size):
    return float(round(bp*size/10000, 2))


def _levels(p, entry, size, carry=0):
    """What a trade makes at its target and loses at its stop, and the most it can lose at all."""
    stop, target = price(p.stop, "stop"), price(p.target, "target")
    win, loss = _net(p.side, entry, target, carry), _net(p.side, entry, stop, carry)
    return dict(stop=float(stop), target=float(target), at_target=_usd(win, size), at_stop=_usd(loss, size),
                worst=_usd(_net("long", entry, Fraction(0), carry), size) if p.side == "long" else None,     # A short can lose without limit.
                gap=_usd(_net(p.side, entry, entry*(1-GAP if p.side == "long" else 1+GAP), carry), size),
                needs=float(round(-loss/(win-loss), 4)) if win > 0 > loss else None)


def build(book, bars, now, size=SIZE, actions=()):
    """The versioned document behind the page. `bars` holds {share: daily bars} up to the last finished session, `actions` as in the journal."""
    if type(size) is not int or not 1 <= size <= 1_000_000:
        raise ValueError("The size of a trade must be whole US dollars")
    history = [r["event"] for r in book.records()]
    if not history or history[0]["stage"] != "generated":
        raise ValueError("The trade view is a prototype for invented data only")
    today = max(d for d in sessions.DAYS if sessions.close(d) <= now)
    index = {(b.security_id, b.day): b for rows in bars.values() for b in rows}
    if any(day > str(today) for _, day in index):
        raise ValueError("A price from a later session was given")
    # A split that the journal saved counts here as well, also when the caller does not mention it.
    inputs = book._inputs()
    actions = set(map(tuple, actions)) | {tuple(a) for e in history if e["kind"] in ("results", "late") for a in inputs[e["inputs"]]["actions"]}
    settled = {k: o for e in history if e["kind"] == "results" for k, o in (e["entered"] | e["hypothetical"]).items()}
    active, done, waiting, other = [], [], [], []
    for e in history:
        for p in (setup.Plan(**x) for x in (e["plans"] if e["kind"] == "session" else ())):
            days = p.days()
            base = dict(share=p.security_id, side=p.side, decided=e["session"], score=p.score, reason=p.reason, regime=p.regime, hold=p.hold)
            if days[0] > today:
                last = index.get((p.security_id, e["session"]))
                close = price(p.close, "close") if p.close else price(last.close, "close") if last else None
                low, high = sorted((price(p.entry_low, "zone"), price(p.entry_high, "zone"))) if p.entry_low else sorted((price(p.stop, "stop"), price(p.target, "target")))
                inside = close is not None and low <= close <= high and min(price(p.stop, "stop"), price(p.target, "target")) < close < max(price(p.stop, "stop"), price(p.target, "target"))
                waiting.append(dict(base, take=p.action == "enter", full=p.action == "capacity", opens=str(days[0]), entry=float(close) if inside else None, low=float(low), high=float(high),
                                    zone=bool(p.entry_low), **(_levels(p, close, size) if inside else dict(stop=float(price(p.stop, "stop")), target=float(price(p.target, "target")), at_target=None, at_stop=None, worst=None, gap=None, needs=None))))
                continue
            if p.action != "enter":
                continue                                    # A skipped trade was never made. It belongs to the engine's own study.
            why, o = setup._result(p, index, now.isoformat(), frozenset(actions))
            known = settled.get(candidate_id(p.decision()))
            if known and known["result"] == "unknown":       # The journal decides. A price given only to this page settles nothing.
                other.append(dict(base, opened=str(days[0]), state="Unclear", why=known["reason"]))
                continue
            if known and {k: v for k, v in known.items() if k != "recorded"} != {k: v for k, v in o.items() if k != "recorded"}:
                raise ValueError(f"{p.security_id} of {e['session']} differs from the result in the journal")
            seen = [index[p.security_id, str(d)] for d in days if (p.security_id, str(d)) in index]
            later = next((d for d in days if d > today), None)
            if why == "missing session" and later and o["reason"] == f"Missing {later}":
                entry, last = price(seen[0].opening, "entry"), seen[-1]
                at, carry = price(last.close, "close"), sum(price(b.carry, "carry", zero=True) for b in seen)
                result, levels = _net(p.side, entry, at, carry), _levels(p, entry, size, carry)
                active.append(dict(base, opened=str(days[0]), entry=float(entry), now=float(at), result=_usd(result, size), percent=float(round(result/100, 2)),
                                   to_stop=float(round(100*abs(at-price(p.stop, "stop"))/at, 2)), left=sum(d > today for d in days), **levels))
            elif o["result"] == "traded":
                entry, at, carry = (price(o[k], k, zero=True) for k in ("entry", "exit", "carry"))
                gross, cost = payoffs.split(p.side, entry, at, carry, payoffs.COSTS, False)
                risk = 10000*abs(entry-price(p.stop, "stop"))/entry
                closed = str(datetime.fromisoformat(o["exited"]).astimezone(journal.NY).date())
                done.append(dict(base, opened=str(days[0]), closed=closed, entry=float(entry), exit=float(at), how=HOW[why], gross=_usd(gross, size), costs=_usd(cost, size), result=_usd(gross-cost, size),
                                 percent=float(round((gross-cost)/100, 2)), r=float(round((gross-cost)/risk, 2)), sessions=[str(d) for d in days].index(closed)+1, stop=float(price(p.stop, "stop")), target=float(price(p.target, "target"))))
            else:
                other.append(dict(base, opened=str(days[0]), state="Not filled" if o["result"] == "no_entry" else "Unclear", why=o["reason"]))
    waiting.sort(key=lambda w: (not w["take"], -w["score"], w["share"]))
    unclear = sum(x["state"] == "Unclear" for x in other)
    return dict(schema=SCHEMA, invented=True, today=str(today), made=now.astimezone(NZ).strftime("%d %b %Y %H:%M NZ"), size=size, costs=dict(payoffs.COSTS), rule=history[0]["strategy"]["rule"],
                active=active, completed=done, opportunities=waiting, other=other, unclear=unclear, missed=[e["session"] for e in history if e["kind"] == "missed"], expected=UNPROVEN)


def own(records, now, prices=(), *, invented=False):
    """The same table for the trades you made, from your own journal. Real fills and fees, in dollars, with nothing assumed.

    `prices` is what `price_sources.compare` returns. Without a good price a trade is shown without a result, and is in no total.
    An open trade counts the fees of the entry twice, because leaving will cost about as much.
    A price counts for a trade only if it was made at or after that entry. Each entry is checked on its own.
    """
    known, prices = trade_journal.positions(records), dict(prices)
    if not records:
        raise ValueError("The journal is empty")
    hold, today = records[0]["hold"], trade_journal.session_of(now)
    reasons = {r["event"]["id"]: r["details"] for r in records if r["kind"] == "event" and r["event"]["event"] == "outcome"}
    active, done, other = [], [], []
    held = lambda a, b: sum(a <= d <= b for d in sessions.DAYS)
    for row in trade_journal.Journal.ledger(records).rows():
        d, o, p = row["decision"], row["outcome"], known.get(row["id"])
        if d["action"] != "enter":
            continue                                        # You did not make it. `trade_journal.py report` shows what skipping was worth.
        sign, late = 1 if d["side"] == "long" else -1, d["stage"] == trade_journal.LATE
        base = dict(share=d["security_id"][3:], side=d["side"], decided=d["session"], score=None, reason=d["reason"], regime="logged afterwards" if late else "logged before", hold=hold)
        if row["state"] == "unknown" and o["reason"] == "No outcome recorded":
            if not p:
                other.append(dict(base, opened=d["session"], state="Entry missing", why="Save it with: trade_journal.py filled"))
                continue
            entry, count, fees, stop = (price(p[k], k, zero=k == "fees_usd") for k in ("entry", "shares", "fees_usd", "stop"))
            target, day = price(p["target"], "target") if p["target"] else None, datetime.fromisoformat(p["entered"]).astimezone(journal.NY).date()
            worth = lambda at: float(round(sign*(at-entry)*count-2*fees, 2))
            found = prices.get(base["share"]) or dict(price=None, says="No price source yet", state="none")
            before = found["price"] is not None and price_sources.predates(found, datetime.fromisoformat(p["entered"]))
            at = None if before else found["price"]
            past = at is not None and sign*(at-stop) <= 0
            active.append(dict(base, opened=str(day), entry=float(entry), shares=float(count), now=float(at) if at else None, price_note=f"{found['says']}, {price_sources.age(found, now)}{', after hours' if found['after_hours'] else ''}" if at else f"{before}. {found['says']}, {price_sources.age(found, now)}" if before else found["says"], result=worth(at) if at else None,
                               percent=float(round(100*worth(at)/(entry*count), 2)) if at else None, stop=float(stop), stop_note="Past your stop. Check now" if past else "moved further away" if p["wider"] else "moved" if p["moved"] else "",
                               to_stop=float(round(100*abs(at-stop)/at, 2)) if at and not past else None, at_stop=worth(stop), target=float(target) if target else None, at_target=worth(target) if target else None, left=max(0, hold-held(day, today))))
        elif row["state"] == "traded":
            entry, at = price(o["entry"], "entry"), price(o["exit"], "exit")
            opened, closed = (datetime.fromisoformat(o[k]).astimezone(journal.NY).date() for k in ("entered", "exited"))
            try:
                count, fees = trade_journal.checked_costs(reasons[row["id"]], o["carry"])
            except ValueError:
                other.append(dict(base, opened=str(opened), state="Check trade costs",
                                  why="The recorded shares or fees are invalid or disagree with the ledger. Dollar result withheld."))
                continue
            if count is None:
                other.append(dict(base, opened=str(opened), state="No share count", why=f"{entry_text(entry)} to {entry_text(at)}. Without the number of shares there is no result in dollars"))
                continue
            gross = sign*(at-entry)*count
            net, risk = gross-fees, abs(entry-price(p["first_stop"], "stop"))*count if p else None
            how = "Closed" if not p else "At your stop or past it" if sign*(at-price(p["stop"], "stop")) <= 0 else "At your target or past it" if p["target"] and sign*(at-price(p["target"], "target")) >= 0 else "Closed by you, in between"
            done.append(dict(base, opened=str(opened), closed=str(closed), entry=float(entry), exit=float(at), how=how, gross=float(round(gross, 2)), costs=float(round(fees, 2)), result=float(round(net, 2)), percent=float(round(100*net/(entry*count), 2)),
                             r=float(round(net/risk, 2)) if risk else None, sessions=held(opened, closed), **(dict(stop=float(price(p["stop"], "stop")), target=float(price(p["target"], "target")) if p["target"] else None) if p else {})))
        else:
            # An older journal can hold "no entry" beside a saved entry. The record stays, and the page does not hide the shares.
            other.append(dict(base, opened=d["session"], state="Not filled" if row["state"] == "no_entry" and not p else "Unclear", why=o["reason"]+(f". An entry is saved: {p['shares']} at {p['entry']}" if p else "")))
    return dict(schema=SCHEMA, invented=invented, mine=True, today=str(today), made=now.astimezone(NZ).strftime("%d %b %Y %H:%M NZ"), size=None, costs=None, rule="own", active=active, completed=done, opportunities=[], other=other,
                unclear=sum(x["state"] != "Not filled" for x in other), missed=[], expected=UNPROVEN)


def entry_text(x):
    return f"{float(x):,.2f}"


def stats(rows):
    """Totals of finished trades. Nothing is averaged away: the best and worst are always there."""
    won, lost = [r for r in rows if r["result"] > 0], [r for r in rows if r["result"] < 0]
    total = lambda rs, k="result": round(sum(r[k] for r in rs), 2)
    return dict(trades=len(rows), won=len(won), lost=len(lost), total=total(rows), costs=total(rows, "costs"), gains=total(won), losses=total(lost),
                best=max((r["result"] for r in rows), default=None), worst=min((r["result"] for r in rows), default=None))


def money(x, sign=True):
    return "–" if x is None else f"{'+' if sign and x > 0 else '−' if x < 0 else ''}${abs(x):,.2f}"


STYLE = """
:root{color-scheme:light dark;--bg:light-dark(#fff,#191919);--soft:light-dark(#f4f4f3,#232323);--line:light-dark(#dededb,#3a3a3a);--ink:light-dark(#191919,#efefef);--dim:light-dark(#5c5c5c,#a8a8a8);
--up:light-dark(#0f7a43,#54c98a);--down:light-dark(#b3261e,#ff8a80);--one:light-dark(#257de0,#338ced)}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 ui-sans-serif,system-ui,sans-serif}
.label{position:sticky;top:0;z-index:3;background:var(--ink);color:var(--bg);padding:7px 20px;font-weight:700;font-size:13px}
main{max-width:1280px;margin:auto;padding:20px 20px 64px}h1{font-size:28px;line-height:1.15;margin:4px 0 4px}.dim{color:var(--dim)}p{margin:0 0 12px;max-width:75ch}
.bar{display:flex;flex-wrap:wrap;gap:8px 24px;align-items:center;justify-content:space-between;margin:18px 0 0;border-bottom:1px solid var(--line)}
[role=tablist]{display:flex;flex-wrap:wrap}button{font:inherit;color:inherit;background:none;border:0;cursor:pointer;min-height:44px}
[role=tab]{padding:0 16px;border-bottom:3px solid transparent;color:var(--dim);font-weight:600}[role=tab][aria-selected=true]{color:var(--ink);border-color:var(--one)}
button:focus-visible,select:focus-visible,summary:focus-visible{outline:2px solid var(--one);outline-offset:-2px}label{display:inline-flex;align-items:center;gap:8px;min-height:44px}select{font:inherit;color:inherit;background:var(--bg);border:1px solid var(--line);border-radius:6px;padding:6px 8px}
.facts{display:flex;flex-wrap:wrap;gap:8px 36px;margin:18px 0}.facts div{min-width:96px}.facts dt{color:var(--dim);font-size:13px}.facts dd{margin:0;font-size:21px;font-weight:600;font-variant-numeric:tabular-nums}dl{margin:0}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%}th,td{text-align:right;padding:9px 10px;border-top:1px solid var(--line);font-variant-numeric:tabular-nums;white-space:nowrap;vertical-align:top}
th:first-child,td:first-child{text-align:left;padding-left:0;position:sticky;left:0;background:var(--bg)}thead th{border:0;padding-top:0;padding-bottom:0}thead button{color:var(--dim);font-weight:500;padding:0;text-align:inherit}thead [aria-sort] button{color:var(--ink);font-weight:600}[aria-sort=ascending] button::after{content:" ↑"}[aria-sort=descending] button::after{content:" ↓"}
td small{display:block;color:var(--dim);font-size:13px;font-weight:400}td.text small{white-space:normal}section>p:first-child{margin-top:14px}td.text{text-align:left;white-space:normal;min-width:150px}th.text{text-align:left}.up{color:var(--up);font-weight:600}.down{color:var(--down);font-weight:600}
.side{display:inline-block;margin-left:8px;padding:0 7px;border:1px solid var(--line);border-radius:9px;font-size:12px;color:var(--dim)}.empty{padding:28px 0;color:var(--dim)}h2{font-size:17px;margin:24px 0 4px}[hidden]{display:none!important}
@media(max-width:640px){main{padding:16px 14px 48px}h1{font-size:23px}[role=tab]{padding:0 10px}.facts{gap:8px 24px}}
"""
# Shows, hides and sorts what is on the page. It never calculates: every total for every choice was written by Python.
SCRIPT = """
{const all=s=>[...document.querySelectorAll(s)],tabs=all('[role=tab]');
const show=t=>{for(const x of tabs){const on=x===t;x.setAttribute('aria-selected',on);x.tabIndex=on?0:-1;document.getElementById(x.getAttribute('aria-controls')).hidden=!on}};
for(const t of tabs){t.addEventListener('click',()=>show(t));t.addEventListener('keydown',e=>{const n={ArrowRight:1,ArrowLeft:-1}[e.key];if(n){const x=tabs[(tabs.indexOf(t)+n+tabs.length)%tabs.length];show(x);x.focus()}})}
const pick=()=>{const side=document.getElementById('side').value,day=document.getElementById('day').value,date=document.getElementById('date').value;
for(const el of all('[data-side]'))el.hidden=!(el.dataset.sum?el.dataset.side===side:side==='both'||el.dataset.side===side);
for(const el of all('[data-day]'))if(el.dataset.day!==day)el.hidden=true;
for(const el of all('[data-date]'))if(date!=='all'&&el.dataset.date!==date)el.hidden=true;
for(const el of all('.none'))el.hidden=[...el.parentElement.querySelectorAll('tbody tr')].some(r=>!r.hidden)};
for(const s of all('select'))s.addEventListener('change',pick);
for(const b of all('thead button'))b.addEventListener('click',()=>{const th=b.parentElement,body=th.closest('table').tBodies[0],n=th.cellIndex,up=th.getAttribute('aria-sort')==='descending';
for(const x of th.parentElement.children)x.removeAttribute('aria-sort');th.setAttribute('aria-sort',up?'ascending':'descending');
const key=r=>{const v=r.cells[n].dataset.v;return v===''?null:isNaN(v)?v:+v};
[...body.rows].sort((a,b)=>{const x=key(a),y=key(b);if(x===null||y===null)return(x===null)-(y===null);return(x<y?-1:x>y?1:0)*(up?1:-1)}).forEach(r=>body.append(r))});
pick()}
"""


TEXT = ("Verdict", "How it ended", "Why")                    # Columns of words start at the left.


def _cell(show, value=None, small="", kind=""):
    """`value` is what sorting uses."""
    return f'<td{f" class={kind}" if kind else ""} data-v="{escape("" if value is None else str(value))}">{escape(str(show))}{f"<small>{escape(small)}</small>" if small else ""}</td>'


def _day(iso):
    return f"{date.fromisoformat(iso):%-d %b %Y}"


def _percent(x):
    return f"{x:+.2f}%".replace("-", "−")


def _risks(x):
    return f"{x:+.2f}R".replace("-", "−")


def _tone(x):
    return "up" if x and x > 0 else "down" if x and x < 0 else ""


def _name(r, small=""):
    return f'<td data-v="{escape(r["share"])}">{escape(r["share"])}<span class=side>{escape(r["side"].capitalize())}</span>{f"<small>{escape(small)}</small>" if small else ""}</td>'


def _table(head, rows):
    return f'<div class=scroll><table><thead><tr>{"".join(f"<th{' class=text' if h in TEXT else ''}><button type=button>{escape(h)}</button></th>" for h in head)}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'


def _facts(items, side, day=None):
    tag = f' data-day="{day}"' if day else ""
    return f'<dl class=facts data-sum=1 data-side="{side}"{tag}>'+"".join(f'<div><dt>{escape(k)}</dt><dd class="{t}">{escape(str(v))}</dd></div>' for k, v, t in items)+"</dl>"


def _done_facts(rows, side, day=None):
    s = stats(rows)
    return _facts([("Result after costs", money(s["total"]), _tone(s["total"])), ("Trades", s["trades"], ""), ("Won / lost", f"{s['won']} / {s['lost']}", ""), ("All gains", money(s["gains"]), ""), ("All losses", money(s["losses"]), ""),
                   ("Best", money(s["best"]), ""), ("Worst", money(s["worst"]), ""), ("Costs paid", money(s["costs"], False), "")], side, day)


def page(doc):
    mine = doc.get("mine") is True
    if doc.get("schema") != SCHEMA or doc.get("invented") is not True and not (mine and doc.get("invented") is False):
        raise ValueError("Only an invented trade report of this version is shown, or your own trades")
    e, size, two = escape, doc["size"], lambda x: "–" if x is None else f"{x:,.2f}"
    known = lambda rows, key: round(sum(r[key] for r in rows if r[key] is not None), 2)
    some = lambda rows, key: f"{sum(r[key] is not None for r in rows)} of {len(rows)}" if any(r[key] is None for r in rows) else len(rows)
    chosen = lambda rows, side: [r for r in rows if side in ("both", r["side"])]
    sides = {"both": "Long and short", "long": "Long only", "short": "Short only"}
    row = lambda r, cells, more="": f'<tr data-side="{r["side"]}"{more}>{"".join(cells)}</tr>'
    active, done, wait = doc["active"], doc["completed"], doc["opportunities"]
    parts = {}

    top = "".join(_facts([("Open result now", money(known(rows, "result")) if any(r["result"] is not None for r in rows) or not rows else "–", _tone(known(rows, "result"))), ("Trades with a price", some(rows, "result"), "") if mine else ("Open trades", len(rows), ""),
                          ("If every stop is hit", money(known(rows, "at_stop")), ""), ("If every target is hit" if all(r["target"] is not None for r in rows) else "If every target is hit, where there is one", money(known(rows, "at_target")), "")], side) for side in sides for rows in [chosen(active, side)])
    left = lambda r: r.get("stop_note") or (f"{r['to_stop']:.1f}% away" if r["to_stop"] is not None else "")
    parts["active"] = top+_table(("Share", "Entry", "Price now", "Result now", "Active stop", "If stopped", "Target", "At target", "Sessions left"),
        [row(r, (_name(r, f"since {_day(r['opened'])}"), _cell(two(r["entry"]), r["entry"], f"{r['shares']:g} shares" if mine else ""), _cell(two(r["now"]), r["now"], r.get("price_note", "")), _cell(money(r["result"]), r["result"], _percent(r["percent"]) if r["percent"] is not None else "", _tone(r["result"])),
                 _cell(two(r["stop"]), r["stop"], left(r), "down" if r.get("stop_note", "").startswith("Past") else ""), _cell(money(r["at_stop"]), r["at_stop"]), _cell(two(r["target"]), r["target"]), _cell(money(r["at_target"]), r["at_target"]), _cell(r["left"], r["left"]))) for r in active])+"<p class='none empty'>No open trades.</p><p class=dim>A share can open past its stop. Then the loss is larger than shown under “If stopped”.</p>"

    days = sorted({r["closed"] for r in done} | {doc["today"]}, reverse=True)
    parts["completed"] = (f'<label>Session <select id=day>{"".join(f"<option value={d}>{_day(d)}{" · latest" if d == doc["today"] else ""}</option>" for d in days)}</select></label>'
        +"".join(_done_facts([r for r in chosen(done, side) if r["closed"] == d], side, d) for d in days for side in sides)
        +_table(("Share", "Entry", "Exit", "How it ended", "Result", "Against the risk", "Costs", "Sessions held"),
            [row(r, (_name(r, f"since {_day(r['opened'])}"), _cell(f"{r['entry']:.2f}", r["entry"]), _cell(f"{r['exit']:.2f}", r["exit"]), _cell(r["how"], r["how"], "", "text"), _cell(money(r["result"]), r["result"], _percent(r['percent']), _tone(r["result"])),
                     _cell(_risks(r["r"]) if r["r"] is not None else "–", r["r"]), _cell(money(r["costs"], False), r["costs"]), _cell(r["sessions"], r["sessions"])), f' data-day="{r["closed"]}"') for r in done])+"<p class='none empty'>No trade was completed in this session.</p>")

    zone = lambda r: f"{r['low']:.2f} to {r['high']:.2f}"
    parts["opportunities"] = ("<p>Setups for the next open, best first. A setup the rules skip stays visible, with its reason. <strong>Average profit:</strong> "+e(doc["expected"][0].lower()+doc["expected"][1:])+".</p>"
        +_table(("Share", "Verdict", "Score", "Entry", "Stop", "Loss at stop", "Target", "Profit at target", "Most you can lose", "Break-even wins"),
            [row(r, (_name(r), _cell("Trade" if r["take"] else "No room" if r["full"] else "Skip", ("0" if r["take"] else "1")+r["reason"], r["reason"], "text"), _cell(f"{r['score']:g}", r["score"]), _cell(f"{r['entry']:.2f}" if r["entry"] else "Outside", r["entry"], f"opening {zone(r)}"),
                     _cell(f"{r['stop']:.2f}", r["stop"]), _cell(money(r["at_stop"]), r["at_stop"]), _cell(f"{r['target']:.2f}", r["target"]), _cell(money(r["at_target"]), r["at_target"]),
                     _cell(money(r["worst"]) if r["side"] == "long" else "No limit", r["worst"] if r["side"] == "long" else -10**9, f"{money(r['gap'])} if it {'falls' if r['side'] == 'long' else 'jumps'} 25% overnight" if r["gap"] is not None else ""),
                     _cell(f"{r['needs']:.0%}" if r["needs"] is not None else "–", r["needs"]))) for r in wait])+"<p class='none empty'>"+("The engine may not suggest real trades yet. Its rules have not passed their tests and are not switched on." if mine else "No setup for the next open. Doing nothing is the answer today.")+"</p>")

    dates = sorted({r["opened"] for r in [*active, *done, *doc["other"]]}, reverse=True)
    log = []
    for r in sorted([*(dict(r, at="Open") for r in active), *(dict(r, at=r["how"]) for r in done), *(dict(r, at=r["state"]) for r in doc["other"])], key=lambda r: (r["opened"], r["share"]), reverse=True):
        log.append(row(r, (_name(r), _cell(_day(r["opened"]), r["opened"], f"decided {_day(r['decided'])}"), _cell(r["at"], r["at"], f"{_day(r['closed'])}, session {r['sessions']}" if "closed" in r else r.get("why", ""), "text"), _cell(f"{r['entry']:.2f}" if "entry" in r else "–", r.get("entry")),
                           _cell(f"{r['exit']:.2f}" if "exit" in r else "–", r.get("exit")), _cell(f"{two(r['stop'])} / {two(r['target'])}" if "stop" in r else "–", r.get("stop")), _cell(money(r.get("gross")), r.get("gross")), _cell(money(r.get("costs"), False), r.get("costs")),
                           _cell(money(r["result"]) if "exit" in r else "–", r["result"] if "exit" in r else None, "", _tone(r.get("result")) if "exit" in r else ""), _cell(_risks(r["r"]) if r.get("r") is not None else "–", r.get("r")), *([_cell(f"{r['score']:g}", r["score"], f"{r['regime']} market")] if not mine else []), _cell(r["reason"], r["reason"], r["regime"] if mine else "", "text")), f' data-date="{r["opened"]}"'))
    parts["journal"] = (f'<label>Opened on <select id=date><option value=all>Every date</option>{"".join(f"<option value={d}>{_day(d)}</option>" for d in dates)}</select></label>'
        +"<h2>All completed trades</h2>"+"".join(_done_facts(chosen(done, side), side) for side in sides)
        +_table(("Share", "Opened", "How it ended", "Entry", "Exit", "Stop / target", "Before costs", "Costs", "Result", "Against the risk", *(() if mine else ("Score",)), "Why"), log)+"<p class='none empty'>No trade on this date.</p>")

    titles = {"active": f"Active ({len(active)})", "completed": "Completed", "opportunities": f"Opportunities ({len(wait)})", "journal": "Journal by date"}
    tabs = "".join(f'<button type=button role=tab id=tab-{k} aria-controls={k} aria-selected={"true" if n == 0 else "false"} tabindex={0 if n == 0 else -1}>{e(v)}</button>' for n, (k, v) in enumerate(titles.items()))
    notes = [f"{doc['unclear']} trade{'s have' if doc['unclear'] > 1 else ' has'} no clear result and {'are' if doc['unclear'] > 1 else 'is'} in no total. See the journal."] if doc["unclear"] else []
    notes += [f"No decision was saved on {', '.join(map(_day, doc['missed']))}."] if doc["missed"] else []
    about = ("Your real fills and fees, in US dollars. An open trade counts the entry fee twice, for the way out. Conversion to NZD and tax are not included." if mine
             else f"${size:,} in each trade, as an example. Every result is after costs. Prices are the last daily close.")
    policy = f"default-src 'none'; style-src {_digest(STYLE)}; script-src {_digest(SCRIPT)}; base-uri 'none'; form-action 'none'"
    return (f'<!DOCTYPE html>\n<html lang=en><head><meta charset=utf-8><meta http-equiv="Content-Security-Policy" content="{policy}"><meta name=viewport content="width=device-width"><title>AEGIS trades</title><style>{STYLE}</style></head>'
            f'<body><div class=label>{f"{MINE} · INVENTED EXAMPLE" if mine and doc["invented"] else MINE if mine else LABEL}</div><main><h1>{f"Your trades in the session of {_day(doc["today"])}" if mine else f"Trades after the close of {_day(doc["today"])}"}</h1><p class=dim>{about} Made {e(doc["made"])}.</p>'
            +"".join(f"<p><strong>{e(n)}</strong></p>" for n in notes)
            +f'<div class=bar><div role=tablist aria-label="Trades">{tabs}</div><label>Show <select id=side>{"".join(f"<option value={k}>{v}</option>" for k, v in sides.items())}</select></label></div>'
            +"".join(f'<section role=tabpanel id={k} aria-labelledby=tab-{k}{"" if n == 0 else " hidden"}>{parts[k]}</section>' for n, k in enumerate(titles))+f"</main><script>{SCRIPT}</script></body></html>\n")


def invented(folder, seed=23, count=14):
    """An invented three weeks with a made-up rule that has no edge. Market 23 is the first with long and short trades in every tab."""
    rng, first = random.Random(seed), sessions.DAYS.index(date(2025, 3, 3))
    days, names = sessions.DAYS[first:first+count], [f"SIM-{c}" for c in "ABCDEFGHIJ"]
    bars, clock = {}, [sessions.close(days[0])-timedelta(hours=1)]
    for name in names:
        last, rows = rng.uniform(20, 180), []
        for d in days:
            o = last*(1+rng.gauss(0, .006))
            c = o*(1+rng.gauss(0, .019))
            h, l = max(o, c)*(1+abs(rng.gauss(0, .006))), min(o, c)*(1-abs(rng.gauss(0, .006)))
            rows.append(setup.Bar(name, str(d), *(f"{x:.2f}" for x in (o, h, l, c)), "0"))
            last = c
        bars[name] = rows
    book = journal.Journal(Path(folder)/"journal", Path(folder)/"another-drive", lambda: clock[0])
    book.start(dict(experiment="INVENTED", rule="invented.v1", adapter="none", code="0"*64, score_version="invented.score.v1", universe="Ten invented shares", hold=5, first=str(days[0])))
    busy = {}
    for n, d in enumerate(days):
        close, plans = sessions.close(d), []
        clock[0] = close+timedelta(hours=1)
        for name in names:
            if rng.random() > .3 or busy.get(name, -1) >= n:
                continue
            side, at, score = rng.choice(("long", "short")), float(bars[name][n].close), rng.randint(42, 91)
            s = 1 if side == "long" else -1
            take = score >= 60
            plans.append(setup.Plan("INVENTED", "invented.v1", name, str(d), close.isoformat(), clock[0].isoformat(), side, "enter" if take else "abstain", "Passed every rule" if take else "Score below 60", "mixed", score,
                                    "invented.score.v1", f"{at*(1-.03*s):.2f}", f"{at*(1+.05*s):.2f}", 5))
            busy[name] = n+5 if take else -1
        book.decide(dict(day=str(d)), lambda facts, now: dict(session=str(d), available=[dict(source="Invented bars", covers=str(d), available=close.isoformat(), sha256="0"*64)], universe=names, changes={}, regime="mixed",
                                                             plans=plans, passed={k: ["no setup", "Nothing near its level"] for k in names if k not in {p.security_id for p in plans}}))
    return book, bars, clock[0]


def invented_own(folder):
    """An invented journal of own trades with invented prices from two sources: long and short, winners and losers, one stop passed, one halted share."""
    clock, zone = [None], journal.NY
    when = lambda day, hour, minute=0: datetime(2025, 3, day, hour, minute, tzinfo=zone)
    book = trade_journal.Journal(Path(folder), lambda: clock[0])
    clock[0] = when(3, 9, 45)
    book.start(10)
    plans = [("AAA", "long", 3, "Pullback to the 20-day line", "100", "10", "96", "110", "1", ("108.40", 5)), ("BBB", "short", 4, "Failed breakout", "50", "20", "52", "45", "1", ("52.30", 6)), ("CCC", "long", 5, "Retest of the old high", "80", "12.5", "77", None, "0.50", ("81", 7)),
             ("DDD", "long", 6, "Pullback in a rising market", "40", "25", "38.50", "44", "1", None), ("EEE", "short", 7, "Lower high under the 50-day line", "120", "8", "125", "108", "1", None), ("FFF", "long", 7, "Strong close, small stop", "30", "33", "29", "33", "1", None), ("GGG", "long", 10, "Bought the reclaim", "64", "15", "61", "70", "1", None)]
    for share, side, day, reason, entry, count, stop, target, fee, out in plans:
        clock[0] = when(day, 10)
        key = book.decide(share, side, "enter", reason)
        clock[0] = when(day, 10, 20)
        book.opened(key, entry, when(day, 10, 5), count, stop, target, fees_usd=fee)
        if out:
            clock[0] = when(out[1], 15, 30)
            book.close(key, entry, out[0], when(day, 10, 5), when(out[1], 15), fees_usd=str(2*float(fee)))
        if share == "DDD":
            clock[0] = when(10, 11)
            book.move_stop(key, "40.20")
    clock[0] = when(10, 14)
    book.decide("HHH", "long", "abstain", "Results are due tomorrow")
    now = when(10, 14, 30)
    ago = lambda minutes: (now-timedelta(minutes=minutes)).astimezone(UTC)
    last = dict(DDD="42.60", EEE="125.80", GGG="65.10")
    quotes = price_sources.read("Alpaca", {k: dict(latestTrade=dict(t=ago(16).isoformat(), p=v)) for k, v in last.items()}, now, feed="delayed_sip")
    quotes += price_sources.read("Tiger", [dict(symbol=k, close=v, time=int(ago(17).timestamp()*1000), halted=0) for k, v in dict(last, GGG="65.15").items()]+[dict(symbol="FFF", close="28.10", time=int(ago(80).timestamp()*1000), halted=3)], now)
    return book.records(), now, price_sources.compare(quotes, now)


def _typed(items, now):
    """`SHARE=PRICE`, as often as needed."""
    if any(i.count("=") != 1 for i in items):
        raise ValueError("Write a price like NVDA=181.20")
    return price_sources.compare([price_sources.typed(*i.split("="), now) for i in items], now)


def _private(path):
    """Your trades must not end up in a repository."""
    path = Path(path).expanduser().resolve()
    if any((p/".git").exists() for p in path.parents):
        raise ValueError("That folder is in a Git repository. Choose a private place such as ~/Desktop")
    return path


def main(argv=None, records=None, now=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False, formatter_class=argparse.RawDescriptionHelpFormatter)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--demo", metavar="FILE", help="Write one page with the engine's invented trades to a new file")
    choice.add_argument("--demo-mine", metavar="FILE", help="Write one page that shows how your own trades will look, with invented ones")
    choice.add_argument("--mine", metavar="FILE", help="Write one private page with your own trades from this Mac's trade journal")
    parser.add_argument("--price", action="append", default=[], metavar="SHARE=PRICE", help="With --mine: a price you read yourself. No price is fetched")
    parser.add_argument("--size", type=int, default=SIZE, help="With --demo: US dollars in each trade")
    args = parser.parse_args(argv)
    file = args.demo or args.demo_mine or args.mine
    try:
        if args.price and not args.mine:
            raise ValueError("--price belongs to --mine")
        path = _private(file) if args.mine else Path(file).expanduser()
        with TemporaryDirectory() as folder:
            if args.demo:
                doc = build(*invented(Path(folder).resolve()), args.size)
            elif args.demo_mine:
                doc = own(*invented_own(Path(folder).resolve()), invented=True)
            else:
                now = now or datetime.now(UTC)
                doc = own(trade_journal.Journal().records() if records is None else records, now, _typed(args.price, now) if args.price else ())
            text = page(json.loads(json.dumps(doc, allow_nan=False)))
        with open(path, "x", opener=lambda name, flags: os.open(name, flags, 0o600)) as f:
            f.write(text)
    except (OSError, ValueError, sqlite3.Error) as exc:
        print(f"Nothing shown · {exc}", file=sys.stderr)
        return 1
    print(f"{file}\n{'Your own trades. Keep this page private.' if args.mine else 'Invented trades only.'} Open it in your browser. It works offline and cannot trade.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
