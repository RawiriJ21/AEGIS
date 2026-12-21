"""Read-only SEC context. Acceptance timestamps do not establish public delivery times."""
from news import stamp
from research import evidence_windows
from sec import CIKS, symbols
from sessions import close, expected

ITEMS = {
    "1.01": "material agreement",
    "2.02": "results of operations",
    "3.02": "unregistered sales of equity securities",
    "4.02": "non-reliance on prior financial statements or audit",
    "5.02": "directors, officers or compensation",
    "5.03": "charter or bylaw amendments or fiscal year change",
    "7.01": "Regulation FD disclosure",
    "8.01": "other events",
    "9.01": "financial statements and exhibits",
}


def operating_margin(metrics):
    sales, income = metrics.get("revenue"), metrics.get("operating_income")
    if not sales or not income or sales["value"] <= 0:
        return None
    if any(sales[k] != income[k] for k in ("start", "end")):
        return None
    current = 100 * income["value"] / sales["value"]
    result = dict(pct=round(current, 2))
    if (sales.get("prior_value", 0) > 0 and "prior_value" in income
            and all(sales[k] == income[k] for k in ("prior_start", "prior_end"))):
        prior = 100 * income["prior_value"] / sales["prior_value"]
        result.update(prior_pct=round(prior, 2), change_pp=round(current - prior, 2))
    return result


def _public(symbol, f):
    acc = f["accession"]
    url = f"https://www.sec.gov/Archives/edgar/data/{CIKS[symbol]}/{acc.replace('-', '')}/{acc}-index.htm"
    return dict(f, url=url, operating_margin=operating_margin(f["metrics"]),
                item_labels=[ITEMS.get(k, "see filing") for k in f["items"]])


def _updates(visible, report):
    """Carry forward salient disclosures, even when they precede a one-day event window."""
    originals = [f for f in visible if f["form"] in ("10-Q", "10-K")]
    # A later amendment to an old period cannot stand in for a new report.
    base = max((stamp(f["accepted"]) for f in originals if f["period"] == report["period"]),
               default=None) if report else None
    updates = {}
    for f in visible:
        when = stamp(f["accepted"])
        if f["form"] in ("8-K", "8-K/A") and "2.02" in f["items"]:
            if base is None or when > base:
                updates["results"] = f
        elif f["form"] in ("NT 10-Q", "NT 10-K"):
            form = f["form"][3:]
            if not any(r["form"] == form and stamp(r["accepted"]) >= when for r in originals):
                updates[form] = f
    return list(updates.values())


def lookup(saved, symbol, cutoff, after=None):
    if symbol not in CIKS:
        return dict(coverage="unsupported", events=[], financial=None)
    issuer = saved["issuers"].get(symbol)
    if issuer is None:
        return dict(coverage="outside_run", events=[], financial=None)
    visible = [f for f in issuer["filings"] if stamp(f["accepted"]) <= cutoff]
    captured = stamp(saved["captured"])
    coverage = "snapshot_ends_early" if captured < cutoff else "recent_submissions"
    if not visible:
        coverage = "no_visible_forms"
    events = [f for f in visible if after is None or stamp(f["accepted"]) > after]
    # A late amendment to a prior period must not become the latest reporting period.
    report = max((f for f in visible if f["form"].startswith("10-")),
                 key=lambda f: (f["period"], stamp(f["accepted"])), default=None)
    warnings = {}
    if report:
        notice = next((f for f in reversed(visible) if "4.02" in f["items"]
                       and stamp(f["accepted"]) >= stamp(report["accepted"])), None)
        if notice:
            warnings["non_reliance"] = _public(symbol, notice)
    return dict(**warnings, coverage=coverage, timing="retrospective" if captured > cutoff else "captured",
                events=[_public(symbol, f) for f in reversed(events)],
                financial=_public(symbol, report) if report else None,
                updates=[_public(symbol, f) for f in _updates(visible, report)])


def _meta(saved):
    return dict(run=saved["run"], captured=saved["captured"], windows=[],
                includes_late_notices=saved.get("includes_late_notices", False))


def attach(doc, saved):
    meta = _meta(saved)
    for symbol, day, kind, after, cutoff in dict.fromkeys(evidence_windows(doc)):
        result = lookup(saved, symbol, cutoff, after)
        meta["windows"].append(dict(symbol=symbol, day=day, kind=kind, after=after.isoformat(),
                                    cutoff=cutoff.isoformat(), **result))
    doc["sec"] = meta


