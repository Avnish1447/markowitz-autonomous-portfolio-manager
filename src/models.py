"""Core domain models and strict typed contracts for the portfolio management system."""

from __future__ import annotations

from enum import Enum
from typing import Any
from pydantic import BaseModel, Field, field_validator


class RiskTolerance(str, Enum):
    LOW = "LOW"
    MODERATE = "MODERATE"
    HIGH = "HIGH"


class AssetClass(str, Enum):
    EQUITY = "EQUITY"
    BOND = "BOND"
    CASH_EQUIVALENT = "CASH_EQUIVALENT"


class OrderAction(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class ExecutionStatus(str, Enum):
    FILLED = "FILLED"
    REJECTED = "REJECTED"
    FAILED = "FAILED"


class MarketRegime(str, Enum):
    BULL = "BULL"
    SIDEWAYS = "SIDEWAYS"
    BEAR = "BEAR"
    CRASH = "CRASH"


class AssetMetadata(BaseModel):
    ticker: str
    name: str
    asset_class: AssetClass
    sector: str
    restricted_tags: list[str] = Field(default_factory=list)
    annual_drift: float = 0.08
    annual_vol: float = 0.15


class ClientProfile(BaseModel):
    client_id: str
    name: str
    initial_capital: float = Field(gt=0)
    risk_tolerance: RiskTolerance
    investment_goal: str
    horizon_years: int = Field(default=2, ge=1)
    restricted_sectors: list[str] = Field(default_factory=list)
    restricted_tickers: list[str] = Field(default_factory=list)
    max_single_asset_pct: float = Field(gt=0, le=1.0)
    max_sector_pct: float = Field(gt=0, le=1.0)
    equity_bounds: tuple[float, float]
    bond_bounds: tuple[float, float]
    min_cash_pct: float = Field(ge=0.0, le=1.0)
    max_portfolio_vol: float = Field(gt=0)
    rebalance_drift_threshold: float = Field(default=0.05, gt=0, le=0.5)

    @field_validator("equity_bounds", "bond_bounds")
    @classmethod
    def check_bounds(cls, v: tuple[float, float]) -> tuple[float, float]:
        if v[0] < 0 or v[1] > 1.0 or v[0] > v[1]:
            raise ValueError(f"Invalid allocation bounds: {v}")
        return v


class PortfolioState(BaseModel):
    client_id: str
    cash: float = Field(ge=0.0)
    holdings: dict[str, float] = Field(default_factory=dict)
    target_weights: dict[str, float] = Field(default_factory=dict)
    last_rebalance_date: str | None = None

    def holdings_value(self, prices: dict[str, float]) -> float:
        return sum(
            qty * prices[t]
            for t, qty in self.holdings.items()
            if qty > 0 and t in prices and prices[t] > 0
        )

    def total_value(self, prices: dict[str, float]) -> float:
        return self.cash + self.holdings_value(prices)

    def current_weights(self, prices: dict[str, float]) -> dict[str, float]:
        total = self.total_value(prices)
        if total <= 0:
            return {}
        weights = {
            t: (qty * prices[t]) / total
            for t, qty in self.holdings.items()
            if qty > 0 and t in prices and prices[t] > 0
        }
        weights["CASH"] = self.cash / total
        return weights


class ProposedOrder(BaseModel):
    order_id: str
    client_id: str
    date: str
    ticker: str
    action: OrderAction
    quantity: float = Field(gt=0)
    estimated_price: float = Field(gt=0)
    reason: str
    proposed_by: str = "PortfolioAgent"


class ComplianceResult(BaseModel):
    approved: bool
    order_id: str
    client_id: str
    violations: list[str] = Field(default_factory=list)
    checked_rules: list[str] = Field(default_factory=list)


class ExecutionReceipt(BaseModel):
    order_id: str
    client_id: str
    date: str
    ticker: str
    action: OrderAction
    quantity: float
    fill_price: float
    gross_amount: float
    fee: float
    slippage_cost: float
    net_cash_delta: float
    status: ExecutionStatus
    reason: str = ""


class ResearchReport(BaseModel):
    date: str
    regime: MarketRegime
    market_summary: str
    asset_scores: dict[str, float]
    sector_outlook: dict[str, str]
    flagged_missing_tickers: list[str] = Field(default_factory=list)
    source: str = "deterministic"  # "gemini" or "deterministic"


class RiskAssessment(BaseModel):
    client_id: str
    date: str
    annualized_vol: float
    var_95_daily: float
    current_drawdown: float
    max_concentration_pct: float
    breaches: list[str] = Field(default_factory=list)
    veto_risk_assets: bool = False
    recommended_risk_scale: float = 1.0


class MarketSnapshot(BaseModel):
    date: str
    prices: dict[str, float]
    valuation_prices: dict[str, float] = Field(default_factory=dict)
    daily_returns: dict[str, float] = Field(default_factory=dict)
    missing_tickers: list[str] = Field(default_factory=list)
    regime: MarketRegime = MarketRegime.SIDEWAYS


class AuditEvent(BaseModel):
    event_id: str
    sim_date: str
    client_id: str
    agent: str
    event_type: str
    payload: dict[str, Any]
