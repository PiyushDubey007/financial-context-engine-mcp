"""Typed models shared across the data layer and MCP tool/resource responses.

Keeping these separate from raw DuckDB rows means every tool/resource in the
MCP layer returns something with a real JSON schema, not a bare dict.
"""

from __future__ import annotations

from datetime import date
from pydantic import BaseModel, Field


class Account(BaseModel):
    id: int
    name: str
    type: str
    institution: str


class Transaction(BaseModel):
    id: int
    account_id: int
    date: date
    category: str
    description: str | None = None
    amount: float  # negative = debit, positive = credit


class Holding(BaseModel):
    id: int
    symbol: str
    asset_class: str
    quantity: float
    cost_basis: float  # price per unit at purchase
    purchase_date: date

    @property
    def cost_total(self) -> float:
        return self.quantity * self.cost_basis


class NetWorthSummary(BaseModel):
    total_cash: float
    total_invested: float
    net_worth: float
    account_breakdown: dict[str, float] = Field(default_factory=dict)


class Quote(BaseModel):
    symbol: str
    price: float
    pe_ratio: float | None = None
    week_52_low: float | None = None
    week_52_high: float | None = None
    fetched_at: str
    from_cache: bool = False


class RateLimitedError(BaseModel):
    error: str = "rate_limited"
    symbol: str
    retry_after_seconds: float


class PortfolioHealthReport(BaseModel):
    sharpe_ratio: float
    var_95_1day: float
    var_99_1day: float
    var_95_1month: float
    concentration_hhi: float
    correlation_matrix: dict[str, dict[str, float]]
    notes: list[str] = Field(default_factory=list)


class RebalancePlan(BaseModel):
    target_allocation: dict[str, float]
    current_allocation: dict[str, float]
    suggested_trades: dict[str, float]  # positive = buy, negative = sell (in $ terms)
