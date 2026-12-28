# Adaptive risk · generated USD swing accounts only

R1a · 26 December 2026 NZ · engineering draft for independent review. [Original proposal](PAPER_RISK_LIMITS.md). All percentages and method constants are test assumptions. No approval to activate, no real inputs, no orders, no effect on monthly momentum, the benchmark, shorts, existing journals or personal holdings. No study of returns has been run.

## What can change

Preset percentages of sizing equity. Open includes pending reservations. Daily, weekly and drawdown thresholds pause new entries on equality. The shock column limits a simultaneous 20% decline plus stressed costs.

| Profile | Trade | Open | Issuer | Sector | Day | Week | Drawdown | Shock |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Conservative | 0.25 | 1 | 5 | 15 | 1 | 2 | 5 | 4 |
| Balanced | 0.5 | 2 | 10 | 25 | 2 | 4 | 10 | 8 |
| Aggressive | 1 | 4 | 15 | 35 | 3 | 6 | 15 | 12 |
| Dynamic | 1 | 4 | 15 | 35 | 3 | 6 | 10 | 12 |

Use `preset("dynamic")` for combined adaptation. The other three default to fixed fractional sizing. The internal fixed reference duplicates Balanced. For a fair method comparison hold the profile constant and vary only method. A frozen Policy can tighten caps in whole basis points and scale the budget down. Its identity includes the version, method, profile, caps, scale and costs. A changed policy starts a new experiment. Never reset an existing account to change a setting.

## Dollar budget

Use the lower of prior final close equity and the reconciled open value. Start with trade cap × equity × scale. For the combined method multiply by the evidence factor and the **smallest** of the other applicable factors. This avoids repeatedly penalising related observations. All factors are in [0,1].

- Volatility uses min(1, 200 bp divided by the larger of daily realised volatility and ATR relative to close). Missing or zero uses ½.
- Drawdown scales linearly from one at the closing peak to zero at the pause limit.
- Evidence uses ½ while unvalidated. With at least eight completed exit dates, a nonpositive sum over the latest twenty supplied date outcomes cuts that to ¼. This is a proposed brake. The eight dates supply no statistical validation. A recovery can only restore the provisional ½. No streak, rank or probability can raise that ceiling. The caller must isolate strategies, sides and regimes and ensure every outcome was known before sizing.
- Structure uses 1 rising, ¾ mixed and ½ falling for longs. Setup uses the frozen score divided by 100. Neither is a probability.
- With other exposures, use 1 minus half the largest positive correlation, or ½ if unavailable. Negative correlation gives no extra capacity. Always apply the simultaneous shock independently.

For example, a USD 10,000 Dynamic account with no drawdown, rising trend, score 80, low volatility, no other holdings and no evidence gets a USD 40 planned budget. At 100 with a stop at 95 it can reserve seven shares under default costs. After eight losing dates that becomes USD 20 and three shares. The change needs testing for gains sacrificed and whipsaw.

## Boundary contract

- Inputs are exact dollars (integers or Fractions). The caller verifies identity, dated source, sector, mark, currency, account reconciliation, evidence ordering and receipts. A nonempty label alone cannot establish identity. Include settled cash before pending buys, existing positions at current marks and pending buys at the highest permitted price. Use the returned immutable Budget for each subsequent reservation.
- Limit new buys to one per issuer across classes and 0.10% of verified trailing 60-session median dollar volume. No borrowing. Drift above any issuer or sector ceiling blocks further exposure. Pending costs include both sides. Held positions keep their future exit reserve. Netting across issuers is forbidden.
- Default assumptions are 4 bp full spread, 3 bp slippage each way and zero commission. Optional commission is the greater of a ticket minimum and a proportional fee. Size under twice all costs. For each fill charge only the selected cost scenario. The high entry must fit every ceiling, including cash. The low entry must clear three times stressed entry and stop fees. Binary search the monotone ceilings, then test that floor once at the largest feasible quantity. A failed floor at that quantity rules out all smaller quantities.
- A positive quantity's reasons explain why one more share failed. Refusals list the blocking checks at that stage. Missing liquidity or a crossed unfilled stop blocks new exposure. A separate Circuit checks consecutive US opens and closes. Daily and weekly pauses expire only with their period. Drawdown and insolvency stay latched. No reset API. A Circuit is state in memory. Durable restart protection requires a separately verified journal.
- Stops, stress and pauses cannot guarantee a maximum loss. A gap may cross a stop. This engine has no intraday monitoring and no liquidation authority. No Kelly sizing or positive uplift until independent forward net payoff evidence and tail tests justify a separate proposal.

## Claude review

Run `python3.13 -B -m unittest test_adaptive_risk`. Write a second enumerator without importing the fee, usage or factor helpers. Try cash exactly at a ticket minimum, two classes of one issuer, factor recovery after losses, a week spanning a holiday and simultaneous pending buys. Check every hand example in R1. Record minimal counterexamples with exact input, expected dollars and actual result. Do not adjust thresholds to make tests pass.
