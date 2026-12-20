"""Offline story selection and prose from one cutoff-bound brief. No forecasts in scores."""
from datetime import date, datetime, time
from statistics import median

from aegis import NY
from history import is_gap
from news_relevance import mentions, TOPICS
from screening import saved_bars
from sessions import DAYS
from story_evidence import local_time, news_source, timeline


def percent(value):
    """Keep the sign of modest changes without printing negative zero."""
    if value == 0:
        return "0.00%"
    if abs(value) < 0.005:
        return f"{value:+.4f}%"
    return f"{value:+.2f}%"


def _band(a, b):
    delta = b.close - a.close
    sign = (delta > 0) - (delta < 0)
    size = sum(abs(delta) * 100 >= a.close * k for k in (1, 3, 5))
    return sign, size


def history(bars):
    """Look back at most 756 sessions. Both legs must finish before the reference close."""
    end = DAYS.index(bars[-1].session)
    by_day = {b.session: b for b in bars}
    sign, size = _band(*bars[-2:])
    label = ("under 1%", "1% to under 3%", "3% to under 5%", "at least 5%")[size]
    condition = ("a gain of " if sign > 0 else "a loss of ") + label if sign else "a flat close"
    matches = []
    eligible = 0
    start = max(1, end - 756, DAYS.index(bars[0].session) + 1)
    for i in range(start, end - 1):
        a, b, c = (by_day.get(day) for day in DAYS[i-1:i+2])
        if not all((a, b, c)) or is_gap(a, b) or is_gap(b, c):
            continue
        eligible += 1
        if _band(a, b) == (sign, size):
            matches.append((str(b.session), 100 * (c.close - b.close) / b.close))
    result = dict(condition=condition, eligible=eligible, count=len(matches),
                  dates=[d for d, _ in matches])
    if len(matches) >= 10:
        result.update(up=sum(r > 0 for _, r in matches),
                      median_pct=round(median(r for _, r in matches), 4))
    return result


# A topic is a question to investigate. It cannot establish an event or its cause.
ANGLES = {
    "security": ("Cyber risk", "An outage can hurt the company affected while lifting demand for protection. "
                 "Check disclosed costs and new orders before drawing a link between the two."),
    "leadership": ("Leadership in focus", "A change at the top can shift sentiment well before it changes "
                   "earnings. Check the effective date and any revision to guidance."),
    "results": ("The earnings test", "Look for a change in the outlook. Growth in sales carries less weight "
                "if it comes at the expense of operating margin."),
    "partnership": ("The deployment question", "A commitment can take years to turn into sales. "
                    "Look for a delivery schedule and the share of revenue already contracted."),
    "energy": ("Energy costs in focus", "A rise in freight or fuel costs could squeeze margins for users "
               "and lift revenue for producers. Compare actual costs with the price of oil."),
    "rates": ("Rates and valuations", "A rise in yields could weigh on valuations. Compare the timing "
              "with Treasury yields and the dollar."),
    "regulation": ("Regulatory exposure", "Check which products and markets are covered and when any "
                   "restrictions would begin to affect sales."),
    "analyst": ("Wall Street expectations", "Check whether new guidance or a valuation assumption "
                "explains the change in estimates."),
    "split": ("Share count under scrutiny", "Check the ratio and effective date against the exchange notice."),
}
ALIASES = {"cybersecurity": "security", "cyber": "security", "management": "leadership",
           "earnings": "results", "guidance": "results", "shipping": "energy", "oil": "energy",
           "gold": "rates", "inflation": "rates"}


def _news_topic(story):
    text = story["headline"] + " " + story.get("summary", "")
    if mentions(r"cyber[- ]?(?:security|attacks?)|ransomware|data breaches|data breach|hacks?", text):
        return "security"
    if story.get("topic"):
        return story["topic"]
    for name, pattern, _ in TOPICS:
        if mentions(pattern, text):
            return name
    return None


