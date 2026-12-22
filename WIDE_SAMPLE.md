# Wide sample test plan

**Status:** Step A passed on 22 December 2026. Step B is paused. Step C needs Rawiri's decision.
The Step A rules below were written before its result and have not changed. Any further change needs a new
experiment ID.

| Step | What | State |
| --- | --- | --- |
| A | Free long history, 1927-2025 | **Passed.** Run once, no variations |
| B | Our own historical test, 2017-25 | **Paused.** Fails the feasibility rule below |
| C | Forward paper test on today's stocks | Allowed by Step A. Rules not written |

## Question
Does ranking liquid US stocks by prior 12-month strength, skipping the latest month, beat holding
the same point-in-time list equally weighted, after costs?

## Why the question changed
The first draft re-tested the 20-session breakout. That repeats the design that keeps stalling:
five-day holds cost about 20 bp each (36 bp hedged) and use only the few stocks that signal.
`scripts/design_power.py` plants the same slow edge in generated markets and tries both designs:

| True edge of the ranking | Monthly ranking, 500 stocks | Breakout, 500 stocks | Breakout, 12 stocks |
| --- | --- | --- | --- |
| None | falsely found 2% | falsely found 0% | falsely found 0% |
| +1.0% a year | found 16% | found 0% | found 0% |
| +2.3% a year | found 45% | found 0% | found 0% |
| +8.8% a year | found 100% | found 0% | found 0% |

Edges are net of assumed costs, over nine years of 100 generated markets each. "Found" means t above 2.
This assumes a slow edge. It does not show that breakouts fail on a fast one.

## Rule for every study from now on
Run `feasibility.py` first with the expected range and blocks. If the smallest edge the test can
find is larger than the edge anyone honestly expects, do not run it. A parked result is not
sliced further.

## Why wider
Generated markets with shared style and sector factors, same rules, same years
(`range_coverage.run`, seed 7). Typical 95% range for falling shorts, in bp:

| Stocks | Hedged ± | Pick ± |
| ---: | ---: | ---: |
| 12 | 47 | 38 |
| 50 | 33 | 26 |
| 200 | 25 | 17 |
| 500 | 22 | 14 |

About 500 stocks cuts the range by a little over half. Beyond 200 the gain is small, because
stocks move together. More years are the only other lever.

**Falling markets stay hard.** The real 12-stock range was ±146 bp on nine blocks. Even with 500
stocks and more years, expect something near ±50 bp. Treat falling-market rows as descriptive.

## Data
- Adjusted and raw daily SIP bars, 4 January 2016 to 31 December 2025. New archive. The pinned
  pairs archive stays untouched.
- **Universe for year Y:** the 500 US common stocks with the highest median daily dollar volume
  over the last 60 sessions of Y−1, raw prices, close at least $5. No ETFs, funds or units.
  First year is 2017.
- Choose from every symbol that traded then, including names since delisted, renamed or acquired.
  Never start from a list of today's stocks.
- A stock that stops trading while held needs an explicit rule. Exit at its last available close
  and flag it. Report results with those events at −100% for longs as a stress case. Do not drop them.
- One symbol can belong to different companies over time. Record the `asof` choice and check it.

## Rules
- At each month's last close, rank by return from 252 to 21 sessions earlier. Hold the top 100,
  equally weighted, from the next open to the next month's change.
- Benchmark: all eligible stocks, equally weighted, same dates.
- Costs from 0.7.3 on actual turnover. Long only. 20-session blocks.
- 100 names measure the signal. A manual portfolio would hold fewer and be noisier.

## Tests
**Step A, free long history.** Kenneth French's data library has monthly returns for ten portfolios
sorted on momentum from January 1927. Use the value-weighted groups and the Fama/French market
return. Leave out all 2026 data.

