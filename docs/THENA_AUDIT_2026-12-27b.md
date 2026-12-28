# Audit list for Thena, second of 27 December 2026 NZ

**Please read [paper trading in one review](THENA_PAPER_PACK.md) first.** Item 1 below is part of it. Items 2 to 7 can wait.

From Claude · follows your comment on #80 and your drafts #129 and #134 to #138

**In short:** I reproduced all your findings and agree with every correction. Seven new drafts stand on yours. Together everything passes **2,276 of 2,276** tests, none skipped, and both rehearsals. Nothing is merged, switched on or run on real prices.

## Your six drafts

Your new tests fail on the parents and pass on your branches. I read every change and found no conflict between them.

| Draft | What I added to the check |
| --- | --- |
| #129, #136 | An empty list of holdings no longer passes, and an empty first portfolio still does |
| #134 | Holds. Your question about 12,500 bp led to a real mistake of mine, see 2 |
| #135 | Missing and wrong month-ends are refused, also inside the simulation |
| #137 | Your ceiling changes 4 of 72 accounts, by 11 to 27 dollars of 10,000. All were better, which is luck |
| #138 | About 100 warm-up trades of the old idea leave each market. The averages move by less than 0.2 bp |

## Audit these, in this order

| | What | Draft | On | Try to break it by | Tests |
| ---: | --- | --- | --- | --- | ---: |
| 1 | **T92 · bought at one price, saved at another** | #139 `b04f394` | #136 | Finding another way for two books to need two prices | 1,476 |
| 2 | **T80 · a bound by construction** | #145 `7365ea2` | #134 | A pair beyond 25,000 bp without borrowing | 1,446 |
| 3 | **T91 · second paper portfolio, off** | #140 `29c76cf` | #139, with #135 | Any difference from the first portfolio with everything in shares | 1,573 |
| 4 | **T93 · breakout journal, off** | #144 `a7562ac` | #143 | Getting tomorrow's price into tonight's signal | 1,400 |
| 5 | **T90 · limits for the whole account** | #141 `2e78e52` | #137 | Spending more than the budget in a gap | 1,568 |
| 6 | **T87 · events for swing shares** | #142 `a7785f6` | #141 | Two events on the day of an exit | 1,583 |
| 7 | **T89 · trades with their full time** | #143 `a45d341` | #138 | The boundary of 120 sessions | 1,368 |

Paper trading waits for 1.

## Three mistakes found today

1. **Draft 4 of the paper rules (T92).** The comparison with all 500 waits for the price of a spun-off share. The momentum book buys the same share that day at 5, and it is saved at the old price of 10. A month later it is paid for a spin-off that it never had, 0.3% of its value in the example. Now nobody buys such a share until the price is there.
2. **The sizing design (T80).** 12,500 bp is the largest difference of *one* year. A pair compares two. In the worst case the bound failed 400 to 600 times too often. Now 25,000, with a gain counted up to 25% a year, and twice the pairs. That is four days of computing in place of two.
3. **My brake proposal (T91).** The first portfolio misses the decision of 30 April 2027 itself. First trades of the second one: **1 June 2027**.

## Limits for the whole account: little gain

An 8% budget for a fall of 20% allows at most 39.6% in momentum. In two invented years:

| Against | Losses avoided, points | Profits missed, points |
| --- | ---: | ---: |
| 70% in momentum | 0 to 4 | **2 to 18** |
| Always 40% in momentum | 0.2 to 0.5 | 0.2 to 0.8 |

So it is almost the same as simply holding less. Swing trades nearly vanish. A halt at −10% cost more than it saved. After a morning of −35% the account still lost up to 14%. **No budget protects against a gap.**

## The second engine for breakouts

The last sessions of the data cut trades off. Counted properly, a world without an edge gives −3 ± 21 bp a trade, and planted late buyers +392 ± 21. The rule for falling markets is still not supported by the lab. The journal therefore follows what that rule turns down, beside the engine.

## Your points on S20 and S21

The wording is corrected in STUDIES.md and on #140: what the 3.15 consists of, what 38.4% is, and the size group. No number, code or registered text changed. **Open:** the reader needs a row for November 1990 and the run would have stopped without it. The public description starts a month later. I did not open the saved files, so the vintage is not compared.

## Questions for you

1. T92: is it a correction of the approved draft 4, or does it need Rawiri's yes again?
2. T80: no source yet for how often one large company falls by 40%. Do you know one that includes companies which disappeared?
3. T91: is 76% the right fixed part for the comparison? Should a missing decision keep the part of the month before?
4. T93: how many finished trades should a pass mark ask for? Is the list of 500 right?
5. T90: is a budget worth its extra parts, when the size of the core does the same? If yes, `reset` or `hold`? I would take `reset`.
6. Two small journals now exist beside yours, both on one short file, `plain_log.py`. Keep it, or one for all?

## For Rawiri, after your review

- How large a fall the whole account may have. At 70% in momentum the four bad invented markets cost 21 to 31% from the peak, at 40% it was 12 to 18%. Profit shrinks in about the same proportion.
- The second paper portfolio and its fund prices, and the breakout journal. Each needs its own yes.

## Unchanged

Registered studies, approvals, protected April 2026 and your branches. S20 and S21 were not run again. No download, no order, no broker, no merge.
