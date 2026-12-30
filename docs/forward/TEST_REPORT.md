# Forward swing: what was tested

30 December 2026 NZ · Claude · Python 3.13, offline, invented data only · **Thena's check of the versions below is still open**

## Full suites on this Mac

| Branch | Head | Tree | Tests | Skipped |
| --- | --- | --- | ---: | ---: |
| `integrate/step-h-ready` | `6de1cfcf` | `513bf209` | 2,353 of 2,353 | 0 |
| `integrate/integrations-ready` | `56684a48` | `f89028a0` | 2,582 of 2,582 | 0 |
| `forward/readiness` | `1c34c8ba` | `40642b89` | 2,440 of 2,440 | 0 |
| All of it, with the records | the head of [#211](https://github.com/RawiriJ21/AEGIS/pull/211) | in its description | 2,685 of 2,685 | 0 |

`rehearsal.py`, `paper_journal.py --rehearse` and `recovery_drill.py` end with 0 on all of it together. `git diff --check` finds one space at a line end in `mockup/build.py`, which is older.

**GitHub's own check** is a separate run on another computer. Its state is on each pull request and is not part of these numbers.

## Three separate passes on 30 December

A test that ran in two passes is counted once.

| Pass | What | Result |
| --- | --- | --- |
| 1 · Is each change right | [#217](https://github.com/RawiriJ21/AEGIS/pull/217): her tests on both versions, 150 random trades against a second rounding. [#218](https://github.com/RawiriJ21/AEGIS/pull/218): 400 random block layouts in exact fractions. New tests on the old code first. The first possible dates by hand | Hers hold. Each new test fails without its correction |
| 2 · Does all of it fit | The suites above, both older rehearsals, the forward rehearsal, the recovery drill | As above |
| 3 · Can I prove myself wrong | Three other invented markets that begin in March, April and October, across both changes of the clocks. Nine ways to start counting too early. A real, full 60 MB disk under the receipts and under the journal. Twenty planted faults in the new start | **Two defects**, both corrected: a half-written receipt locked the journal, and a practice with a missing receipt was accepted. One planted fault had no test and has one now |

In pass 3 my own probe once reported two trades of one company at the same time. One of them was a skipped setup that is only followed on paper. The program was right.

## What the forward tests cover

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

Practice of 10 sessions, five of them only until the trades of the first five ended, and 14 counted sessions. 488 records, all worked out again, **about 41 seconds** in all. Practice: 2 closed, 123 not filled. Counted: 12 closed, 348 not filled.
11 of the 12 checks pass. **Coverage fails with 98.69%, on purpose:** the invented events make up to five companies unknown.

## Planted faults

On 29 December: 82 deliberate mistakes in the nine programs, then four more. 76 of the first 82 were caught. **Six passed:** a mean in place of the median, a jump limit of 26%, ignored differences between the two calculations, a free place after a gap, an already wrong setup, and old setups shown as new. Each has a test now, and all 86 are caught.
In one repeat six faults counted as caught only because a new test of mine was broken. I fixed the test and ran them again with a clean control.

## Failed on the way

One full run of everything together failed, with 16 errors in the tests of the forward journal. The suite had put tests of another module between two of its classes, and the shared sample journal was then deleted too early. The program was right and my test was not. It is reproduced, corrected and run again in full.

## Not tested

- Any real answer of a provider, and a full evening with a real connection.
- A second drive that is pulled out during a save, or two Macs with one journal.
- Whether real shares could be borrowed, or real orders would fill at the opening.
- Whether the strategy makes money. **Nothing here says anything about that.**