def _topic(row):
    for event in row.get("research", [])[:2]:
        for theme in event["themes"]:
            key = ALIASES.get(theme, theme)
            if key in ANGLES:
                return key
    for story in row.get("news", {}).get("stories", []):
        if topic := _news_topic(story):
            return topic
    items = {key for f in row.get("sec", {}).get("events", []) for key in f["items"]}
    if "2.02" in items:
        return "results"
    return None


def _gap(row, end):
    return next((g for g in row["gaps"] if g["session"] == end), None)


def _weight(row, end):
    events = row.get("research", [])
    direct = any(m["link"] == "direct" for m in events)
    news = row.get("news", {}).get("stories", [])
    filing = bool(row.get("sec", {}).get("events"))
    evidence = 6 if direct else 5 if events else 4 if filing else 3 if news else 0
    price = row["price"]
    change = price["moves"]["1d"] if price else {}
    move = abs(change.get("vs_spy_pp") or 0) + abs(change.get("change_pct") or 0)
    obs = row.get("premarket", {})
    large = bool(_gap(row, end)) or obs.get("status") == "large move under review"
    if obs.get("fresh") and "move_pct" in obs:
        move = abs(obs["move_pct"])
        if obs["status"] == "watch":
            evidence = max(evidence, 1)
    return (max(evidence, 5 if large else 0), large, row["held"], move, price.get("rvol", 0) if price else 0)


def _select(rows, end):
    """Give a shared event one story. Use a single price lead on a quiet news day."""
    selected, used = [], set()
    for row in sorted(rows, key=lambda r: _weight(r, end), reverse=True):
        rank = _weight(row, end)[0]
        if not rank and (selected or not row["price"] or row["gaps"]):
            continue
        topic = _topic(row)
        keys = {("event", m["id"]) for m in row.get("research", [])}
        keys.update(("story", n["id"]) for n in row.get("news", {}).get("stories", []))
        if topic:
            keys.add(("topic", topic))
        if keys & used:
            for lead, angle, peers in selected:
                shared = {m["id"] for m in row.get("research", [])} & {m["id"] for m in lead.get("research", [])}
                if shared or (angle and angle == topic):
                    peers.append(row)
                    break
            continue
        if len(selected) < 3:
            used.update(keys)
            selected.append((row, topic, []))
    return selected


def _market(doc):
    s = doc["summary"]
    n = s["comparable"]
    parts = []
    if "spy_move_pct" in s:
        parts.append(f"SPY returned {percent(s['spy_move_pct'])} on {doc['price_session']}. "
                     f"Its 20-session trend was {s['spy_regime']}.")
    if n:
        up, down, flat = s["advancing"], s["declining"], s["flat"]
        if n > 1 and n in (up, down, flat):
            count = "Both" if n == 2 else f"All {n}"
            direction = "advanced" if up else "fell" if down else "finished unchanged"
            parts.append(f"{count} comparable names on the watchlist {direction}.")
        else:
            parts.append(f"Watchlist breadth · {up} up, {down} down, {flat} flat.")
    if n < s["total"]:
        parts.append(f"Prices under review or unavailable for {s['total']-n} of {s['total']} selected symbols.")
    q = next((r["price"] for r in doc["rows"] if r["symbol"] == "QQQ" and not r["gaps"]), None)
    if q and (spread := q["moves"]["1d"]["vs_spy_pp"]) is not None and abs(spread) >= 0.1:
        verb = "outpaced" if spread > 0 else "lagged"
        parts.append(f"QQQ {verb} SPY by {abs(spread):.2f} percentage points.")
    return " ".join(parts)


