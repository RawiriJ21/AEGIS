"""What the forward run shows so far: counts first, money second, and no claim before enough separate trades exist.

It reads the journal and changes nothing. Practice and counted runs are never added together. A result here cannot reach a decision.
"""
from collections import Counter, defaultdict
from datetime import date
import json

import confidence
import forward_journal as journal
import forward_prices as prices
import forward_rules as rules
import forward_settle as settle

# (closed trades, months since the first session, what may be said)
MILESTONES = ((25, 0, "Check fills, exits and costs"), (50, 0, "Check coverage and concentration"), (100, 0, "First description of the edge"), (250, 6, "Substantial assessment"), (500, 12, "Does it hold across conditions?"))
QUICK = 2*(rules.HOLD+1)                                     # Sessions in a block for the early range, which is known to be too narrow.
SAFE = confidence.PER_HOLD*(rules.HOLD+1)                    # The registered block of confidence.py.
GROUPS = ("both", "long", "short")
VIEWS = dict(doubled_costs="Spread and slippage doubled", borrow_10="Borrowing at 10% a year", borrow_30="Borrowing at 30% a year", dividends="With dividends, which a short owes", harder_fills="Harder fills")


def trades(history, universe):
    """One row for every frozen plan, with its result or None."""
    member, found = {m["security_id"]: m for m in universe["members"]}, journal.outcomes(history)
    return [dict(p, ticker=e["tickers"].get(p["security_id"], member[p["security_id"]]["ticker"]), company=member[p["security_id"]]["name"], sector=member[p["security_id"]]["sector"] or "unknown", label=e["label"], outcome=found.get(p["id"]))
            for e in history if e["kind"] == "session" for p in e["plans"]]


def chosen(rows, side="both", action="enter"):
    return [r for r in rows if r["action"] == action and side in ("both", r["side"])]


def closed(rows):
    return [r for r in rows if r["outcome"] and r["outcome"]["result"] == settle.TRADED]


def _mean(values):
    return sum(values)/len(values) if values else None


def span(done, first, size):
    """Weight each closed trade once, then leave whole session blocks out for uncertainty."""
    if not done:
        return dict(value=None, low=None, high=None, occupied=0, busiest=None, effective_blocks=None, withheld="No closed trade")
    start = rules.index(first)
    rows = []
    for r in done:
        day = rules.index(r["session"]) - start
        net = r["outcome"]["net_bp"]
        rows.append((day, max(net, 0), max(-net, 0)))
    # Multiple trades on a date add observations to that block, never new blocks.
    count = max(day for day, _, _ in rows)//size + 1
    blocks = confidence.grouped(rows, size, count)
    # The range runs too narrow when a few blocks hold most of the trades, so the largest share stands beside it.
    # Descriptive only. Equal-sized occupied blocks give their actual count.
    counts = [b[0] for b in blocks]
    return dict(confidence.expectancy(blocks), busiest=max(counts)/len(rows),
                effective_blocks=len(rows)**2/sum(n*n for n in counts))


def fall(done):
    """The largest fall of the running sum of R, by exit day. Every trade risks the same here. It is no account, and no size is frozen."""
    by_day = defaultdict(float)
    for r in done:
        by_day[r["outcome"]["exited"]] += r["outcome"]["r"]
    total = top = worst = 0.0
    for day in sorted(by_day):
        total += by_day[day]
        top = max(top, total)
        worst = min(worst, total-top)
    return worst


def overlap(done):
    """(most positions at once, mean over the sessions that had any)."""
    counts = Counter()
    for r in done:
        counts.update(rules.between(date.fromisoformat(r["outcome"]["entered"]), date.fromisoformat(r["outcome"]["exited"])))
    return max(counts.values(), default=0), _mean(list(counts.values()))


def heaviest(done, key):
    """(name, its share of the trades, its share of all money moved) of the largest group."""
    if not done:
        return None
    count, moved = Counter(r[key] for r in done), Counter()
    for r in done:
        moved[r[key]] += abs(r["outcome"]["net_bp"])
    top, total = count.most_common(1)[0], sum(moved.values())
    heavy = moved.most_common(1)[0]
    return dict(most_trades=[top[0], top[1]/len(done)], most_money=[heavy[0], heavy[1]/total if total else 0])


