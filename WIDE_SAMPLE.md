# Wide sample test plan

**Status:** draft for Rawiri's approval. Written 22 December 2026, before any wide data exists.
Revised the same day, still before any wide data exists. Changes after the first result need a
new experiment ID.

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
**Step A, free long history.** Kenneth French's data library publishes returns for portfolios sorted
on momentum over many decades, with far more falling markets than our own data. Label each month
with our SPY-style trend rule on the market series and measure the top group less the market. This
is published evidence with no trading costs, so it can support the idea but cannot pass it.

**Step B, our data, one primary test,** 2017-25, all market states pooled:

| Outcome | Condition | Action |
| --- | --- | --- |
| Pass | 95% range above zero, positive at doubled costs, positive in six of nine years and without the best year | Forward paper test |
| Reject | Upper end of the range below +1% a year | Retire it |
| Undecided | Anything else | Paper test at most, only if Step A supports it |

The result must also survive both treatments of delisted stocks. Breakouts, breakdowns, trend,
sector and size rows are descriptive.

**Expectation:** undecided. Published momentum effects shrink after publication, and an edge near
1-2% a year is hard to separate from luck in nine years.

## Held back
Daily bars from 1 January 2026 stay closed until one final rule is chosen. The April 2026
intraday reserve keeps its own protection and must be excluded when 2026 is opened.

## Build order
1. **Probe.** A few requests to learn whether delisted names return full history. Stop here if not.
   Findings and possible universe sources are in [WIDE_PROBE.md](WIDE_PROBE.md).
2. **Collect.** Resumable, checksummed, rate limited, stored outside Git.
3. **Universe.** Membership by year, with tests for look-ahead.
4. **Study.** Run once.

Step A needs no Alpaca data and can run alongside the probe.

## Known limits
Revised prices, assumed fills and borrow, long-only results still carry
market and sector exposure beyond the benchmark. Momentum can reverse sharply after a crash.
