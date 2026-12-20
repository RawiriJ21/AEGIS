"""Plain-text and self-contained, printable HTML editions of the same report."""
from datetime import datetime
from html import escape
from urllib.parse import urlsplit

from aegis import NY, NZ


def _stamp(value, zone=NY):
    return datetime.fromisoformat(value).astimezone(zone).strftime("%d %b %Y %H:%M %Z")


def _pct(value):
    return "—" if value is None else f"{value:+.2f}%"


def _filing(item):
    labels = ", ".join(item["item_labels"])
    form = " ".join(filter(None, (item["form"], labels)))
    return f"{form} · {_stamp(item['accepted'])}"


def _context(row):
    for match in row.get("research", []):
        yield "Research", f"{match['link']} · {match['status']} · {match['claim']}", None
        for source in match["sources"]:
            label = f"{source['origin']} {source['stance']} · {_stamp(source['available_at'])}"
            yield "Source", label, source["url"]
    if "news" in row:
        news = row["news"]
        shown = len(news["stories"])
        yield "News", (f"{news['coverage']} · showing {shown} of {news['count']} relevant · "
                       f"{news.get('withheld_count', 0)} withheld for review"), None
        for story in news["stories"]:
            label = f"{story['source']} · {story['timing']} · {story['relevance']} · {_stamp(story['updated_at'])}"
            yield "Headline", f"{story['headline']} ({label})", story["url"]
    if "sec" in row:
        info = row["sec"]
        timing = info.get("timing", "")
        coverage = " ".join(filter(None, (info["coverage"], timing))).replace("_", " ")
        count = len(info["events"])
        yield "SEC", f"{coverage} · {count} {'filing' if count == 1 else 'filings'} in window", None
        seen = set()
        for field, label in (("updates", "Review"), ("events", "Filing")):
            for item in info.get(field, []):
                if item["accession"] not in seen:
                    yield label, _filing(item), item["url"]
                    seen.add(item["accession"])
        if report := info["financial"]:
            parts = [report["form"] + " through " + report["period"]]
            for key, val in report["metrics"].items():
                amount = val["value"]
                usd = f"${amount / 1e6:,.1f}M" if abs(amount) >= 1e6 else f"${amount:,.0f}"
                text = f"{key.replace('_', ' ')} {usd}"
                if "yoy_pct" in val:
                    text += f" ({val['yoy_pct']:+.1f}% YoY)"
                parts.append(text)
            if margin := report["operating_margin"]:
                text = f"operating margin {margin['pct']:.2f}%"
                if "change_pp" in margin:
                    text += f" ({margin['change_pp']:+.2f} pp YoY)"
                parts.append(text)
            yield "Financials", " · ".join(parts), report["url"]
    if scenario := row.get("scenario"):
        yield "Hypothesis", scenario["case"], None
        yield "Counterpoint", scenario["counter"], None
        for note in scenario["research_notes"]:
            yield "Check", note, None


def _notes(row, details):
    p = row["price"]
    if row["reasons"]:
        yield "Screen", ", ".join(row["reasons"]), None
    for gap in row["gaps"]:
        yield "Review", (f"{gap['session']} open ${gap['open']:.2f} vs {gap['previous']} close "
                         f"${gap['close']:.2f} ({gap['change_pct']:+.2f}%). Check corporate actions."), None
    for check in row.get("split_checks", []):
        if "residual_pct" in check:
            event = check["events"][0]
            yield "Split", (f"{event['new_rate']} for {event['old_rate']} on {check['day']} · "
                            f"residual {_pct(check['residual_pct'])} · raw review retained"), None
        else:
            yield "Split", f"{check['day']} · {check['status']}. Coverage may be incomplete.", None
    if p:
        daily, five = p["moves"]["1d"], p["moves"]["5d"]
        yield "Price", (f"Open vs prior close {_pct(p['gap_pct'])} · open to close {_pct(p['intraday_pct'])}"
                        f" · five sessions {_pct(five['change_pct'])}"), None
        if daily["vs_spy_pp"] is not None:
            spread = daily["vs_spy_pp"]
            rel = f"{spread:+.2f} pp vs SPY in one session"
            if five["vs_spy_pp"] is not None:
                rel += f" and {five['vs_spy_pp']:+.2f} pp over five"
                if spread * five["vs_spy_pp"] < 0:
                    rel += ". The latest session reversed the direction of relative performance."
            yield "Relative", rel, None
        if "rvol" in p:
            line = (f"Close {p['position']} the prior 20-session range "
                    f"(${p['prior_low']:.2f}–${p['prior_high']:.2f}) · volume {p['rvol']:.2f}× normal")
            if details:
                line += f" · 20-session move {_pct(p['move_20d_pct'])}"
                if p["rsi14"] is not None:
                    line += f" · RSI14 {p['rsi14']:.1f}"
            yield "Range", line, None
    yield from _context(row)