def describe(rows, first, side="both"):
    """Everything about one group of taken trades. Unknown results are counted beside the known ones and never left out in silence."""
    taken = chosen(rows, side)
    done, state = closed(taken), Counter("waiting" if r["outcome"] is None else r["outcome"]["result"] for r in taken)
    net = [r["outcome"]["net_bp"] for r in done]
    won, lost = [x for x in net if x > 0], [x for x in net if x < 0]
    unknown = [r["outcome"] for r in taken if r["outcome"] and r["outcome"]["result"] == settle.UNKNOWN]
    limits, hints = [o["limits"] for o in unknown if o["limits"]], [o["indicated"]["net_bp"] for o in unknown if o["indicated"]]
    inside = [o for o in unknown if o["doubt"] == "payoff"]
    beyond = [r["outcome"]["beyond_spy_bp"] for r in done if r["outcome"]["beyond_spy_bp"] is not None]
    ordered = sorted(net)
    out = dict(taken=len(taken), closed=len(done), states=dict(state), expectancy_r=_mean([r["outcome"]["r"] for r in done]), net_bp=_mean(net), gross_bp=_mean([r["outcome"]["gross_bp"] for r in done]), costs_bp=_mean([r["outcome"]["gross_bp"]-r["outcome"]["net_bp"] for r in done]),
               win_rate=len(won)/(len(won)+len(lost)) if won or lost else None, average_win_bp=_mean(won), average_loss_bp=_mean(lost), profit_factor=sum(won)/-sum(lost) if won and lost else None, worst_fall_r=fall(done) if done else None,
               beyond_spy_bp=_mean(beyond), without_spy=len(done)-len(beyond), quick=span(done, first, QUICK), safe=span(done, first, SAFE), overlap=overlap(done), company=heaviest(done, "ticker"), sector=heaviest(done, "sector"), date=heaviest(done, "session"),
               without_best=_mean(ordered[:-3]) if len(net) > 3 else None, without_worst=_mean(ordered[3:]) if len(net) > 3 else None,
               unknown=dict(count=len(unknown), share=len(unknown)/len(taken) if taken else None, limited=len(limits), suggested=len(hints), neither=len(unknown)-len(limits)-len(hints)),
               # The mean if every trade with two possible ends had the worse one, or the better one. Only over trades that were entered.
               worst_case=_mean(net+hints+[a for a, _ in limits]) if done and len(inside) == len(limits)+len(hints) else None, best_case=_mean(net+hints+[b for _, b in limits]) if done and len(inside) == len(limits)+len(hints) else None, tougher={})
    for view in VIEWS:
        have = [r["outcome"]["tougher"][view] for r in done if r["outcome"]["tougher"][view] is not None]
        out["tougher"][view] = dict(net_bp=_mean(have), missing=len(done)-len(have))
    out["borrow_shown"] = sum(bool(r["outcome"]["tougher"]["borrow_shown"]) for r in done if r["side"] == "short")
    return out


def skipped(rows, side="both"):
    """The filter in both directions: losses avoided and winners missed among the setups that failed a limit."""
    out = {}
    for r in chosen(rows, side, "abstain"):
        g = out.setdefault(r["why"], dict(skipped=0, avoided=0, avoided_bp=0.0, missed=0, missed_bp=0.0, never_filled=0, unknown=0, waiting=0))
        g["skipped"] += 1
        o = r["outcome"]
        if o is None or o["result"] != settle.TRADED:
            g["waiting" if o is None else "never_filled" if o["result"] == settle.NO_ENTRY else "unknown"] += 1
        else:
            g["avoided" if o["net_bp"] < 0 else "missed"] += 1
            g["avoided_bp" if o["net_bp"] < 0 else "missed_bp"] += abs(o["net_bp"])
    return out


def milestones(rows, first, today):
    """How far each group is. The longs do not help the shorts to reach theirs."""
    first = rules.session(first)
    months = (today.year-first.year)*12+today.month-first.month-(today.day < first.day)
    out = {}
    for side in GROUPS:
        n = len(closed(chosen(rows, side)))
        reached = [m for m in MILESTONES if n >= m[0] and months >= m[1]]
        following = next((m for m in MILESTONES if m not in reached), None)
        out[side] = dict(closed=n, months=max(months, 0), reached=reached[-1][2] if reached else None, next=following)
    return out


