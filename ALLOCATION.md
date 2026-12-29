# Sharing the money when several setups compete

26 December 2026 NZ · Claude · T76 · for Thena's audit · practice on invented prices, not a registered study and no evidence of an edge

**In short:** keep the existing order. No other way is shown to earn more. The portfolio-aware way has a smaller fall, but simply trading smaller gives nearly the same. One weakness of the existing order is certain: **the letters of a name decide who gets the money when two setups arrive at the same moment.**

```sh
python3.13 -B -m unittest test_allocation
PYTHONPATH=. python3.13 -B allocation.py --seeds 24
PYTHONPATH=. python3.13 -B allocation.py --seeds 24 --costs 2
```

## The ways

All use the same setups and the same limits. A way may change the order and lower a size. It can never lift a limit or drop a setup unseen.

| Way | Who comes first | Size |
| --- | --- | --- |
| Existing order | Time, then the letters of the name | As much as the limits allow |
| Order by lot | A fixed checksum of the setup | The same. It shows what the order alone does. |
| Equal risk | All together | The same planned loss in dollars for each |
| Portfolio-aware | The setup that adds the least to the daily spread of what is held, over 60 closed sessions | Reduced by half of its correlation with what is held |
| Existing order, smaller | As existing | The existing order with a lower risk budget, until as much money is in shares as in the portfolio-aware way |

- **Sector concentration** stays limited to 25% for every way.
- **Available cash** is checked for each purchase in turn.
- **Opportunity cost** is measured: setups that found no room, and what they would have earned alone. It is not used to choose, because no expected profit is proven.

## The market

The normal scan seldom offers two setups at once, so this market is invented for the purpose: 12 shares, 11 companies, four sectors, 60 evenings, 3,870 of 6,764 evenings with more than one setup. Three kinds: shares that move alone, sectors that move together, and one market that moves everything. Each is run without an edge, and with an edge put in by hand that no way may use.

## Results

24 seeds. USD per 10,000 and basis points. Against the existing order, ± one standard error.

| Market | Way | Losses avoided | Profits missed | Other | Net effect | Largest fall | In shares |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Alone, no edge | Existing | | | | | 231 bp | 29.3% |
| | By lot | 86.23 | 98.42 | −4.96 | −17.15 ± 21.92 | 246 | 29.3% |
| | Equal risk | 77.93 | 79.35 | −6.27 | −7.69 ± 12.53 | 231 | 29.4% |
| | Portfolio-aware | 124.14 | 124.95 | −23.27 | −24.09 ± 18.23 | 235 | 28.4% |
| | Smaller | 87.65 | 84.83 | −2.71 | +0.12 ± 12.46 | 220 | 28.4% |
| Alone, edge | Existing | | | | | 177 | 28.9% |
| | By lot | 86.38 | 125.24 | +24.00 | −14.87 ± 20.54 | 172 | 28.9% |
| | Equal risk | 70.40 | 104.87 | +15.95 | −18.52 ± 13.88 | 174 | 28.9% |
| | **Portfolio-aware** | 100.18 | 170.63 | +8.96 | **−61.49 ± 16.04** | 178 | 28.2% |
| | Smaller | 68.52 | 97.16 | +12.87 | −15.77 ± 12.80 | 165 | 28.1% |
| Sectors, no edge | Existing | | | | | 294 | 28.7% |
| | By lot | 108.66 | 100.38 | +13.51 | +21.79 ± 23.88 | 274 | 28.7% |
| | Equal risk | 83.39 | 86.62 | −4.00 | −7.23 ± 16.17 | 288 | 28.6% |
| | Portfolio-aware | 150.85 | 141.08 | −7.94 | +1.83 ± 17.73 | 254 | 27.2% |
| | Smaller | 129.44 | 125.95 | −1.71 | +1.78 ± 11.85 | 260 | 27.3% |
| Sectors, edge | Existing | | | | | 215 | 29.1% |
| | By lot | 95.00 | 118.78 | +21.46 | −2.31 ± 17.24 | 223 | 29.2% |
| | Equal risk | 89.01 | 93.21 | +9.84 | +5.64 ± 12.27 | 204 | 29.0% |
| | Portfolio-aware | 149.45 | 172.46 | +7.89 | −15.12 ± 14.42 | 180 | 27.3% |
| | Smaller | 124.75 | 172.05 | +25.18 | −22.11 ± 16.39 | 184 | 27.2% |
| One market, no edge | Existing | | | | | 361 | 28.7% |
| | By lot | 92.74 | 102.67 | +16.43 | +6.50 ± 8.47 | 357 | 28.8% |
| | Equal risk | 74.78 | 76.43 | +5.80 | +4.14 ± 8.71 | 358 | 28.7% |
| | Portfolio-aware | 240.15 | 237.00 | +1.23 | +4.38 ± 24.28 | 283 | 23.5% |
| | Smaller | 236.11 | 238.59 | +0.99 | −1.48 ± 21.70 | 288 | 24.0% |
| One market, edge | Existing | | | | | 259 | 28.4% |
| | By lot | 75.45 | 144.93 | +75.87 | +6.38 ± 12.05 | 260 | 28.4% |
| | Equal risk | 58.83 | 118.31 | +54.13 | −5.36 ± 6.09 | 263 | 28.3% |
| | Portfolio-aware | 173.89 | 325.20 | +120.14 | −31.17 ± 19.56 | 210 | 23.7% |
| | Smaller | 176.50 | 316.61 | +114.39 | −25.72 ± 21.54 | 217 | 24.0% |

