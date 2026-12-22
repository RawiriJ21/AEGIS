# AEGIS activity and handoff

[Roadmap](ROADMAP.md) · [Session instructions](AGENTS.md) ·
[December 2026 archive](docs/archive/2026-12.md) ·
[Open PRs](https://github.com/RawiriJ21/AEGIS/pulls)

**Last checked 22 December 2026 NZ by Claude Code.** Base for #15, #20–#26, #30–#32 and #34 is
`feature/wide-history` at `d04a103`. The performance stack is #26 → #27 → #28 → #29 → #33. The paper stack is #21 → #35.
All are open. Verify the parent after each integration step.
[#8](https://github.com/RawiriJ21/AEGIS/pull/8) and [#7](https://github.com/RawiriJ21/AEGIS/pull/7) target other branches. `main` is 54 commits behind
`feature/wide-history`, so reaching it needs its own decision from Rawiri.

## Next session

1. Fetch and compare current PR heads with the table below. Check newer
   comments before duplicating any work.
2. Independently check #28 then #29. No M4 work or real market inputs in this scope.
3. Review the paper rules in #35 on #21. Rawiri then decides on the rules, the
   2026 ranking inputs and the start date. P2–P3 with fakes can continue in parallel.
4. Work on one ready item, update the checklist, and append the evidence below.
   If access is interrupted, record the last safe point and what remains.

| Item | Reviewed version | What remains |
| --- | --- | --- |
| P4 · [#15](https://github.com/RawiriJ21/AEGIS/pull/15) | `fcb7995` · fix pushed | Independent review of recovery evidence and benchmark weighting. Included in the 830-test scratch check |
| A · [#20](https://github.com/RawiriJ21/AEGIS/pull/20) | `54cee2a` · findings resolved | Await integration decision. Keep the pinned study unchanged |
| P1–P5 · [#21](https://github.com/RawiriJ21/AEGIS/pull/21) | `8a42e8f` · draft rehearsal | Review rules, protected endpoint, data source and durable journal. No real run |
| B1 · [#22](https://github.com/RawiriJ21/AEGIS/pull/22) | `dc52563` · rechecked | Target bar opening and exact touch cases resolved. Breakouts stay parked |
| B2 · [#23](https://github.com/RawiriJ21/AEGIS/pull/23) | `ce75402` · reviewed | Keep F3 separate from baseline. No real-data measurement run |
| M1–M5 · [#24](https://github.com/RawiriJ21/AEGIS/pull/24) | `2ff4e1d` · design reviewed | Block length and profit factor method were superseded by #27. Read #24 with that in mind |
| M1 · [#26](https://github.com/RawiriJ21/AEGIS/pull/26) | `f0d7f9d` · reviewed | The main ledger remains separate from shadows |
| M2 · [#27](https://github.com/RawiriJ21/AEGIS/pull/27) | `24ddecf` · reviewed | Include #28 before integration. Keep eight holds per block until a different design is validated |
| M2 follow-up · [#28](https://github.com/RawiriJ21/AEGIS/pull/28) | `b6eaaab` · awaiting review | Recheck both calendar endpoints and proportional blocks |
| M3 · [#29](https://github.com/RawiriJ21/AEGIS/pull/29) | `1e8bc58` · awaiting review | Review matched skips, missing outcomes and state differences. See below |
| P1 · [#35](https://github.com/RawiriJ21/AEGIS/pull/35) | `ac73027` · draft on #21 | Review the exception rules, limits and review trigger. Rawiri approves |
| I-01 · [#30](https://github.com/RawiriJ21/AEGIS/pull/30) | `f56971e` · awaiting review | Other PRs are only checked once it is merged into the base |
| I-02, I-03 · [#32](https://github.com/RawiriJ21/AEGIS/pull/32) | `70ab2f1` · awaiting review | Rawiri's first real backup |
| I-04 · [#33](https://github.com/RawiriJ21/AEGIS/pull/33) | `d00247e` · on #29 | Review after #29 |
| I-05 · [#31](https://github.com/RawiriJ21/AEGIS/pull/31) | `923be15` · awaiting review | Rawiri's broker fees |
| I-06 · [#34](https://github.com/RawiriJ21/AEGIS/pull/34) | `bf23451` · awaiting review | Thena checks the rows for studies they built |

## Activity awaiting catch-up

Use NZ dates. Add an entry for each meaningful change, review, decision,
failed attempt or unfinished task. Attribute the work so another contributor
can resume it. New work on an existing PR gets a new revision entry.
Do not paste market data or long terminal output.

### 2026-12-22 NZ · I-01 to I-06, P1 · Claude Code · Ready for review

- **Approved** Rawiri approved all six ideas and paper trading preparation on 22 December 2026.
  No activation, real 2026 inputs, orders or merges.
- **P1** [#35](https://github.com/RawiriJ21/AEGIS/pull/35) · `ac73027` · draft on #21 · `paper_rules.py`, `PAPER_RULES.md`. Same formula as version 1.
  Problems found in #21: one missing open blocks both books, a missed month (April 2027 is one) stops the
  pilot for good, one short history stops the ranking, and 5% funding is charged on an unborrowed book.
  Version 2 sets a rule for each. Thena's files are unchanged. 729 tests, 22 planted faults caught.
- **Ideas** CI [#30](https://github.com/RawiriJ21/AEGIS/pull/30), 694 tests and one passing GitHub run. Costs [#31](https://github.com/RawiriJ21/AEGIS/pull/31), 703 tests. Status and
  backup [#32](https://github.com/RawiriJ21/AEGIS/pull/32), 710 tests. Trade journal [#33](https://github.com/RawiriJ21/AEGIS/pull/33), 776 tests. Study register [#34](https://github.com/RawiriJ21/AEGIS/pull/34), 696 tests.
- **Integration** #15 and #20–#35 combined without conflicts in a scratch copy. All 897 tests passed.
- **Real folder** Status was run read-only. A throwaway backup of 25 databases and 285 records was restored,
  matched and deleted. No lasting backup exists.
- **Known gaps** `status.py` still shows version 1's 1 January window. Change it once Rawiri picks a version.
  Figures for studies S02 to S06 were never recorded in Git. The journal cannot detect records removed from
  its end without a backup. Costs are not yet joined to the journal.
- **Not done** #28 and #29 were not independently reviewed in this session. #33 relies on both. #15 and #21
  still need a full review.
- **Next** 1. Review #28, then #29, then #33. 2. Thena challenges #35. 3. Rawiri decides on the rules, 2026
  ranking inputs and start date. 4. Build P2 and P3 with fakes.
- [ ] Independent catch-up · reviewer, date, checked SHA, result

### 2026-12-22 NZ · M2 follow-up and M3 · Thena · Ready for review

- **Scope** Rawiri requested M3. Reviewed #26, #27 and #22 before starting.
  No new market data, private files, keys or orders. No remote merges.
- **M2 follow-up** `feature/confidence-guards` on #27 · [#28](https://github.com/RawiriJ21/AEGIS/pull/28) · `b6eaaab`.
  Refuse off-calendar fills and withhold spurious point intervals for proportional
  gains and losses. Two regression tests failed in five places before the fix.
  All 741 tests now pass. Original and corrected `python3.13 -B confidence_check.py`
  output matched byte for byte. All 40 required cells passed. Year-long shocks
  still gave only 29.5–34.7% coverage. Keep this warning visible.
- **M3** `feature/abstention-regimes` on #28 · [#29](https://github.com/RawiriJ21/AEGIS/pull/29) · `1e8bc58`.
  Separate shadow events, exact matched random skips, four cost cases and
  date-weighted state comparisons. The first hold test supplied a one-day fill
  instead of the intended overnight hold. Corrected the fixture. 20 targeted
  tests, 761 branch tests and 11 temporary fault checks passed. The contrast
  check declared at `4db3c3b` passed 18/18 cells (94.48–96.85%).
- **Integration** #15 and #20–#29 including #25 at `25b0d92` combined cleanly
  in a separate local checkout. All 830 tests passed with `python3.13 -B -m unittest`.
- **Next** Recheck #28 then #29. Run `python3.13 -B abstention.py --demo`
  and `python3.13 -B regime_check.py`. Verify exclusion of incomplete groups
  and covariance on shared blocks. P1–P3 can continue with fictional inputs.
  Review the six ideas and integration order with Rawiri separately.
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
