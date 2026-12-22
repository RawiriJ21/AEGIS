# Portfolio risk audit

This offline diagnostic measures how long positions move together. It never reads
holdings, credentials, archives or market feeds and never changes trading decisions.

```sh
python3.13 -B portfolio_risk.py --demo
python3.13 -B portfolio_risk.py --demo --details
python3.13 -B portfolio_risk.py --demo --format json
```

## How to read the demo

Each case uses 64 artificial sessions. Five equally weighted holdings with 1% daily
volatility each produce 0.447% daily portfolio volatility at zero correlation.
If A, B and C share a factor with pairwise correlation 0.90 and the others remain
uncorrelated, the portfolio rises to 0.645% daily volatility. A, B and C account
for 60% of capital and about 80.8% of volatility. Mean correlation across all ten
pairs is only 0.27. Check the individual contributions and peers in `--details`.

The last two cases change one feature at a time starting from zero correlation.
A 60% allocation to A puts 90% of the volatility contribution in A. Returning to
equal allocations and tripling A's own volatility gives A a 69.2% contribution.
The synthetic assets have six orthogonal sign patterns available, one shared and
five individual. These examples are mathematical checks only.

## Inputs for the Python function

Call `audit(positions, observations, before=day, lookback=60, cash_cents=0)`.
The caller supplies a frozen long book valued at the preceding close and is
responsible for verifying security identities, valuation times, adjustments and
the availability of each observation. All values use a single currency.

- `Position(security_id, value_cents)` holds the full marked value as positive
  integer cents. Combine lots under one stable ID. Cash is nonnegative with zero
  return and enters the capital denominator. At least one holding is required.
- `Observation(security_id, session, known, return_bp)` holds one simple daily
  return in basis points, measured from the preceding scheduled close. One percent
  is 100 bp. Supply values from a consistent series accounting for corporate actions.
- `before` is a supported US decision session. Both the observation session and its
  first known date must precede it. Only the preceding scheduled window is used.
  Dates use end-of-day precision. Late data cannot fill gaps. Duplicate in-window
  observations, invalid dates, unexpected IDs or malformed returns raise ValueError.
- Missing or constant series withhold the entire risk estimate. The result retains
  capital weights, effective names, missing dates and flat IDs. No interpolation,
  substitution, pairwise deletion or redistribution occurs.

## Calculations and limits

All estimates use the same sessions and fixed current weights. Book volatility
is the sample standard deviation of the weighted daily returns using n−1 degrees
of freedom. This is equivalent to the square root of w′Σw. The calculation works
even when there are more holdings than observations, with no matrix inversion.

- **Names** is 1 / Σuᵢ² for weights normalised over invested capital. Correlation
  does not enter this measure. It cannot count independent bets.
- **Mean ρ** gives each distinct pair equal weight. Peer indicates the largest
  Pearson correlation for a holding. Sorted IDs break exact ties. A single holding
  has no peer.
- **ρ=0** is the volatility under zero pairwise correlations. **ρ=1** is the sum
  of weighted individual volatilities. **Halfway** averages the observed and
  perfectly correlated covariance matrices before taking the square root.
  The scenarios hold individual volatilities constant. Losses and volatility can
  be much greater if individual risks also rise.
- **Diversification ratio** divides the perfectly correlated volatility by observed
  portfolio volatility. Negative correlations can make this ratio very large.
- **Risk bp** for holding i equals wᵢ Cov(rᵢ, rₚ) / σₚ. **Risk share** divides this
  component by σₚ. Contributions sum to book volatility before display rounding.
  An offsetting holding can contribute negatively, and another can exceed 100%.
  At or below 10⁻¹² of perfectly correlated volatility, the ratio and contributions
  are withheld to avoid unstable division.

These estimates describe a fixed book under supplied returns. They exclude trading
costs, leverage, shorts, liquidity, changing positions and tail loss modelling.
Short samples can give unstable correlations. No forecast, sizing rule, strategy
filter or entry threshold follows from the demo.
