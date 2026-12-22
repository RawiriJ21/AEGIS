# Wide sample test plan

**Status:** draft for Rawiri's approval. Written 22 December 2026, before any wide data exists.
Changes after the first result need a new experiment ID.

## Question
Do daily 20-session breakouts and breakdowns pick stocks better than a point-in-time list of
liquid US stocks, after paying to trade them? The 12-stock study cannot tell.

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

## Rules, unchanged from 0.7.3
20-session channel, next open, five sessions, one position per name, same costs, 20-session blocks.

## Tests
Two primary tests, all market states pooled, 2017–25, excluding the 12 stocks already studied.

1. Long breakouts
2. Short breakdowns

Each passes only if **all** hold:
- Hedged and Pick ranges are both above zero, at 97.5% each because there are two tests
- Hedged is above zero at doubled costs
- Hedged is positive in at least six of nine years, and still positive without its best year
- The result does not depend on how delisted stocks are treated

Trend, year, sector and size rows are descriptive.

**Expectation:** neither passes. Hedged breakout longs in rising markets were −7 bp on 12 stocks.
If both fail, retire this breakout family as a standalone signal rather than tuning it.

## Held back
Daily bars from 1 January 2026 stay closed until one final rule is chosen. The April 2026
intraday reserve keeps its own protection and must be excluded when 2026 is opened.

## Build order
1. **Probe.** A few requests to learn whether delisted names return full history. Stop here if not.
2. **Collect.** Resumable, checksummed, rate limited, stored outside Git.
3. **Universe.** Membership by year, with tests for look-ahead.
4. **Study.** Run once.

## Known limits
Revised prices, assumed fills and borrow, equal-dollar hedge rather than beta matched. Hard-to-borrow
stocks may cost far more than 3% to short.
