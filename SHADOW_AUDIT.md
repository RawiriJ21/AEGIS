# Four reports on the same trades

Run `python3.13 -B shadow_audit.py --demo`. `--seed` gives another invented
market and `--json` everything. In code use `shadow_audit.audit(journal)`.
It only reads. Invented data, no order, no change of a rule.

## What it joins

| Question | Report | Trades |
| --- | --- | --- |
| What did the skipped trades cost or save? | [M3 value](OPPORTUNITY_VALUE.md) | skipped, against taken |
| How fragile is the average? | [Downside](PAYOFF_DOWNSIDE.md) | taken |
| What did stop and target change? | [Exits](EXIT_ATTRIBUTION.md) | taken, and skipped apart |

All of them get the candidates, results, bars and corporate actions that the
[journal](SHADOW_JOURNAL.md) saved, for the same sessions. Sessions that still
wait for results are left out of all of them together.

## What must hold before it answers

1. The journal repeats from its own inputs.
2. The exit comparison starts from exactly the results in the journal.
3. The mean net payoff of the taken trades is the same number in all reports
   that show it, for each side and each cost case. Otherwise it stops.
4. One unresolved session withholds the pooled exit comparison. Each side
   names the status of its whole group in `overall`.

Every session has one vote, as in M1. `benefit_per_fill` gives every trade one
vote. If the signs differ, `sign_depends_on_weight` is true.

## What it cannot say

- **The control is not neutral.** It stays in the market longer. See
  `sessions_held`. In a trending market leaving sooner is a gain or a loss of
  its own, without any skill in the levels. Judge an exit rule with the
  [fairer control](EXIT_CONTROL.md) instead.
- **Do not add the exit gains of skipped trades to those of taken trades.**
  A skipped trade had no money in it.
- **A late bar.** `journal.late(...)` adds prices that were missing after an
  exit. They complete the comparison and never touch a result: everything saved
  before must be repeated exactly, or the record is refused. Rawiri decided
  this on 26 December 2026.
- **Overlapping trades** make the sessions dependent. There is no confidence
  range here. The method for one failed its test, see S17.
- The demo uses seed 3, the first market in which a taken setup is filled. In
  seeds 1 and 2 none is, and the shared averages have nothing to compare.

## A large move after an exit

When a share opens 25% or more away from its last close after we have left it, the comparison stops. It may be a real move, or a split in disguise. **`journal.release(...)`** lets a real one in, when both of these agree:

1. **Another price source** shows the same two prices, within 1%. A source with the same name does not count.
2. **A list or notice of corporate actions** that covers that very day shows none.

It saves both, their times and who decided. A split found later withholds the move again. Only a move *after* a known exit can be released, so **no result of a trade ever changes**. One source alone is never enough. The same name in other capitals, widths or accents is the same source, and "unknown" is none. A release that an older version accepted without such proof stays in the journal and counts for nothing. The original source must be named too. A source mixing Latin, Greek or Cyrillic letters waits for review. Different labels alone cannot prove different publishers. A whole name in look-alike letters, such as CBOE typed on a Russian keyboard, still passes.
Suggested on 26 December 2026 and built when Rawiri asked to build what can be built. The 1% limit is a choice for Thena to challenge: the smallest common split that hides here (4 for 3) moves a price by 25%.
