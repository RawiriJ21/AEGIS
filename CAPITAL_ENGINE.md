# One swing account, from screen to cash

26 December 2026 NZ · Generated USD only · Review after #106

Run these in a checkout of this branch with Python 3.13. No key, network, journal, account or display server is required.

```sh
python3.13 -B capital_engine.py --demo --days 1
python3.13 -B capital_engine.py --demo --days 5
python3.13 -B capital_engine.py --demo --days 6 --json
python3.13 -B capital_engine.py --demo --audit
python3.13 -B capital_engine.py --demo --profile dynamic --market down --audit
```

Day 1 stays in cash. Day 5 reserves three possible entries. On day 6 only AMD opened in the zone. Its shares, fees and remaining risk affect the next decision. The tickers are labels on made-up prices. A reservation is a maximum quantity conditional on the next regular open. No orders can be sent.

## Four decisions

1. **What qualifies?** Scan all ten names every session. Preserve the original daily filter, swing scores, 60-point floor, 1.5R entry check, occupied slots and exclusions. Both sides are visible. Only eligible long pullbacks can use this cash account. Short setups remain research only. The separate intraday breakout project stays parked.
2. **When to enter?** Calculate after the US close and data buffer. Sort simultaneous offers by time, security and ID. Reserve once at the zone high. Recheck price, account and limits at the next opening. A gap outside the zone cancels that entry. No same-batch recycling or size increases. Filling at an observed open is an optimistic simulation.
3. **When to exit?** Use the original stop and first target for up to five sessions counting entry. A gap through the stop pays the worse opening price. Both boundaries in one bar cause two scenario replays. A prior ambiguous fill withholds a single answer even if the scenarios later converge. Exit proceeds enter equity immediately but cannot fund that evening's reservations.
4. **When to preserve cash?** Distinguish an empty screen, a held position, no capacity, a loss pause and unresolved evidence. A daily or weekly closing breach blocks the next batch even at a week boundary. Existing exits continue. Data gaps and suspect moves stop the calculation. A valid abstention and an unmeasurable result must remain distinguishable.

## Account risk

Balanced is the rehearsal default. It caps planned loss at 0.50% per entry and 2% across the account. Issuer and sector caps are 10% and 25%. A simultaneous 20% fall plus stressed costs must fit an 8% budget. The daily, weekly and drawdown thresholds are 2%, 4% and 10%. These are limits on new exposure. A gap can lose more. No automatic sale or cash transfer is triggered by an existing overweight position.

The other generated profiles are conservative, aggressive and dynamic. All use the existing [R2 sizing rules](RISK_REVIEW.md). Dynamic adjusts the risk budget using the risk trend, setup score, realised volatility, drawdown, peer correlation and closed results. The short-term SPY label used in the strategy score is distinct from the 220-close trend used for sizing. The latter compares the close against the 200-session average and its slope. A score is not a probability.

The JSON includes current positions, reservations, sectors and issuers before and after, free cash, loss and shock headroom, binding limits, current scan rows, realised trades and receipts. Fractions are exact strings in USD or ratios. Payoffs assume the indicated exit actually occurs. Binary break-even is loss divided by gain plus loss when gain is positive. Gaps, time exits and other outcomes make this an illustration only. Base costs use half a 4 bp spread and 3 bp slippage each side. Commission defaults to zero. No interest, tax, dividends, currency conversion, broker or other assets participate.

## What does staying out cost?

The audit runs over the same signal dates and adds five exit-only sessions. Each comparison replays all subsequent cash, capacity, history and positions. Read After minus Before. Never add rows together.

| Change | Before | After |
| --- | --- | --- |
| Apply volume | Waive low relative volume only when it alone failed the first screen | Original screen |
| Pause falling | Original account | Omit new falling-trend entries, honour existing exits |
| Carry pause | Let a closing breach expire normally | Carry it through the next opening |
| vs half fixed | Same Dynamic caps, fixed half trade budget | Dynamic sizing |

The volume alternative gives the normal gate points to newly eligible names and rechecks the whole strategy. The falling alternative acts at allocation time and retains the scanner's occupied slots. Neither alternative can change the demo decision. The fixed comparison halves the trade budget. Other limits and rounding mean gross exposure can differ. This comparison does not establish timing skill.

For a reduced or omitted fill, a positive net change counts as a loss avoided. A negative one counts as a gain missed. Increased or replacement fills contribute their own signed difference. The sum must reconcile exactly to the change in final equity. Unchanged fills alone cannot distinguish two rules. Both possible exit orders and both cost assumptions are reported separately. Cash earns zero.

For example, on the default 40-close path the volume rule avoided USD 91.62, missed USD 57.56 and lost USD 21.41 on extra exposure. The net improvement was USD 12.65. The account still lost USD 39.06. On the downward-shifted Dynamic path, skipping all falling entries avoided USD 20.64 and surrendered USD 24.05. There is no basis here for adopting a market veto.

## Reproduce and review

```sh
python3.13 -B -m unittest test_capital_engine
PYTHONPATH=. python3.13 -B examples/check-capital-cash.py
# Only in a combined scratch checkout containing #99 and #103
PYTHONPATH=. python3.13 -B examples/check-capital-shadow.py
```

Choose 1–180 decisions, whole USD starting capital and a market fixture of neutral, up or down. The default seed is 3. The latter two add or subtract 0.002 from daily log drift including warmup. They share randomness. Actual signal trends are counted independently. These are engineering examples, neither a preregistered study nor evidence for a profitable rule. No data from #105 is read.

The receipt binds inputs and decisions for local replay. It is not an external timestamp. There is no persistent account, live quote, action adjustment or automatic bridge to saved trades. The export check creates a temporary generated journal and compares eligibility and inputs only. Missing evidence, revisions, shared issuer aliases, halts, split handling, external receipts, execution assumptions and independent R2 reconciliation must be addressed before using real records. The monthly 100 versus 500 experiment stays separate.
