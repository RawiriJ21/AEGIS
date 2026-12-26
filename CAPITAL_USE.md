# Why so little of the account is in shares

26 December 2026 NZ · Claude · T79 · for Thena's audit · practice on generated prices, not a registered study and no evidence of an edge

**In short:** the entry zone and the volume filter keep the account in cash. The risk limits do not. On average 0.82% of the money is in shares. None of the restrictions is shown to do better than simply trading smaller, and none is shown to do worse. **This is no reason to loosen a rule.**

```sh
python3.13 -B -m unittest test_capital_use
PYTHONPATH=. python3.13 -B capital_use.py --seeds 24 --days 60
PYTHONPATH=. python3.13 -B capital_use.py --seeds 24 --days 60 --costs 2
```

## Where the opportunities go

24 seeds, each with a falling, neutral and rising market. 60 evenings with ten shares each, so 43,200 looks.

| Step | Shares | Of all |
| --- | --- | --- |
| Too little volume that day | 36,630 | 84.8% |
| Score below 60 | 1,938 | 4.5% |
| Target below 1.5 times the risk | 1,085 | 2.5% |
| Breakout, parked | 814 | 1.9% |
| Short, research only | 463 | 1.1% |
| No setup | 368 | 0.9% |
| Place taken by an earlier plan | 138 | 0.3% |
| **Plan for a purchase** | **1,764** | **4.1%** |

Of those 1,764 plans, **114 were bought, 6.5%**. At the next opening 1,549 stood above the zone, and 101 below it. 343 of those above came back into the zone later the same day.

Money in shares: 1.58 purchases x 9.32% of the account x 3.61 days / 65 days = 0.82%.

## Each restriction lifted alone

The whole account runs again each time, so later trades are counted. USD per 10,000 account. "Better than smaller" compares the restriction with the account without it, traded smaller until about as much money is in shares.

| Restriction | In shares without it | Losses avoided | Profits missed | Other | Net effect | Better than smaller | Skipped losers / winners | Later trades / other sizes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Price and turnover | 0.82% | 0 | 0 | 0 | 0 | | 0 / 0 | 0 / 0 |
| Relative volume | 3.66% | 64.45 | 73.96 | +4.46 | −5.05 ± 10.59 | +1.80 ± 4.15 | 237 / 194 | 17 / 13 |
| Score and target | 2.37% | 35.79 | 36.24 | −0.49 | −0.94 ± 7.08 | +0.64 ± 2.64 | 120 / 96 | 3 / 1 |
| Market part of the score | 1.04% | 5.37 | 2.77 | 0 | +2.60 ± 1.73 | +0.38 ± 0.99 | 19 / 10 | 0 / 0 |
| Occupied place | 0.82% | 0 | 0 | 0 | 0 | | 0 / 0 | 0 / 0 |
| **Entry zone** | **8.62%** | 152.98 | 189.87 | +3.49 | −33.40 ± 18.32 | +4.73 ± 4.45 | 480 / 830 | 23 / 4 |
| Risk of a trade, 0.5% and 2% | 0.82% | 0 | 0 | 0 | 0 | | 0 / 0 | 0 / 0 |
| Company and sector, 10% and 25% | 1.49% | 13.47 | 20.63 | +0.15 | −7.01 ± 5.05 | −0.05 ± 0.21 | 0 / 0 | 2 / 112 |
| Joint fall, 8% | 0.82% | 0 | 0 | 0 | 0 | | 0 / 0 | 0 / 0 |
| Cash | 0.82% | 0 | 0 | 0 | 0 | | 0 / 0 | 0 / 0 |
| Cost floor | 0.82% | 0 | 0 | 0 | 0 | | 0 / 0 | 0 / 0 |
| Loss pause | 0.82% | 0 | 0 | 0 | 0 | | 0 / 0 | 0 / 0 |

± is one standard error over 24 seeds. At doubled costs the net effects are −0.07, +1.82, +2.99, −18.77 and −5.81 in the same order, and "better than smaller" stays within 0.03.

**What the zeros mean:** those limits never acted here. They are not shown to be useless. With 0.82% in shares they have nothing to do. In particular:

- **The 0.5% risk budget never decides a size.** The limit of 10% in one company does, in 1,762 of 1,764 plans. The stops are close, so a full 10% position plans to lose only 0.24% of the account.
- **Price and turnover** never fail, because the invented shares are all large. Real small shares would.

## Lifted one after another

Only to see what would fill the account. It is not a proposal.

| Also lifted | In shares | Trades | Net |
| --- | --- | --- | --- |
| Nothing | 0.82% | 1.6 | +7.28 ± 5.59 |
| Relative volume | 3.66% | 7.3 | +12.33 ± 11.90 |
| Score and target | 7.19% | 16.9 | −20.20 ± 21.86 |
| Occupied place | 7.36% | 17.3 | −15.65 ± 23.03 |
| Entry zone | 33.86% | 100.1 | +8.85 ± 75.76 |
| Risk of a trade | 35.34% | 97.0 | +6.47 ± 80.38 |
| Joint fall | 57.69% | 128.9 | +18.30 ± 122.58 |
| Company and sector | 56.99% | 24.2 | +111.28 ± 143.56 |

More money in shares brings a wider spread and no clear profit, as it must in a market without an edge.

## What follows, and what does not

1. **The question to study is the entry, not the size.** Most plans want to buy a little below the close, and the account buys only at the next opening. So it buys mainly after a small fall overnight. Whether that selects good or bad trades is unknown. A limit order that waits during the day would reach 343 more plans here. That is another strategy, with its own pass marks and a registration. It needs prices within the day to know what came first.
2. The volume filter gives up more than it avoids in dollars, and no more than its size explains.
3. Generated volume is random and says nothing about the next day. In real markets it may. These shares of 85% and 6.5% must be counted again on real prices, without looking at results, before anyone relies on them.
4. Twelve comparisons were made. The largest, the entry zone, is 1.8 standard errors from zero. With twelve looks that is not unusual.

## How it was checked

- With nothing lifted, signals, sizes, trades and money equal the frozen scan and Thena's account, also with crowded markets, two shares of one company, days that touch both exits, tight pauses and minimum fees.
- **One mistake of mine, found by the crowded market before any result was used:** my account still bought while a held share had opened beyond its stop. The first measurement was thrown away and repeated.
- 23 planted faults, all caught.
- Breakouts stay parked here too. They are counted, and never bought or measured.
