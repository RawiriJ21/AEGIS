# One risk budget for the whole account

28 December 2026 NZ · Claude · T104 · **a design and its arithmetic. Connected to nothing. No budget, profile or halt is chosen or approved** · invented prices only

**In short:** each increase of risk gets the smallest amount that any limit allows, and the budget never sells anything. A budget that fits its profile cost almost nothing on invented prices and stopped the parts from piling up. A budget that is too small doesn't make a profile safer. It replaces it: with 8%, Balanced and Aggressive became the same account, and swing trades disappeared. **So a budget and a profile must be chosen as a pair.**

```sh
PYTHONPATH=. python3.13 -B account_budget.py --table
PYTHONPATH=. python3.13 -B account_budget.py --practice 12       # about two minutes
python3.13 -B -m unittest test_account_budget
```

## The rule

From Thena's review of [#162](https://github.com/RawiriJ21/AEGIS/pull/162): the tighter of the account budget and each strategy's own limit, at every increase.

> **New risk = the smallest of:** cash · the strategy's own limit · the profile's maximum · what the budget leaves

| | |
| --- | --- |
| **Budget** | One morning, every long opens 20% lower **and** every short 20% higher. Everything is closed at doubled costs. That may cost at most *B* of the account |
| **Shorts** | A short never pays for a long. Both can go wrong together |
| **Order** | Positions that exist count first, momentum and swing alike |
| **Value used** | The lower of the last close and now, so a jump at the open makes no room |
| **Prices carry it over** | Nothing new, and no sale. The monthly momentum trades go on, also downwards, because that is the strategy |
| **Cash** | Entry costs come out of it. A short puts its own value aside. What Dynamic would free stays in cash |
| **Two profiles mixed up** | The more careful limit counts |
| **Old votes**, only if Dynamic is ever on | One month late may still buy. Later than that it buys nothing, and may still sell |

Room for a new long, with *c* for the costs of one side:

> (*B* × account − loss so far) / (20% + 2*c* × 80% + 2*c*)

## What a bad morning costs

At each profile's proposed maximum. **40, 55 and 70% are proposals.**

| Part of the account | Conservative 40% | Balanced 55% | Aggressive 70% |
| --- | ---: | ---: | ---: |
| Everything −20%, momentum alone | 8.0% | 11.0% | 14.1% |
| The same with 20% in swing longs | 12.0% | 15.1% | 18.1% |
| 10% long and 10% short, both wrong | 12.1% | 15.1% | 18.1% |
| Everything −35%, momentum alone | 14.0% | 19.3% | 24.5% |
| Everything −35% with 20% in swing longs | 21.0% | 26.3% | 31.6% |
| 10% in shorts that double / triple | 10.1 / 20.1% | 10.1 / 20.1% | 10.1 / 20.1% |

Only the 20% morning limits anything. The others stand beside it, so nobody reads *B* as the largest possible loss. **A slow fall is not in it at all:** see the worst falls below.

## Which pairs fit

Largest momentum part inside a budget, with some points kept for swing trades:

| Budget | None kept | 2 points | 4 points |
| ---: | ---: | ---: | ---: |
| 8% | 39.8% | 29.9% | 19.9% |
| 10% | 49.8% | 39.8% | 29.9% |
| **12%** | 59.8% | 49.8% | **39.8%** |
| **15%** | 74.7% | 64.7% | **54.8%** |
| **18%** | 89.6% | 79.7% | **69.7%** |

So **12, 15 and 18%** are what the three proposed profiles need with about four points for swing trades. They follow from the profiles. They aren't a recommendation of how much to risk.

## Practice

12 invented markets of two years in each world, open seeds, swing trades on. Momentum was given something to earn, so **only differences mean something**. Doubled costs changed no difference by more than about half a point.

