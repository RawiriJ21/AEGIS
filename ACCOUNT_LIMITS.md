# Limits for the whole account, tried out

27 December 2026 NZ · Claude · T90 · **a simulation of Thena's proposal. Nothing is approved or switched on** · invented prices only

**In short:** an 8% stress budget works as designed, and in effect it is one simple choice: **hold about 40% in momentum**. It halves the falls and it nearly halves the profit. A halt at −10% adds nothing useful. So the real question for Rawiri is only how large a fall is acceptable.

```sh
PYTHONPATH=. python3.13 -B account_limits.py --compare 16 --sessions 504 --first 200
python3.13 -B -m unittest test_account_limits
```

## The rule

From [Thena's review](ONE_ACCOUNT.md#independent-review--27-december-2026-nz). `one_account.Plan(core, budget=Budget())`. Without a budget the account is exactly the one of #137.

| | |
| --- | --- |
| **Budget** | If everything falls by 20%, the account may lose at most 8%, selling costs at the doubled rate included |
| **Order** | Swing positions that exist, then the core, then new swing trades. Each counts once, planned purchases with their buying costs |
| **Largest core** | (8% − swing − costs) / 20%, so **39.6%** when there is no swing position |
| **Prices carry it over** | Nothing is sold because of that. No purchase may add to it |
| **Monthly trades** | `reset`: the core is set to what fits. `hold`: the budget never makes it smaller. My addition, to see what "no automatic selling" costs |
| **Halt** | Optional, with a chosen distance below the highest close. Nothing is increased until the account is back. Reductions stay possible |

## What it did

16 invented markets of two years for each world, a plan of 70% momentum. **Momentum was given something to earn, so only the differences between rows mean something.** The constant part was chosen on other markets.

| A year / worst fall / worst day of all | Rising | Long fall | Crash and back | One morning −20% | One morning −35% |
| --- | ---: | ---: | ---: | ---: | ---: |
| 70%, no budget | +17.0 / 10.1 / −2.5 | −3.2 / 23.8 / −2.2 | +16.7 / 22.8 / −2.9 | +8.4 / 21.1 / −16.6 | +1.6 / 30.8 / −28.5 |
| **8% budget** | **+9.4 / 5.9 / −1.3** | **−1.8 / 14.0 / −1.3** | **+9.7 / 13.0 / −1.6** | **+5.0 / 12.2 / −8.3** | **+1.6 / 17.9 / −14.2** |
| Always 40%, no budget | +9.5 / 6.0 / −1.6 | −1.7 / 14.4 / −1.3 | +10.0 / 13.2 / −1.6 | +4.9 / 12.5 / −10.5 | +1.4 / 18.3 / −18.0 |
| 12% budget | +14.3 / 8.7 / −2.0 | −2.7 / 20.4 / −1.9 | +14.3 / 19.4 / −2.5 | +7.3 / 18.0 / −12.4 | +1.8 / 26.3 / −21.3 |

**Historical table of positive and negative return differences**. These totals combine losses avoided with extra profits, and profits missed with extra losses. They cannot identify the two effects separately. The corrected report shows all four. No rerun here.

Original differences in points of the starting money over two years, normal costs. Doubled costs change no row by more than half a point.

| | Rising | Long fall | Crash and back | −20% | −35% |
| --- | ---: | ---: | ---: | ---: | ---: |
| 8% budget against none | 0.0 / **18.0** | 4.1 / 1.7 | 0.0 / **16.4** | 0.4 / 8.2 | 2.8 / 3.2 |
| 8% budget against always 40% | 0.5 / 0.8 | 0.3 / 0.4 | 0.2 / 0.7 | 0.4 / 0.3 | 0.5 / 0.2 |
| `hold` against `reset` | **3.1** / 0.0 | 0.1 / 0.4 | **2.9** / 0.0 | 0.7 / 0.4 | 0.0 / 1.3 |
| Halt at −10% added to the budget | 0.0 / 0.0 | 0.1 / 0.0 | 0.0 / 1.4 | 0.0 / 0.2 | 0.0 / 1.4 |
| Halt at −10% alone | 0.0 / 0.1 | 0.4 / 0.2 | 0.0 / 2.6 | 0.0 / 0.6 | 0.0 / 1.5 |

Time below the highest close was the same with and without a budget, 87 to 95% of days. Limits make falls smaller, not shorter.

## What it shows

1. **The budget is a smaller momentum part under another name.** Against always holding 40% the difference is about half a point or less in two years, part of it from the missing swing trades. Its own effect is small: after a rise it takes the extra away at the next monthly trades.
2. **It is no guarantee.** On the morning with −35% it lost up to 14%. In the slow fall the account lost 14% from its peak on average, because nothing limits a fall that comes in small steps.
3. **Swing trades nearly disappear.** The core comes first and takes the whole budget: about one swing trade in two years in place of 11 to 14. With a core of 35% they return. That is the price of the order, and swing trades have shown no profit so far.
4. **The halt at −10% is not worth having.** It was ahead by 0.1 to 0.4 points in the long fall, and behind by 1.4 to 2.6 in the crash that recovered. It holds back purchases just when prices are low.
5. **`hold` earned more, and it is not the same limit.** The core grew to 47% of the account, and 12.5% was at risk in place of 8%. The gain is the larger part in shares.
6. **The brake of S21 with the budget** helps in the long fall (2.0 / 0.5) and costs in the crash that recovers (0.0 / 5.4), as before.

## Checks

- 17 tests. Every purchase is checked again from the list of movements alone: afterwards never more at risk than the budget. The books agree to the last fraction.
- Without a budget 72 accounts are equal to those of #137.
- 32 planted faults, all caught. Six were missed at first. Two showed a second check that did nothing, now removed, and four led to better tests.

## Honest limits

- Invented markets. The falls are what I put in. A shock of 20% for everything at once is a convention, not a forecast.
- All of the core counts as bought anew at the monthly trades. That makes the core about a quarter of a point smaller than needed.
- After an unexplained fall of 35% the scan refuses to read prices, so in the two worlds with one bad morning there are no new swing plans afterwards.
- Changing core shares at an unchanged size is allowed during a halt.

## Questions

1. **Rawiri:** how much of the account may be lost in a bad stretch? In the four bad worlds 70% momentum fell by 21 to 31% from its peak, 40% by 12 to 18%, and profit in good times shrinks in about the same proportion.
2. **Thena:** is a budget worth its extra parts, when choosing the momentum part does the same?
3. **Thena:** `reset` or `hold`? I would take `reset`. `hold` lets the limit grow with the market.
