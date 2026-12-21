"""Point-in-time watchlist editions built exclusively from saved local inputs."""
from datetime import datetime, time

from aegis import NY, NZ
from archive import History
from feeds import FEEDS
import news_context
import editorial
import day_review
import intraday
import execution_costs
import minute_review
import holdings as portfolio
import local_editor
import watchlist
import premarket
import research
import scenarios
import sec_context
import splits
from screening import build_report, saved_bars, select
from sessions import DAYS, DAY_SET, close
from swing.scoring import regime


def _window(day, edition, now):
    if day not in DAY_SET or day == DAYS[0] or edition not in ("morning", "evening"):
        raise ValueError("Choose a supported US session and a morning or evening edition")
    previous = DAYS[DAYS.index(day)-1]
    if edition == "morning":
        cutoff = datetime.combine(day, time(9), NY)
        if now < cutoff:
            raise ValueError("The morning edition requires 09:00 New York time")
        return previous, close(previous), cutoff
    return day, close(previous), close(day).astimezone(NY)


def _prices(row, record, end, spy):
    symbol = row["symbol"]
    if row["state"] == "excluded":
        return None
    bars = saved_bars(record, symbol, end)[-21:]
    by_day = {b.session: b for b in bars}
    i = DAYS.index(end)
    moves = {f"{n}d": scenarios._relative(by_day, spy, DAYS[i-n:i+1], symbol) for n in (1, 5)}
    last, previous = bars[-1], bars[-2]
    data = dict(close=last.close/100, moves=moves,
                gap_pct=round(100 * (last.opening / previous.close - 1), 4),
                intraday_pct=round(100 * (last.close / last.opening - 1), 4))
    if row["metrics"]:
        low = min(b.low for b in bars[:-1]) / 100
        m = row["metrics"]
        position = "above" if m["breakout"] else "below" if m["close"] < low else "inside"
        data.update(rvol=m["rvol"], prior_low=low, prior_high=m["prior_high"], position=position,
                    move_20d_pct=m["move_pct"], rsi14=row["indicators"]["values"]["rsi14"])
    return data


def _scenario(row, price, min_rvol, matches):
    if not price or row["gaps"]:
        return None
    low, high = price["prior_low"], price["prior_high"]
    volume = f"at least {min_rvol:.2f}× normal volume"
    if price["position"] == "inside":
        case = f"Check whether the next close stays between ${low:.2f} and ${high:.2f}."
        counter = f"A close outside that range on {volume} would challenge a range-bound reading."
    else:
        above = price["position"] == "above"
        boundary = high if above else low
        case = f"A further close {price['position']} ${boundary:.2f} on {volume} would support continuation."
        counter = f"A close back inside the prior range of ${low:.2f} to ${high:.2f} would weaken that case."
    notes = [m["reason"] for m in matches if m["status"] != "disputed"]
    if any(m["status"] == "disputed" for m in matches):
        notes = ["Sources disagree. Resolve the dispute before attributing a move."]
    return dict(case=case, counter=counter, research_notes=notes)


def _summary(rows, benchmark):
    usable = [r for r in rows if r["state"] in ("filtered", "qualified")]
    changes = [(r["price"]["moves"]["1d"]["change_pct"], r["symbol"]) for r in usable]
    advancing = sum(v > 0 for v, _ in changes)
    declining = sum(v < 0 for v, _ in changes)
    headline = "No comparable closes in this selection"
    if len(changes) == 1:
        value, symbol = changes[0]
        headline = f"{symbol} returned {editorial.percent(value)} for the session."
    elif changes:
        top, bottom = max(changes), min(changes)
        if top[0] == bottom[0]:
            headline = f"All {len(changes)} comparable symbols returned {editorial.percent(top[0])}."
        else:
            headline = (f"{top[1]} led at {editorial.percent(top[0])}. "
                        f"{bottom[1]} trailed at {editorial.percent(bottom[0])}.")
    return dict(headline=headline, advancing=advancing, declining=declining,
                flat=len(changes)-advancing-declining, comparable=len(changes),
                total=len(rows), qualified=sum(r["state"] == "qualified" for r in rows),
                spy_regime=regime(benchmark))


