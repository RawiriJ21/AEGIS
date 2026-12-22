"""Offline long-only portfolio diagnostics. The CLI uses generated returns only."""
import argparse
from dataclasses import dataclass
from datetime import date
from itertools import combinations
import json
from math import fsum, hypot, isfinite, sqrt, sumprod

from sessions import DAYS, DAY_SET
from study_output import aligned


@dataclass(frozen=True)
class Position:
    security_id: str
    value_cents: int  # marked value at the prior close, in one common currency


@dataclass(frozen=True)
class Observation:
    security_id: str
    session: date
    known: date  # first day the supplied value was known, at end-of-day precision
    return_bp: float  # simple return since the preceding session close


def _weights(positions, cash_cents):
    if type(cash_cents) is not int or cash_cents < 0:
        raise ValueError("Cash must be nonnegative whole cents")
    values = {}
    for p in positions:
        key = p.security_id
        if (not isinstance(key, str) or not key or key != key.strip() or not key.isprintable()
                or key in values):
            raise ValueError("Use a unique, printable security ID per position")
        if type(p.value_cents) is not int or p.value_cents <= 0:
            raise ValueError("Long positions require positive whole cents")
        values[key] = p.value_cents
    invested = sum(values.values())
    if not invested:
        raise ValueError("Need at least one long holding")
    total = invested + cash_cents
    weights = {k: values[k] / total for k in sorted(values)}
    effective = 1 / fsum((v / invested)**2 for v in values.values())
    return weights, total, effective


def _sample(weights, observations, days, before):
    """Align all assets to the same prior sessions. Never backfill or drop a name."""
    rows = {key: {} for key in weights}
    for obs in observations:
        if type(obs.session) is not date or type(obs.known) is not date:
            raise ValueError("Use dates for session and first availability")
        if not days[0] <= obs.session < before or obs.known >= before:
            continue
        if obs.known < obs.session or obs.session not in DAY_SET:
            raise ValueError("Invalid session or availability date")
        key = obs.security_id
        if key not in rows or obs.session in rows[key]:
            raise ValueError("Expected one return per held security and session")
        r = obs.return_bp
        if type(r) not in (int, float) or not isfinite(r) or r < -10000:
            raise ValueError("Expected finite simple returns in bp, at least -10000")
        rows[key][obs.session] = r

    missing, flat, centered = {}, [], {}
    for key, sample in rows.items():
        absent = [str(day) for day in days if day not in sample]
        if absent:
            missing[key] = absent
        elif min(sample.values()) == max(sample.values()):
            flat.append(key)
        else:
            mean = fsum(sample.values()) / len(days)
            centered[key] = [sample[d] - mean for d in days]
    return centered, missing, flat


def _pairs(centered, norms):
    """Stream pair summaries instead of building a square matrix."""
    largest, count, total = None, 0, 0.0
    highest_by_name = {}
    unit = {k: [v / norms[k] for v in series] for k, series in centered.items()}
    for a, b in combinations(centered, 2):
        rho = min(1.0, max(-1.0, sumprod(unit[a], unit[b])))
        if largest is None or rho > largest["rho"]:
            largest = dict(ids=[a, b], rho=rho)
        for key, other in ((a, b), (b, a)):
            if key not in highest_by_name or rho > highest_by_name[key]["rho"]:
                highest_by_name[key] = dict(peer=other, rho=rho)
        count += 1
        total += rho
    return dict(count=count, mean=total / count if count else None, highest=largest,
                highest_by_name=highest_by_name)


def audit(positions, observations, *, before, lookback=60, cash_cents=0):
    """Measure a frozen book before a US session. All volatilities are daily bp."""
    if type(before) is not date or before not in DAY_SET:
        raise ValueError("Choose a supported decision session")
    end = DAYS.index(before)
    if type(lookback) is not int or not 2 <= lookback <= end:
        raise ValueError("Need at least two prior returns within the calendar")
    days = DAYS[end-lookback:end]
    weights, total, effective = _weights(positions, cash_cents)
    centered, missing, flat = _sample(weights, observations, days, before)
    report = dict(before=str(before), first=str(days[0]), last=str(days[-1]), sessions=lookback,
                  total_cents=total, cash_weight=cash_cents / total, effective_names=effective,
                  weights=weights, missing=missing, flat=flat, risk=None)
    if missing or flat:
        return report

    # Evaluate w' S w directly from the common portfolio return series.
    scale = sqrt(lookback - 1)
    norms = {k: hypot(*x) for k, x in centered.items()}
    vol = {k: norms[k] / scale for k in weights}
    portfolio = [fsum(weights[k]*centered[k][i] for k in weights) for i in range(lookback)]
    sigma = hypot(*portfolio) / scale
    weighted = [weights[k]*vol[k] for k in weights]
    together = fsum(weighted)
    # Near cancellation makes ratios and signed risk shares numerically unstable.
    stable = sigma > 1e-12 * together
    contributions = {}
    if stable:
        direction = [value / sigma for value in portfolio]
        for key, weight in weights.items():
            component = weight * sumprod(centered[key], direction) / (lookback - 1)
            contributions[key] = dict(bp=component, share=component / sigma)
    report["risk"] = dict(
        vol_bp=sigma, zero_corr_bp=hypot(*weighted), perfect_corr_bp=together,
        halfway_bp=hypot(sigma, together) / sqrt(2),
        diversification_ratio=together / sigma if stable else None,
        pairs=_pairs(centered, norms), individual_bp=vol, contributions=contributions or None)
    return report