def _headline(row, topic, morning, gap):
    name, p = row["symbol"], row["price"]
    if gap:
        if _split_check(row, gap).get("events"):
            return f"{name} has a split record on the gap date"
        direction = "higher" if gap["change_pct"] > 0 else "lower"
        if morning:
            return f"{name} under review after a {abs(gap['change_pct']):.2f}% opening gap last session"
        headline = f"{name} opens {abs(gap['change_pct']):.2f}% {direction}"
        if p["intraday_pct"] * gap["change_pct"] > 0:
            headline += " and extends the move"
        elif p["intraday_pct"] * gap["change_pct"] < 0:
            if (gap["open"] - gap["close"]) * (p["close"] - gap["close"]) <= 0:
                headline += " before erasing the move"
            else:
                headline += " before giving back ground" if direction == "higher" else " before a partial recovery"
        return headline
    if topic:
        label = ANGLES[topic][0]
        if p and not row["gaps"]:
            move = p["moves"]["1d"]["change_pct"]
            if abs(move) >= 1:
                side = "gain" if move > 0 else "drop"
                if morning:
                    return f"{label} for {name} after a {abs(move):.2f}% {side}"
                return f"{label} as {name} closes {'up' if move > 0 else 'down'} {abs(move):.2f}%"
        return f"{label} for {name}"
    if not p or row["gaps"]:
        return f"{name} under review"
    move = p["moves"]["1d"]["change_pct"]
    if row.get("sec", {}).get("events"):
        return f"A new filing puts {name} in focus"
    if row.get("news", {}).get("stories") or row.get("research"):
        return f"{name} in the news {'before the bell' if morning else 'at the close'}"
    if abs(move) < 0.005:
        return f"{name} ended the previous session nearly flat" if morning else f"{name} ends the session nearly flat"
    verb = "gained" if move > 0 else "lost"
    return f"{name} {verb} {abs(move):.2f}% {'in the previous session' if morning else 'on the day'}"


def _split_check(row, gap):
    return next((c for c in row.get("split_checks", []) if c["day"] == gap["session"]), {})


def _tape(row, gap, morning):
    p, symbol = row["price"], row["symbol"]
    if not p:
        return f"{symbol} has no usable closing price in this snapshot."
    if gap:
        direction = "above" if p["close"] > gap["open"] else "below" if p["close"] < gap["open"] else "at"
        line = (f"From a prior close of ${gap['close']:.2f}, {symbol} opened at ${gap['open']:.2f} "
                f"and finished at ${p['close']:.2f}, {direction} the open. ")
        check = _split_check(row, gap)
        if "residual_pct" in check:
            line += f"On the recorded split basis the gap was {percent(check['residual_pct'])}. "
        elif check.get("status") in (None, "no_split_match"):
            # Descriptive only. Keep the screened return unavailable.
            daily = 100 * (p["close"] / gap["close"] - 1)
            line += (f"On raw prices, the close-to-close return was {percent(daily)}, "
                     f"versus {percent(p['intraday_pct'])} from the open. ")
            retained = 100 * (p["close"] - gap["close"]) / (gap["open"] - gap["close"])
            if not morning:
                if 0 < retained < 100:
                    line += f"By the close, {retained:.1f}% of the opening gap remained. "
                elif retained <= 0:
                    line += "The entire opening gap had closed by the end of the session. "
            if check:
                line += "The saved split file contained no matching ex-date. "
        return line + "The raw gap remains under review and is excluded from comparisons."
    if row["gaps"]:
        return f"{symbol} closed at ${p['close']:.2f}. A recent opening gap remains under review."
    day, week = p["moves"]["1d"], p["moves"]["5d"]
    when = "The previous session" if morning else "The session"
    text = (f"{when} left {symbol} at ${p['close']:.2f} ({percent(day['change_pct'])}) "
            f"on {p['rvol']:.2f} times its usual volume.")
    spread = day["vs_spy_pp"]
    if spread is not None and abs(spread) >= 0.01:
        verb = "beat" if spread > 0 else "trailed"
        text += f" It {verb} SPY by {abs(spread):.2f} percentage points."
        if week["vs_spy_pp"] is not None and spread * week["vs_spy_pp"] < 0:
            side = "ahead of" if week["vs_spy_pp"] > 0 else "behind"
            text += f" Over five sessions it was still {abs(week['vs_spy_pp']):.2f} points {side} SPY."
    if not morning:
        text += (f" The opening move was {percent(p['gap_pct'])}. The return from the open to "
                 f"the close was {percent(p['intraday_pct'])}.")
    return text


