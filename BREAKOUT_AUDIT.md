# Breakout and breakdown audit

**Verdict:** the engine does its arithmetic correctly and treats longs and shorts alike, with five
exceptions below. The strategy itself has not earned more work. Breakouts stay parked.

Corrected on 22 December 2026 after review: the 93% figure, the reward-to-risk rule, the F2 wording and
the 20 bp hurdle.

Generated prices only. No archive was opened, no past result was rerun, no rule changed and the
April 2026 reserve stays closed. Fixes below are proposals for review.

```sh
python -B -m unittest test_breakout_reconciliation
python -B scripts/breakout_math.py
```

The second command prints every generated number quoted here, in about 15 seconds.

## What was checked

A second engine was written from the README rules, with separate long and short code and exact
fractions. It matched production on 4,000 random paths and their mirror images, for the 30-minute
control and the uncapped first break: same decision, minutes, price, net R and doubled-cost R.
Fourteen faults planted in the production code were all caught.

| Area | Result |
| --- | --- |
| Break, entry, stop, target, 30-bar cap | Correct. The cap includes the entry bar |
| Long and short | Mirror images give the same decision and gross cents (exception: F1) |
| Gap through the stop | Fills at the worse open |
| Gap past the target | Earns the target only |
| Both exits in one minute | Unknown, unless the open already decided it |
| False breakout | Still entered at the next open, and can lose the full stop |
| Open past the level, at 09:30 or between minutes | Skipped |
| Missing minute, or daily and minute opens that differ | Unknown. The guarded replay stays separate |
| Early close, break in the last minute | Exits at the close. No entry |
| Costs | 4 bp full spread plus 3 bp slippage a side is 10 bp a round trip. Doubling is correct |
| Report totals | Each candidate counts once. Text matches JSON |
| Daily 20-session channel, swing retest levels | Mirror correctly |

**It does not invent an edge.** On random prices with no edge, the 30-minute control made
+1.1 ± 1.6 bp long and +0.4 ± 1.6 bp short before costs, and lost about 9 bp after them. When a
20 bp drift was planted after each break, it recovered 19.9 ± 1.1 bp.

## Discrepancies

Each has a small reproducer in `test_breakout_reconciliation.py`, class `Findings`.

| | Finding | Effect | Proposed fix |
| --- | --- | --- | --- |
| **F1** | Prices are rounded half up to a cent. A print of 53.005 over 53.00 counts as a long break. A print of 46.995 under 47.00 does not count as a short break | The two sides are treated differently. Frequency unknown, because snapshots only keep cents | Keep the provider's precision in new snapshots. Require a full cent beyond the level |
| **F2** | The modelled spread can be under one cent. At USD 7 it is 0.28 cents | Costs may be too low under USD 25. With a one-cent spread, a round trip at USD 7 costs about 20 bp, not 10 | Keep the 4 bp baseline. Add a separate one-cent spread stress, applied to each leg |
| **F3** | A break minute that also reaches the stop is unknown. The model enters a minute later, so either order means no entry | Overstates unknowns. No effect on returns | Count it as no entry |
| **F4** | The reversal test puts its stop one cent past the break bar. Risk can be one cent | In fair markets it lost 9 bp a trade but showed about -1.3R. Mean R is meaningless for this rule | Report bp first. Set a minimum stop distance |
| **F5** | EMA20 starts from the archive's first 20 closes. That average still has 37% weight on the first breadth session | The same day's SPY label can change with the archive's start date | Require 100 closes before using EMA20 |

F2 and F3 cannot rescue any past result. F2 only makes cheap stocks look worse, and F3 changes no
return. The effect of F1 and F5 on past results is unknown.

F2 is a stress case, not a measured cost. The SEC's [Rule 612](https://www.law.cornell.edu/cfr/text/17/242.612)
limits the steps used for quotes. It does not set the spread a trade really pays, which can be smaller
when an order fills inside the quote. Only recorded quotes and fills can settle that.

## Mathematical weaknesses

**1. The hold is too short for the cost.** Cost is fixed while ordinary movement grows with the square
root of time. For a stock moving 2.5% a day:

| Hold | Cost | Typical move | Cost / move |
| --- | ---: | ---: | ---: |
| 30 minutes | 10 bp | 69 bp | 0.144 |
| 1 session | 10 bp | 250 bp | 0.040 |
| 5 sessions, long | 20 bp | 559 bp | 0.035 |

To stay positive at doubled costs, the average move from the entry price to the exit price must beat
20 bp. That hurdle is twice the 10 bp baseline, so it rises if real costs are higher. A move that
happens before the next-minute entry does not count towards it.

**2. The levels do not create an edge.** The target is one range `w` past the level and the stop is one
range behind it. Entering `d` past the level gives reward `w - d` against risk `w + d`:

- Entered beyond the level (`d` above zero): reward is smaller than risk.
- Entered exactly at the level: they are equal.
- Entered back inside the range (`d` below zero): reward is larger than risk. For example, entering at
  99.92 with a level of 100.03, target of 100.53 and stop of 99.53 risks 0.39 to make 0.61.

In a fair market the target is hit `(w + d) / 2w` of the time, which exactly offsets the payoff in all
three cases. This assumes no time limit and exits filled exactly at the levels, with no overshoot. The
real rule has a 30-minute cap, so treat it as a guide. With a 150 bp range, costs add 3.3 points to the
hit rate needed.

**3. The levels rarely matter.** With a 1.5% range, 92% of generated trades left on the time cap. The
rule is close to "hold for 30 minutes after a break". Tuning stops and targets would mostly fit noise.

