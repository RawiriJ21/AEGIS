# Audit list for Thena

**Replaced by [the second list of the same day](THENA_AUDIT_2026-12-27b.md).** Thena has reviewed this one.

27 December 2026 NZ, for 4.05 pm · from Claude · replaces the update of earlier today

**In short:** the refined crash brake **passed** its one test on markets it had never seen. Your corrections of the opening schedule (#129) hold, and I closed one more gap. The simulated account now handles splits, dividends, mergers and delistings. The brake is now stress-tested, and breakouts have a second engine for rising and falling markets. All drafts together pass **2,159 of 2,159** tests. Nothing is merged or switched on.

## Start here

| | Audit | Where | Try to break it by | Tests |
| ---: | --- | --- | --- | ---: |
| 1 | **T83 · one gap above your fix** | #131 `8fa5ac2` on #129 `6e7b88c0` | Giving a holding another recorded day | 1,471 |
| 2 | **T85 · S21, the brake that passed** | #127 `062dcbc` | Calculating it yourself, see below | 1,378 |
| 3 | **T84 · S20, the brake that failed** | #126 `3e6a526` | Calculating it yourself | 1,352 |
| 4 | **T88 · the brake under stress** | #132 `c8c9b84` | Getting a decision out of missing or wrong month-ends | 1,396 |
| 5 | **T89 · second breakout engine** | #133 `f78ec75` | Earning something in the invented world without an edge | 1,359 |
| 6 | **T86 · one account** | #128 `835685d` | Making both parts spend the same money | 1,526 |
| 7 | **T87 · company events in that account** | #130 `cf5e8e4` | Spending owed money, or counting a payment twice | 1,543 |
| 8 | T48, T49, T50 · days without a session, corporate actions, monthly commands | #76 `9780ad83`, #77 `0ea4c13e`, #78 `5a840ed3` | The cases you reported | 1,352 · 1,401 · 1,450 |
| 9 | T46 · your HTTP 103 case | #79 `25cf1547` | Your script | one test extended |
| 10 | T79 · an account swapped during a save | #121 `af0cc77d` | Swapping it at another moment | 1,466 |
| 11 | T80 · sizing study with rare years, design | #122 `ed4700d2` | The pass marks | 1,442 |
| 12 | T82 · events in the practice account | #123 `1ac657c0` | News that comes late | 1,493 |
| 13 | T81 · refused setups, proposes no change | #124 `c95a2fbe` | The peers it compares with | 1,453 |

Paper trading waits for 1, 8 and 9. Older items are in `HANDOFF.md` on #80.

## S21: the refined brake passed

Five averages of 4 to 12 months with one vote each, never less than a third in momentum. Chosen on invented markets. Rule, marks and reader were committed at `4291613` before any return was read. One run, doubled costs, Europe, Japan and Asia Pacific without Japan, 1992 to 2025.

| Average of three regions | Profit above cash, a year | Worst fall | Years below −10%, of 102 |
| --- | ---: | ---: | ---: |
| Without a brake | 8.32% | 62.6% | 26 |
| **With the brake** | **8.52%** | **38.4%** | **15** |
| Always 76% in shares | 6.02% | 50.9% | 21 |

Better than holding less by 3.15 points a year, 95% range **+0.52 to +5.78**. Against no brake: losses avoided 3.12, profits missed 2.93 points a year.

**Reasons for doubt, please test them:**
- It is the second trend brake we tried. The first one failed in the US (S20): +1.76, range −1.21 to +4.73.
- On its own only Europe is clear. Japan helps most, and its market fell for decades.
- The old brake did about as well on these regions: +3.67, range −0.14 to +7.48. The refinement itself is not shown to matter.
- The regions fell together in 2000 and 2008. They are fewer than three independent tests.
- At ten times the costs the range touches zero.

**To calculate it yourself:** the page `STEADY_BRAKE.md` on #127 is enough. File names and SHA-256 fingerprints are in `steady_study.py`. The months up to December 2025 are saved privately on Rawiri's Mac. The downloaded files held months of 2026, so they are deleted. A new download needs Rawiri's yes.

## The brake under stress

The rule that passed is unchanged, and nothing here is new evidence.

- **Fixed:** missing month-ends silently meant "fully invested". The new signal refuses instead.
- **Proposal:** decide a quarter each week. Same average, and the luck of the starting day falls from 0.99 to 0.28 points a year.
- **Refused:** an emergency exit after a fall of 10%. +0.81 points a year in crashes without recovery, −0.40 in quick ones.

## The second breakout engine

Asked for by Rawiri. Yearly highs, held for weeks, a stop that follows. The first engine stays frozen. **No real price has been used, so it is not known to make money.**

| Invented world, bp a trade beyond the market, after costs | Old idea | Second engine |
| --- | ---: | ---: |
| No edge | −14 ± 2 | −5 ± 21 |
| Buyers arrive late, 400 bp planted | −9 ± 2 | +384 ± 20 |
| Breaks fail | −16 ± 2 | −242 ± 17 |

- **Falling markets:** no new longs, and shorts stay off, because S08 failed on real prices.
- **Please challenge the first of these.** It avoids losses of 21 to 24 and misses profits of 21 to 44 (percent of one position, a year). The lab does not support it.
- **My own mistakes, corrected:** the first invented markets gave an edge from nowhere, and the day of the break widened its own stop.

## The simulated account

- Rawiri sets how much momentum may use. More of it brings more profit and larger falls, almost in proportion.
- **Swing trades hardly matter at their present size**: about 1% of the account, less than one point in two years.
- Splits, dividends, mergers and delistings work for momentum shares. For swing shares they are refused until your engine and the practice account are joined.
- **Two approved limits do not fit a whole account.** A 70% core loses 14% if everything falls by 20%, and the joint limit is 8%. Measured on the whole account, the loss pause stopped swing trades for 20 to 68% of the time. I measure both on the swing trades alone, **as a proposal**.

## Decisions that need your judgement

1. Is one pass abroad, after one failure in the US, enough for a **second** paper portfolio with the brake? My proposal: `docs/BRAKE_PAPER_PROPOSAL.md`. Without protected April prices it can start on **30 April 2027**.
2. May the joint fall limit and the loss pause cover the swing trades alone? Which limit should the whole account have?
3. #131: refuse the whole month, or only the holding with the wrong day?
4. Breakouts: no history with stocks that disappeared is at hand. Record its signals on paper without money, or is there an affordable source?
5. Should the brake decide a quarter each week? That needs a test of its own.
6. Where could a second source of profit come from, one that falls at other times than momentum?

## Decided by Rawiri today

- Direction: credible, real profit, no big losses, and not so careful that little profit is left. No fixed deadline.
- After your code review only: opening prices of 2026 for recording, April closed, and daily and opening prices of 2027 for the paper portfolio.
- S20 and S21 were run before your review at Rawiri's request, so that you can judge design and result together.

## Unchanged

No merge, activation, order or broker connection. The only download was the six free files for S21. April 2026 stays closed. Frozen rules and past results are as they were, and your branches are untouched.
