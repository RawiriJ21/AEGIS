"""Daily pairs research. Annual by default, close decisions, following open execution."""
from math import fsum, log, sqrt
from statistics import fmean

LOOKBACK = 252
ENTRY, EXIT, BREAK, MAX_HOLD = 2.0, 0.5, 3.5, 20
SIDE_BP, FUNDING, BORROW = 5, 0.05, 0.03
# MacKinnon (2010), Table 2, tau_c, two series, 5%, no trend. One observation lost.
T = LOOKBACK - 1
CRITICAL = -3.33613 - 6.1101/T - 6.823/T**2


def fit(closes):
    """Log A on log B with intercept. Residual Dickey-Fuller, zero added lags."""
    if len(closes) != LOOKBACK or None in closes:
        return dict(status="missing history")
    y, x = zip(*[(log(a), log(b)) for a, b in closes])
    mx, my = fmean(x), fmean(y)
    xx = fsum((b-mx)**2 for b in x)
    if xx < 1e-12:
        return dict(status="flat hedge")
    beta = fsum((a-my)*(b-mx) for a, b in zip(y, x)) / xx
    alpha = my-beta*mx
    residuals = [a-alpha-beta*b for a, b in zip(y, x)]
    sigma = sqrt(fsum(e*e for e in residuals)/(LOOKBACK-2))
    model = dict(alpha=alpha, beta=beta, sigma=sigma)
    lag = residuals[:-1]
    ss = fsum(e*e for e in lag)
    if sigma < 1e-8 or ss < 1e-12:
        return dict(model, status="degenerate")
    delta = [b-a for a, b in zip(lag, residuals[1:])]
    slope = fsum(a*b for a, b in zip(lag, delta))/ss
    noise = fsum((b-slope*a)**2 for a, b in zip(lag, delta))
    if noise < 1e-12:
        return dict(model, status="degenerate")
    tau = slope * sqrt(ss*(T-1)/noise)
    rho = 1+slope
    half = log(0.5)/log(rho) if 0 < rho < 1 else None
    status = ("nonpositive hedge" if beta <= 0 else "failed EG" if tau >= CRITICAL
              else "invalid decay" if half is None else "eligible")
    return dict(model, status=status, tau=tau, rho=rho, half_life=half)


def score(model, prices):
    a, b = prices
    return (log(a) - model["alpha"] - model["beta"]*log(b))/model["sigma"]


def regime(spy):
    """Last 220 SPY closes through the signal session."""
    if len(spy) != 220:
        raise ValueError("Regime needs 220 closes")
    current, prior = fmean(spy[20:]), fmean(spy[:-20])
    if spy[-1] > current > prior:
        return "rising"
    if spy[-1] < current < prior:
        return "falling"
    return "mixed"


def returns(beta, side, entry, exit_prices, days):
    """Basis points per initial gross dollar. Side +1 buys A and shorts B."""
    a, b = 1/(1+beta), beta/(1+beta)
    ra, rb = (last/first for last, first in zip(exit_prices, entry, strict=True))
    gross = 10000 * side * (a*(ra-1) - b*(rb-1))
    execution = SIDE_BP * (1+a*ra+b*rb)
    long, short = (a, b) if side == 1 else (b, a)
    carry = 10000 * (long*FUNDING+short*BORROW)*days/365
    cost = execution+carry
    return dict(gross_bp=gross, execution_bp=execution, carry_bp=carry,
                net_bp=gross-cost, stressed_bp=gross-2*cost)


def replay(model, previous, days, bars, regimes, *, checks=None, refits=None):
    """One pair-year. A missing leg suspends the pair, never forward-fill."""
    position = pending = None
    trades = []
    result = dict(trades=trades, halt=None, unresolved=None, signals=0)
    for i, day in enumerate(days):
        if refits and day in refits:
            model = refits[day]
        eligible = model.get("status", "eligible") == "eligible"
        row = bars.get(day)
        if not eligible and not (position or pending):
            previous = row[1] if row else None
            continue
        if row is None:
            result.update(halt=dict(date=str(day), reason="missing leg"),
                          unresolved=position or pending)
            break
        opening, closing = row
        if pending and position:
            trade = dict(position, exit=str(day), exit_prices=opening, reason=pending,
                         held=i-entered, exit_signal=str(days[i-1]))
            trade.update(returns(locked["beta"], position["side"], position["entry_prices"],
                                 opening, (day-days[entered]).days))
            trades.append(trade)
            position = pending = None
            if trade["reason"] == "stop":
                result["halt"] = dict(date=str(day), reason="stop")
                break
        elif pending:
            entered = i
            position = dict(pending, entry=str(day), entry_prices=opening)
            pending = None

        if position:
            z = score(locked, closing)
            distance = -position["side"] * z
            if distance >= BREAK:
                pending = "stop"
            elif distance <= EXIT:
                pending = "convergence"
            elif i-entered+1 >= MAX_HOLD:
                pending = "timeout"
            elif i == len(days)-2:
                pending = "year end"
        elif eligible and i < len(days)-2:
            # Score both sides of a crossing with the same fit, even at a quarter boundary.
            ready = previous is not None and abs(score(model, previous)) < ENTRY
            if checks is not None:
                checks.append((day, ready))
            z = score(model, closing)
            if ready and ENTRY <= abs(z) < BREAK:
                result["signals"] += 1
                locked = model  # Hedge and exit rules belong to the signal, through the exit fill.
                pending = dict(signal=str(day), z=z, side=-1 if z > 0 else 1, regime=regimes[day])
        previous = closing
    return result


def study(series, pairs, years, *, checks=None, quarterly=False):
    """Use SPY's verified exchange calendar. Never compress time around a missing leg."""
    days = [bar.session for bar in series["SPY"]]
    spy = [bar.close for bar in series["SPY"]]
    regimes = {day: regime(spy[i-219:i+1]) for i, day in enumerate(days) if day.year in years}
    by_symbol = {s: {bar.session: bar for bar in rows} for s, rows in series.items()}
    folds = []
    for a, b in pairs:
        left, right = by_symbol[a], by_symbol[b]
        bars = {d: ((left[d].opening, right[d].opening), (left[d].close, right[d].close))
                for d in left.keys() & right.keys()}
        for year in years:
            test = [d for d in days if d.year == year]
            start = days.index(test[0])
            refits, fits = {}, []
            for i, day in enumerate(test, start):
                if i != start and not (quarterly and day.month in (4, 7, 10)
                                       and days[i-1].month != day.month):
                    continue
                train = days[max(0, i-LOOKBACK):i]
                model = fit([bars[d][1] if d in bars else None for d in train])
                refits[day] = model
                fits.append(dict(start=str(day), train_start=str(train[0]),
                                 train_end=str(train[-1]), model=model))
            first = fits[0]
            fold = dict(pair=f"{a}/{b}", year=year, train_start=first["train_start"],
                        train_end=first["train_end"], test_start=str(test[0]), test_end=str(test[-1]),
                        model=first["model"], missing=sum(d not in bars for d in test),
                        trades=[], signals=0, halt=None, unresolved=None)
            if quarterly:
                fold["fits"] = fits
            if any(m["status"] == "eligible" for m in refits.values()):
                prior = bars.get(days[start-1])
                fold.update(replay(first["model"], prior[1] if prior else None, test, bars,
                                   regimes, checks=checks, refits=refits))
            folds.append(fold)
    return folds, regimes