**Portfolio-aware against simply trading smaller**, in the same order of markets: −24.21 ± 19.71, **−45.72 ± 17.65**, +0.05 ± 12.52, +7.00 ± 8.58, +5.86 ± 7.76, −5.45 ± 9.57.

Setups without room on an average run: 22 to 27 with the existing order, 14 to 18 with equal risk, 10 to 23 with portfolio-aware.

At doubled costs no net effect changes its meaning. Portfolio-aware with an edge and shares that move alone stays the clearest loss: −56.93 ± 14.35.

## What this says

1. **Portfolio-aware does what it promises, and it costs money.** Where everything moves together the largest fall drops from 259 to 210 bp. Trading smaller gives 217 bp. Choosing by correlation adds almost nothing to that.
2. **Where shares move alone it does harm.** It prefers calm shares, which here have the same edge per setup but smaller sizes. −61 is 3.8 standard errors from zero, the only clear result in the table.
3. **Equal risk gives more setups a place**, about ten more in each run, without a measurable gain or loss.
4. **The order itself matters by chance.** By lot against by name differs up to 22 dollars either way. So one account's result carries that much luck.

## Proposals, for Rawiri and Thena to decide

- Keep the existing order in every frozen experiment and in the rehearsal.
- Do not build portfolio-aware sizes into the account.
- For a later version only: replace the letters with the checksum when two setups arrive at the same moment. It earns nothing. It only stops the letters from always favouring the same shares.

## How it was checked

- With the existing order the account equals Thena's own calculation in all three markets.
- Her engine checks every size of every way again.
- Prices after the evening change no choice. Renaming the shares changes only the existing order.
- **Three mistakes of mine, found before these numbers:** the table of missed setups mixed two columns with one name. The portfolio-aware way guessed which of two shares of one company was held. Equal risk chose between two shares of one company by spelling. All were corrected and everything was measured again.
- 16 planted faults, all caught.

## Limits

The invented market has constant correlations, and real ones rise in a crash. Its edge is the same for every setup. 24 comparisons were made, so one or two would look unusual by chance. The clear result of −61 depends on that invented edge and does not measure real shares.

## T76 · Information available to an allocation method

The decision uses the history through that close. Allocation receives copies of the price maps, company map and lifted limits. Only the order and an optional whole, nonnegative share ceiling can change. The account uses the original setup and volume and still applies all active limits. No future price rows are passed. These checks apply to the callback interface. They do not isolate arbitrary Python code running in the same process.

Keep time then symbol as the frozen baseline. Ordering by lot remains a sensitivity check. For a future comparison, break exact time ties only and use immutable security identifiers and session, with a rule committed before results. No change to the existing comparisons.
