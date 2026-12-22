"""Edition-specific research screens. Nothing here modifies a scan or places orders."""
from datetime import date, datetime, timedelta
from decimal import Decimal

from editorial import percent
from swing.report import evaluate


def _top(rows, key, direction):
    return sorted((r for r in rows if direction * r[key] > 0),
                  key=lambda r: (-direction * r[key], r["symbol"]))[:3]


def _observe(raw, snapshot, filters, split_symbols):
    symbol = raw["symbol"]
    result = dict(symbol=symbol)
    rows = snapshot["observations"]
    if not rows.get(symbol):
        return dict(result, status="no bars" if symbol in rows else "outside query")
    obs = rows[symbol]
    last = datetime.fromisoformat(obs["last_minute"])
    cutoff = datetime.fromisoformat(snapshot["cutoff"])
    high, low = obs["high"], obs["low"]
    fresh = cutoff-last <= timedelta(minutes=5) and obs["count"] >= 5
    result.update(minute=last.isoformat(), bars=obs["count"], shares=obs["volume"], fresh=fresh,
                  last=obs["close"]/100, high=high/100, low=low/100)
    metrics = raw["metrics"]
    if symbol in split_symbols:
        return dict(result, status="split on file")
    if not metrics:
        return dict(result, status="review prices or split")
    prior = round(metrics["close"]*100)
    delta = obs["close"] - prior
    result.update(prior=prior/100, move_pct=round(100*delta/prior, 4))
    if max(high-prior, prior-low)*4 >= prior:
        return dict(result, status="large move under review", high_pct=100*(high-prior)/prior,
                    low_pct=100*(low-prior)/prior)
    if not fresh:
        return dict(result, status="stale or sparse")
    if (metrics["close"] < filters["min_close"]
            or metrics["turnover_usd"] < filters["min_turnover_usd"]):
        return dict(result, status="below price or turnover floor")
    if obs["volume"] * low < 100_000 * 100:
        return dict(result, status="thin premarket volume")
    if abs(delta)*100 < prior or high == low:
        return dict(result, status="small move or flat range")
    return dict(result, status="watch")


def morning(session, speculate, scan, snapshot, split_run):
    stocks = [r for r in scan["rows"] if r["kind"] == "stock"]
    if snapshot is None:
        prior = []
        for row in stocks:
            if row["metrics"]:
                last = row["bars"][-1]
                prev = row["bars"][-2]["close"]
                prior.append(dict(symbol=row["symbol"], high=last["high"], low=last["low"],
                                  close=last["close"], move_pct=round(100*(last["close"]/prev-1), 4)))
        return dict(basis="previous close", stocks=sorted(prior, key=lambda r: (-abs(r["move_pct"]), r["symbol"]))[:3])
    splits = {e["symbol"] for e in (split_run or {}).get("events", [])
              if e["ex_date"] == session and e["process_date"] <= session}
    observations = [_observe(row, snapshot, scan["filters"], splits) for row in stocks]
    eligible = [r for r in observations if r["status"] == "watch"]
    board = dict(basis="premarket", feed=snapshot["archive"]["feed"], observations=observations,
                 window_minutes=300)
    for side, sign in (("long", 1), ("short", -1)):
        board[side] = []
        for row in _top(eligible, "move_pct", sign):
            idea = row.copy()
            if speculate:
                trigger, invalid = (row["high"], row["low"]) if sign == 1 else (row["low"], row["high"])
                target = round(2*trigger-invalid, 2)
                idea.update(trigger=trigger, invalidation=invalid, target=target if target > 0 else None)
            board[side].append(idea)
    return board


def _long_term(row, day):
    sec = row.get("sec", {})
    f = sec.get("financial")
    if not f or sec.get("updates") or sec.get("non_reliance") or sec["coverage"] != "recent_submissions":
        return None
    age = (day-date.fromisoformat(f["period"])).days
    margin = f["operating_margin"]
    growth = f["metrics"].get("revenue", {}).get("yoy_pct")
    if (0 <= age <= 180 and growth and growth > 0 and margin and margin["pct"] > 0
            and margin.get("change_pp", -1) >= 0):
        return dict(symbol=row["symbol"], form=f["form"], through=f["period"], sales_yoy_pct=growth,
                    margin_pct=margin["pct"], change_pp=margin["change_pp"], url=f["url"], timing=sec["timing"])
    return None