def build(number, record, now, day, edition, *, selection=None, holdings=None, events=None,
          news=None, sec=None, speculate=False, split_run=None, newsletter=False,
          pre_open=None, positions_file=None, editor=None, review_open=None, regular=None, costs=None):
    end, after, cutoff = _window(day, edition, now)
    source = record if isinstance(record, History) else FEEDS[record["source"]]
    if isinstance(record, History) and end > record.end:
        raise ValueError("Price date outside archive")
    if not newsletter and any(v is not None for v in (pre_open, positions_file, editor, review_open)):
        raise ValueError("These options require a newsletter")
    if pre_open is not None and (edition != "morning" or not isinstance(record, History)
            or pre_open["source"] != premarket.source(number, day) or pre_open["cutoff"] != cutoff.isoformat()
            or pre_open["archive"] != splits.binding(number, record)):
        raise ValueError("Use premarket data for this morning and archive")
    if review_open is not None and (edition != "evening" or not isinstance(record, History)
            or review_open["source"] != premarket.source(number, day)
            or review_open["cutoff"] != datetime.combine(day, time(9), NY).isoformat()
            or review_open["archive"] != splits.binding(number, record)):
        raise ValueError("Review requires the same archive and US session")
    if costs is not None and regular is None:
        raise ValueError("Cost simulation requires regular-session minutes")
    if regular is not None:
        if review_open is None:
            raise ValueError("Minute replay requires a morning run to review")
        minute_count = intraday.validate(regular, number, record, day, now)
    positions = None
    if positions_file is not None:
        if holdings is not None:
            raise ValueError("Use either positions or holdings")
        positions = portfolio.read(positions_file, str(end))
        holdings = ",".join(positions)
    held = select(source, holdings) if holdings is not None else []
    scan = build_report(number, record, now, end, selection, details=newsletter)
    chosen = {r["symbol"] for r in scan["rows"]}
    if not set(held) <= chosen:
        raise ValueError("Include every holding in the selected symbols")
    benchmark = next((r for r in scan["rows"] if r["symbol"] == "SPY"), None)
    if benchmark is None and "SPY" in record["symbols"]:
        benchmark = build_report(number, record, now, end, "SPY")["rows"][0]
    spy = scenarios._history(record, "SPY", end) if regime(benchmark) != "unknown" else {}
    if split_run is not None and not isinstance(record, History):
        raise ValueError("Split context requires a matching price archive")
    rows = []
    for raw in scan["rows"]:
        sym = raw["symbol"]
        price = _prices(raw, record, end, spy)
        matches = research.evidence_at(events or [], sym, cutoff, after=after)
        row = dict(symbol=sym, held=sym in held, state=raw["state"], reasons=raw["reasons"],
                   gaps=raw["gaps"], price=price)
        if split_run is not None:
            row["split_checks"] = []
            for gap in raw["gaps"]:
                matches_on_day = [e for e in split_run["events"] if e["symbol"] == sym
                                  and e["ex_date"] == gap["session"] and e["process_date"] <= str(end)]
                row["split_checks"].append(splits.reconcile(record, sym, gap["session"], matches_on_day))
        if events is not None:
            row["research"] = [{k: v for k, v in m.items() if k != "reason"} for m in matches]
        if news is not None:
            row["news"] = news_context.lookup(news, sym, after, cutoff, summaries=newsletter)
        if sec is not None:
            row["sec"] = sec_context.lookup(sec, sym, cutoff, after)
        if speculate:
            row["scenario"] = _scenario(raw, price, scan["filters"]["min_rvol"], matches)
        rows.append(row)
    rows.sort(key=lambda r: (not r["held"], not r["gaps"], r["symbol"]))
    summary = _summary(rows, benchmark)
    if spy:
        summary["spy_move_pct"] = scenarios._change(spy, DAYS[DAYS.index(end)-1:DAYS.index(end)+1])
    focus = []
    for row in rows:
        for gap in row["gaps"]:
            if gap["session"] == str(end):
                focus.append(f"{row['symbol']} opened {gap['change_pct']:+.2f}% from its previous close "
                             "and is under review.")
    if edition == "morning":
        focus.extend(f"{r['symbol']} · Curated research · {m['claim']}" for r in rows for m in r.get("research", [])
                     if m["status"] == "primary" and m["link"] == "direct")
    movers = [r for r in rows if r["state"] == "qualified" and r["price"]["position"] != "inside"]
    for r in movers:
        focus.append(f"{r['symbol']} closed {r['price']['position']} its 20-session range "
                     f"on {r['price']['rvol']:.2f}× normal volume.")
    summary["focus"] = focus[:3]
    sources = {}
    if split_run:
        sources["splits"] = dict(run=split_run["run"], captured=split_run["requested"])
    if news:
        sources["news"] = {k: news[k] for k in ("run", "captured", "start", "end", "skipped")}
    if sec:
        sources["sec"] = dict(run=sec["run"], captured=sec["captured"],
                              includes_late_notices=sec.get("includes_late_notices", False))
    doc = dict(schema="aegis.brief.v1", version=scan["version"], edition=edition, session=str(day),
                price_session=str(end), after=after.astimezone(NY).isoformat(), cutoff=cutoff.isoformat(),
                auckland=cutoff.astimezone(NZ).isoformat(), source=scan["source"], run=number,
                archive=isinstance(record, History), started=scan["started"], status=scan["status"],
                close_basis=scan["close_basis"], summary=summary, rows=rows, sources=sources,
                speculation=speculate, research_only=True)
    if newsletter:
        if pre_open is not None:
            sources["premarket"] = dict(run=pre_open["run"], captured=pre_open["captured"])
        board = watchlist.build(doc, scan, record, pre_open, split_run)
        observations = {r["symbol"]: r for r in board.get("observations", [])}
        for row in rows:
            observation = observations.get(row["symbol"])
            if not observation or not row.get("scenario"):
                continue
            if observation["status"] in ("large move under review", "split on file", "review prices or split"):
                row["scenario"] = None
            elif observation["status"] == "watch":
                row["scenario"].update(
                    case="Check whether the regular session sustains the premarket direction.",
                    counter="A return to the previous regular close would erase the premarket move.")
        issue = doc["newsletter"] = editorial.compose(doc, record, board)
        issue["watch"] = board
        if review_open is not None:
            # Rebuild morning levels before comparing them with regular-session prices.
            previous = DAYS[DAYS.index(day)-1]
            prior_scan = build_report(number, record, now, previous, selection, details=True)
            morning = watchlist.morning(str(day), True, prior_scan, review_open, split_run)
            sources["premarket_review"] = dict(run=review_open["run"], captured=review_open["captured"])
            issue["day_review"] = day_review.compare(morning, scan, review_open["run"])
            if regular is not None:
                sources["intraday"] = dict(run=regular["run"], captured=regular["captured"])
                minute_review.attach(issue["day_review"], regular, minute_count)
                if costs is not None:
                    execution_costs.attach(issue["day_review"], regular, costs)
        if held:
            issue["holdings"] = portfolio.report(rows, positions)
        if editor is not None:
            issue["editor"] = local_editor.choose(editor, issue["stories"])
    return doc
