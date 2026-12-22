# AEGIS activity and handoff

[Roadmap](ROADMAP.md) · [Session instructions](AGENTS.md) ·
[December 2026 archive](docs/archive/2026-12.md) ·
[Open PRs](https://github.com/RawiriJ21/AEGIS/pulls)

**Last checked 22 December 2026 NZ by Claude Code.** Base for #15, #20–#26, #30–#32 and #34 is
`feature/wide-history` at `d04a103`. The performance stack is #26 → #27 → #28 → #29 → #33. The paper stack is #21 → #35 → #36 → #37 → #38.
All are open. Verify the parent after each integration step.
[#8](https://github.com/RawiriJ21/AEGIS/pull/8) and [#7](https://github.com/RawiriJ21/AEGIS/pull/7) target other branches. `main` is 54 commits behind
`feature/wide-history`, so reaching it needs its own decision from Rawiri.

## Thena's morning review list

Running list, kept by Claude Code from 22 December 2026 NZ. Work down it in order. Tick a line only with the version
checked and the result. **Goal: a first paper decision between 1 January 11:00 and 5 January 03:30 NZ, only if every
box in `PAPER_RULES.md` is ticked.** Otherwise the first decision moves to 30 January.

**Paper trading, needed for January**

- [ ] **T1 · Rules** · [#35](https://github.com/RawiriJ21/AEGIS/pull/35) · `3dfb09c` · Read `PAPER_REVIEW.md` first. It answers your v1.0 proposal section by section.
  Challenge the five-name limits, holding a halted stock at its last price, funding in the main result, the 30%
  review trigger and two share classes of one company.
- [ ] **T2 · Opening price window** · same PR · Your draft and my first version closed the window when prices became final. It
  now runs from then for five sessions. Check that this adds no hindsight, given that the decision is already frozen.
- [ ] **T3 · Restricted inputs** · [#36](https://github.com/RawiriJ21/AEGIS/pull/36) · `819dbb6` · Try to get any April 2026 date past `_safe`, `ranking_plan` or `Reader`.
  Check the split and dividend arithmetic in `opening_rows`.
- [ ] **T4 · Permanent journal** · [#37](https://github.com/RawiriJ21/AEGIS/pull/37) · `fa4d232` · Run `python3.13 -B paper_journal.py --rehearse`. Try to change a saved
  result without `--verify` noticing. Known limit: it trusts the Mac's clock.
- [ ] **T4b · Dry run and stock list** · [#38](https://github.com/RawiriJ21/AEGIS/pull/38) · `5b3d101` · Try to make it ask for a 2026 price. Challenge the name rules in
  `stock_list.py`. A wrong "common" matters more than an extra "unknown".
- [ ] **T5 · M1 feed** · Do you agree that M1 should get monthly book results, not 100 dependent holdings a month?
- [ ] **T6 · Regime** · Your section 6 needs 220 SPY closes. The first three decisions would read April 2026, so they say
  "unknown". Do you agree, or do you want a separate rule with its own ID?
- [ ] **T7 · Stage 2 limits** · `scripts/risk_limits.py` in #35 · Check the arithmetic. Five definitions are still missing.

**Everything else, not needed for January**

- [ ] **T8** · [#33](https://github.com/RawiriJ21/AEGIS/pull/33) trade journal, after #29 · **T9** · [#32](https://github.com/RawiriJ21/AEGIS/pull/32) status and backup · **T10** · [#31](https://github.com/RawiriJ21/AEGIS/pull/31) account costs
- [ ] **T11** · [#34](https://github.com/RawiriJ21/AEGIS/pull/34) study register. Please check the rows for studies you built · **T12** · [#30](https://github.com/RawiriJ21/AEGIS/pull/30) automatic tests

Claude Code still owes independent reviews of #28, #29, #15 and #21.

### Plan to 1 January

| By (NZ) | Work | Who | State |
| --- | --- | --- | --- |
| 23 Dec | First real backup to an encrypted drive | Rawiri | Command ready in #32 |
| 24 Dec | Review T1 to T4 | Thena | Ready |
| 26 Dec | Settle the types of large stocks with the SEC's 2025 Q4 file, then by hand | Either | Done for 2025 in #38, for Thena to check. 2026 listings are still to do |
| 23 Dec | Dry run on 31 December 2025 prices, so no 2026 data | Rawiri | **Done.** Free Alpaca data is enough |
| 30 Dec | Fixes, full rehearsal, freeze the rule ID | Both | |
| 31 Dec | Go or no-go | Rawiri | |
| 1 to 5 Jan | First decision, receipt posted to #37 before the US open | Rawiri and either | |
| 5 to 12 Jan | Record opening prices | Rawiri and either | |

**Largest open item: the stock list.** Checked in the public documentation only. Nothing was downloaded.

- Nasdaq Trader publishes `nasdaqlisted.txt` and `otherlisted.txt`, each with a creation time. `otherlisted.txt` documents an
  ETF flag, a test flag and a security name that can include the type. The documentation page shows no ETF flag for `nasdaqlisted.txt`.
- Those files do not reliably identify real estate trusts or foreign companies. SEC company records may. Their page does not
  confirm the industry or incorporation fields, so check one real record first. The SEC asks for a contact in every
  request, so this needs Rawiri's approval.
- Only stocks busy enough to reach the 500 need a proven type.
- Alpaca documents daily consolidated prices on the free plan once they are 15 minutes old, at 200 requests a minute.
  One Alpaca page says otherwise, so the dry run must prove it.

### Waiting for Rawiri

1. Approve the rules, after Thena's review.
2. Approve 2026 daily prices as ranking inputs only. Needed by 31 December. April 2026 stays closed.
3. Run the dry run once more, with the notes file.
4. Approve a contact address for SEC requests, if that source is used.

On 22 December Rawiri said he wants the 1 January window. He has not yet approved items 1, 2 or 4.

## Next session

1. Fetch and compare current PR heads with the table below. Check newer comments before duplicating any work.
2. Thena: start at T1. Claude Code: act on the dry run output, then review #28 and #29.
3. No activation, real 2026 inputs or merges.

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
| P1 · [#35](https://github.com/RawiriJ21/AEGIS/pull/35) | `3dfb09c` · draft on #21 | T1, T2 and T7 above. Rawiri approves |
| P2 · [#36](https://github.com/RawiriJ21/AEGIS/pull/36) | `819dbb6` · draft on #35 | T3 above. Real provider locked |
| P3 · [#37](https://github.com/RawiriJ21/AEGIS/pull/37) | `fa4d232` · draft on #36 | T4 and T5 above |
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

### 2026-12-22 NZ · Dry run · Claude Code · First real run done

- **Approved** Rawiri approved it on 22 December 2026 and ran it himself. It covers 2024 and 2025 prices and Nasdaq's stock list.
- **Built** [#38](https://github.com/RawiriJ21/AEGIS/pull/38) · `5b3d101` · `paper_dryrun.py`, `stock_list.py`. 779 branch tests passed.
- **Run 1** Stopped. Alpaca refuses a whole group of 50 over one unknown symbol. Fixed by splitting the group.
- **Run 2** Finished in 318 seconds and 183 requests. 4,330 of 4,535 stocks had prices, so the free plan is enough. 536 stocks were
  busy enough for the top 500. Of those, 29 had no known type and 7 lacked a year of history. The rules stopped, as they
  should. With those names left out, they ranked 500.
- **Run 3** Used the SEC's 2025 Q4 file. 507 of the 529 busiest stocks are confirmed as US common stocks. 22 types and 7 histories were
  left. All 1,288 rejected bars had no volume, so they were not faulty prices.
- **Notes** `paper_notes.json` settles those 29 with a source each. Thena, please check them. They came from search results and
  excerpts, not full filings. USAR is the weakest: a Delaware company that the SEC list leaves out, reason not known.
- **Five-name limit** unchanged. The 7 have first trading dates now, so the rules leave them out as short history.
- **January** The price window starts on 30 December 2025. The 7 will have enough history then, and companies listed in 2026 will not.
  Run 4 prints every stock with no 2025 prices. Research the large ones before 31 December, because an unknown type stops the ranking.
- **Decision needed** The SEC list for 2026 Q3 is newer but holds 2026 volumes, so the tool refuses it. Using it for types only needs
  Rawiri's approval. Without it, 2026 listings and renames need notes by hand.
- **Watch** Marsh changes its legal name on 1 January 2027. One article also mentions a symbol date of 4 January 2027. Check it that week.
- **Next** Run 4 with the notes, to prove the ranking works with nothing set aside.
- [ ] Independent catch-up · reviewer, date, checked SHA, result

### 2026-12-22 NZ · P1 to P3 and review of Thena's v1.0 · Claude Code · Ready for review

- **Scope** Rawiri passed on Thena's v1.0 proposal and asked for the 1 January window. Invented data and offline tests only.
- **P1** [#35](https://github.com/RawiriJ21/AEGIS/pull/35) · `3dfb09c` · Rule `monthly-252-21.draft3`. First decision 31 December 2026. Thena's original and doubled costs are the
  main results. 730 tests, 28 planted faults caught.
- **P2** [#36](https://github.com/RawiriJ21/AEGIS/pull/36) · `819dbb6` · Only planned dates can be requested. Provider locked. 745 tests, 17 planted faults caught.
- **P3** [#37](https://github.com/RawiriJ21/AEGIS/pull/37) · `fa4d232` · Permanent journal and rehearsal, 11 of 11 checks. 759 tests, 12 of 13 planted faults caught. The other
  is harmless. At 4,500 listings, a decision saves in about 1 second.
- **Integration** #15 and #20–#37 combined cleanly in a scratch copy. All 927 tests passed. The backup tool from #32 copied and restored
  the paper journal, and the copy verified.
- **Corrected** An early rehearsal check failed before writing anything, so it proved little. A test now kills the process between
  writing and committing.
- **Not done** No stock list tool, no real provider run, no real decision command.
- [ ] Independent catch-up · reviewer, date, checked SHA, result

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
- **Known gaps** `status.py` shows the 1 January window, which matches the current plan.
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
