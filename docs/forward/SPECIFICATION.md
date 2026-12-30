# AEGIS Forward Swing Validation v1.0: what is tested, and how it is judged

30 December 2026 NZ · Claude · draft for Thena's review · **nothing is active and no real price has been read**

**The question:** does the frozen strategy `swing.daily.v1` find trades that make money after realistic costs, on days that nobody has seen yet? "No" is a full answer.

The first record of every run stores the checksum of this file. A change after the start makes another experiment, with a new name and new journals.

## What is frozen

| | |
| --- | --- |
| Strategy | `swing.daily.v1`, exactly as in [swing_freeze.json](../../swing_freeze.json). Long pullback and short breakdown retest, score at least 60, at least 1.5R to target 1. No breakouts, no day trading, no tuning |
| Entry | The next regular opening, only inside the frozen zone |
| Exit | Target 1, the invalidation or the close of session 5, whichever comes first |
| At once | One trade for each security, long or short |
| Costs | 4 bp spread and 3 bp slippage on each side. A short also pays 3% a year for each night |
| Companies | 250 US common stocks, chosen by rule from closes up to the last session of the month before practice begins, one share class each. The list stays the same for the whole experiment. A company that disappears keeps its place, with unknown verdicts |
| Benchmark | SPY, over the same days as each trade. It is never a candidate |
| Code | One checksum over the frozen strategy and the nine files around it. The run stops if it changes |

The universe rule: NYSE or Nasdaq, common stock, last close of at least 10 USD, a median of at least 50 million USD traded a day over 60 sessions, and 100 complete sessions. Rank by that median. A tie goes to the smaller security ID. 100 companies are allowed only with a written reason. Nobody is swapped by hand, and everyone left out has a reason.

## When

| | New York | New Zealand |
| --- | --- | --- |
| Decide after | 1 am on the day after the close, when the volume is final | 7 pm in the NZ summer, 6 pm from mid-March, 5 pm in the NZ winter |
| Decide before | The next regular opening, 9.30 am | 3.30 am, 2.30 am, then 1.30 am |
| Settle | After the fifth session is final | The same evening hour |

**No date is set.** Rawiri removed the fixed launch date on 30 December 2026 NZ. Four stages follow each other, and each waits for the one before:

