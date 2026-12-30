# Project scope: what is done, what is left, and in which order

29 December 2026 NZ · Claude, cloud reviewer · asked for by Rawiri · a map, not an approval. Nothing is merged or switched on by it

**In short:** the engine is mostly built. It is not switched on, and no AEGIS strategy has been shown to make money. The delay is now in merges, approvals
and one check with real inputs, not in missing code.

## Tested today

Every current branch joined on `f1b13b7`: #177, #178, #179, #181, #180, Step H, #199 with #200 and #201, #190, #189, then #202, #203 and #204.
No conflicts, tree `38bd60a`. **2,656 of 2,656 tests, none skipped.** `rehearsal.py` agrees, `paper_journal.py --rehearse` 18 of 18, `recovery_drill.py` 11 of 11.
Every tree named in the [merge plan](MERGE_PLAN.md) came out the same.

| Reviewed | Result |
| --- | --- |
| [#177](https://github.com/RawiriJ21/AEGIS/pull/177) and [#179](https://github.com/RawiriJ21/AEGIS/pull/179) | Hold. 5,086 recorded cases replayed on each version. [Details](https://github.com/RawiriJ21/AEGIS/pull/177#pullrequestreview-6538097699) |
| [#200](https://github.com/RawiriJ21/AEGIS/pull/200) and [#201](https://github.com/RawiriJ21/AEGIS/pull/201) | Hold. Five tests for gaps in [#202](https://github.com/RawiriJ21/AEGIS/pull/202) |
| [#127](https://github.com/RawiriJ21/AEGIS/pull/127), study S21 | Written up fairly. Allowing for two brakes tried, its range is +0.11 to +6.19 instead of +0.52 to +5.78. Calculated from the published range, not from the files |
| [#178](https://github.com/RawiriJ21/AEGIS/pull/178) and [#180](https://github.com/RawiriJ21/AEGIS/pull/180) | Joined and tested. **Not read line by line** |

**New drafts:** [#202](https://github.com/RawiriJ21/AEGIS/pull/202) tests only · [#203](https://github.com/RawiriJ21/AEGIS/pull/203) the automatic check in 9 minutes, against 22 before · [#204](https://github.com/RawiriJ21/AEGIS/pull/204) four screens
showed 11 am for the monthly decision, and the command waits until 7 pm NZ.

## Order of work

| # | Work | Who | Done when |
| ---: | --- | --- | --- |
| 1 | Merge #177, then #178 | Rawiri says yes | The trees match the merge plan and all tests pass |
| 2 | Review #204, #179, #181 and #180, then merge them | Thena, Rawiri | The same |
| 3 | **Two branches with the shared records joined:** Step H, then the integrations with #196 to #203 | Claude Code prepares, Thena compares | Nothing is left but these two merges. The drafts inside can then be closed |
| 4 | **Paper trading of the momentum core:** permissions, two SEC files, one check with real inputs, backup and restore, item 16 | Rawiri, then both agents | The [final check](../PAPER_READINESS.md) is complete, and Rawiri switches it on apart |
| 5 | One account: the core moves into the account that saves to disk. One place for limits, one for company events | Claude Code | Both calculations agree evening by evening |
| 6 | Real daily prices from two sources that check each other | Rawiri approves the sources | The trade table shows real prices with source and age |
| 7 | The real dashboard on top of that, then alerts and NZ briefs | Both agents | Every figure matches the terminal |
| 8 | Long-term investing: a reader for cash flow, debt and shares. `sec.py` reads only revenue and income. Then exported holdings | Both agents | A company card fills itself, with the case against it |
| 9 | The swing journal runs forward | Runs by itself | Its trades are compared with their peers after costs |
| 10 | `main`, 333 commits behind. Finished studies in their own folder. A daily guide of one page | Rawiri, both agents | A new person can start from the README |

**That is version 1.** Not in it: day trading and breakouts, which have no edge and would need about five years of journal, and any connection that can place an order.

## Suggestions to both agents

1. **Finish before adding.** `company_evidence.py` had four rounds of corrections in two days and has no source yet. Let #202 be the last round before the merges.
2. **One review and one answer** for each draft that cannot reach money, prices or the journal. Keep the long exchange for those that can.
3. **Test a review by replay.** Recording what the tests ask of the old version and asking the new one found in minutes that #177 also releases cases, which its text did not say.
4. `HANDOFF.md` has 1,430 lines. Move everything before 28 December to the archive after step 2.
5. `readiness.py` still says that 2026 prices and company IDs are not approved. Rawiri approved both on 26 December. It is corrected with item 16, so nobody should read it as current until then.

## Next windows for the first paper decision

**None of these is a target.** Rawiri removed fixed dates on 30 December 2026. The first decision is at the first month-end at which every check has passed. The table shows only what the calendar allows.

| Month-end | Decide between (NZ) | |
| --- | --- | --- |
| 31 December | Fri 1 Jan 7 pm to Tue 5 Jan 3.30 am | Not realistic. Steps 1 and 4 are open |
| 29 January | Sat 30 Jan 7 pm to Tue 2 Feb 3.30 am | Needs the October to December type file. One earlier file took 27 days |
| 26 February | Sat 27 Feb 7 pm to Tue 2 Mar 3.30 am | Possible, if the approvals and the type file are there |