def _related(row, peers, sources):
    """Compare only names linked by evidence, without implying a sector-wide result."""
    if not row["price"] or row["gaps"]:
        return ""
    peers = [r for r in peers if r["price"] and not r["gaps"]]
    if not peers:
        return ""
    def move(r):
        return r["price"]["moves"]["1d"]["change_pct"]
    peer = max(peers, key=lambda r: abs(move(r) - move(row)))
    event = next(iter(peer.get("research", [])), None)
    if event:
        for src in event["sources"]:
            sources.append(dict(label=f"{src['origin']} · {src['stance']} · {local_time(src['available_at'])}",
                                url=src["url"]))
    else:
        for item in peer.get("news", {}).get("stories", []):
            if _news_topic(item) == _topic(peer):
                sources.append(news_source(item))
                break
        for item in peer.get("sec", {}).get("events", [])[:1]:
            sources.append(dict(label=f"{item['form']} · {item['accession']}", url=item["url"]))
    a, b = move(row), move(peer)
    line = (f"The same theme also appears in coverage of {peer['symbol']}, which returned {percent(b)} "
            f"against {percent(a)} for {row['symbol']}.")
    if a * b < 0:
        line += " The two moved in opposite directions, complicating a single explanation."
    return line


def _financials(row, sources):
    paragraphs = []
    info = row.get("sec", {})
    report = info.get("financial")
    if notice := info.get("non_reliance"):
        paragraphs.append("An item 4.02 filing flags earlier financial statements or an audit for review. "
                          "Check which periods it covers before interpreting growth or margins.")
        sources.append(dict(label=f"{notice['form']} · {notice['accession']}", url=notice["url"]))
    elif report and report["metrics"]:
        sales = report["metrics"].get("revenue", {})
        margin = report.get("operating_margin") or {}
        parts = []
        if "yoy_pct" in sales:
            parts.append(f"revenue growth of {percent(sales['yoy_pct'])} year over year")
        if "change_pp" in margin:
            parts.append(f"an operating margin of {margin['pct']:.2f}% ({margin['change_pp']:+.2f} points year over year)")
        if parts:
            line = (f"The {report['form']} for the period ending {report['period']} showed "
                    + " and ".join(parts) + ".")
            if sales.get("yoy_pct", 0) > 0 and margin.get("change_pp", 0) > 0:
                line += " The company kept more operating profit from each dollar of sales as it grew."
            if sales.get("yoy_pct", 0) > 0 and margin.get("change_pp", 0) < 0:
                line += " Sales grew, but each dollar of revenue yielded less operating profit."
            paragraphs.append(line)
            sources.append(dict(label=f"{report['form']} · {report['accession']}", url=report["url"]))
    for f in info.get("updates", []):
        if f["form"].startswith("NT "):
            paragraphs.append(f"A {f['form']} late filing notice is still flagged.")
        else:
            paragraphs.append(f"An earnings disclosure on {local_time(f['accepted'])} may contain newer "
                              "figures. Check the release before relying on the prior financial statements.")
        sources.append(dict(label=f"{f['form']} · {f['accession']}", url=f["url"]))
    return paragraphs