**4. False breakouts are normal.** Three different questions, all measured with no edge at all:

| Question | Trades counted | Result |
| --- | --- | ---: |
| Did the break minute close back on or inside the level? | All | 35% |
| Was price at or inside the level at some point in the next 30 minutes? | All, including those entered inside | 93% |
| Did price come back to the level while the trade was open? | Entered beyond it, with a known order of events. 61% of trades | 89% |

The second row is not a retest rate. It counts trades that were inside from the start, ignores exits
and can cover fewer than 30 minutes near the close. The third row is the retest rate. A minute that
opens at or inside the level counts as a retest, even if the target follows. If the target and the level
are both reached and the open does not settle the order, the trade is unknown and left out. None was here. Both are high by
chance, so counting false breakouts proves nothing, and "it came back to retest" is not a signal by
itself.

**5. The shortlist misses some breaks and mislabels others.** The premarket range stops at 08:59. A
break between 09:00 and 09:29 that reverses is still treated as a fresh first break. Breaks that jump
the level between minutes are skipped, although the next-minute entry needs no fill at the level. If
follow-through exists, it may be strongest in those skipped cases.

**6. Unknowns are not random.** The earlier audit found 38 of 89 tech candidates unknown against 12 of
70 others, mostly because Nasdaq opening prices differ. One late missing minute also hides a trade that
finished hours earlier. Unknown trades should be shown as a best and worst case, not only left out.

**7. There is no error range.** The intraday reports show sums and omissions only. Trades on one day
move together, so ranges must use dates, not trades.

## Indicators and filters

| Tool | Now | Weakness | Recommendation |
| --- | --- | --- | --- |
| **VWAP** | Estimated from minute bars since 09:30, through the break minute. Shadow filter only | When the break minute closes beyond the level, the break was on the right side of VWAP in over 99% of generated cases. It adds almost nothing to "close beyond the level" | Do not use as a breakout filter |
| **EMA20** | Swing scores, pullback level and the SPY label. Not used by the intraday breakout | F5 | Fix the warm-up. Do not add it to entries |
| **ATR14** | 21 sessions. Shadow stop cap only | 60% of its weight is a plain average of the oldest 14 days, so it reacts slowly and differs from chart values | Use 100 sessions. Use it to size and to scale ranges, not to predict |
| **Relative volume, same clock** | Median of five prior sessions | On ordinary days 95% of readings run from 0.33x to 3.08x. Twenty sessions only narrows this to 0.36x to 2.74x, as most of the noise is today's volume | Require a high reading, such as 3x or more, or drop it |
| **Volume close filter** | Break minute at least 1.5x the last five minutes | Volume falls after the open, so it passes more easily later in the day: 16% by chance at minute 5, 23% at minute 120 | Compare with the same minute on earlier days |
| **Liquidity** | Median turnover of USD 20M and USD 100,000 premarket | No quotes, no size at the entry minute, no market impact | Record the bid, ask and size at entry |
| **Market regime** | Three definitions: SMA20/EMA20, SMA200 slope, and Step A's 10 months | Same words, different meanings. No volatility state, and no SPY minutes to show the market at entry | Name them separately. Add SPY minutes before any new test |

**Shorts are easier on paper than in practice.** After a 10% fall from the prior close,
[Rule 201](https://www.law.cornell.edu/cfr/text/17/242.201) stops ordinary short sales at or below the
best bid for the rest of that day and the next. Breakdown candidates are the stocks most likely to
trigger it. The model has no check for this, for borrow or for trading halts.

## What would justify reopening

Past evidence does not. The falling-market breakdown failed its pass mark at +30 bp hedged
(-116 to +176) and -6 bp at doubled costs. That range could only reliably find an edge of about 202 bp.

One generated 30-minute trade varies by 68 bp. Assuming three trades a day that partly move together:

| Net edge | Trading days needed |
| ---: | ---: |
| 5 bp | about 780 (3 years) |
| 10 bp | about 195 |
| 20 bp | about 49 |

The 60 discovery days could reliably find 18 to 25 bp net. **The 20 reserve days could only find 31 to
43 bp, so opening the reserve would settle nothing.** Leave it closed.

Reopen only when all of these are true:

1. **A reason.** A written explanation of who trades late and why, that predicts an
   average move of more than 20 bp from entry to exit, before costs. A pattern in the inspected windows does not count.
2. **Measurement fixed.** F1 to F5 resolved, 09:00 to 09:29 included, and SPY minutes, bid, ask and size
   recorded at entry.
3. **Few unknowns.** At most 5% overall, with a similar share in every exchange and sector.
4. **Enough new data.** Dates never inspected, a stock list fixed on each date, and enough days by
   `feasibility.py` for the edge claimed. Spread over at least eight blocks and two calendar years.
5. **One rule, written first.** A new experiment ID and one primary measure in bp, averaged by date.

**Pass mark for that test:** the 95% range is above zero after costs, the average stays positive at
doubled costs and without the best stock and best month, and the worst case for unknowns is still
positive. Longs and shorts are judged separately.

If a new idea is wanted, a longer hold is the only change with arithmetic on its side: the same cost
is spread over a larger move. That would be a new hypothesis, not a repair of this one.

## Limits of this audit

- Generated markets are simpler than real ones: constant volatility, no jumps, no news and no spread.
  Volatility, range, volume shape and correlation are assumptions.
- The VWAP figure depends on where the day opens. When the break minute closed back inside, agreement
  was 66% to 100%.
- Matching two engines shows the code follows its rules. It does not show the fills could be had.
- The drift test spreads the move evenly over 30 minutes. A faster move would lose more to the
  next-minute entry.