def _evening(doc, scan, record):
    raw = {r["symbol"]: r for r in scan["rows"]}
    movers, research = [], []
    blocked = []
    for row in doc["rows"]:
        symbol = row["symbol"]
        if row["state"] not in ("qualified", "filtered"):
            blocked.append(symbol)
            continue
        price = row["price"]
        movers.append(dict(symbol=symbol, kind=raw[symbol]["kind"], close=price["close"],
                           move_pct=price["moves"]["1d"]["change_pct"], intraday_pct=price["intraday_pct"]))
        if raw[symbol]["kind"] == "stock" and (candidate := _long_term(row, date.fromisoformat(doc["session"]))):
            research.append(candidate)
    board = dict(basis="regular close", comparable=len(movers), withheld=sorted(blocked),
                 gainers=_top(movers, "move_pct", 1), decliners=_top(movers, "move_pct", -1),
                 long_term=sorted(research, key=lambda r: (-r["sales_yoy_pct"], r["symbol"]))[:3])
    if "sec" in doc["sources"]:
        stocks = [r for r in doc["rows"] if raw[r["symbol"]]["kind"] == "stock"]
        board["sec_coverage"] = dict(stocks=len(stocks), reports=sum(
            r["sec"]["coverage"] == "recent_submissions" and bool(r["sec"]["financial"]) for r in stocks))
    if doc["speculation"]:
        for side in ("long", "short"):
            results = []
            for r in raw.values():
                result = evaluate(r, doc["summary"]["spy_regime"], None, Decimal("1.5"), record, None, side)
                if (result["state"] == "ranked" and result["score"] >= 60
                        and result["entry"]["group"] in ("in_zone", "watchlist")):
                    results.append(result)
            readiness = {"within_entry_zone": 0, "approaching_entry": 1, "monitoring": 2}
            board[side] = sorted(results, key=lambda r: (readiness[r["entry"]["status"]],
                                                         -r["score"], r["symbol"]))[:3]
    return board


def build(doc, scan, record, snapshot, split_run):
    if doc["edition"] == "morning":
        return morning(doc["session"], doc["speculation"], scan, snapshot, split_run)
    return _evening(doc, scan, record)


def _morning_lines(board, speculate):
    yield "h3", "Stocks to watch"
    if board["basis"] == "previous close":
        yield "small", "Prior session only · largest absolute moves among selected stocks. No premarket data attached."
        for r in board["stocks"]:
            yield "p", (f"{r['symbol']} {percent(r['move_pct'])} to USD {r['close']:.2f}"
                        f" · prior range USD {r['low']:.2f}–{r['high']:.2f}")
        if not board["stocks"]:
            yield "p", "No comparable stock closes in this selection."
        return
    observations = board["observations"]
    available = sum("last" in r for r in observations)
    yield "small", (f"{available} of {len(observations)} selected stocks with bars · {board['feed'].upper()} · 04:00 to 09:00 ET, excluding the 09:00 bar. "
                    "Retrospective minute bars versus the previous close. Stocks only.")
    for side in ("long", "short"):
        yield "h3", f"{side.title()} watch · premarket"
        if not board[side]:
            yield "p", "No qualifying moves."
        for r in board[side]:
            minute = datetime.fromisoformat(r["minute"]).strftime("%H:%M")
            text = (f"{r['symbol']} {percent(r['move_pct'])} to USD {r['last']:.2f} · {minute} ET bar"
                    f" · {r['shares']:,} shares in {r['bars']}/{board['window_minutes']} minute bars.")
            if r["bars"] * 10 < board["window_minutes"]:
                text += " Bars cover less than 10% of the window. Check liquidity and feed coverage."
            if speculate:
                way = "above" if side == "long" else "below"
                text += (f" After the regular open, watch for a break {way} USD {r['trigger']:.2f}."
                         f" Invalidate at USD {r['invalidation']:.2f}.")
                if r["target"] is not None:
                    text += f" One range beyond the break is USD {r['target']:.2f}."
            yield "p", text
    shown = {r["symbol"] for side in ("long", "short") for r in board[side]}
    for r in observations:
        if r["symbol"] in shown:
            continue
        move = f" {percent(r['move_pct'])} raw" if "move_pct" in r else ""
        status = "outside top three" if r["status"] == "watch" else r["status"]
        if "minute" in r:
            minute = datetime.fromisoformat(r["minute"]).strftime("%H:%M")
            status += f" · last bar {minute} ET · {r['bars']}/{board['window_minutes']} bars"
            if not r["fresh"] and r["status"] != "stale or sparse":
                status += " · stale or sparse"
        yield "small", f"{r['symbol']}{move} · {status}"
    yield "small", ("Minimum move 1%. Recheck the range, spreads, news and short availability at 09:30 ET. "
                    "These scenarios are untested. No fills assumed.")


