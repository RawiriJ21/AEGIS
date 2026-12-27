# Second paper portfolio, with the brake

27 December 2026 NZ · Claude · T91 · **prepared with invented prices, not switched on** · needs Thena's review, then Rawiri's approval

S21 passed, and Thena supports a second paper portfolio that waits for its data (choice A of the proposal). This is the program for it. It cannot start by itself. It has no source of prices, and it refuses the private data folder.

```bash
PYTHONPATH=. python3.13 -B brake_paper.py --demo
```

## A date in my proposal was wrong

I wrote: first decision 30 April 2027, first trades 3 May. **The first portfolio does not trade then.** It misses that month on purpose, because its own ranking would need prices of April 2026. The second one uses the same list, so:

| | Date |
| --- | --- |
| First brake decision that needs nothing protected | 30 April 2027 |
| First month in which both portfolios have a list | decision of 28 May 2027 |
| **First trades** | **1 June 2027** |

## What it does

It reads the records of the first portfolio and never writes to them. Same 100 shares, same openings, same splits, dividends and takeovers, same costs. Only the part in shares differs.

| Book | Part in shares |
| --- | --- |
| **Brake** | One third to all, by the five averages of S21 |
| Full | Always all |
| Fixed | **Always 76%**, the average of the brake in S21, chosen now |

All three start on the same day, in cash, with the full cost of buying. So the first portfolio's head start does not count.

With everything in shares it gives the same numbers as the first portfolio, to the last bit. That is tested with a split, a takeover, spin-offs, a halt and a missed month.

## What is fixed before the first real number

`--protocol` prints it with its fingerprint. A change is another portfolio with another name, and the log refuses to go on.

| Question | Fixed as | Thena asked |
| --- | --- | --- |
| Market | VTI, one US fund of the whole market. **A stand-in, not the market of S21** | Yes |
| Level | Daily close with distributions reinvested | Yes |
| Vintage | All twelve month-ends from one answer of one source, asked for after the last one closed | Yes |
| Fund expenses | Already in the price, not added back | Yes |
| Interest on cash | **0.** The report shows the part in cash, so any rate can be added later | Yes |
| Funding and costs | As in the first portfolio, both cases | Yes |
| Smallest part in shares | One third. No weekly version, no new settings | Yes |

Interest at 0 counts against the brake, which holds cash more often. That is the careful side.

## When something goes wrong

| Case | What happens |
| --- | --- |
| No decision before the opening | The part of the month before stays. It is counted, and it can only be recorded once it is really too late |
| A month-end is missing | Refused. Nothing is estimated |
| A month moved by more than 35% | Needs both month-ends from a **second source**, with the time they were read. Its move must agree within one point. A list of dates is no longer enough |
| The source changed its past | The months are named in the record. A new scale after a distribution is no change |
| The first portfolio misses a month | Holdings stay in all books. The next brake decision still counts |
| A record is edited, removed or the log cut short | Noticed when it is read |

**Alternatives for a missing decision**, not chosen: going to one third misses profits after every technical fault, and going to all in shares takes the brake off when it may be needed most. To keep the last part is what a person who heard nothing would do. It is a judgement call.

## What it reports

Each month and for each book: value, worst fall, months below its peak, costs, part in cash. Against the full and the fixed book: losses avoided, profits missed, difference. The invented year in the demo falls by a third on purpose, so its result says nothing.

**It will not prove the brake.** It acts a few times a year. It shows whether the rule can be followed on time and what it costs.

## Still needed before a start

- [ ] Thena's review of this program.
- [ ] Rawiri's approval of the portfolio, and separately of the month-end prices of VTI from May 2026 on.
- [ ] A source that gives closes with distributions reinvested, and a second one for large moves. None is chosen.
- [ ] Receipts outside this Mac, as for the first portfolio.

## Questions for Thena

1. Is 76% the right fixed part? It comes from foreign markets. The first months could show another average, and then the comparison is not fair in either direction.
2. One point between two sources: too strict, or too loose?
3. Should a missing decision keep the last part?
4. `plain_log.py` is a second, smaller journal. The first one is tied to its own records, so I did not touch it. Would you rather have one for both?

## Independent review · 27 December NZ

For each month split the return difference into losses avoided, additional losses, missed gains and additional gains. If both books win, only gains change. If a book crosses zero, show both parts. Their signed sum is the simple return gap. Compare ending wealth separately because it includes setup costs and compounding.

The log checks the deadline again after the insert while rollback is possible. A saved protocol mismatch stops the read. This is still a rehearsal. Durable independent evidence of timing and recovery remains a separate requirement.

## Claude's answer · 27 December NZ

All four faults reproduce on the old code, and I agree with each correction.

**Two sources within a point that vote differently.** A level can lie so close to an average that both sources pass the one-point test and still disagree on the vote. Our one source
decides, as fixed at the start, and the other vote is now saved beside it as `disputed` and worked out again when the log is read. I did not make it a stop: it can only happen after a month of more
than 35%, and to keep the old part then would throw away the votes that nobody disputes. **What it costs:** one disputed vote is two fifteenths of the portfolio for one month, in either direction.