def standalone(saved, selection, day, now):
    chosen = symbols(selection) if selection is not None else list(saved["issuers"])
    last = expected(min(now, stamp(saved["captured"])))
    day = day or last
    if day > last:
        raise ValueError("Use a completed US session covered by this SEC run")
    cutoff = close(day)
    meta = _meta(saved)
    for symbol in chosen:
        result = lookup(saved, symbol, cutoff)
        meta["windows"].append(dict(symbol=symbol, day=str(day), kind="filing history",
                                    cutoff=cutoff.isoformat(), **result))
    return dict(schema="aegis.filings.v1", version="0.6.11", sec=meta)


def check(row, doc):
    """Point an optional scenario to the same gap or close window. Never confirm a headline."""
    gap = row["gaps"][-1] if row["gaps"] else None
    day, kind = (gap["session"], "gap open") if gap else (doc["session"], "close")
    window = next((w for w in doc["sec"]["windows"] if w["symbol"] == row["symbol"]
                   and w["day"] == day and w["kind"] == kind), None)
    if not window or window["coverage"] != "recent_submissions":
        return "SEC coverage is limited for this window."
    for code, note in (
        ("4.02", "Check which earlier statements the issuer says can no longer be relied on."),
        ("5.02", "Check director, officer or compensation details. The item alone cannot confirm a leadership change."),
        ("2.02", "Check the results release and guidance against the financial statements."),
    ):
        for event in window["events"]:
            if code in event["items"]:
                return f"SEC {day} {event['form']} item {code} ({event['accession']}). {note}"
    if window.get("updates"):
        return "Check the newer SEC disclosure before using the periodic figures to interpret this move."
    report = window["financial"]
    if report and report.get("operating_margin"):
        margin = report["operating_margin"]
        if "change_pp" in margin:
            return (f"SEC {report['form']} through {report['period']}. Operating margin changed "
                    f"{margin['change_pp']:+.2f} pp year over year. Check whether sales or costs drove the change.")
    return "No specific SEC cross-check found in these recent forms. The catalyst remains unverified."


def _show(f, details):
    items = ", ".join(f"{code} {label}" for code, label in zip(f["items"], f["item_labels"]))
    print(f"  {f['form']} | accepted {f['accepted']} | {f['accession']}" + (f" | {items}" if items else ""))
    if f["form"].startswith("10-"):
        print(f"    Period ending {f['period']} | USD")
        if not f["metrics"]:
            print("    No comparable standard figures in this filing")
        for key, value in f["metrics"].items():
            change = ""
            if "prior_value" in value:
                change = f" | prior year {value['prior_value']:,}"
                if "yoy_pct" in value:
                    change += f" ({value['yoy_pct']:+.2f}%)"
            print(f"    {key.replace('_', ' ')} {value['value']:,}{change}")
            if details:
                print(f"      {value['tag']} | {value['start']} to {value['end']}")
        if margin := f["operating_margin"]:
            change = f" ({margin['change_pp']:+.2f} pp YoY)" if "change_pp" in margin else ""
            print(f"    operating margin {margin['pct']:.2f}%{change}")
    if details:
        print(f"    {f['url']}")


def render(doc, details):
    meta = doc["sec"]
    print(f"\nSEC EDGAR run {meta['run']} | captured {meta['captured']} | recent forms only")
    print("Acceptance time is a proxy. Retrospective context cannot validate a price move.")
    if not meta.get("includes_late_notices"):
        print("This run predates NT 10-Q and NT 10-K coverage. Refresh to include late filing notices.")
    seen = set()
    for window in meta["windows"]:
        label = window.get("timing", "")
        print(f"{window['symbol']} {window['day']} {window['kind']} | {window['coverage']} {label}")
        financial = window["financial"]
        events = window["events"]
        if window["kind"] == "filing history" and not details:
            events = events[:5]
        for update in window.get("updates", []):
            form = update["form"]
            if form.startswith("NT "):
                message = f"{form} late filing notice. Check the filing for scope and timing."
            else:
                message = f"{form} item 2.02 results disclosure. Check the release for updated figures."
            print(f"  Review | {message} Accepted {update['accepted']} | {update['accession']}")
            if update not in events:
                print(f"    {update['url']}")
        if not events and label:
            print("  No new matching filings in this window")
        for event in events:
            _show(event, details)
            seen.add(event["accession"])
        if financial and financial["accession"] not in seen:
            print("  Latest 10-Q or 10-K period at cutoff")
            _show(financial, details)
            seen.add(financial["accession"])
        elif financial and financial not in events:
            print(f"  Latest 10-Q or 10-K period {financial['period']} | {financial['accession']}")
