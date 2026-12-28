# Comparing results fairly

Batch 4 of the integrations, 28 December 2026. [fair_comparison.py](fair_comparison.py). It stands on Steps P, F and G. **Invented data only. No benchmark, pass mark or recorded result changed, and no study was run.**

```bash
PYTHONPATH=. python3.13 -B fair_comparison.py --demo
```

## When two results may be compared

| Must be the same | How it is checked |
| --- | --- |
| Capital | The money on the first day |
| Money added or taken out | Each day and amount |
| Dates | Every session, so a monthly path is never held against a daily one |
| Costs | Basis points a trade, and interest a year |
| Inputs | A digest of the prices and events of each session |
| Benchmark | Its name. For the paper test it stays **all 500** |

**What is not stated is never equal**, also when both sides leave it out. Without a comparison all reasons are named, and no growth is shown beside the other.

## Windows that add up

`windows` cuts a path so that every move is in exactly one window. Their growth multiplies to the whole path, exactly.

- The first window starts at the starting capital. A loss or a cost on the first day counts.
- A cut without a real price cannot be used. Its two windows become one, and the date is named.
- What comes after the last usable cut is `partial`, with the date it reaches. What nobody knows is `not measured`, never 0%.
- With missing days inside, the fall is only `at least` so deep.

`errors` checks windows from elsewhere. It names a move that is in no window or counted twice.

## Checked against what exists

The three cost cases of the paper test give the same growth, worst fall and difference as `paper_rules.report`, on the four monthly openings of the invented rehearsal. The growth, gaps and falls themselves still come from [book_returns.py](book_returns.py). This adds the windows and the refusal.

Thena's eight checks are run outside the repository and unchanged. They are not copied into the suite.

## Losses avoided and gains missed

It filters no trade. The table shows how many periods were ahead and behind, and the best and worst one, so a small fall is never shown without what it cost.

## Where the idea is from

| Project | Taken | Not taken |
| --- | --- | --- |
| [Vibe-Trading](https://github.com/HKUDS/Vibe-Trading) at `7a67074c10`, MIT | Returns are kept across a cut. The first loss is measured from the starting cash. A window that cannot be measured is an error, not zero. **Original adaptation, no code used** | Its strategies, data and scores |
| [AI-Trader](https://github.com/HKUDS/AI-Trader) at `f9c0864fd7`, MIT | One start, one amount of money and the same inputs for everyone that is compared. Original adaptation | Its agents and its ranking |

## Limits

- The digests say that inputs are equal. They cannot say that they are right.
- Results of the ledger and of `one_account.py` don't state their inputs yet, so they are "not compared" until the caller states them.
- The paper test has only monthly values. A fall within a month is not in them.
- One good comparison is no proof. The frozen test plan and its 64 months stay as they are.
