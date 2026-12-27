# Dynamic as an option inside a risk profile

28 December 2026 NZ · Claude · T100 · **mathematics and a design. Connected to nothing. No profile is chosen, no limit changes, nothing is approved** · invented prices only

**Independent review · 28 December NZ.** Keep the overlay off. A profile caps the momentum target at rebalance. An independently chosen whole-account stress budget would constrain all risk increases, including swing entries. Use the lower permitted amount after existing holdings and costs. A breach from price drift blocks additions pending review. No automatic selling. A stress budget cannot guarantee a maximum loss.

Keep the amount cut from momentum in cash. The swing room helper checks that reservation and swing stress only. It does not size an order or check the whole account. It now rejects a target inconsistent with its profile and votes. Where shorts give no offset we pay to cover them at unchanged prices. The separate adverse short scenario permits prices to more than double.

The historical practice table below is preserved. Treat the borrowed-schedule figures as descriptive. Practice markets are reused as donors and the old control excluded zero rotation. Do not infer independent timing skill from those intervals. The swing-enabled rows use the existing account logic and do not validate point 9.

**In short:** a profile sets the most that momentum may hold. Dynamic is an extra switch, off by default. It can only lower that maximum, once a month, and never below a third of it. On invented prices **Balanced with Dynamic did about the same as plain Conservative**. It was better in the long fall and worse in every sharp one. So it stays an option to test, not a recommendation.

```sh
PYTHONPATH=. python3.13 -B profile_overlay.py --table
PYTHONPATH=. python3.13 -B profile_overlay.py --practice 8
python3.13 -B -m unittest test_profile_overlay
```

## One word, three things