- **Main measure:** top momentum group less the market, 1927-2025, 95% range from 12-month blocks.
- **Pass:** the full-period range is above zero **and** the average since 1994 is positive.
- **Description only:** since 2000, by decade, worst year, worst fall, and by market state. A month
  is falling when the market index is below its 10-month average and that average is lower than a
  month earlier, using the prior month-end. Rising is the reverse. Other months are mixed.
- Returns are before costs. Show the yearly cost that would remove the result, and the smallest
  edge the test could find.
- Run once. No variations afterwards.

This is widely published evidence. A pass supports the idea. It does not show that AEGIS can earn it.

**Step A result.** Percent a year, before all costs, from `long_history.py`:

| Measure | Result |
| --- | --- |
| Full period, 1927-2025 | +6.46%, 95% range +4.09% to +8.84%. **Above zero** |
| Average since 1994 | +3.45%. **Positive** |
| Smallest edge the full-period range alone could show, at about 80% power | 3.39% |
| Cost that removes the full-period average | 6.46% |
| Cost at which the pass mark is missed | 3.45% |

Description only: the ranges since 1994 (-0.78% to +7.68%) and since 2000 (-2.33% to +6.75%, average
+2.21%) both include zero. The edge has been smaller in recent decades, and smallest in falling
months (+1.41%). The worst year was 2021, 28.9 points behind the market.

**Step C, forward paper test.** Rank a list fixed on each date from stocks trading then, so later
survivors cannot leak in and no historical list is needed. Save the list, ranks, prices and
intended trades before each next open. It checks data, costs and process. It cannot prove an edge
of 1-2% a year in any useful time. Write its exact rules before the first ranking.

**Why Step B is paused.** In `scripts/design_power.py` a true edge of 2.3% a year gave a median t
of 1.9 over nine years. That implies a smallest reliable edge near 3.4% a year, in generated
markets that are calmer than real ones. The expected edge is 1-2%. By this plan's own rule it
should not run. The SEC stock-list pilot in [UNIVERSE_FEASIBILITY.md](UNIVERSE_FEASIBILITY.md) is
paused with it. Its design (Why wider, Data, Rules and the table below) is kept in case the expected edge or the data changes.

**Step B, our data, one primary test,** 2017-25, all market states pooled:

| Outcome | Condition | Action |
| --- | --- | --- |
| Pass | 95% range above zero, positive at doubled costs, positive in six of nine years and without the best year | Forward paper test |
| Reject | Upper end of the range below +1% a year | Retire it |
| Undecided | Anything else | Paper test at most, only if Step A supports it |

The result must also survive both treatments of delisted stocks. Breakouts, breakdowns, trend,
sector and size rows are descriptive.

**Expectation for Step B:** undecided. Published momentum effects shrink after publication, and an edge near
1-2% a year is hard to separate from luck in nine years.

## Held back
Daily bars from 1 January 2026 stay closed until one final rule is chosen. The April 2026
intraday reserve keeps its own protection and must be excluded when 2026 is opened.

**Open decision for Step C.** Ranking today's stocks needs prices from the past 12 months, which
includes 2026. Rawiri must approve using them as ranking inputs only, with no 2026 performance
calculated, before Step C starts.

## Build order
1. **Step A.** `long_history.py`, offline tests, one run. Done.
2. **Decide.** If it fails, retire momentum as the lead idea. If it passes, write Step C's rules.
3. **Step C.** Forward paper test.

The delisted-stock probe finished. All six names had complete history to their final date, but
Alpaca's inactive list cannot supply a historical universe. See [WIDE_PROBE.md](WIDE_PROBE.md).

If Step B is ever resumed, its identity rule needs revising first. Requiring zero unresolved names
blocks on companies such as CVS that simply had no failed trades. Unbroken trading under one ticker
should count as evidence, with outside identifiers needed for tickers that start, stop or have gaps.

## Data terms
Rawiri still needs to check which Alpaca terms apply to this account before raw bars are shared
with an AI tool. Share summaries until then.

## Known limits
Revised prices, assumed fills and borrow, long-only results still carry
market and sector exposure beyond the benchmark. Momentum can reverse sharply after a crash.
