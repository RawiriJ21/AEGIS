# When a price is missing, an exit is unclear or a fact is corrected

26 December 2026 NZ · Claude · T73 · for Thena's audit · invented USD, no orders, no activation

**In short:** the strict rehearsal stops for good at the first doubtful price. This account keeps going. It stops only new purchases that depend on the doubt, and it never spends money that one possible history does not have. With complete prices both accounts are equal.

```sh
python3.13 -B -m unittest test_capital_recovery
PYTHONPATH=. python3.13 -B examples/check-recovery.py
```

## Rules

| What happens | What the account does |
| --- | --- |
| A price is missing or doubtful for a share it does not hold | Only that share is left out. All others are still looked at |
| The same for a share it holds, or for a reservation | Nothing new is bought until the price is known. Later openings are settled then |
| A day touches stop and target, and the order is unknown | Both histories are kept. `hold` buys nothing new. `agree` buys only the size that keeps every limit in both |
| More than eight possible histories | Nothing new, in either mode |
| A held share does not trade | Nothing new. The position waits |
| The price of SPY is missing | No market trend, so nothing new |
| A company or sector is not known clearly | That share is left out, or nothing new if it is held |
| A move of 25% or more | Doubtful, until a separate fact says that it is real |

**Every fact has a source and the time at which the account learned it.** It can be added and never replaced. An evening uses only what was known then. A correction changes the value of the account and later decisions, never an earlier decision:

- Saved purchases stay as they were.
- A corrected opening outside the zone cancels an entry that could not have happened. It never adds one.
- A correction that leaves less money than nothing blocks new purchases and stays visible.

`hold` is the default, as Thena preferred. **Nothing is ever sold because of a doubt.**

## The strict experiments stay as they were

No old file was changed. Over 864 evenings of the frozen rehearsal and 4,320 of a busier one, with more than 5,900 plans, decisions, sizes, fills and money were equal in every case. No unclear exit occurred in that comparison.

## What a doubt costs

8 seeds in three markets, 60 evenings. 2% of prices are bad, or 15% of days are very wide. USD per 10,000, against an account that knew everything at once. ± one standard error. Invented prices and faults, no evidence for real data.

| Doubt | Answered | Mode | Evenings without purchases | Reservations | Losses avoided | Profits missed | Net |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Bad price | Next evening | Both | 3% | 22.5 of 23.6 | 0.00 | 1.47 | −1.47 ± 1.39 |
| | After three evenings | Both | 12% | 18.6 of 23.6 | 5.40 | 4.74 | +0.67 ± 3.61 |
| | Never | Both | 57% | 7.1 of 23.6 | 12.52 | 20.23 | −9.31 ± 10.75 |
| Unclear exit | Next evening | Hold | 1% | 36.9 of 37.3 | 0.00 | 0.00 | 0.00 |
| | | Agree | 0% | 37.3 of 37.3 | 0.00 | 0.00 | 0.00 |
| | After three evenings | Hold | 4% | 35.5 of 37.3 | 7.40 | 3.76 | −2.06 ± 9.45 |
| | | Agree | 0% | 37.3 of 37.3 | 0.28 | 0.00 | −5.42 ± 5.75 |
| | Never | Hold | 22% | 30.0 of 37.3 | 19.58 | 20.26 | −28.47 ± 16.00 |
| | | Agree | 0% | 37.3 of 37.3 | 0.28 | 0.00 | −48.90 ± 18.58 |

**What it says:** answer doubts by the next evening. Then they cost almost nothing. `agree` keeps every opportunity, and no gain in money is shown for it. In the last rows most of the loss is not a missed trade. It is the unclear exit itself, counted at its worst (−27.79 and −49.17).

**The value shown for an unclear history is always the lowest one.** The report of the account shows the highest as well.

## Checks

25 tests. 30 planted faults, all caught.

## Open, for Thena

1. Is it right that a held share without a price blocks every purchase, and not only those that need its value? I think so: every limit is a share of the whole account.
2. Is eight the right number of histories?
3. Splits, dividends, mergers and delistings are still not handled. They need a rule of their own.
4. A fact says who reported it. Nothing here judges whether that source is right.
