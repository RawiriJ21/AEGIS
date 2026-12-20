"""Optional whole-share allocation of the existing, frozen backtest candidates."""
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from datetime import date
from fractions import Fraction

from swing.levels import cents


@dataclass(frozen=True)
class Limits:
    capital_usd: int
    risk_bps: int = 50
    max_risk_bps: int = 100
    max_positions: int = 3

    def __post_init__(self):
        if not all(type(v) is int for v in asdict(self).values()):
            raise ValueError("Use integer portfolio inputs")
        if not 1 <= self.capital_usd <= 10**9:
            raise ValueError("Use 1 to 1,000,000,000 hypothetical whole USD")
        if not 1 <= self.risk_bps <= self.max_risk_bps <= 10000:
            raise ValueError("Require 1 <= risk-bps <= max-risk-bps <= 10000")
        if not 1 <= self.max_positions <= 10:
            raise ValueError("Use 1 to 10 simultaneous reservations")


@dataclass
class _Reservation:
    row: dict
    release: date | None
    cash: Fraction
    risk: Fraction
    decision: dict


def _usd(value):
    return round(float(value) / 100, 4)


def _size(row, limits, fee, equity, reserved, risk, occupied):
    """Use only frozen levels and budgets at this close. All amounts in cents."""
    levels = row["levels"]
    high, low = cents(levels["entry_high"]), cents(levels["entry_low"])
    stop = cents(levels["invalidation"])
    short = row["direction"] == "short"
    worst = low if short else high
    distance = stop - low if short else high - stop
    if distance <= 0 or distance != cents(levels["risk"]):
        raise ValueError("Portfolio risk disagrees with frozen levels")
    unit_risk = distance + fee * (worst + stop)
    # Short proceeds cannot fund other orders. Keep at least the planned loss in reserve.
    unit_cash = max(high * (1 + fee), unit_risk)
    if occupied >= limits.max_positions:
        return 0, "slots", 0, 0
    caps = {
        "cash": (equity - reserved) // unit_cash,
        "trade_risk": (equity * limits.risk_bps / 10000) // unit_risk,
        "total_risk": (equity * limits.max_risk_bps / 10000 - risk) // unit_risk,
    }
    reason = min(caps, key=caps.get)
    qty = max(0, caps[reason])
    return qty, reason, qty * unit_cash, qty * unit_risk


def allocate(limits, cost_bps, days, rows, releases):
    """Settle at the close, then reserve before the next session. Never use future proceeds."""
    fee = Fraction(cost_bps, 10000)
    peak_basis = None
    equity = peak_equity = Fraction(100 * limits.capital_usd)
    drawdown = gross = costs = peak_cash = peak_risk = peak_slots = 0
    signals = defaultdict(list)
    for row, release in zip(rows, releases, strict=True):
        signals[row["signal_day"]].append((row, release))
    active, decisions = [], []
    halted = None
    for day in days:
        today = str(day)
        # A data break during an allocated trade makes subsequent cash unknowable.
        if any(a.row.get("blocked_on") == today and (a.row["entry_day"] or a.row["reason"] == "missing_bar")
               for a in active):
            halted = today
            break
        remaining = []
        for order in active:
            row, item, risk = order.row, order.decision, order.risk
            if row.get("blocked_on") == today:
                item.update(status="blocked", released=today)
            elif order.release != day:
                remaining.append(order)
            elif row["outcome"] == "no_entry":
                item.update(status="missed", released=today)
            else:
                if row["exit_day"] != today:
                    raise ValueError("Portfolio settlement date disagrees with exit")
                entry, price = cents(row["entry"]), cents(row["exit"])
                side = -1 if row["direction"] == "short" else 1
                gain = item["shares"] * side * (price-entry)
                charge = item["shares"] * (entry+price) * fee
                net = gain - charge
                if net != row["net_r"] * item["shares"] * cents(row["levels"]["risk"]):
                    raise ValueError("Portfolio settlement disagrees with net R")
                gross += gain
                costs += charge
                equity += net
                item.update(status="closed", released=today, net_usd=_usd(net),
                            excess_loss_usd=_usd(max(0, -net-risk)), exceeded_plan=-net > risk)
        active = remaining
        peak_equity = max(peak_equity, equity)
        drawdown = max(drawdown, peak_equity-equity)

        # Preserve the strategy's per-symbol overlap rule, including skipped candidates.
        for row, release in sorted(signals[today], key=lambda pair: (-pair[0]["score"], pair[0]["symbol"])):
            cash = sum(a.cash for a in active)
            risk = sum(a.risk for a in active)
            qty, reason, reserve, planned = _size(row, limits, fee, equity, cash, risk, len(active))
            item = dict(signal_day=today, symbol=row["symbol"], shares=qty, limiting_factor=reason,
                        reserved_usd=_usd(reserve), planned_loss_usd=_usd(planned),
                        status="pending" if qty else "skipped")
            decisions.append(item)
            if qty:
                active.append(_Reservation(row, release, reserve, planned, item))
                peak_cash = max(peak_cash, cash+reserve)
                if risk + planned > peak_risk:
                    peak_risk = risk + planned
                    peak_basis = dict(day=today, equity_usd=_usd(equity),
                                      limit_usd=_usd(equity * limits.max_risk_bps / 10000),
                                      used_bps=round(float(peak_risk * 10000 / equity), 4))
                peak_slots = max(peak_slots, len(active))
    if halted:
        for order in active:
            order.decision["status"] = "unresolved"
    counts = Counter(d["status"] for d in decisions)
    skips = Counter(d["limiting_factor"] for d in decisions if not d["shares"])
    return dict(model="reserved_cash.v1", limits=asdict(limits), decisions=decisions,
                counts=dict(counts), skipped_by=dict(skips), halted_on=halted,
                unprocessed=len(rows)-len(decisions), peak_slots=peak_slots,
                peak_reserved_usd=_usd(peak_cash), peak_planned_loss_usd=_usd(peak_risk),
                peak_risk_basis=peak_basis,
                gross_usd=_usd(gross), costs_usd=_usd(costs), net_usd=_usd(gross-costs),
                realized_equity_usd=_usd(equity), max_closed_drawdown_usd=_usd(drawdown),
                losses_beyond_plan=sum(d.get("exceeded_plan", False) for d in decisions))