def demo():
    """Orthogonal synthetic factors isolate changes in weights, volatility and correlation."""
    before = date(2025, 1, 2)
    end = DAYS.index(before)
    days = DAYS[end-64:end]
    # Six balanced, mutually orthogonal sign patterns. Each has sample SD of 100 bp.
    unit = 100 * sqrt(63/64)
    factors = [[unit if i & (1 << bit) else -unit for i in range(64)] for bit in range(6)]
    cases = [
        # label, invested percentages, names sharing one factor, within-group rho, A multiplier
        ("Equal", [20]*5, "", 0, 1),
        ("A-C correlated", [20]*5, "ABC", .90, 1),
        ("Shared factor", [20]*5, "ABCDE", .90, 1),
        ("Move together", [20]*5, "ABCDE", 1, 1),
        ("60% in A", [60, 10, 10, 10, 10], "", 0, 1),
        ("A 3x volatility", [20]*5, "", 0, 3),
    ]
    results = {}
    for label, sizes, group, group_rho, multiple in cases:
        positions, observations = [], []
        for j, name in enumerate("ABCDE"):
            positions.append(Position(name, sizes[j]*10000))
            rho = group_rho if name in group else 0
            for i, day in enumerate(days):
                change = sqrt(rho)*factors[0][i] + sqrt(1-rho)*factors[j+1][i]
                observations.append(Observation(name, day, day, change * (multiple if j == 0 else 1)))
        results[label] = audit(positions, observations, before=before, lookback=len(days))
    return results


def render(cases, details):
    print("AEGIS · Portfolio risk · synthetic only · 5 long holdings · 64 sessions")
    print("Daily volatility in bp · Halfway moves each correlation halfway to +1.")
    print("Names = effective invested names by value · A risk = A's share of volatility.")
    table = [("Case", "Names", "Mean ρ", "ρ=0", "Book", "Halfway", "ρ=1", "A risk")]
    for label, report in cases.items():
        risk = report["risk"]
        table.append((label, f"{report['effective_names']:.2f}", f"{risk['pairs']['mean']:.2f}",
                      *(f"{risk[k]:.2f}" for k in ("zero_corr_bp", "vol_bp", "halfway_bp", "perfect_corr_bp")),
                      f"{risk['contributions']['A']['share']:.1%}"))
    aligned(table)
    if details:
        for label, report in cases.items():
            r = report["risk"]
            top = r["pairs"]["highest"]
            print(f"\n{label} · diversification ratio {r['diversification_ratio']:.2f}"
                  f" · highest pair {'/'.join(top['ids'])} {top['rho']:.2f}")
            table = [("ID", "Weight", "Own bp", "Risk bp", "Risk share", "Peer", "ρ")]
            for key, weight in report["weights"].items():
                part = r["contributions"][key]
                peer = r["pairs"]["highest_by_name"][key]
                table.append((key, f"{weight:.1%}", f"{r['individual_bp'][key]:.2f}",
                              f"{part['bp']:.2f}", f"{part['share']:.1%}", peer["peer"], f"{peer['rho']:.2f}"))
            aligned(table)
    print("Fixed weights and individual volatilities. No forecast, loss limit or trade decision.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--demo", action="store_true", required=True, help="Compare fictional portfolios")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    parser.add_argument("--details", action="store_true", help="Show individual risk contributions in text")
    args = parser.parse_args(argv)
    cases = demo()
    if args.format == "json":
        print(json.dumps(dict(synthetic=True, cases=cases), allow_nan=False))
    else:
        render(cases, args.details)


if __name__ == "__main__":
    main()