STYLE = """
*{box-sizing:border-box}body{background:#f4f4ed;color:#142f31;margin:0;font:16px/1.55 system-ui,sans-serif}
main{max-width:960px;margin:auto;padding:32px 6% 64px}header{border-top:5px solid;padding:14px 0;
display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;align-items:center}
b,h2{letter-spacing:.06em}header b{font-size:22px;letter-spacing:.22em}
h1{font:normal clamp(32px,5vw,52px)/1.13 Georgia,serif;margin:12px 0 20px;max-width:28ch}
p{margin:6px 0}small,footer{display:block;color:#486260;font-size:14px}div{background:#d9e8de;color:#113838;border-left:4px solid #116058;
padding:16px 22px;margin:22px 0}article{border-top:1px solid #abc1b9;padding:16px 0;break-inside:avoid}
h2{margin:0 0 10px;font-size:20px}span{color:#116058;display:inline-block;min-width:110px;font-weight:600}
a{color:#08605c;text-decoration-thickness:1px;text-underline-offset:3px;overflow-wrap:anywhere}
article,footer{display:block}footer{border-top:3px solid #142f31;padding-top:14px}em{display:block;font-style:normal;color:#87460b}
@media print{body,div{background:white;color:#111}main{padding:0}article{font-size:10pt}}
"""


def render(doc, details=False, *, html=False):
    def line(tag, text):
        print(f"<{tag}>{escape(text)}</{tag}>" if html else text)

    if html:
        print('<!doctype html><html lang="en"><meta charset="utf-8">'
              '<meta name="viewport" content="width=device-width, initial-scale=1">'
              '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">')
        line("title", f"AEGIS · {doc['session']} · {doc['edition']}")
        print(f"<style>{STYLE}</style><body><main><header><b>AEGIS</b>")
    title = f"{doc['edition'].upper()} BRIEF · {doc['session']} US · {doc['status']}"
    line("strong", title if html else "AEGIS " + doc["version"] + " | " + title)
    if html:
        print("</header>")
    line("small", f"Cutoff {_stamp(doc['cutoff'])} / {_stamp(doc['auckland'], NZ)}")
    line("p", f"Raw USD closes through {doc['price_session']}. " +
         ("Pre-open edition. No current-session prices." if doc["edition"] == "morning"
          else "Closing edition. After-hours events excluded."))
    summary = doc["summary"]
    line("h1", summary["headline"])
    for focus in summary["focus"]:
        line("p", focus)
    line("div", (f"SPY {_pct(summary.get('spy_move_pct'))} · {summary['spy_regime']} trend  |  "
                   f"Watchlist {summary['advancing']} up · {summary['declining']} down · {summary['flat']} flat  |  "
                   f"{summary['comparable']}/{summary['total']} comparable · {summary['qualified']} passed"))
    if summary["comparable"] < summary["total"]:
        line("em", "Review and missing rows are excluded from the watchlist comparison.")
    for row in doc["rows"]:
        print("<article>" if html else "")
        p = row["price"]
        data = f"${p['close']:.2f} · {_pct(p['moves']['1d']['change_pct'])}" if p else "No valid close"
        flag = " · Holding" if row["held"] else ""
        line("h2", f"{row['symbol']}{flag} · {data} · {row['state'].replace('_', ' ')}")
        for label, note, url in _notes(row, details):
            if html:
                value = escape(note)
                if url and urlsplit(url).scheme == "https":
                    value = f'<a rel="noreferrer noopener" href="{escape(url, quote=True)}">{value}</a>'
                print(f"<p><span>{escape(label)}</span> {value}</p>")
            else:
                print(f"  {label} | {note}")
                if details and url:
                    print(f"    {url}")
        if html:
            print("</article>")
    print("<footer>" if html else "")
    kind = "archive" if doc["archive"] else "run"
    line("p", f"AEGIS {doc['version']} · {doc['source']} {kind} {doc['run']} · saved from {_stamp(doc['started'])}")
    if doc["close_basis"] == "last_regular_minute":
        line("p", "Close uses the last regular-session minute. The auction price may differ.")
    if doc["source"].endswith("iex"):
        line("p", "IEX only. One exchange supplies these prices and volumes.")
    line("p", f"Evidence window after {_stamp(doc['after'])} through {_stamp(doc['cutoff'])}.")
    for key, src in doc["sources"].items():
        line("p", f"{key.upper()} run {src['run']} · collected {_stamp(src['captured'])}")
        if key == "sec":
            line("p", "SEC acceptance is a timing proxy. Coverage is limited to recent supported forms.")
            if not src["includes_late_notices"]:
                line("p", "This run excludes late filing notices.")
    line("p", "Saved data may include revisions. Retrospective evidence was collected later. Timing alone cannot establish cause.")
    line("p", "— means unavailable. Relative volume compares the prior 20 sessions. No orders placed.")
    if html:
        print("</footer></main></body></html>")
