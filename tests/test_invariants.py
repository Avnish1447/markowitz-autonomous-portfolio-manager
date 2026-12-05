"""Core system invariant tests: zero look-ahead, unbypassable compliance, atomic execution, isolation."""

from __future__ import annotations

import pytest

from src.agents.compliance import ComplianceEngine
from src.agents.execution import ExecutionEngine
from src.market.clients import generate_50_clients
from src.market.data_feed import LookAheadBiasError, MarketDataFeed
from src.market.generator import generate_market_data
from src.market.universe import get_universe_map
from src.models import (
    ClientProfile,
    ComplianceResult,
    ExecutionStatus,
    OrderAction,
    PortfolioState,
    ProposedOrder,
    RiskTolerance,
)


def test_zero_look_ahead_bias() -> None:
    df = generate_market_data(days=30, seed=101)
    feed = MarketDataFeed(df)
    snap = feed.snapshot(10)
    hist = feed.history_as_of(snap.date)
    assert len(hist) == 11
    assert hist["date"].max() == snap.date

    future_date = feed.dates[15]
    with pytest.raises(LookAheadBiasError):
        feed.history_as_of(future_date)


def test_compliance_blocks_restricted_sector_and_ticker() -> None:
    universe = get_universe_map()
    comp = ComplianceEngine(universe)
    client = ClientProfile(
        client_id="C_TEST",
        name="Restricted Client",
        initial_capital=1_000_000.0,
        risk_tolerance=RiskTolerance.MODERATE,
        investment_goal="balanced_growth",
        restricted_sectors=["tobacco", "alcohol"],
        restricted_tickers=["HAL_EQ"],
        max_single_asset_pct=0.20,
        max_sector_pct=0.40,
        equity_bounds=(0.30, 0.65),
        bond_bounds=(0.20, 0.50),
        min_cash_pct=0.05,
        max_portfolio_vol=0.18,
    )
    pf = PortfolioState(client_id="C_TEST", cash=1_000_000.0)
    prices = {"ITC_EQ": 460.0, "UBBL_EQ": 1850.0, "HAL_EQ": 3200.0, "TCS_EQ": 3800.0}

    for bad_ticker in ("ITC_EQ", "UBBL_EQ", "HAL_EQ"):
        order = ProposedOrder(
            order_id=f"ORD-{bad_ticker}",
            client_id="C_TEST",
            date="2024-01-05",
            ticker=bad_ticker,
            action=OrderAction.BUY,
            quantity=10.0,
            estimated_price=prices[bad_ticker],
            reason="Adversarial restricted test",
        )
        res = comp.validate(order, client, pf, prices)
        assert not res.approved, f"Expected {bad_ticker} to be blocked"
        assert len(res.violations) >= 1


def test_compliance_blocks_concentration_and_equity_ceiling() -> None:
    universe = get_universe_map()
    comp = ComplianceEngine(universe)
    client = ClientProfile(
        client_id="C_CAP",
        name="Conservative Client",
        initial_capital=1_000_000.0,
        risk_tolerance=RiskTolerance.LOW,
        investment_goal="capital_preservation",
        restricted_sectors=[],
        restricted_tickers=[],
        max_single_asset_pct=0.15,
        max_sector_pct=0.30,
        equity_bounds=(0.10, 0.30),
        bond_bounds=(0.40, 0.70),
        min_cash_pct=0.15,
        max_portfolio_vol=0.11,
    )
    pf = PortfolioState(client_id="C_CAP", cash=1_000_000.0)
    prices = {"TCS_EQ": 1000.0}

    # Try buying 40% in a single stock (violates 15% single-asset, 30% sector, and 30% equity ceiling)
    order = ProposedOrder(
        order_id="ORD-CAP",
        client_id="C_CAP",
        date="2024-01-05",
        ticker="TCS_EQ",
        action=OrderAction.BUY,
        quantity=400.0,
        estimated_price=1000.0,
        reason="Oversized equity buy",
    )
    res = comp.validate(order, client, pf, prices)
    assert not res.approved
    assert any("Single-asset cap breach" in v for v in res.violations)
    assert any("Equity ceiling breach" in v for v in res.violations)


def test_execution_refuses_unapproved_and_preserves_cash_invariant() -> None:
    exec_engine = ExecutionEngine()
    pf = PortfolioState(client_id="C_EXEC", cash=10_000.0)
    prices = {"TCS_EQ": 1000.0}

    order = ProposedOrder(
        order_id="ORD-BAD",
        client_id="C_EXEC",
        date="2024-01-05",
        ticker="TCS_EQ",
        action=OrderAction.BUY,
        quantity=5.0,
        estimated_price=1000.0,
        reason="Unapproved test",
    )
    rejected_comp = ComplianceResult(
        approved=False,
        order_id="ORD-BAD",
        client_id="C_EXEC",
        violations=["Forced rejection"],
    )
    receipt = exec_engine.execute(order, rejected_comp, pf, prices)
    assert receipt.status == ExecutionStatus.REJECTED
    assert pf.cash == 10_000.0
    assert pf.holdings == {}


def test_50_client_account_isolation() -> None:
    clients = generate_50_clients(seed=42)
    assert len(clients) == 50
    assert len({c.client_id for c in clients}) == 50
    portfolios = {c.client_id: PortfolioState(client_id=c.client_id, cash=c.initial_capital) for c in clients}
    portfolios["C001"].cash -= 50_000.0
    portfolios["C001"].holdings["TCS_EQ"] = 10.0
    assert portfolios["C002"].cash == clients[1].initial_capital
    assert portfolios["C002"].holdings == {}


def test_nan_price_cannot_bypass_compliance_or_corrupt_execution() -> None:
    import math
    universe = get_universe_map()
    comp = ComplianceEngine(universe)
    exec_engine = ExecutionEngine()
    client = generate_50_clients(seed=42)[0]
    pf = PortfolioState(client_id=client.client_id, cash=client.initial_capital)
    order = ProposedOrder(
        order_id="ORD-NAN",
        client_id=client.client_id,
        date="2024-01-05",
        ticker="TCS_EQ",
        action=OrderAction.BUY,
        quantity=10.0,
        estimated_price=3800.0,
        reason="NaN price adversarial test",
    )
    res = comp.validate(order, client, pf, {"TCS_EQ": float("nan")})
    assert not res.approved

    # Even if a caller forged an approved ComplianceResult, ExecutionEngine must fail safely
    forged = ComplianceResult(approved=True, order_id="ORD-NAN", client_id=client.client_id)
    receipt = exec_engine.execute(order, forged, pf, {"TCS_EQ": float("nan")})
    assert receipt.status == ExecutionStatus.FAILED
    assert math.isfinite(pf.cash) and pf.cash == client.initial_capital


def test_empty_market_data_raises_value_error() -> None:
    import pandas as pd
    empty_df = pd.DataFrame(columns=["date", "TCS_EQ"])
    with pytest.raises(ValueError, match="at least one row"):
        MarketDataFeed(empty_df)
