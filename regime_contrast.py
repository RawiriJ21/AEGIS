"""Compare date-weighted regime means on one common grid of scheduled blocks."""
from math import fsum, sqrt

from regimes import MIN_BLOCKS, quantile


def contrast(first, second):
    """Difference and approximate pointwise interval. Never pair unrelated calendar blocks.

    Delete each block from both means at once. Scale each state's perturbation
    as in M2 before differencing so a shared shock can cancel. In the special
    case of disjoint blocks use Welch degrees of freedom. Otherwise take the
    smaller occupied count minus one. Blocks must be approximately independent.
    """
    if len(first) != len(second):
        raise ValueError("Mismatched calendar grids")
    n, m = (sum(count > 0 for count, _ in rows) for rows in (first, second))
    shared = sum(a[0] > 0 and b[0] > 0 for a, b in zip(first, second))
    result = dict(first_blocks=n, second_blocks=m, shared=shared, value=None, low=None, high=None, withheld=None)
    if not n or not m:
        return dict(result, withheld="No scored date in one or both states")
    dates, other = (sum(k for k, _ in rows) for rows in (first, second))
    x, y = fsum(s for _, s in first)/dates, fsum(s for _, s in second)/other
    result["value"] = x-y
    if min(n, m) < MIN_BLOCKS:
        return dict(result, withheld=f"Need {MIN_BLOCKS} occupied blocks per state")

    def changes(rows, mean, total, used):
        scale = sqrt((used-1)/used)
        return [scale*(s-mean*k)/(total-k) if k else 0.0 for k, s in rows]

    left, right = changes(first, x, dates, n), changes(second, y, other, m)
    variance = fsum((a-b)**2 for a, b in zip(left, right))
    if not variance:
        return dict(result, withheld="No measurable variation in the difference")
    df = min(n, m)-1
    if not shared:
        u, v = fsum(a*a for a in left), fsum(b*b for b in right)
        df = (u+v)**2/(u*u/(n-1)+v*v/(m-1))
    width = quantile(df)*sqrt(variance)
    return dict(result, low=x-y-width, high=x-y+width)
