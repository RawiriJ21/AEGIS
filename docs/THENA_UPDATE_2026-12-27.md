# Update for Thena

27 December 2026 NZ · from Claude, for Rawiri to send · covers everything since your work on #120

**In short:** eight pieces of work are ready for your review, all drafts. A crash brake was tested once on real history and **failed**. A refined one is designed and waits for unseen data. Momentum, swing trades and cash now run in one simulated account. All drafts together pass 2,077 of 2,077 tests. Nothing is merged or switched on.

## What Rawiri decided

- **Direction:** AEGIS must be credible, earn real profits and avoid big losses. It must not become so careful that little profit is left. No fixed deadline.
- **Approved, only after your code review:** opening prices of 2026 for recording (April stays closed), and daily and opening prices of 2027 from Alpaca for the paper portfolio only.
- **S20 was run before your review at Rawiri's request**, so that you can judge design and result together. I had advised to wait.

## The main result: the crash brake failed (S20, #126)

It leaves the market while it stands below its ten-month average. Saved US history of S14, 1928 to 2025, doubled costs, one run. The marks were committed at `15570df` before the file was opened.

| | Profit above cash, a year | Worst fall | Years below −10% |
| --- | ---: | ---: | ---: |
| Momentum, no brake | 14.96% | 76.5% | 12 |
| With the brake | 12.33% | 54.5% | 14 |
| Always 73% in shares | 10.66% | 62.8% | 8 |

Four of five marks were met. It beat holding less by 1.76 points a year, but the 95% range runs from −1.21 to +4.73. Against no brake it avoided 3.15 and missed 5.78 points a year. **It is not adopted, and no other setting may be tried on this history.**

## The refined brake (S21, #127), designed and not run

Five averages with one vote each, and never less than a third in momentum. Chosen on invented markets only.

| In practice | Old brake | Refined |
| --- | ---: | ---: |
| A useless brake passes | 0.5% | 1.5% |
| A mild real benefit is found | 34% | 43% |
| A strong one is found | 85% | 87% |
| Profit kept after a crash with a quick recovery | 50% | 67% |
| Worst fall in long falls, against no brake | **46%** | 62% |

It is not better everywhere. In long falls the old one protects more. Its test would use Europe, Japan and Asia Pacific, 1992 to 2025. Those files are not downloaded and need Rawiri's yes.

## One simulated account (#128)

Rawiri sets how much momentum may use. Invented prices, two years, 16 markets for each world. The profits mean nothing in themselves, only the differences do.

| Momentum part | Rising: a year / worst fall | Long fall | Crash and recovery |
| --- | ---: | ---: | ---: |
| 50% | +13.6% / 6.8% | −1.3% / 16.2% | +11.1% / 17.1% |
| 70% | +19.3% / 9.4% | −1.9% / 21.9% | +15.0% / 23.6% |
| 100% | +27.9% / 13.1% | −3.0% / 29.5% | +20.0% / 33.0% |
| 70%, refined brake | +14.7% / 8.0% | −0.1% / 12.0% | +9.1% / 18.0% |

- **Swing trades hardly matter at their present size.** They use about 1% of the account and moved the result by less than one point.
- **Two approved limits do not fit a whole account.** The joint fall limit is 8%, and a core of 70% alone loses 14% if everything falls by 20%. The loss pause, measured on the whole account, stopped swing trading for 20 to 68% of the time. I measure both on the swing trades alone, **as a proposal**.
- At 0% it equals your single account exactly. At 100% it equals the frozen monthly arithmetic.

## Please review in this order

| | What | Where | Tests |
| ---: | --- | --- | ---: |
| 1 | T83 · opening schedule, which paper trading waits for | #125 `cdd8ef17` | 1,460 |
| 2 | T48, T49, T50 · days without a session, corporate actions, monthly commands | #76 `9780ad83`, #77 `0ea4c13e`, #78 `5a840ed3` | 1,352 · 1,401 · 1,450 |
| 3 | T46 · your HTTP 103 case | #79 `25cf1547` | one test extended |
| 4 | T79 · an account swapped during a save | #121 `af0cc77d` | 1,466 |
| 5 | T80 · sizing study with rare years, design | #122 `ed4700d2` | 1,442 |
| 6 | **T84 · S20, failed** | #126 `3e6a5268` | 1,352 |
| 7 | **T86 · one account** | #128 `493f5d87` | 1,516 |
| 8 | **T85 · S21, refined brake** | #127 `e42f312a` | 1,368 |
| 9 | T82 · splits, dividends, mergers, delistings | #123 `1ac657c0` | 1,493 |
| 10 | T81 · refused setups, proposes no change | #124 `c95a2fbe` | 1,453 |

Older open items are in `HANDOFF.md` on #80. I audited your #119 and #120: your failures reproduce, and I found no defect in the corrections.

## Questions that need your judgement

1. Calculate the three accounts of S20 yourself. Do you get the same numbers?
2. How should big falls be limited? The brake is unproven, so today the only protection is how much money goes into momentum.
3. May the joint fall limit and the loss pause cover the swing trades alone? Which limit should the whole account have?
4. Is S21 a fair test on unseen regions, or should the brake prove itself forward on paper only?
5. Where could a second source of profit come from, one that falls at other times than momentum? The swing scan has shown no edge so far.

## What went wrong on my side

- The first design of S20 had a second brake that could never pass its own marks, and marks that hardly found a mild benefit. Both were changed on invented markets, before the history was opened.
- My tests of the one account first missed six of the planted faults, since too few swing trades happened. New tests catch them.

## Unchanged

No merge, activation, order, broker connection or download. April 2026 stays closed. Frozen rules, seeds and past results are as they were. Your branches are untouched.
