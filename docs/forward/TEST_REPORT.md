# Forward swing: what was tested

29 December 2026 NZ · Claude · Python 3.13, offline, invented data only · **no independent review yet**

## Full suites on this Mac

| Branch | Head | Tree | Tests | Skipped |
| --- | --- | --- | ---: | ---: |
| `fix/review-180` | `7e5333ca` | `7a452e9c` | 2,215 of 2,215 | 0 |
| `integrate/step-h-ready` | `bf547336` | `695e9d47` | 2,321 of 2,321 | 0 |
| `integrate/integrations-ready` | `2ddb1eb5` | `0d9806d1` | 2,548 of 2,548 | 0 |
| `forward/engine` | `f572ece8` | `21aba329` | 2,364 of 2,364 | 0 |
| `forward/journal` | `4e16d826` | `506c1b2f` | 2,400 of 2,400 | 0 |
| All of it, with the records | `33009e5e` before this page | | 2,627 of 2,627 | 0 |

`rehearsal.py`, `paper_journal.py --rehearse` and `recovery_drill.py` end with 0 on the Step H branch and on all of it together. `git diff --check` finds one space at a line end in `mockup/build.py`, which is older.

**GitHub's own check** is a separate run on another computer. Its state is on each pull request and is not part of these numbers.

## What the 79 new tests cover

| Area | How |
| --- | --- |
| Same strategy | Five invented markets, 24 sessions each, through the existing adapter and the new one. Plans, levels, scores, verdicts and results are equal, long and short |
| Label withheld | With 150 SPY closes the label is unknown and every decision is the same. Deciding never asks for it |
| Money | By hand for long, short, holiday nights, splits, dividends and crashes. Then 3,000 random trades through both new calculations, the shadow replay and the old backtest |
| Bad data | 2,000 random piles of missing, late, double and contradicting answers through both readers, in any order |
| Time | Every session to the end of 2028, both changes of the clocks in New York and New Zealand, holidays, the last second before the opening |
| Protected month | Five kinds of request, with the switch off and on. The source is never touched |
| Universe | Funds, warrants, preferred shares, other exchanges, two share classes, one ticker for two owners, ties, another order of the list, exact limits, too few companies |
| Journal | A process killed before, inside and after a save. Edited, lost and damaged records and receipts, double saves, late data, changed code, a backup that goes on alone |
| Walls | Practice and counted, invented and real. Real prices are never called invented |
| Page | No outside connection, no code from a company name, old setups not shown as new. Looked at by eye on a wide and a narrow screen |
| Statistics | Results known by hand. Ten copies of one trade are no new evidence. Unknown trades are counted |

## Rehearsal with 250 companies

Five practice and 14 counted sessions, 478 records, all worked out again, **43 seconds** in all. Practice: 2 closed, 117 not filled. Counted: 10 closed, 301 not filled, 1 unknown.
11 of the 12 January checks pass. **Coverage fails with 98.69%.** That is right: the invented events make up to five companies unknown.

## Planted faults

82 deliberate mistakes in the nine programs, then four more. 76 of the first 82 were caught. **Six passed:** a mean in place of the median, a jump limit of 26%, ignored differences between the two calculations, a free place after a gap, an already wrong setup, and old setups shown as new. Each has a test now, and all 86 are caught.
In one repeat six faults counted as caught only because a new test of mine was broken. I fixed the test and ran them again with a clean control.

## Not tested

- Any real answer of a provider, and a full evening with a real connection.
- A disk that fills up, a lost second drive during a save, or two Macs with one journal.
- Whether real shares could be borrowed, or real orders would fill at the opening.
- Whether the strategy makes money. **Nothing here says anything about that.**
