# AEGIS activity and handoff

[Roadmap](ROADMAP.md) · [Session instructions](AGENTS.md) ·
[December 2026 archive](docs/archive/2026-12.md) ·
[Open PRs](https://github.com/RawiriJ21/AEGIS/pulls)

**Last checked 22 December 2026 NZ by Claude Code.** Base for #15 and #20–#26 is
`feature/wide-history` at `d04a103`. #27 is stacked on #26. All are open and unmerged.
[#8](https://github.com/RawiriJ21/AEGIS/pull/8) and [#7](https://github.com/RawiriJ21/AEGIS/pull/7) target other branches. `main` is 54 commits behind
`feature/wide-history`, so reaching it needs its own decision from Rawiri.

## Next session

1. Fetch and compare current PR heads with the table below. Check newer
   comments before duplicating any work.
2. Independent review of M1 (#26), then M2 (#27), then the B1 fix (#22).
   **M3 must not start before that review and Rawiri's go-ahead.**
3. P1 specification review and P2–P3 with fakes can continue in parallel.
4. Work on one ready item, update the checklist, and append the evidence below.
   If access is interrupted, record the last safe point and what remains.

| Item | Reviewed version | What remains |
| --- | --- | --- |
| P4 · [#15](https://github.com/RawiriJ21/AEGIS/pull/15) | `fcb7995` · fix pushed | Independent review of recovery evidence and benchmark weighting. Outside the five-PR suite |
| A · [#20](https://github.com/RawiriJ21/AEGIS/pull/20) | `54cee2a` · findings resolved | Await integration decision. Keep the pinned study unchanged |
| P1–P5 · [#21](https://github.com/RawiriJ21/AEGIS/pull/21) | `8a42e8f` · draft rehearsal | Review rules, protected endpoint, data source and durable journal. No real run |
| B1 · [#22](https://github.com/RawiriJ21/AEGIS/pull/22) | `dc52563` · fix pushed, not yet rechecked | Confirm the target-minute opening cases in both directions and at the exact level |
| B2 · [#23](https://github.com/RawiriJ21/AEGIS/pull/23) | `ce75402` · reviewed | Keep F3 separate from baseline. No real-data measurement run |
| M1–M5 · [#24](https://github.com/RawiriJ21/AEGIS/pull/24) | `2ff4e1d` · design reviewed | Block length and profit factor method were superseded by #27. Read #24 with that in mind |
| M1 · [#26](https://github.com/RawiriJ21/AEGIS/pull/26) | `f0d7f9d` · awaiting review | Check the ledger rules, bounds and four cost cases |
| M2 · [#27](https://github.com/RawiriJ21/AEGIS/pull/27) | `24ddecf` · awaiting review, stacked on #26 | Check the method, the failed first check and the known limit |

## Activity awaiting catch-up

Use NZ dates. Add an entry for each meaningful change, review, decision,
failed attempt or unfinished task. Attribute the work so another contributor
can resume it. New work on an existing PR gets a new revision entry.
Do not paste market data or long terminal output.

### 2026-12-22 NZ · Ideas · Claude Code · Waiting for Rawiri

- **Changed** Added six proposals to the idea inbox. Documentation only. None is approved.
- **Seen** Thena resolved the #22 finding, supports #26 and found two boundary bugs in #27. Thena is fixing
  those in a separate follow-up, so do not duplicate it. #27 should not be integrated before that.
- **Suggested order** Paper preparation (P1 to P3) before M3. Months missed cannot be recovered, while M3 can
  wait. The first possible decision is due by 5 January 2027 at 3.30 am NZDT, the second by 2 February.
- **Next** Rawiri to choose the order. Claude Code can independently review #15 and #21 meanwhile.
- [ ] Independent catch-up · reviewer, date, checked SHA, result

### 2026-12-22 NZ · M2 · Claude Code · Ready for review

- **Branch** `feature/confidence-ranges`, stacked on `feature/trade-ledger` · [#27](https://github.com/RawiriJ21/AEGIS/pull/27) · tested at `24ddecf`.
- **Changed** Added `confidence.py`, `confidence_check.py`, tests and a README section. A fixed plan sets the
  start, longest hold, block length and seed before outcomes are read.
- **Checks** 739 of 739 tests, 22 new. 15 of 15 planted faults caught after two tests were strengthened.
  `python3.13 -B confidence_check.py` is the coverage check, about a minute.
- **Negative finding** Declared check 1 (`1ebec07`, seed 20261223) **failed** 1 of 40 cells: uneven dates with
  eight blocks covered 92.6%. The error formula changed, the cases and pass mark did not. Check 2 (`c38c841`,
  seed 20261224) passed 40 of 40, from 94.2% to 95.7%.
- **Risks** Year-long shocks cut coverage to about 30%. `regimes.estimate` still uses the older error, so
  past ranges with few uneven blocks may be slightly narrow. No past result was changed or rerun.
- **Next** Review after #26. Decide whether eight holds per block suits monthly trades that never overlap,
  since a 21-session hold gives 168-session blocks.
- [ ] Independent catch-up · reviewer, date, checked SHA, result

### 2026-12-22 NZ · M1 · Claude Code · Ready for review

- **Branch** `feature/trade-ledger` from `d04a103` · [#26](https://github.com/RawiriJ21/AEGIS/pull/26) · tested at `f0d7f9d`.
- **Changed** Added `trade_ledger.py`, `payoffs.py`, tests and a README section. No existing report changed.
- **Checks** 717 of 717 tests, 23 new. The #24 example matches exactly. 18 of 18 planted faults caught after
  one new test.
- **Mistake recorded** The first commit, `82c9ad2`, was pushed with a failing test while its PR said all tests
  passed. The cause was a real rounding bug. It was fixed in `f0d7f9d` and the PR says so.
- **Open** Skipped trades cannot hold shadow results until M3. The ledger is in memory only. Saving belongs to P3.
- **Next** Independent review.
- [ ] Independent catch-up · reviewer, date, checked SHA, result

### 2026-12-22 NZ · B1 · Claude Code · Ready for recheck

- **Branch** `feature/breakout-reconciliation` · [#22](https://github.com/RawiriJ21/AEGIS/pull/22) · tested at `dc52563`.
- **Changed** A target minute that opens at or inside the level is a known retest. A target gap is not. An
  order the open cannot settle stays unknown. The rate is over entries beyond the level with known order.
- **Checks** 715 of 715 tests. The new test covers both directions and the exact touch, and fails on the old
  helper. The synthetic 89% did not change. Breakouts stay parked.
- **Next** Thena to confirm the finding is resolved.
- [ ] Independent catch-up · reviewer, date, checked SHA, result

### 2026-12-22 NZ · Integration check · Claude Code

- #15 and #20 to #27 merged cleanly in a scratch copy, before this documentation update. All 808 combined
  tests passed. Nothing was merged on GitHub. No real archive, 2026 input, reserve, key or order was used.
- B2 (#23) is unchanged at `ce75402`, with F2 and F3 still apart from the baseline.
- [ ] Independent catch-up · reviewer, date, checked SHA, result

### Copy for each update

```md
### YYYY-MM-DD NZ · Task ID · Contributor · In progress / blocked / ready for review

- Branch, base and PR link · last tested code SHA or local checkpoint
- Changed · files, behaviour and reason
- Checks · exact commands, outcomes, fixture or data scope, tests not run
- Decisions · approved by whom and when, open questions, restrictions
- Next · precise action or command, dependency, dirty files if interrupted
- [ ] Independent catch-up · reviewer, date, checked SHA, result
```

## How to clear the queue

Tick the catch-up box only after checking the named revision. Archive the
reviewed note with its evidence. Keep any unresolved work in the table or
as a new open entry. Link the new monthly archive here. A reviewed PR can
still be open. A merged change can still be disabled. Update those states
only after verifying them.