| Balanced, a year / worst fall / most at risk | Rising | Long fall | Crash and back | One morning −20% | One morning −35% |
| --- | ---: | ---: | ---: | ---: | ---: |
| Profile alone | 11.3 / 8.8 / 16.2 | −1.2 / 17.6 / 16.4 | 13.3 / 18.4 / 15.1 | 4.7 / 17.0 / 16.2 | −0.5 / 25.1 / 16.2 |
| **With 15%** | 11.3 / 8.8 / **15.0** | −1.2 / 17.6 / **15.0** | 13.3 / 18.4 / **15.0** | 4.8 / 17.0 / **15.0** | −0.4 / 25.0 / **15.0** |
| With 8%, no sales | 9.4 / 6.9 / 11.4 | −0.7 / 13.4 / 10.0 | 11.2 / 14.7 / 11.6 | 4.0 / 13.4 / 11.2 | −0.2 / 19.8 / 11.2 |
| With 8%, sells back monthly | 8.0 / 6.3 / 8.9 | −0.6 / 12.7 / 8.6 | 9.6 / 13.3 / 8.8 | 3.6 / 12.1 / 8.9 | 0.3 / 17.8 / 8.9 |

**What it avoids and what it gives up**, in points of the starting money over two years:

| Losses avoided / **profits missed** | Rising | Long fall | Crash and back | −20% | −35% |
| --- | ---: | ---: | ---: | ---: | ---: |
| Conservative with 12% | 0 / **0** | 0 / **0** | 0 / **0** | 0 / **0** | 0 / **0** |
| Balanced with 15% | 0.0 / **0.1** | 0.0 / **0.0** | 0.0 / **0.1** | 0.1 / **0.0** | 0.1 / **0.0** |
| Aggressive with 18% | 0.1 / **0.4** | 0.1 / **0.3** | 0.1 / **0.5** | 0.3 / **0.2** | 0.4 / **0.2** |
| Conservative with 8% | 0.3 / **0.7** | 0.4 / **0.3** | 0.3 / **0.8** | 0.5 / **0.4** | 0.7 / **0.4** |
| Balanced with 8% | 3.9 / **8.5** | 7.1 / **6.3** | 6.3 / **11.2** | 6.4 / **8.3** | 8.6 / **8.2** |
| Aggressive with 8% | 9.4 / **22.2** | 14.9 / **13.2** | 15.9 / **28.8** | 14.9 / **19.7** | 19.6 / **18.1** |

## What it shows

1. **A budget that fits is a safety rail.** Aggressive reached 20% at risk without it and 18% with it. It hardly touched the result in good or bad worlds, so it also won't save anybody from a fall.
2. **A budget that is too small takes the decision away from the profile.** With 8%, Balanced and Aggressive earned and lost the same.
3. **Momentum then takes all of it.** Swing trades fell from 8 to 15 in two years to fewer than one. Opportunities of that part are gone, not reduced.
4. **"No sales" and "at most 8%" don't go together.** The part in shares grew with the market until 11 to 12% was at risk. With a pair that fits, the profile brings momentum back every month by its own rule, and the question doesn't come up.
5. **The size of the falls comes from the momentum part.** The worst falls were 6 to 18% for Conservative, 9 to 25% for Balanced and 11 to 32% for Aggressive, on average in each world.

## Proposed, for Thena to break

- [ ] The rule above, with longs and shorts wrong at the same time
- [ ] A pair is chosen together, never a profile and a budget apart
- [ ] No halt after a fall. [T90](ACCOUNT_LIMITS.md) showed that −10% held back purchases just when prices were low
- [ ] No sale because of the budget
- [ ] Dynamic stays off and for research

## For Rawiri, later

**How much may the account lose in one bad morning, and how deep a fall can you sit through?** The answer is one pair. It isn't needed for the first paper portfolio, which runs momentum alone under its own rules. It is needed before a second strategy shares the same money.

| Pair | One morning −20% | Worst falls in the invented worlds |
| --- | ---: | ---: |
| 40% and 12% | at most about 12% | 6 to 18% |
| 55% and 15% | at most about 15% | 9 to 25% |
| 70% and 18% | at most about 18% | 11 to 31% |

"At most" holds on the day of a purchase. Between purchases prices can carry it higher.

## Checks

21 tests, by hand and a second way. For longs the room equals the older rule of the running account to the last fraction. In 500 random accounts all of the room fits and one dollar more doesn't. 29 planted faults, all caught.

## Limits

- Invented prices, open seeds, 12 markets. No short in the practice, because the running account has none.
- A shock of 20% for everything is a convention. Neither the worst case nor a forecast.
- Borrowing costs of shorts, taxes and currency are not in it.
- Trades that keep the size of momentum and only change its shares aren't counted as an increase.
- If this is ever connected, one place must decide for all strategies at the same moment. Two that ask one after the other would both get the same room.