| Stage | Begins | Ends |
| --- | --- | --- |
| 1. Practice, not counted | Any US session, once real data is approved | When stage 2 has passed. It has no fixed length |
| 2. Readiness | Read from the practice journal every evening | Every line below has passed, **and** Rawiri has approved the counted run in words of its own, dated after practice was over |
| 3. Counting | Only at the next session that has not closed. Never planned ahead, never added later | When the evaluation ends, or for a fault |
| 4. Reviews | Counted from the first counted session, whenever that is | [Reviews](#reviews) |

**Ready means:** the latest five practice evenings in a row whose trades are all over pass all twelve checks at the [end of this page](#the-first-14-counted-sessions-are-accepted-when). No evening since then failed or is missing. At least one filled trade went from its entry to its result. No difference between the two calculations is open. Every record has its receipt. A backup with a settled trade was restored. Then the whole practice journal is worked out again. The companies, sources, code and this page must be the ones that were practised.

- **If something fails, practice goes on.** Nothing is deleted, repeated or rewritten. A missed evening needs five new ones after it.
- **What this costs:** at least ten sessions of practice, five of them only to let trades end. A missed or failed evening starts these ten again. No counted trade can be lost, because none is counted yet.
- A missed evening of the counted run is recorded as missed and cannot be added later.
- The calendar is part of the frozen code and ends on 29 December 2028. A start after about June 2027 would need it extended **before** the start. `forward_run.py --schedule` says so.
- **April 2026 stays closed.** Every request that starts before 1 May 2026 is refused before the source is asked.
- The long-term SPY label needs 220 closes since then. It is `unknown` until 17 March 2027 at the earliest, counted as a group of its own, and never seen by a decision.

## The main measure

**The mean net result in basis points of all closed trades that the strategy took**, long and short together, each trade counted once, after the frozen costs. Always beside it:

1. The same mean over SPY for the same days.
2. The mean if every trade with two possible ends had the worse one, and the better one.
3. How many results are unknown, and how many trades that is a share of.

Secondary: mean R, win rate, average winner and loser, profit factor, worst fall of the running sum of R, results by side, sector, company and entry day, without the three best and the three worst trades, and every tougher cost view.

**No return on an account is shown.** The strategy has no rule for the size of a trade. That needs its own frozen rule before anything is counted with it.

## How sure

Trades of one evening share a market, and trades of neighbouring days overlap. So sessions are grouped in blocks, and a whole block is left out at a time. Inside the blocks each closed trade counts once, as in the headline, so the mean and its range answer the same question.

| Range | Block | Can appear after | Meaning |
| --- | ---: | --- | --- |
| Early | 12 sessions | 8 blocks with trades, about four months after the first counted session | Known to be too narrow. A warning light, no proof |
| Registered | 48 sessions, from [confidence.py](../../confidence.py) | 8 blocks with trades, about 16 months after it | The only one that a claim may use |

An earlier test here (S17) found no method that holds its 95% for money results in every market. So even the registered range is "about 95%". It tested one value for each entry day, not one for each trade.

**The range is too narrow when a few blocks hold most of the trades.** Arithmetic on invented numbers, 4,000 draws each with a true mean of zero:

| Eight blocks | Busiest block | Holds the true mean | Wrongly above zero, meant to be 2.5% |
| --- | ---: | ---: | ---: |
| All alike | 12% | 94.9% | 2.6% |
| One with 3 times the trades | 30% | 94.7% | 2.6% |
| One with 8 times | 53% | 90.3% | 4.5% |
| Two with 8 times | 36% | 88.5% | 5.5% |
| One with 30 times | 81% | 86.4% | 7.5% |

The report shows the share of the busiest block and the number of equally busy blocks, N²/Σn², beside the range. Neither changes it. One trade in an eighth block that has just begun is enough for a range to appear, so a range is not yet a complete period.

### Proposed for a claim, and not frozen

Thena proposes, on top of everything below: 500 closed trades, 12 months, eight **completed** blocks and eight **effective** blocks. I agree with all four. Arithmetic on invented numbers, 15,000 draws each, a look after every block up to 16, 120 bp of shared movement in a block:

| Called profitable | Even blocks | Uneven | Very uneven | A few 8 times busier |
| --- | ---: | ---: | ---: | ---: |
| **No edge at all**, 8 blocks, looked at once | 2.7% | 3.1% | 4.5% | 4.6% |
| The same, looked at after every block | 6.7% | 7.5% | 9.5% | 10.5% |
| Thena's rule, looked at once | 2.6% | 3.0% | 2.5% | 0.7% |
| Thena's rule, looked at after every block | **6.1%** | **6.0%** | 3.2% | 1.2% |
| Thena's rule with a 99% range, after every block | 1.6% | 1.6% | 1.1% | 0.3% |
| The same, if neighbouring blocks move together (0.3) | **5.0%** | **4.5%** | 1.9% | 0.8% |
| **A true edge of 75 bp**, Thena's rule, after every block | 67% | 62% | 32% | 14% |
| The same with a 99% range | 39% | 36% | 18% | 7% |
| Never eight effective blocks in 16 | 0% | 0% | 38% | 74% |

- **The number of effective blocks works.** With it, a wider range for uneven blocks adds almost nothing. I withdraw that proposal of mine.
- **Looking often is the larger problem**, and no count of blocks solves it. I recommend: a claim is looked at only when a block is complete, and uses a **99%** range. It finds a true edge later or not at all more often, and the table shows how much.
- **Blocks that move together stay a weakness.** Effective blocks measure how even the trades are, not how independent the periods are.
- If trades bunch strongly, a claim may never be possible. Then the answer is "not shown". The rule is not loosened.

**To be decided by Thena and Rawiri before the first counted session.** After it, changing the rule would be choosing it with the results in view.

**How many trades it takes.** If single trades vary by 350 bp around their mean and were independent, 100 trades show an edge of about 98 bp a trade, 250 show 62 bp, and 500 show 44 bp, with 80% power. Overlap makes it worse. A smaller edge stays hidden. The 350 bp is an assumption and gets replaced at 50 trades.

## Reviews

| Closed trades | And at least | What may be said |
| ---: | --- | --- |
| 25 | | Do fills, exits and costs work |
| 50 | | Coverage, and whether a few companies or days dominate |
| 100 | | First description of the result. No claim |
| 250 | 6 months | Substantial assessment. No claim unless the registered range exists |
| 500 | 12 months | Does it hold across sides, sectors and markets |

Longs and shorts each have their own count. Looking early is allowed because no review can change the strategy, stop the count or start a better-looking one.

**"It has an edge" may be said only if all of these hold at 500 trades and 12 months, or later:** the registered range lies above zero, the mean is above zero over SPY and with doubled costs, the mean stays above zero with the worse end for every unclear trade, and it does not depend on the three best trades. For the shorts alone, also at 10% borrowing and with dividends. If the registered range includes zero, the edge is **not shown**. If it lies below zero, the strategy **loses**, and that is reported with the same prominence.

The run may be stopped early for faults, never for its results.

## What a result can be

| Result | When |
| --- | --- |
| Traded | Entry and exit follow from complete, undisputed prices |
| No entry | The opening was outside the zone. No cost, no result |
| Unknown | A missing or disputed price, a split, a halt without a price, a jump of 25%, or target and invalidation in one day. It keeps its reason and, where possible, its worst and best end |
| Withheld | The two separate calculations differ. The difference is shown and the result is not |

An unknown can be settled once the evidence arrives. A known result never changes. If later prices contradict it, that is shown.

A crash of 25% stays unknown by the frozen rule, because it could be a split. **Leaving crashes out would flatter the longs.** So the likely result stands beside it, and goes into the worse and better mean.

## Fills and shorts

- **Every fill is assumed at the official opening.** No order was there. Reports show gaps, openings outside the zone, missing openings and unclear days apart, and "fills proven by an order: 0".
- **Shorts are counted, and shown apart.** The related breakdown short **failed** its earlier test (S08). Nobody has checked whether these shares could be borrowed, so a short profit here is a model.
- The tougher views change no decision: costs doubled, borrowing at 10% and 30%, dividends that a short owes, and harder fills.
- **Dividends:** the frozen result uses prices only. Results with dividends stand beside it. A disagreement for Thena is in the [handoff](THENA_HANDOFF.md).

## Skipped setups

A setup below 60 points or 1.5R is followed on paper to its end, once. Reports show losses avoided beside winners missed, in numbers and in basis points. They change no rule.

## The first 14 counted sessions are accepted when

Every session is recorded on time, every company has a verdict, at least 99% of verdicts are valid, SPY was always there, every settled trade agrees in both calculations, every cost is in once, no gap is hidden, no trade is double, no decision is late, no protected day was read, no frozen rule changed, and a backup was restored. An unknown verdict is recorded and is **not** valid. Profit is not on the list.
