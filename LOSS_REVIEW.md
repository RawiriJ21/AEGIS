# Why did we lose, and what may we block?

Rawiri asked for this on 23 December 2026. It explains the monthly paper test after the fact. It changes no rule, no record and no result.

```bash
.venv/bin/python -B loss_review.py --demo    # Six invented months
.venv/bin/python -B loss_review.py --saved   # The paper journal on this Mac, read only and recalculated first
```

## Where a result came from

Every amount is a share of the starting capital. The lines add up to the saved result exactly, or the review stops and says so. The gains
are worked out again here from the saved prices and company events, not copied from the book.

| Line | Meaning | What may be done about a loss |
| --- | --- | --- |
| Market | The average move of all 500, on the money that was invested | Only holding more cash avoids it. That is a new rule, so it needs a forward test |
| Sectors | Holding more or less of a sector than the 500 | A sector cap limits losses and gains. Forward test |
| Shares | Each share against the average of its sector | Normal in a book of 100. Check the largest for bad data. Do not remove shares because they lost |
| Funding | 5% a year on the whole book, as in the frozen rule | Certain. Compare it with the case without borrowing |
| Trading costs | 5 bp for each dollar traded | Certain. Trade less or pay less |
| Faults in running it | Missed months, failed requests on our side, shares without a price | **Fix at once.** It does not change which shares are picked |

Sector labels are the ones frozen with each decision, so a later change never rewrites an old month. If any of the 500 had no price, the review says
how many did and how much of the value they were. The market and sector lines use only those.

A holding without a price is listed as unknown. It is not a zero. "Concentrated" means five shares made over half of the losses.

**The hurdle.** With funding, the book has to earn about 5% a year before it makes anything. Trading comes on top: replacing 40% of the book
each month would cost about 0.5% a year at 5 bp. Doubled costs make both twice as large. The 40% is an example, not a measurement.

## Testing a block without hurting the rest

1. Write the block down first: its name, reason and the time it was frozen. Months decided before that time never count, so it cannot be
   tested on the losses that suggested it.
2. Each month, note which of the 100 picks it would skip, after the decision is frozen and before the opening. The paper test still buys all 100.
3. `judge` shows losses avoided **and gains given up**, as counts and amounts, with the largest gain given up. It also compares the block with skipping as many picks at random. Blocking everything
   avoids every loss and scores zero here.
4. A pick that could not be traded at that opening is left out, on both sides of the comparison. An old holding without a price could not be sold, and a new
   one was never bought, so a skip changes nothing. They are counted apart. If no skipped share is left with a price, there is no estimate. That is not the same as zero. Only months with a measured skip count.
5. It stays off until there are 64 such monthly results and a range from the frozen test plan. Then Rawiri decides.

64 months is more than five years. That is the honest price of one result a month. Rules that trade more often can be judged sooner, but trades on
the same day still count together. So the first blocks worth having are the ones for faults and bad data, which need no forecast.

## Limits

- It describes one path. It does not say whether the strategy works, or what comes next.
- The order matters: market first, then sector, then shares. Another order would divide the same total differently.
- Sectors are the ones saved with each decision. A missing one shows as "Unknown".
- Results are seen at rebalances only. It cannot see a stop, a gap or a fall between them.
- `judge` trusts the times it is given. A store that proves them, like the paper journal, is not built.
- What a block would save in trading costs is shown beside the result, for normal and doubled costs, and is not added to it. It is the most possible: each
  skipped share bought at the start and sold at the end, at its value then. A holding that stays from month to month costs less. Shares without a price are not in it.
- Skipped money stays in cash here. If a block would buy something else instead, compare the two whole books.
- [#69](https://github.com/RawiriJ21/AEGIS/pull/69) proposes a rule for judging every loss filter. Results by market condition and a range are the parts not built here.
- It covers the monthly paper test. Entries and exits of short trades are in the performance ledger, and are not joined yet.
