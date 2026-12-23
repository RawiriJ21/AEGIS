# AEGIS forward momentum | Step C

**Draft 1 for review.** Rawiri selected the top 100 against all 500. The other
choices below are proposals. This PR rehearses the workflow with invented
listings and prices. It makes no market requests and places no orders. Step B
stays paused. Neither the Step A result nor the April intraday reserve changes.

```sh
python3.13 -B forward_paper.py --schedule
python3.13 -B forward_paper.py --demo
python3.13 -B forward_paper.py --demo --json
```

The schedule is a calendar check. It neither schedules jobs nor certifies data
availability. The demo uses a temporary private SQLite journal and deletes it
on completion. Its dollar values illustrate bookkeeping only. There is no
command to import market data, submit orders or change the system clock.

## First decision

Use the scheduled US month-end on 31 December 2026. Wait one hour after
the regular close. The earliest decision is **1 January 2027 at 11 am NZDT**.
Record it strictly before the next regular US open on 4 January, which is
**5 January at 3.30 am NZDT**. The decision can be recorded days before that
deadline. No need to be awake at the opening bell to log it. Confirm the
exchange calendar before activation. A missed deadline means no backfill.

| Input | US sessions for that decision |
| --- | --- |
| Adjusted closes for momentum | 30 December 2025 and 1 December 2026 |
| Raw closes and volumes for liquidity | 7 October through 31 December 2026, 60 sessions |
| First possible simulated opening prices | 4 January 2027 |
| Second decision and opening prices | 29 January and 1 February 2027 |

Use 2026 daily data only for the approved screen and ranking. No historical
2026 portfolio returns, trade simulations or alternative rankings. A future
adapter must request only the required dates. Never fetch one continuous
year and discard protected rows later. The **30 April 2027** decision needs
the **29 April 2026** adjusted close. The draft blocks this dependency before
ranking and will not resume past a missing record. Resolve that daily endpoint
policy before activation. The intraday reserve remains closed regardless.

## Rules to freeze before the first real decision

1. Capture a dated list of then-listed US domestic common shares each month.
   Exclude funds, units, preferred shares, REITs, ADRs and foreign issuers.
   Preserve the original roster with exclusion reasons, identity evidence and
   retrieval times. Use a stable share-class ID. An ambiguous identity or
   unknown classification blocks the decision. Never use eventual survivors.
   Document verifiable new listings without enough history separately.
2. For eligible histories, require complete, positive raw close and consolidated
   volume pairs for all 60 scheduled sessions through the decision. Require
   a raw last close of at least $5. Select the 500 highest medians of daily
   raw close times share volume. Break ties by ascending stable ID.
3. Rank those 500 by adjusted close at T−21 divided by adjusted close at T−252,
   less one. Use adjustments known at decision time. The code sorts the exact
   ratio, which gives the same order. Break ties by ascending stable ID.
   Use equal target weights of 1% across the first 100 and 0.2% across all
   500 in the benchmark. Keep the same dates and cost assumptions. No vetoes,
   stops, replacements or breakout signals.
4. Save the inputs, provenance, rule version, decision time, full ranking,
   exclusions and both sets of target weights before observing opening prices.
   Weights specify the trades in advance. Fractional units depend on the
   opening marks. An opening mark is a hypothetical price and does not prove
   an executable fill.
5. Rebalance at the following regular open. Update all old positions first,
   including dropped names. Charge 5 bp on each dollar bought or sold after
   netting retained holdings. Apply the existing 5% annual funding assumption
   to previous invested NAV for actual calendar days divided by 365. Also run
   a separate book with both rates doubled. No short positions or leverage.
   Both books start with one dollar. Solve for equal allocations after fees so
   expenses never create a negative cash balance.
6. If a required price or exit is unresolved, withhold both results. Preserve
   the frozen instruction and stop. No assumed sale at the last close, free
   replacement or redistribution. Reconcile any economic event before resuming.
7. Report both book values and the cumulative net difference per starting
   dollar, plus turnover, funding, trading costs and exceptions. For the actual
   pilot also retain drawdown at observation dates and concentration by issuer
   and sector. Review operational failures independently of returns. A year of
   observation cannot settle the small expected edge in WIDE_SAMPLE.md.
   Record any future rule change under a fresh ID and keep the original history.

## What still needs review and integration

The demo starts with a supplied set of fictional eligible identities and
histories. It cannot establish market coverage. Production needs a dated roster
source, evidence of exclusions, a restricted daily input reader, trusted clock
checks at capture and commit, and a persistent private journal outside Git.
The rehearsal uses offset-aware injected times. Each journal row is unique
by decision and event. A checksum detects accidental changes. A local database
owner can still modify both data and checksums.

The simulation assumes no corporate actions. Before real observations,
reconcile splits, distributions, mergers, suspensions and final settlements
against stable IDs and dated evidence. Do not use raw opening ratios across
an unresolved action. Add the risk reports and a recovery procedure for
interrupted observations. Review these choices with Rawiri and record the
approved version before enabling any market inputs.

## Separate breakout work for Claude Code

Start from the latest feature/wide-history in a clean worktree on
feature/breakout-reconciliation. Keep changes isolated from forward momentum.
First add independent synthetic tests for the existing strict first break,
next-minute open, original stop and target, 30-minute cap, 4 bp full spread and
3 bp slippage per side. Check long and short symmetry, gap-through stops,
same-minute ambiguous exits, missing bars, 09.30 breaks, early closes, the
exact cap boundary and daily versus minute opening conflicts. Check each
candidate appears once as modelled, no entry or unknown. Keep guarded replays
separate. Reconcile terminal and JSON totals and stress costs.

Use generated fixtures only. No new performance study, parameter search,
network refresh, keys, reserve access, rule changes or order submission.
Report any discrepancy with the smallest reproducer, run the full offline
suite and open a separate PR against feature/wide-history. Leave it unmerged.
