# AEGIS activity and handoff

[Roadmap](ROADMAP.md) · [Session instructions](AGENTS.md) ·
[December 2026 archive](docs/archive/2026-12.md) ·
[Open PRs](https://github.com/RawiriJ21/AEGIS/pulls)

**Last checked 22 December 2026 NZ by Thena.** Current base for #15 and
#20–#24 was `feature/wide-history` at `d04a103`. Those PRs were open.
The older [#8](https://github.com/RawiriJ21/AEGIS/pull/8) and
[#7](https://github.com/RawiriJ21/AEGIS/pull/7) target different branches.
Check ancestry and base changes before integrating. No merge is implied.

## Next session

1. Fetch and compare current PR heads with the table below. Check newer
   comments before duplicating any work. If #22 has moved, inspect the new
   diff and run the mirrored fixtures first.
2. Confirm Rawiri's scope decision for M1 and M2. The engineering review
   supports both in order. P1 specification review can continue independently.
3. Work on one ready item, update the checklist, and append the evidence below.
   If access is interrupted, record the last safe point and what remains.

| Item | Reviewed version | What remains |
| --- | --- | --- |
| P4 · [#15](https://github.com/RawiriJ21/AEGIS/pull/15) | `fcb7995` · fix pushed | Independent review of recovery evidence and benchmark weighting. Outside the five-PR suite |
| A · [#20](https://github.com/RawiriJ21/AEGIS/pull/20) | `54cee2a` · findings resolved | Await integration decision. Keep the pinned study unchanged |
| P1–P5 · [#21](https://github.com/RawiriJ21/AEGIS/pull/21) | `8a42e8f` · draft rehearsal | Review rules, protected endpoint, data source and durable journal. No real run |
| B1 · [#22](https://github.com/RawiriJ21/AEGIS/pull/22) | `288de1b` · follow-up needed | [Target bar opens inside](https://github.com/RawiriJ21/AEGIS/pull/22#pullrequestreview-6455601297). Test both directions and exact touch |
| B2 · [#23](https://github.com/RawiriJ21/AEGIS/pull/23) | `ce75402` · reviewed | Keep F3 separate from baseline. No real-data measurement run |
| M1–M5 · [#24](https://github.com/RawiriJ21/AEGIS/pull/24) | `2ff4e1d` · design reviewed | [Five recommendations](https://github.com/RawiriJ21/AEGIS/pull/24#pullrequestreview-6455603687). Start with ledger and payoff tests once authorised |

## Activity awaiting catch-up

Use NZ dates. Add an entry for each meaningful change, review, decision,
failed attempt or unfinished task. Attribute the work so another contributor
can resume it. New work on an existing PR gets a new revision entry.
Do not paste market data or long terminal output.

### 2026-12-22 · M1, M2 · Claude Code · In progress

- Rawiri approved building M1 and M2 on 22 December 2026, offline and on generated data, in separate PRs.
  Stop for review before M3.
- Branches `feature/trade-ledger` from `d04a103`, then `feature/confidence-ranges` on top of it.
- Next: M1 schema, payoff measures and tests.

### 2026-12-22 · DOC1 · Thena · Ready for independent check

- **Branch** `feature/project-roadmap` from `feature/wide-history` at `d04a103`.
- **Work** Added the roadmap, shared activity log, archive and startup
  instructions. Linked the roadmap from README. Documentation only.
- **Evidence** See the documentation PR for the exact revision, link checks
  and combined suite. This entry is in the initial documentation commit.
- **Decision needed** Rawiri to confirm whether M1 and M2 should start.
- **Next** Check the links and priorities, fetch current reviews, then add
  your first activity entry. Preserve all unresolved items in the table.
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
