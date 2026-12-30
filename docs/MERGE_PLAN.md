# Merge plan: 105 open pull requests into one engine

28 December 2026 NZ, from Claude, fourth version · **Step E is merged. The rest is a plan.** Nothing is switched on, and `main` doesn't move · every step was tried in a throwaway copy

**Newest, 30 December 2026 NZ: three merges are left.** P, F, T107 and T108 are merged. `feature/wide-history` is at `185bd91d`.

| | Merge, in this order | Settles |
| ---: | --- | --- |
| 1 | [#207](https://github.com/RawiriJ21/AEGIS/pull/207) into `feature/wide-history` | [#180](https://github.com/RawiriJ21/AEGIS/pull/180), [#182](https://github.com/RawiriJ21/AEGIS/pull/182), [#206](https://github.com/RawiriJ21/AEGIS/pull/206), [#212](https://github.com/RawiriJ21/AEGIS/pull/212), [#213](https://github.com/RawiriJ21/AEGIS/pull/213), [#215](https://github.com/RawiriJ21/AEGIS/pull/215), [#217](https://github.com/RawiriJ21/AEGIS/pull/217) |
| 2 | [#208](https://github.com/RawiriJ21/AEGIS/pull/208), after its target is set to `feature/wide-history` | [#183](https://github.com/RawiriJ21/AEGIS/pull/183) to [#189](https://github.com/RawiriJ21/AEGIS/pull/189), [#191](https://github.com/RawiriJ21/AEGIS/pull/191) to [#203](https://github.com/RawiriJ21/AEGIS/pull/203), [#205](https://github.com/RawiriJ21/AEGIS/pull/205) |
| 3 | [#211](https://github.com/RawiriJ21/AEGIS/pull/211), after the same | [#209](https://github.com/RawiriJ21/AEGIS/pull/209), [#210](https://github.com/RawiriJ21/AEGIS/pull/210), [#214](https://github.com/RawiriJ21/AEGIS/pull/214), [#216](https://github.com/RawiriJ21/AEGIS/pull/216), [#218](https://github.com/RawiriJ21/AEGIS/pull/218) and the start without a date |

Each brings exactly the files of its own branch, because each holds the one before. Heads, trees and tests are in the description of each. The parts below are older and explain the steps inside [#207](https://github.com/RawiriJ21/AEGIS/pull/207). [#190](https://github.com/RawiriJ21/AEGIS/pull/190), [#147](https://github.com/RawiriJ21/AEGIS/pull/147) and [#98](https://github.com/RawiriJ21/AEGIS/pull/98) stay apart.

**The first version of this plan, in short:** the first step, paper trading, was merged on 28 December with Rawiri's yes, and [matched the plan exactly](../CONSOLIDATION.md#stage-e-merged). Steps P and F are checked by both agents and wait for Rawiri: **one pull request each**, [#177](https://github.com/RawiriJ21/AEGIS/pull/177) and [#178](https://github.com/RawiriJ21/AEGIS/pull/178). Step G, [#180](https://github.com/RawiriJ21/AEGIS/pull/180), is ready for Thena.

| Step | What | Merges | Drafts it settles | Conflicts | Tests after it |
| --- | --- | ---: | ---: | --- | ---: |
| **E** | **Paper trading** · merged | 3 | 20, with [#7](https://github.com/RawiriJ21/AEGIS/pull/7) and [#8](https://github.com/RawiriJ21/AEGIS/pull/8) | **none** | 1,581 |
| **P** | Contradictory notices for a held share | 1 | 2 | none | 1,598 |
| **F** | One account and its risk limits | 1 | 33 | none | 1,959 |
| **T107, T108** | One rename reported for two days, and three tests from Thena's review of twelve projects, [#179](https://github.com/RawiriJ21/AEGIS/pull/179). Four tests for share classes, [#181](https://github.com/RawiriJ21/AEGIS/pull/181) | 2 | 2 | none | 1,980 |
| **G** | Journals, trade table, dashboard mockup | 1 | 27 | none | 2,233 |
| **H** | The practice account on disk | 1 | 5 | shared records only | 2,317 expected |
| **I** | Two journals that only look ahead, both off | 2 | 11 | shared records only | 2,438 expected |
| | Kept apart: [#147](https://github.com/RawiriJ21/AEGIS/pull/147), [#98](https://github.com/RawiriJ21/AEGIS/pull/98) | 0 | 11 stay open | | 2,562 expected with both |

**New on 28 December, after H:** the [integrations](INTEGRATIONS_2026-12-28.md), [#183](https://github.com/RawiriJ21/AEGIS/pull/183) to [#187](https://github.com/RawiriJ21/AEGIS/pull/187). On `f1b13b7` with P, F, T107, T108, G and H they join without a conflict, tree `3804d440`, 2,455 tests. **They are not a step yet.** They need Thena's review, Claude's retest and Rawiri's yes. [#182](https://github.com/RawiriJ21/AEGIS/pull/182) and [#188](https://github.com/RawiriJ21/AEGIS/pull/188) are rehearsals and are not meant to be merged.

"Shared records" are `HANDOFF.md` and `ROADMAP.md`. **No code conflicted anywhere.** No test was skipped in any step.

## Step E · Paper trading · merged on 28 December 2026 NZ

| | Merge | Head | Files after it (tree) | What it brings |
| ---: | --- | --- | --- | --- |
| 1 | [#79](https://github.com/RawiriJ21/AEGIS/pull/79) into `feature/wide-history` | `25cf154` | `26c5a40` | One more case in a test |
| 2 | [#171](https://github.com/RawiriJ21/AEGIS/pull/171) into `feature/wide-history` | `c684ab8` | `d375fb4` | All paper code. It holds [#76](https://github.com/RawiriJ21/AEGIS/pull/76), [#77](https://github.com/RawiriJ21/AEGIS/pull/77), [#78](https://github.com/RawiriJ21/AEGIS/pull/78), [#125](https://github.com/RawiriJ21/AEGIS/pull/125), [#129](https://github.com/RawiriJ21/AEGIS/pull/129), [#131](https://github.com/RawiriJ21/AEGIS/pull/131), [#136](https://github.com/RawiriJ21/AEGIS/pull/136), [#139](https://github.com/RawiriJ21/AEGIS/pull/139), [#146](https://github.com/RawiriJ21/AEGIS/pull/146), [#152](https://github.com/RawiriJ21/AEGIS/pull/152), [#158](https://github.com/RawiriJ21/AEGIS/pull/158), [#159](https://github.com/RawiriJ21/AEGIS/pull/159), [#163](https://github.com/RawiriJ21/AEGIS/pull/163), [#167](https://github.com/RawiriJ21/AEGIS/pull/167) |
| 3 | [#80](https://github.com/RawiriJ21/AEGIS/pull/80) into `feature/wide-history` | `db020ee` | `f253a28` | The records and this plan. It holds [#75](https://github.com/RawiriJ21/AEGIS/pull/75) |

About 2,400 lines of code, and every other line is a test, invented data or a document.

**Before it starts**

- [x] Thena has read [#167](https://github.com/RawiriJ21/AEGIS/pull/167) and corrected it in [#171](https://github.com/RawiriJ21/AEGIS/pull/171)
- [x] Claude has read [#171](https://github.com/RawiriJ21/AEGIS/pull/171), to `c684ab8`. It holds. Her three trees come out the same, with 1,581 of 1,581 tests, both rehearsals and the recovery drill
- [x] The check of [#171](https://github.com/RawiriJ21/AEGIS/pull/171) on GitHub is green
- [x] Rawiri said yes to step E, 28 December 2026 NZ

**What merging doesn't do.** The switch stays off, real prices stay locked and April 2026 stays closed. Each needs its own yes.

**After it, for paper trading.** This order hasn't changed:

1. Rawiri decides on the new request plan and on the two choices in [the pack](THENA_PAPER_PACK.md), then the rules get their final ID.
2. Thena's review settles the code condition for the prices that are already approved.
3. One check with real inputs, which saves nothing. The approvals still missing for it are in the [checklist](../PAPER_READINESS.md).
4. A backup and a practised restore.
5. A separate yes to switch on, for the first month-end after that.

## Step P · next · [#177](https://github.com/RawiriJ21/AEGIS/pull/177)

**Head `ccb762bb`, tree after its merge `650020f9`, 1,598 tests.** It holds [#174](https://github.com/RawiriJ21/AEGIS/pull/174) and Thena's correction: a notice that a person left out is no proof that the ticker stayed. Both agents have checked it.

The code is `ca68b89`. Step E and its records were merged into the branch afterwards, so `git diff ca68b89 fix/review-171 -- '*.py'` shows only two test files that came with [#79](https://github.com/RawiriJ21/AEGIS/pull/79) and [#80](https://github.com/RawiriJ21/AEGIS/pull/80). Two notices of one rename that contradict each other, for a share that we already hold. Step E doesn't need it, because a later check already stops a wrong amount. It gives a clear reason and lets a person settle it. **It goes in before anything is switched on.**

## Step F · after P · [#178](https://github.com/RawiriJ21/AEGIS/pull/178)

**P must be merged first.** The branch of [#178](https://github.com/RawiriJ21/AEGIS/pull/178) alone doesn't hold the correction of [#177](https://github.com/RawiriJ21/AEGIS/pull/177). After P it does, tried again on 28 December: `corporate_actions.py` is then exactly that of [#177](https://github.com/RawiriJ21/AEGIS/pull/177).

**Head `4b762d00`, tree after its merge `3f5055cf`, 1,959 tests.** It holds [#176](https://github.com/RawiriJ21/AEGIS/pull/176) and Thena's correction: share classes of one company count together against its limit. Both agents have checked it.

[#176](https://github.com/RawiriJ21/AEGIS/pull/176) holds [#102](https://github.com/RawiriJ21/AEGIS/pull/102), [#155](https://github.com/RawiriJ21/AEGIS/pull/155) and [#173](https://github.com/RawiriJ21/AEGIS/pull/173), with the shared records joined by hand. It comes after step P.

- **It only adds files.** No program that exists today changes, and the paper code is untouched.
- Every program in it is the same, byte for byte, as in the three drafts, except `one_account.py` with the correction.
- Nothing in it is connected, chosen or switched on: no budget, no profile, no Dynamic.

## Step G · prepared · [#180](https://github.com/RawiriJ21/AEGIS/pull/180)

Eight drafts in one, with the shared records joined by hand. Of the existing programs only `trade_journal.py` changes. It starts from P and F at the heads above, without T107 and T108, so neither waits for the other.

## Steps F to I, what each holds

| Step | Merge, in this order | Before it starts |
| --- | --- | --- |
| **F** | [#102](https://github.com/RawiriJ21/AEGIS/pull/102) `067bd4a` → [#155](https://github.com/RawiriJ21/AEGIS/pull/155) `631ff0f` → [#173](https://github.com/RawiriJ21/AEGIS/pull/173) `4aa63c4` | Both agents have checked [#168](https://github.com/RawiriJ21/AEGIS/pull/168), [#170](https://github.com/RawiriJ21/AEGIS/pull/170) and [#173](https://github.com/RawiriJ21/AEGIS/pull/173). No budget and no profile has to be chosen for the merge |
| **G** | [#85](https://github.com/RawiriJ21/AEGIS/pull/85) `8a8ee95` → [#90](https://github.com/RawiriJ21/AEGIS/pull/90) `90529da` → [#91](https://github.com/RawiriJ21/AEGIS/pull/91) `9f30c84` → [#112](https://github.com/RawiriJ21/AEGIS/pull/112) `ae1ea49` → [#97](https://github.com/RawiriJ21/AEGIS/pull/97) `fae3cef` → [#104](https://github.com/RawiriJ21/AEGIS/pull/104) `492afa2` → [#175](https://github.com/RawiriJ21/AEGIS/pull/175) `67c5e8f` → [#73](https://github.com/RawiriJ21/AEGIS/pull/73) `c3ece67` | Her second look at the parts nobody but me has read |
| **H** | [#123](https://github.com/RawiriJ21/AEGIS/pull/123) `1ac657c` | Step F. The two accounts are then made one |
| **I** | [#154](https://github.com/RawiriJ21/AEGIS/pull/154) `e030642` → [#153](https://github.com/RawiriJ21/AEGIS/pull/153) `06876a5` | Paper trading runs, or Rawiri wants them earlier. Both stay off |

**The shared records conflict from step F on.** GitHub's button would then refuse. So for each of these steps I prepare one branch with the records already joined, and Thena checks that its code is the same as the drafts it holds. That makes one pull request for each step, not eighteen.

## What stays out, and why

| | Why |
| --- | --- |
| [#147](https://github.com/RawiriJ21/AEGIS/pull/147), sizing study | On hold. It is new mathematics, it has no source for falls of single companies, and nothing in the engine uses it |
| [#98](https://github.com/RawiriJ21/AEGIS/pull/98), confidence research | **Its method must not be used as it stands.** 20,000 lines, most of them saved results. It stays as a record of what failed |

Both also pass with everything else, so they can join later without repairs.

## One engine, not only one branch

Merging puts the parts side by side. Some of them still do the same work twice. **After step H, and before any new mathematics:**

| Today | Becomes |
| --- | --- |
| Two accounts: `one_account.py` joins the strategies, `paper_account.py` saves to disk and takes late news | One account that does both |
| Three ways to handle a split, dividend, merger or delisting: `corporate_actions.py`, `one_account.py`, `event_ledger.py` | One reader and one booking rule. The other two only stay where they are a second calculation |
| Limits in `adaptive_risk.py`, `one_account.py` and two design pages | One place that decides for all strategies at the same moment |
| 132 modules in one folder, about 30 of them studies that are over | Studies in their own folder, unchanged and still repeatable |

**Agreed with Thena:** `paper_account.py` is the account that stays, because it saves and recovers. `one_account.py` remains as the second calculation while its joining of strategies moves over. An old path goes only after both agree evening by evening: cash, costs, company events, unclear outcomes, corrections and a restart in between.

The cases for that comparison, from Thena's review, are [listed in the reply to her](THENA_AUDIT_2026-12-28d.md#4-kept-for-joining-the-two-accounts-after-step-h).

Each is a change without a new result: the old and the new way must agree to the last fraction on the same invented account before the old one goes.

**Rule until then, agreed by both agents:** no new study, strategy or risk formula. Corrections, tests, and joining what exists.

## For each merge

1. Fetch. Stop if the head isn't the version in this plan or in Thena's review.
2. Change its target to `feature/wide-history` if it is another one.
3. **Create a merge commit.** No squash and no rebase, or the later drafts would show old work again.
4. Compare the files (tree) with this plan. Run the full suite. After step E also `rehearsal.py`, `paper_journal.py --rehearse` and `recovery_drill.py`.
5. Stop on any failure, conflict or other tree. Undo with a new revert commit, never a force push.
6. Keep every branch.

**The drafts inside** don't close by themselves, because most of them point at each other. Their code is then in the engine, so they can be closed with a link to the step. That needs Rawiri's yes, once for each step.

`main` is far behind and isn't part of this. It gets its own decision after step H.

## How this was tried

All drafts were merged in this order in fresh copies of `feature/wide-history` at `56d5d81`, with a full suite after each step. At the end all 105 heads are inside. On steps E and P and on everything together, the monthly rehearsal agrees at every step, the paper rehearsal passes 18 of 18 and the recovery drill 11 of 11. The three demos give the same result as before. Planted faults: 86 from the first version of this plan and 38 more for the new drafts. All are caught.

The heads move when Thena corrects something. Then the plan is tried again with the new ones before anyone merges.
