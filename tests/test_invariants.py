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


def test_rejected_orders_do_not_mutate_portfolio_targets() -> None:
    from src.agents.coordinator import Coordinator
    from src.agents.portfolio import PortfolioAgent
    from src.agents.research import ResearchAgent
    from src.agents.risk import RiskAgent
    from src.models import MarketRegime, MarketSnapshot, ResearchReport

    universe = get_universe_map()
    client = ClientProfile(
        client_id="C_REJ",
        name="Rejected Orders Client",
        initial_capital=1_000_000.0,
        risk_tolerance=RiskTolerance.MODERATE,
        investment_goal="balanced_growth",
        restricted_sectors=[],
        restricted_tickers=[],
        max_single_asset_pct=0.20,
        max_sector_pct=0.40,
        equity_bounds=(0.30, 0.65),
        bond_bounds=(0.20, 0.50),
        min_cash_pct=0.05,
        max_portfolio_vol=0.18,
    )
    initial_targets = {"OLD_EQ": 0.5}
    initial_rebalance_date = "2024-01-01"
    pf = PortfolioState(
        client_id="C_REJ",
        cash=1_000_000.0,
        target_weights=dict(initial_targets),
        last_rebalance_date=initial_rebalance_date,
    )

    prices = {t: 1000.0 for t in universe}
    snapshot = MarketSnapshot(
        date="2024-01-10",
        prices=prices,
        valuation_prices=prices,
        daily_returns={t: 0.0 for t in universe},
        regime=MarketRegime.SIDEWAYS,
    )
    research_report = ResearchReport(
        date="2024-01-10",
        regime=MarketRegime.SIDEWAYS,
        market_summary="Neutral",
        asset_scores={t: 0.05 for t in universe},
        sector_outlook={},
    )

    # ComplianceEngine with empty universe rejects every proposed order
    coordinator = Coordinator(
        research_agent=ResearchAgent(universe),
        risk_agent=RiskAgent(universe),
        portfolio_agent=PortfolioAgent(universe),
        compliance_engine=ComplianceEngine({}),
        execution_engine=ExecutionEngine(),
    )

    outcome = coordinator.process_client_day(
        client=client,
        portfolio=pf,
        snapshot=snapshot,
        research_report=research_report,
        nav_history=[1_000_000.0],
        peak_nav=1_000_000.0,
    )

    assert len(outcome.receipts) > 0
    assert outcome.compliance_blocks == len(outcome.receipts)
    assert all(r.status == ExecutionStatus.REJECTED for r in outcome.receipts)
    assert pf.target_weights == initial_targets
    assert pf.last_rebalance_date == initial_rebalance_date
    assert pf.holdings == {}
    assert pf.cash == 1_000_000.0


def test_receipt_to_cash_reconciliation() -> None:
    universe = get_universe_map()
    with pytest.raises(ValueError):
        ExecutionEngine(fee_bps=-1.0)
    with pytest.raises(ValueError):
        ExecutionEngine(slippage_bps=-1.0)
    with pytest.raises(ValueError):
        ComplianceEngine(universe, fee_bps=-1.0)
    with pytest.raises(ValueError):
        ComplianceEngine(universe, slippage_bps=-1.0)

    exec_engine = ExecutionEngine(fee_bps=10.0, slippage_bps=5.0)
    initial_cash = 100_000.0
    pf = PortfolioState(client_id="C_REC", cash=initial_cash)
    prices = {"TCS_EQ": 3812.345, "INFY_EQ": 1543.21}
    receipts = []

    orders = [
        ProposedOrder(
            order_id="ORD-1",
            client_id="C_REC",
            date="2024-01-05",
            ticker="TCS_EQ",
            action=OrderAction.BUY,
            quantity=12.3456789,
            estimated_price=prices["TCS_EQ"],
            reason="Rebalance buy 1",
        ),
        ProposedOrder(
            order_id="ORD-2",
            client_id="C_REC",
            date="2024-01-05",
            ticker="INFY_EQ",
            action=OrderAction.BUY,
            quantity=23.4567891,
            estimated_price=prices["INFY_EQ"],
            reason="Rebalance buy 2",
        ),
        ProposedOrder(
            order_id="ORD-3",
            client_id="C_REC",
            date="2024-01-06",
            ticker="TCS_EQ",
            action=OrderAction.SELL,
            quantity=5.1234567,
            estimated_price=prices["TCS_EQ"],
            reason="Rebalance sell 1",
        ),
    ]

    for order in orders:
        comp_res = ComplianceResult(approved=True, order_id=order.order_id, client_id="C_REC")
        receipt = exec_engine.execute(order, comp_res, pf, prices)
        assert receipt.status == ExecutionStatus.FILLED
        receipts.append(receipt)

    assert pf.cash >= 0.0
    assert abs((initial_cash + sum(r.net_cash_delta for r in receipts)) - pf.cash) < 1e-6