def _interpret(row, morning, gap, entries):
    if not row["price"] or row["gaps"]:
        if gap and _split_check(row, gap).get("events"):
            return ""
        if gap and entries and not morning:
            opening = datetime.combine(date.fromisoformat(gap["session"]), time(9, 30), NY)
            times = [datetime.fromisoformat(s["available_at"]) for m in row.get("research", [])[:2]
                     if m["link"] == "direct" and m["status"] != "disputed" for s in m["sources"]]
            if any(e["label"] == "Research update" for e in entries):
                return "An earlier claim received fresh coverage. The update alone cannot explain the opening gap."
            if times:
                minutes = (opening - min(times)).total_seconds() / 60
                if minutes >= 1:
                    return (f"The earliest supporting source was available {int(minutes)} minutes before the open. "
                            "That timing fits a reaction to the news, though it cannot establish the cause.")
                if minutes < 0:
                    return "The supporting research appeared after the open. It cannot explain the initial gap."
            return "The timing of the opening gap needs a separate check against the original publication times."
        return ""
    p = row["price"]
    day = p["moves"]["1d"]
    spread = day["vs_spy_pp"]
    if morning and entries:
        text = "The previous close came before this news window."
        if spread is not None and abs(spread) >= 1:
            text += (" The question at the open is whether the gap with SPY narrows "
                     "or the two diverge further.")
        return text
    if spread is not None and abs(spread) >= 1:
        direction = "strength" if spread > 0 else "weakness"
        return (f"The size of the gap with SPY makes relative {direction} the central question. "
                "A sector comparison would help separate company news from a wider industry move.")
    if not morning and p["intraday_pct"] * p["gap_pct"] < 0:
        return "Trading during the session ran against the opening move."
    if spread is not None and abs(spread) < 0.25:
        return "The close tracked SPY within a quarter of a percentage point. That leaves little relative movement to explain."
    return ""


def _benchmark_reading(row, rows):
    """Check a large company move against both available benchmarks."""
    if row["symbol"] in ("QQQ", "SPY", "IWM") or not row["price"] or row["gaps"]:
        return ""
    qqq = next((r["price"] for r in rows if r["symbol"] == "QQQ" and not r["gaps"]), None)
    day = row["price"]["moves"]["1d"]
    if not qqq or day["vs_spy_pp"] is None:
        return ""
    relative = day["change_pct"] - qqq["moves"]["1d"]["change_pct"]
    if abs(relative) < 1 or abs(day["vs_spy_pp"]) < 1:
        return ""
    if relative * day["vs_spy_pp"] < 0:
        return f"{row['symbol']} finished between SPY and QQQ. The choice of benchmark changes the comparison."
    side = "ahead of" if relative > 0 else "behind"
    return (f"{row['symbol']} finished {abs(relative):.2f} percentage points {side} QQQ. "
            "The comparison points in the same direction against both benchmarks.")


def _comparison(row, record, end):
    if not row["price"] or row["gaps"]:
        return None, "Historical comparisons are withheld while price checks are outstanding."
    stats = history(saved_bars(record, row["symbol"], date.fromisoformat(end)))
    n = stats["count"]
    text = (f"{row['symbol']} recorded {stats['condition']} in {n} of "
            f"{stats['eligible']} eligible prior sessions. ")
    if not stats["eligible"]:
        return stats, "The available history contains no usable earlier comparisons."
    if not n:
        return stats, (f"None of the {stats['eligible']} eligible earlier sessions for {row['symbol']} "
                       f"showed {stats['condition']}. There is no historical comparison in this sample.")
    if "median_pct" not in stats:
        return stats, text + "Fewer than ten matches leave too little evidence for a tendency."
    return stats, (text + f"The next close was higher {stats['up']} times. The median next-session "
                   f"return was {percent(stats['median_pct'])}. These are price matches only.")


