# Daily shadow decisions

Run `python3.13 -B shadow_setup.py --demo`. The example is fictional.
It neither reads a data source nor writes a journal. No orders, monthly
changes, learned probabilities or new strategy rules are enabled.

## Four questions for each proposed strategy

1. **What?** One stable security ID per decision session, long or short.
   Name the experiment, rule, setup reason, regime and versioned score.
   The adapter supplies candidates. A score is never a probability.
2. **When to enter?** Version 1 only models a next regular open strictly
   inside the planned stop and target. Use the regular close as the signal
   cutoff and decide before the next open. Reject a stale or late plan.
   Any strategy with other timing needs a separately tested fill model.
3. **When to exit?** Freeze stop, target and a maximum of 1 to 20 scheduled
   sessions inclusive. Later adverse gaps use the actual open. Favourable
   gaps are capped at the target. The open precedes the day's range.
   A single touch fills at its level. Two unordered touches are unknown.
   Otherwise exit at the last allowed close. The close timestamp for an
   intraday touch is an upper bound and cannot be used for intraday sizing.
4. **When to do nothing?** Preserve the decision reason. Abstentions
   replay on the identical path in a separate M1 shadow record. A capacity
   exclusion remains unscored. A gap veto means no entry. A missing first
   bar means uncertain participation and a later gap in coverage means
   uncertain payoff. These remain distinct.

Two touches leave exactly two possible exits. Both are kept as limits, so M1 can show the worst and best result.
Name every split, payout or other corporate action in `actions`. A trade still open on that day has an unknown payoff. Daily bars alone
make a 2 for 1 split look like a 50% fall, and a win for a short. The receipt also names the fill model, so a later change to it is noticed.

## Review boundary

Freeze one batch before seeing prices. Keep its receipt and the exact
plans together. Replay verifies the receipt and accepts only the scheduled
instrument/date pairs after the latest horizon closes. Pass explicit
incremental USD carry per share for each session, including any opening
exit. Later bars cannot change a closed trade. Send the returned ledger to
M1 or M3 with the same baseline costs. Keep reasons keyed by candidate ID.
The demo includes a gap loss, a profitable skipped short and a long with
uncertain ordering. Simulated fills cannot establish profitability.

A digest detects edits against a retained copy. It cannot prove when the
caller made the plans or that the caller supplied the entire universe.
No forward evidence is created. Real operation needs an independently
timestamped receipt, a complete roster including empty dates, evidence of
source availability and revisions, corporate actions, borrow, liquidity
and portfolio limits. No live price or paper adapter exists here. Preserve
the monthly control, keep historical and prospective evidence separate,
and use different adapters for pairs or intraday signals.