def test_propose_rebalance_uses_valuation_prices_on_missing_price_day() -> None:
    from src.agents.portfolio import PortfolioAgent
    from src.models import MarketRegime, MarketSnapshot, OrderAction, ResearchReport, RiskAssessment

    universe = get_universe_map()
    client = ClientProfile(
        client_id="C_VAL",
        name="Valuation Prices Client",
        initial_capital=1_000_000.0,
        risk_tolerance=RiskTolerance.MODERATE,
        investment_goal="balanced_growth",
        restricted_sectors=[],
        restricted_tickers=[],
        max_single_asset_pct=0.25,
        max_sector_pct=0.50,
        equity_bounds=(0.30, 0.70),
        bond_bounds=(0.20, 0.50),
        min_cash_pct=0.05,
        max_portfolio_vol=0.20,
        rebalance_drift_threshold=0.05,
    )

    all_prices = {t: 1000.0 for t in universe}
    missing_ticker = "TCS_EQ"
    tradable_prices = {t: p for t, p in all_prices.items() if t != missing_ticker}

    snapshot = MarketSnapshot(
        date="2024-02-01",
        prices=tradable_prices,
        valuation_prices=all_prices,
        daily_returns={t: 0.0 for t in universe},
        missing_tickers=[missing_ticker],
        regime=MarketRegime.SIDEWAYS,
    )
    research = ResearchReport(
        date="2024-02-01",
        regime=MarketRegime.SIDEWAYS,
        market_summary="Neutral",
        asset_scores={t: 0.05 for t in universe},
        sector_outlook={},
    )
    risk = RiskAssessment(
        client_id="C_VAL",
        date="2024-02-01",
        regime=MarketRegime.SIDEWAYS,
        annualized_vol=0.10,
        var_95_daily=0.01,
        current_drawdown=0.02,
        max_concentration_pct=0.20,
        veto_risk_assets=False,
        recommended_risk_scale=1.0,
    )

    agent = PortfolioAgent(universe)

    # 1) When held missing-price ticker is valued via valuation_prices, no phantom drift occurs
    pf_balanced = PortfolioState(
        client_id="C_VAL",
        cash=500_000.0,
        holdings={missing_ticker: 500.0},
        target_weights={missing_ticker: 0.50},
    )
    orders_no_drift, targets_no_drift = agent.propose_rebalance(
        client=client,
        portfolio=pf_balanced,
        research=research,
        risk=risk,
        snapshot=snapshot,
        force_rebalance=False,
    )
    assert orders_no_drift == []
    assert targets_no_drift is None

    # 2) When forced to rebalance, missing-price ticker is not traded and buys respect true NAV cash floor
    pf_high_held = PortfolioState(
        client_id="C_VAL",
        cash=100_000.0,
        holdings={missing_ticker: 900.0},
        target_weights={missing_ticker: 0.50},
    )
    orders, target_w = agent.propose_rebalance(
        client=client,
        portfolio=pf_high_held,
        research=research,
        risk=risk,
        snapshot=snapshot,
        force_rebalance=True,
    )
    assert target_w is not None
    assert all(o.ticker != missing_ticker for o in orders)
    assert all(o.action == OrderAction.BUY for o in orders)
    total_buy_gross = sum(o.quantity * o.estimated_price for o in orders)
    # True NAV is 1,000,000 so 5% min_cash_pct reserves 50,000 (cannot spend > 50,000 of the 100,000 cash)
    assert total_buy_gross <= 50_000.0