def _conclusion(row, morning, gap):
    name, p = row["symbol"], row["price"]
    if row["gaps"]:
        if gap and _split_check(row, gap).get("events"):
            return f"Verify the split terms and price adjustment for {name} before comparing closes."
        if gap:
            midpoint = (round(100 * gap["open"]) + round(100 * gap["close"])) / 200
            level = f"${midpoint:.3f}" if round(midpoint * 1000) % 10 else f"${midpoint:.2f}"
            side = "above" if gap["open"] > gap["close"] else "below"
            return (f"The midpoint of the raw gap is {level}. A close {side} it would retain more than "
                    "half the move. Verify the prices and corporate actions before interpreting that level.")
        return f"Check the earlier gap in {name} against another price feed and the corporate action record."
    if not p:
        return f"Resolve the missing price history for {name} before assessing the reaction."
    level = p["prior_low"] if p["position"] == "below" else p["prior_high"]
    if p["position"] == "inside":
        return (f"For {name}, the reference points are ${p['prior_low']:.2f} and ${p['prior_high']:.2f}, "
                "the boundaries of its prior 20-session range.")
    verb = "reclaims" if p["position"] == "below" else "holds above"
    when = "at today's close" if morning else "at the next close"
    return f"Watch whether {name} {verb} ${level:.2f} {when}. That was the edge of its prior 20-session range."


def _premarket_story(story, row, obs, speculate):
    """Separate the previous close, a pre-open observation and the upcoming regular open."""
    name = row["symbol"]
    status = obs["status"]
    story["premarket"] = obs
    review = status in ("large move under review", "split on file", "review prices or split")
    if status == "split on file":
        title = f"{name} has a split on file for this morning"
        text = "Check the split terms and the share basis before comparing the two sessions."
    elif "move_pct" not in obs:
        if not review:
            return
        title = f"{name} needs a prior price check"
        text = "Premarket returns are unavailable without a comparable previous close."
    else:
        minute = datetime.fromisoformat(obs["minute"]).strftime("%H:%M")
        move = obs["move_pct"]
        title = f"{name} {percent(move)} before the open"
        if not obs["fresh"]:
            title = f"{name} has limited premarket data"
        elif status == "large move under review":
            title += " · raw move under review"
        text = (f"The {minute} ET bar closed at ${obs['last']:.2f}, {percent(move)} from the "
                f"previous regular close of ${obs['prior']:.2f}. "
                f"Observed premarket prices ranged from ${obs['low']:.2f} to ${obs['high']:.2f}.")
        if not obs["fresh"]:
            text += " The sample is stale or sparse."
        if status == "large move under review":
            extreme = max((obs["high_pct"], obs["low_pct"]), key=abs)
            text += f" At its largest, the raw move was {percent(extreme)}, meeting the 25% review threshold."
        previous = row["price"]["moves"]["1d"]["change_pct"]
        if obs["fresh"] and move*previous < 0 and abs(previous) >= 1 and abs(move) >= 1:
            combined = (1 + previous/100) * (1 + move/100) - 1
            if combined * move > 0:
                verb = "erased the previous session’s loss" if previous < 0 else "wiped out the previous session’s gain"
                text += f" On raw prices that more than {verb}."
        if story["timeline"]:
            text += " The saved range cannot establish when the move began relative to the news."
    story["paragraphs"].insert(0, text)
    story["timeline_index"] = 1
    story["headline"] = title
    if review:
        story["outlook"] = []
        if (speculate and status == "large move under review" and story["topic"]
                and not any(m["status"] == "disputed" for m in row.get("research", []))):
            story["outlook"] = [ANGLES[story["topic"]][1]]
        story["history"] = None
        story["tendency"] = "Prior daily returns do not describe this premarket event. Comparisons are withheld."
        story["conclusion"] = (f"Verify {name} against a second feed and check split records before interpreting "
                               "the move. No premarket trade levels are assigned.")
    else:
        story["tendency"] = "This comparison uses the previous regular session only. " + story["tendency"]
    if status == "watch":
        story["conclusion"] = (f"At the regular open, compare {name} with the observed premarket range of "
                               f"${obs['low']:.2f} to ${obs['high']:.2f}. The last half hour before the open is outside this sample.")