| Name | What it is | Here |
| --- | --- | --- |
| **Dynamic momentum**, S21 | Five averages of the market lower the momentum part once a month | This page |
| The full version, 100% down to 33⅓% | S21 as it ran | Stays the experimental challenger. Unchanged |
| `preset("dynamic")` in R2, [#105](https://github.com/RawiriJ21/AEGIS/pull/105) | Makes each **swing** trade smaller | Separate. Unchanged. This page never calls it |

## The mathematics

**1. The maximum.** Each profile has a maximum *C* for momentum at the monthly rebalance.

| Profile | *C*, proposed | Dynamic, lowest to highest | Fixed control, 76% of *C* |
| --- | ---: | ---: | ---: |
| Conservative | 40% | 13⅓% to 40% | 30.4% |
| Balanced | 55% | 18⅓% to 55% | 41.8% |
| Aggressive | 70% | 23⅓% to 70% | 53.2% |

40, 55 and 70% are the sizes already being compared. **Joining them to these names is my proposal, and nobody has approved it.** The swing limits of the same names stay as they are.

**2. The votes.** *v* counts how many of the averages over 4, 6, 8, 10 and 12 months the market stands at or above. Only finished months count.

> target = *C* × (⅓ + ⅔ × *v* / 5)

The third belongs to the profile, not to the account. For 55% that makes 18⅓, 25⅔, 33, 40⅓, 47⅔ and 55%.

**3. What it can never do.** The factor is at most 1, and it looks at the market only. Not at profits, streaks, scores or earlier targets. So a good run can't lift a maximum. A test tries every sequence of three months.

**4. Missing data.** Without a valid decision the last votes stay, marked as carried. Without any decision before, the layer refuses to begin. It never guesses and never repairs a month later.

**5. One bad morning.** If everything opens a part *g* lower:

> loss = target × *g* + selling the rest at doubled costs

At 55% and *g* = 20%, momentum alone costs **3⅔ points of the account with no votes and 11 with five**, before drift and costs. With costs 3.68 to 11.04. At *g* = 35% it is 6.43 to 19.29.

**6. Between rebalances the part drifts.** After growth *a* of momentum and *b* of the rest:

> part = *C*(1+*a*) / (*C*(1+*a*) + (1−*C*)(1+*b*))

55% becomes 59.5% after a rise of 20%. So *C* is a target on one day, not a ceiling. Selling every day to hold it would be another rule with its own costs, and isn't proposed.

**7. The whole account counts.**

> gross = momentum + longs + shorts, net = momentum + longs − shorts
>
> loss together = *g* × (momentum + longs − shorts) + costs of closing all

A short earns in a fall only if it falls too. So the loss without its help stands beside it, and so does the short alone jumping up. They are never set against each other.

**8. The budget for the whole account stays on top.** If Rawiri ever chooses the 8% budget of [the limits page](ACCOUNT_LIMITS.md), the target is the smaller of the two:

> min(target, what the budget leaves)

With no swing position that leaves 39.6%. Then all three profiles are the same portfolio in good months. Dynamic only changes something at two votes or fewer for Balanced, and one or none for Aggressive. **A profile above the budget is a label, not a choice.** Rawiri should choose one or the other as the real limit.

**9. Money taken out of momentum stays in cash.** If swing trades could buy with it, the account would be just as full in the month in which the layer says less. So new swings may use

> min(cash − *C* + target, what the swing limit leaves)

This is new, and it costs swing trades in weak months. **The running account of [#137](https://github.com/RawiriJ21/AEGIS/pull/137) doesn't do it today.** The practice below leaves that as it is and shows both.

## Practice

16 invented markets of three years for each world, open practice seeds, normal costs. Momentum was given something to earn, so **only differences mean something**. Balanced shown. The other two follow in proportion.

| A year / worst fall | Rising | Long fall | Crash and back | Opens −20% | Opens −35% |
| --- | ---: | ---: | ---: | ---: | ---: |
| Balanced, fixed 55% | 12.0 / 10.2 | 4.7 / 17.1 | 13.4 / 17.8 | 7.7 / 16.8 | 4.2 / 24.5 |
| **Balanced with Dynamic** | **9.3 / 7.3** | **4.1 / 10.1** | **8.6 / 13.6** | **5.0 / 12.9** | **2.1 / 19.1** |
| Balanced, always 41.8% | 9.0 / 7.9 | 3.7 / 13.2 | 10.2 / 13.7 | 5.9 / 12.9 | 3.4 / 18.9 |
| Conservative, fixed 40% | 8.6 / 7.5 | 3.5 / 12.7 | 9.7 / 13.1 | 5.6 / 12.4 | 3.3 / 18.1 |

Points of starting money over the three years, ± for 16 markets:

| Balanced with Dynamic | Rising | Long fall | Crash and back | Opens −20% | Opens −35% |
| --- | ---: | ---: | ---: | ---: | ---: |
| Against always 41.8% | +1.1 ± 3.6 | +1.4 ± 2.0 | **−5.7 ± 3.3** | −3.2 ± 4.1 | −4.3 ± 4.8 |
| Against the same at the wrong months | +3.5 ± 4.5 | +4.0 ± 4.6 | −1.1 ± 6.1 | −0.4 ± 4.6 | −1.9 ± 5.3 |

After the morning with −35% it was back at its old high in 3 of 16 markets, the fixed account in 7.

**With swing trades** the average part in shares rises by about 1 point. The most ever at risk rises from 12.0 to between 16.2 and 17.0% of the account. That is the whole account if everything opens 20% lower, sold at doubled costs. A profile of 55% therefore isn't a limit of 11% on such a morning. Point 8 is.

## What it gives up

| Balanced with Dynamic against the fixed 55% | Rising | Long fall | Crash and back | Opens −20% | Opens −35% |
| --- | ---: | ---: | ---: | ---: | ---: |
| Losses avoided | 8.0 | 13.3 | 8.7 | 11.0 | 13.0 |
| **Profits missed** | **18.8** | **15.8** | **26.8** | **21.4** | **20.9** |
| Together | −10.7 | −2.3 | −18.1 | −10.3 | −7.8 |

It missed more than it avoided in every world, because shares were given a profit. Extra profits and extra losses stayed at 0.2 or less.

The freed cash of point 9 gives up swing trades in weak months. What those would have earned is unknown, because no swing rule has shown a profit yet.

## Before anything changes

1. Thena checks the mathematics and points 8 and 9.
2. The comparison of [#157](https://github.com/RawiriJ21/AEGIS/pull/157) is settled first. If Dynamic has no better timing than a schedule that knows nothing, a smaller profile does the same more simply.
3. Rawiri chooses a profile, or none. Then Dynamic on or off, as a second choice.
4. A changed profile begins a new experiment with a new name. No running book is changed.

It would read the month-end levels of VTI on paper. Those are not approved.

## Checks

20 tests by hand or a second way. The budget test uses the existing rule of the account, unchanged. 25 planted faults, all caught. One slipped through at first, an account without its votes, and has a test now. The budget sentence in point 8 was wrong in my first draft by one vote. A test pins it.

## Limits

- Invented prices. Momentum was given something to earn. No bankruptcies, takeovers or missing prices.
- With less than 12 months of history S21 counts a missing average as a yes. A real start needs 12 full months before its first decision.
- All shares opening 20% lower is a convention, not a forecast or the worst case.
- Costs of borrowing for shorts are not in it.

## T102 · the control must follow the rule on this page · 28 December NZ

Review of Thena's #165 together with #166. Her cases fail on the parents and pass on hers. One fault was left between the two.

- **#166 lets the control follow the rule that is being tested. This page built its own accounts and still borrowed S21.** Put a fixed account in place of Dynamic, and it appeared to lose 1.7 to 4.0 points to timing in a year. It is exactly zero now.
- With the drawn rotation, zero included, the borrowed rows are more negative in the sharp falls. **Descriptive only. No interval and no claim of skill.** All other rows are the same as above.

| Balanced with Dynamic against the borrowed schedule, 16 markets, three years | Rising | Long fall | Crash and back | Opens −20% | Opens −35% |
| --- | ---: | ---: | ---: | ---: | ---: |
| Losses avoided / extra losses | 4.0 / 3.7 | 5.2 / 4.5 | 4.2 / 5.1 | 4.5 / 5.7 | 4.7 / 8.8 |
| Extra profits / profits missed | 10.8 / 9.0 | 7.9 / 7.6 | 9.2 / 14.6 | 8.3 / 9.8 | 7.8 / 9.7 |
| Together | +2.2 | +1.0 | −6.4 | −2.7 | −6.0 |

**Agreed with Thena:** shelve the registered comparison unused. These markets can't say more.

**For a later connection, not decided here:** a carried decision has no date, so nothing stops it being carried for a year. And `swing_room` takes the swing limits of another profile without a word. [The budget page](ACCOUNT_BUDGET.md) proposes answers.