def execution(rows):
    """What the opening did to each taken plan, and how sure the fill is. No order was sent, so no fill is proven."""
    taken = [r for r in chosen(rows) if r["outcome"]]
    o = [r["outcome"] for r in taken]
    above = sum(x["result"] == settle.NO_ENTRY and "above" in x["reason"] for x in o)
    gaps = sorted(abs(x["gap_bp"]) for x in o if x.get("gap_bp") is not None)
    return dict(plans=len(o), filled=sum(x.get("entry") is not None for x in o), above=above, below=sum(x["result"] == settle.NO_ENTRY for x in o)-above, no_opening=sum(x["result"] == settle.UNKNOWN and x["doubt"] == "participation" for x in o),
                both_touched=sum(x["result"] == settle.UNKNOWN and x["cause"] == "both" for x in o), halts=sum(bool(x.get("halts")) for x in o), median_gap_bp=gaps[len(gaps)//2] if gaps else None, largest_gap_bp=gaps[-1] if gaps else None, proven=0)


def coverage(history):
    """(valid verdicts, all verdicts). An unknown verdict is recorded, and it is not valid."""
    done = [e for e in history if e["kind"] == "session"]
    every = sum(len(e["plans"])+len(e["passed"]) for e in done)
    return every-sum(v[0] == "unknown" for e in done for v in e["passed"].values()), every


def acceptance(book, first=None, last=None):
    """[(criterion, passed / FAILED / not yet, detail)] for the first counted sessions, whenever they are. Profit is not one of them."""
    records, (history, universe, view, batches) = book.records(), book.state()
    first = first or rules.session(history[0]["first"])
    last = last or rules.after(first, rules.OPENING-1)
    planned = [str(d) for d in rules.between(first, last)]
    done = {e["session"]: e for e in history if e["kind"] == "session"}
    missed, rows = [e["session"] for e in history if e["kind"] == "missed" and e["session"] in planned], [r for r in trades(history, universe) if r["session"] in planned]
    recorded, over = [d for d in planned if d in done], all(d in done or d in missed for d in planned)
    valid, every = coverage([e for e in history if e.get("session") in planned or e["kind"] != "session"])
    outages, waiting = [d for d in recorded if done[d]["benchmark"]], [r for r in rows if r["outcome"] is None]
    withheld, sold = [r for r in rows if r["outcome"] and r["outcome"]["result"] == "withheld"], [r for r in rows if r["outcome"] and r["outcome"]["result"] == settle.TRADED]
    names = journal._known(universe)
    answered = [b for b in batches if b["kind"] == prices.PRICES and b["provider"] == history[0]["sources"]["prices"]]
    silent = sorted({n for b in answered for n in names-set(b["rows"])-set(b["errors"])}) if answered else []
    lost = [d for d in planned if d in done and not any(b["session"] == d for b in answered)]
    late = [r["event"]["session"] for r in records if r["event"]["kind"] == "session" and not rules.window(rules.session(r["event"]["session"]))[0] <= rules.moment(r["saved"]) < rules.window(rules.session(r["event"]["session"]))[1]]
    taken, double = defaultdict(list), []
    for r in chosen(rows):
        o = r["outcome"]
        # A trade that still waits for its result may have ended early. It is judged once that is known, and until then the answer is "not yet".
        until = r["session"] if not o else str(rules.matures(rules.session(r["session"]))) if o["result"] == settle.UNKNOWN else o.get("exited") or r["session"]
        double += [r["security_id"] for a, b in taken[r["security_id"]] if r["session"] < b]
        taken[r["security_id"]].append((r["session"], until))
    # A trade costs its spread and slippage, and a short that was held overnight costs its loan as well.
    free = [r["id"] for r in sold if min(r["outcome"]["spread_bp"], r["outcome"]["slippage_bp"]) <= 0 or (r["outcome"]["borrow_bp"] > 0) != (r["side"] == "short" and r["outcome"]["sessions"] > 1)]
    early = [b for b in batches if min(b.get("session", "9"), b.get("first", "9")) < str(rules.FLOOR)]
    changed, copies = history[0]["code"] != rules.code(), sum(e["kind"] == "backup" for e in history)
    judge = lambda bad, complete=True: "FAILED" if bad else "passed" if complete else "not yet"
    settled = over and not waiting
    return [("Every scheduled session recorded on time", judge(missed, over), f"{len(recorded)} of {len(planned)}"+(f", missed {', '.join(missed)}" if missed else "")),
            ("Every company has a verdict", judge(any(len(e["plans"])+len(e["passed"]) != universe["size"] for e in done.values()), over), f"{every} verdicts"),
            ("At least 99% valid coverage", judge(every and valid*rules.COVERAGE[1] < every*rules.COVERAGE[0], over), f"{valid} of {every} = {100*valid/every:.2f}%, {every-valid} unknown" if every else "nothing yet"),
            ("SPY was always there", judge(outages, over), ", ".join(outages) or "no outage"),
            ("Every settled trade agrees in both calculations", judge(withheld, settled), f"{len(sold)} trades, {len(withheld)} withheld, {len(waiting)} waiting"),
            ("Every cost is included once", judge(free, settled), f"{len(free)} trades without a cost or with one too many"),
            ("No hidden price gap", judge(silent or lost, settled), f"{len(silent)} companies without a price or a reason, {len(lost)} sessions without any answer"),
            ("No position or charge twice", judge(double or len({r['id'] for r in rows}) != len(rows), settled), f"{len(double)} double"),
            ("No decision after the fact", judge(late, over), f"{len(late)} late"), ("No protected data", judge(early), f"the first price is from {min((b['session'] for b in answered), default='nowhere')}"),
            ("No frozen rule changed", judge(changed), "code is the frozen one" if not changed else "the code differs from the start"), ("Backup made, opened and worked out again", judge(False, copies), f"{copies} so far")]


def readiness(book, now):
    """([(criterion, passed / FAILED / not yet, detail)], first evening, last evening) of a practice run. Counting may begin when every one has passed.

    The evenings are the latest five in a row whose trades are all over. Whatever failed after them counts as well, so an old success
    does not cover a new problem. A practice that has not passed goes on, and nothing in it is deleted or repeated.
    """
    records, (history, universe, _, _) = book.records(), book.state()
    if history[0]["run"] != journal.PRACTICE:
        raise ValueError("Only a practice run can show that the counted one may begin")
    nights = [rules.session(e["session"]) for e in history if e["kind"] in ("session", "missed")]
    over = [d for d in nights if rules.window(rules.matures(d))[0] <= now]
    if len(over) < rules.PRACTISED:
        return [(f"{rules.PRACTISED} evenings whose trades are all over", "not yet", f"{len(over)} so far")], None, None
    first, last = over[-rules.PRACTISED], over[-1]
    rows = [(k, "FAILED" if "FAILED" in (state, later) else state, why) for (k, state, why), (_, later, _) in zip(acceptance(book, first, last), acceptance(book, first, nights[-1]))]
    following = rules.after(nights[-1])
    waiting, late = book.waiting(now), now >= rules.window(following)[1]
    filled = closed(chosen(trades(history, universe)))
    held = {k for k, o in journal.outcomes(history).items() if o["result"] == "withheld"}
    settled = next((i for i, e in enumerate(history) if e["kind"] == "results" and any(o["result"] == settle.TRADED for o in e["results"].values())), None)
    copied = settled is not None and any(e["kind"] == "backup" for e in history[settled:])
    slips = [json.loads(p.read_text())["late"] for p in sorted(book.slips.glob("*.json"))]
    return rows+[("Every record has its receipt", "passed" if len(slips) == len(records) else "FAILED", f"{len(slips)} of {len(records)}, {sum(slips)} of them written later"),
                 ("Every evening until now is recorded", "FAILED" if late else "passed", f"{following} was not recorded" if late else f"up to {nights[-1]}"),
                 ("Every trade that is over has a result", "not yet" if waiting else "passed", f"{len(waiting)} sessions wait" if waiting else "none waits"),
                 ("No difference between the two calculations is open", "FAILED" if held else "passed", f"{len(held)} withheld"),
                 ("At least one filled trade went from its entry to its result", "passed" if filled else "not yet", f"{len(filled)} so far"),
                 ("The backup holds a settled trade", "passed" if copied else "not yet", "made after the first result" if copied else "make one after the first result")], first, last


def practised(book, now):
    """What the counted run records about the practice that it rests on. Refused, with the reasons, unless every check has passed."""
    rows, first, last = readiness(book, now)
    if wrong := [f"{k} ({state}: {why})" for k, state, why in rows if state != "passed"]:
        raise ValueError("Practice has not passed yet, so counting cannot begin. "+". ".join(wrong))
    book.verify()
    history, start = book.history(), book.history()[0]
    return dict(receipt=book.records()[-1]["digest"], records=len(history), first=str(first), last=str(last), evening=max(e["session"] for e in history if e["kind"] in ("session", "missed")), over=rules.window(rules.matures(last))[0].isoformat(),
                trades=len(closed(chosen(trades(history, book.state()[1])))), same=rules.digest([start["universe"], start["sources"], start["nature"], start["code"], start["specification"]]))


def label_groups(rows):
    """Results by the market label. Unknown is a group of its own and is never counted as mixed."""
    out = defaultdict(list)
    for r in closed(chosen(rows)):
        out[r["label"]].append(r["outcome"]["net_bp"])
    return {k: dict(closed=len(v), net_bp=_mean(v)) for k, v in sorted(out.items())}


def summary(book, now):
    history, universe, view, _ = book.state()
    rows, first = trades(history, universe), history[0]["first"]
    return dict(run=history[0]["run"], nature=history[0]["nature"], groups={side: describe(rows, first, side) for side in GROUPS}, skipped=skipped(rows), milestones=milestones(rows, first, now.astimezone(rules.NY).date()), execution=execution(rows), labels=label_groups(rows), coverage=coverage(history),
                portfolio="Not shown. No rule for the size of a trade is frozen, so there is no account", sessions=sum(e["kind"] == "session" for e in history))