def compose(doc, record, board=None):
    morning = doc["edition"] == "morning"
    end = doc["price_session"]
    observations = {o["symbol"]: o for o in (board or {}).get("observations", [])} if morning else {}
    rows = [dict(r, premarket=observations.get(r["symbol"], {})) for r in doc["rows"]]
    selected = _select(rows, end)
    stories = []
    for row, topic, peers in selected:
        gap = _gap(row, end)
        sources = []
        entries = timeline(row, morning, topic, _news_topic, doc["after"])
        sources.extend(src for entry in entries for src in entry["sources"])
        evidence = _financials(row, sources)
        tape = _tape(row, gap, morning)
        obs = row["premarket"]
        reading = "" if obs.get("minute") else _interpret(row, morning, gap, entries)
        paragraphs = [tape]
        benchmark = _benchmark_reading(row, doc["rows"])
        if benchmark:
            paragraphs.append(benchmark)
        related = _related(row, peers, sources)
        if related:
            paragraphs.append(related)
        before_timeline = len(paragraphs) if morning else 0
        paragraphs.extend(evidence)
        if reading and (morning or not benchmark):
            paragraphs.append(reading)
        scenario = row.get("scenario")
        outlook = []
        if scenario:
            notes = scenario["research_notes"][:1]
            if not notes and topic:
                notes = [ANGLES[topic][1]]
            outlook = [*notes, scenario["case"], scenario["counter"]]
        elif (gap and topic and doc["speculation"] and not morning
              and not any(m["status"] == "disputed" for m in row.get("research", []))
              and not _split_check(row, gap).get("events")):
            outlook = [ANGLES[topic][1]]
        stats, tendency = _comparison(row, record, end)
        stories.append(dict(symbol=row["symbol"], held=row["held"], topic=topic,
                            headline=_headline(row, topic, morning, gap), paragraphs=paragraphs,
                            timeline=entries, timeline_index=before_timeline,
                            outlook=outlook, history=stats, tendency=tendency,
                            conclusion=_conclusion(row, morning, gap),
                            sources=list({s["url"]: s for s in sources}.values())))
        if obs.get("minute"):
            _premarket_story(stories[-1], row, obs, doc["speculation"])
    notes = []
    if any(r["gaps"] for r in doc["rows"]):
        names = ", ".join(r["symbol"] for r in doc["rows"] if r["gaps"])
        notes.append(f"Opening gaps under review · {names}. Use --details for the price checks.")
    info = {}
    if "news" in doc["sources"]:
        covered = [r["symbol"] for r in doc["rows"] if r["news"]["coverage"] == "queried"]
        partial = [r["symbol"] for r in doc["rows"] if r["news"]["coverage"] == "partial"]
        info["coverage"] = (f"News run {doc['sources']['news']['run']} · Full query window for "
                            f"{len(covered)} of {len(doc['rows'])} selected symbols")
        if covered and len(covered) != len(doc["rows"]):
            info["coverage"] += " (" + ", ".join(covered) + ")"
        if partial:
            info["coverage"] += " · Partial query for " + ", ".join(partial)
        quoted = [e for story in stories for e in story["timeline"] if e["kind"] == "news"]
        summaries = sum(e["summary_used"] for e in quoted)
        if quoted:
            notes.append(f"Provider summaries available for {summaries} of {len(quoted)} featured news updates. "
                         "News times refer to the selected revision.")
        else:
            notes.append("No news updates were selected. Coverage may be incomplete.")
    if any(r.get("news", {}).get("withheld_count") for r in doc["rows"]):
        notes.append("Some ticker matches were withheld for review.")
    if any(r.get("sec", {}).get("timing") == "retrospective" for r in doc["rows"]):
        notes.append("SEC records were collected after the cutoff.")
    if not stories:
        notes.append("No comparable prices or new evidence to feature. Check the selected snapshot.")
    return dict(info, schema="aegis.newsletter.v1", market=_market(doc), stories=stories, notes=notes)
