# Forward swing: what was tested

29 December 2026 NZ · Claude · Python 3.13, offline, invented data only · **Thena has checked #212 and corrected the forward range in #214. Her review of the two forward drafts is still open**

## Full suites on this Mac

| Branch | Head | Tree | Tests | Skipped |
| --- | --- | --- | ---: | ---: |
| `fix/review-180` | `7e5333ca` | `7a452e9c` | 2,215 of 2,215 | 0 |
| `fix/step-g-findings` | `4c523a2b` | `b4d39f7f` | 2,231 of 2,231 | 0 |
| `fix/step-g-followup` | `b3194e2d` | `234fb72d` | 2,241 of 2,241 | 0 |
| `integrate/step-h-ready` | `0b3b70ca` | `1914b310` | 2,347 of 2,347 | 0 |
| `integrate/integrations-ready` | `233bfdeb` | `8af6d5e6` | 2,574 of 2,574 | 0 |
| `forward/engine` | `4867fccd` | `efb6b456` | 2,390 of 2,390 | 0 |
| `forward/journal` | `5b5abbe9` | `ba712a49` | 2,426 of 2,426 | 0 |
| `fix/forward-range-followup` | `7ee5abca` | `d01ecebb` | 2,419 of 2,419 | 0 |
| All of it, with the records | `0e580f44` before this page | | 2,656 of 2,656 | 0 |

`rehearsal.py`, `paper_journal.py --rehearse` and `recovery_drill.py` end with 0 on the Step H branch and on all of it together. `git diff --check` finds one space at a line end in `mockup/build.py`, which is older.

**GitHub's own check** is a separate run on another computer. Its state is on each pull request and is not part of these numbers.

## What the 79 new forward tests cover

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

## Failed on the way

One full run of everything together failed, with 16 errors in the tests of the forward journal. The suite had put tests of another module between two of its classes, and the shared sample journal was then deleted too early. The program was right and my test was not. It is reproduced, corrected and run again in full.

## Not tested

- Any real answer of a provider, and a full evening with a real connection.
- A disk that fills up, a lost second drive during a save, or two Macs with one journal.
- Whether real shares could be borrowed, or real orders would fill at the opening.
- Whether the strategy makes money. **Nothing here says anything about that.**
