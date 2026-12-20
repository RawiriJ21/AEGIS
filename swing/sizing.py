"""One independent whole-share illustration using explicit NZD inputs."""
from dataclasses import dataclass
from decimal import Decimal
import re


@dataclass(frozen=True, repr=False)
class Budget:
    cash_nzd: Decimal
    risk_nzd: Decimal
    usd_per_nzd: Decimal

    @classmethod
    def parse(cls, cash, risk, fx):
        if (not all(re.fullmatch(r"[0-9]{1,10}(?:\.[0-9]{1,2})?", v) for v in (cash, risk))
                or not re.fullmatch(r"[0-9]{1,2}(?:\.[0-9]{1,8})?", fx)):
            raise ValueError("Enter positive NZD amounts and USD per NZD using decimal digits")
        return cls(Decimal(cash), Decimal(risk), Decimal(fx))

    def __post_init__(self):
        if not (0 < self.risk_nzd <= self.cash_nzd and self.usd_per_nzd > 0):
            raise ValueError("Risk must be positive and within cash. FX must be positive.")

    def shares(self, plan):
        cost_limit = int(self.cash_nzd * self.usd_per_nzd * 100) // plan["entry_high"]
        risk_limit = int(self.risk_nzd * self.usd_per_nzd * 100) // plan["risk"]
        return min(cost_limit, risk_limit)