def lines(doc):
    board = doc["newsletter"]["watch"]
    if doc["edition"] == "morning":
        yield from _morning_lines(board, doc["speculation"])
        return
    yield "h3", "Closing leaders and laggards"
    yield "small", (f"{board['comparable']} of {len(doc['rows'])} selected stocks and ETFs comparable. "
                    "Ranked by change from the prior close.")
    for key in ("gainers", "decliners"):
        yield "strong", key.title()
        if not board[key]:
            yield "p", "None in this selection."
        for r in board[key]:
            yield "p", (f"{r['symbol']} {percent(r['move_pct'])} to USD {r['close']:.2f}"
                        f" · {percent(r['intraday_pct'])} from the open")
    if board["withheld"]:
        yield "small", "Review or missing prices · " + ", ".join(board["withheld"])
    if doc["speculation"]:
        yield "h3", "Swing watch"
        yield "small", "Minimum score 60 and first target 1.5R before costs. Levels in USD."
        if doc["summary"]["spy_regime"] == "unknown":
            yield "p", "Swing screen unavailable without a valid SPY benchmark."
        for side in ("long", "short"):
            if not board[side] and doc["summary"]["spy_regime"] != "unknown":
                yield "p", f"No qualifying {side} setup."
            for idea in board[side]:
                p = idea["levels"]
                entry = idea["entry"]
                state = entry["status"].replace("_", " ")
                if entry["side"] != "inside":
                    way = "rise" if entry["side"] == "below" else "fall"
                    state += f" · needs a {entry['distance_pct']:.2f}% {way} from {entry['close']:.2f} to reach the zone"
                yield "p", (f"{idea['symbol']} · {side} · {p['setup'].replace('_',' ')} · score {idea['score']}"
                            f" · {state}. Zone {p['entry_low']:.2f}–{p['entry_high']:.2f},"
                            f" invalidation {p['invalidation']:.2f}, targets {p['target1']:.2f} and"
                            f" {p['target2']:.2f} ({p['reward_risk']:.2f}R to first).")
                if (p["close"] <= p["target1"] if side == "short" else p["close"] >= p["target1"]):
                    yield "small", ("The close already reached or passed the first target level. "
                                    "This scenario requires a return to the entry zone first.")
                for caution in idea["cautions"]:
                    if not caution.startswith("Hypothetical short only"):
                        yield "small", caution
        if board["short"]:
            yield "small", "Hypothetical shorts only. Borrow availability and margin have not been checked."
    yield "h3", "Long-term research"
    if coverage := board.get("sec_coverage"):
        yield "small", (f"Saved SEC coverage includes a periodic report at the cutoff for "
                        f"{coverage['reports']} of {coverage['stocks']} selected stocks.")
    if "sec" not in doc["sources"]:
        yield "p", "Attach a saved SEC run with --sec to check sales and operating margins."
    elif not board["long_term"]:
        yield "p", "No comparable stock met the growth, margin and filing checks with the available SEC coverage."
    else:
        overlap = {idea["symbol"] for idea in board.get("short", [])}
        for r in board["long_term"]:
            yield "p", (f"{r['symbol']} · {r['form']} through {r['through']} · {r['timing']}. "
                        f"Revenue rose {r['sales_yoy_pct']:.2f}% year over year. Operating margin was"
                        f" {r['margin_pct']:.2f}% ({r['change_pp']:+.2f} pp).")
            if r["symbol"] in overlap:
                yield "small", (f"{r['symbol']} also appears on short watch. The swing setup tracks recent price "
                                "weakness. The filing describes earlier business growth and says little about today's valuation.")
        yield "small", "Check whether cash flow supports growth across multiple years, then examine debt and valuation."
