"""Adversarial and stress-test suite: flash crash, missing NaN data, insufficient cash, out-of-sample."""

from __future__ import annotations

import numpy as np

from src.agents.compliance import ComplianceEngine
from src.agents.coordinator import Coordinator
from src.agents.execution import ExecutionEngine
from src.agents.portfolio import PortfolioAgent
from src.agents.research import ResearchAgent
from src.agents.risk import RiskAgent
from src.market.clients import generate_50_clients
from src.market.data_feed import MarketDataFeed
from src.market.generator import generate_market_data
from src.market.universe import get_universe_map
from src.models import (
    ClientProfile,
    OrderAction,
    PortfolioState,
    ProposedOrder,
    RiskTolerance,
)
from src.simulation.engine import SimulationEngine


def test_flash_crash_triggers_risk_veto() -> None:
    df = generate_market_data(days=40, seed=7)
    eq_cols = [c for c in df.columns if c.endswith("_EQ")]
    # Inject a sudden -30% flash crash on the last 5 days
    for idx in range(35, 40):
        df.loc[idx, eq_cols] = df.loc[idx - 1, eq_cols] * 0.92

    feed = MarketDataFeed(df)
    universe = get_universe_map()
    research = ResearchAgent(universe)
    risk = RiskAgent(universe)
    portfolio_agent = PortfolioAgent(universe)
    comp = ComplianceEngine(universe)
    exec_engine = ExecutionEngine()
    coord = Coordinator(research, risk, portfolio_agent, comp, exec_engine)

    client = generate_50_clients()[0]
    pf = PortfolioState(client_id=client.client_id, cash=client.initial_capital)
    nav_hist: list[float] = []
    peak = client.initial_capital
    veto_seen = False

    for i in range(40):
        snap = feed.snapshot(i)
        rep = research.analyze(feed, snap)
        out = coord.process_client_day(
            client, pf, snap, rep, nav_hist, peak, force_rebalance=(i == 0)
        )
        nav_hist.append(out.nav)
        peak = max(peak, out.nav)
        if out.risk_veto_triggered:
            veto_seen = True

    assert veto_seen, "RiskAgent should trigger veto during -30% equity flash crash"


def test_missing_nan_market_data_handled_safely() -> None:
    df = generate_market_data(days=25, seed=99)
    # Inject NaN and zero prices on day 15
    df.loc[15, "TCS_EQ"] = np.nan
    df.loc[15, "INFY_EQ"] = 0.0

    feed = MarketDataFeed(df)
    snap = feed.snapshot(15)
    assert "TCS_EQ" in snap.missing_tickers
    assert "INFY_EQ" in snap.missing_tickers
    assert "TCS_EQ" not in snap.prices

    universe = get_universe_map()
    research = ResearchAgent(universe)
    report = research.analyze(feed, snap)
    assert "TCS_EQ" in report.flagged_missing_tickers
    assert report.asset_scores["TCS_EQ"] < 0


def test_insufficient_cash_buy_blocked() -> None:
    universe = get_universe_map()
    comp = ComplianceEngine(universe)
    client = ClientProfile(
        client_id="C_CASH",
        name="Cash Test",
        initial_capital=100_000.0,
        risk_tolerance=RiskTolerance.HIGH,
        investment_goal="growth",
        max_single_asset_pct=0.50,
        max_sector_pct=0.80,
        equity_bounds=(0.0, 0.90),
        bond_bounds=(0.0, 0.90),
        min_cash_pct=0.05,
        max_portfolio_vol=0.30,
    )
    pf = PortfolioState(client_id="C_CASH", cash=5_000.0)
    order = ProposedOrder(
        order_id="ORD-CASH",
        client_id="C_CASH",
        date="2024-01-05",
        ticker="TCS_EQ",
        action=OrderAction.BUY,
        quantity=10.0,
        estimated_price=3800.0,
        reason="Insufficient cash test",
    )
    res = comp.validate(order, client, pf, {"TCS_EQ": 3800.0})
    assert not res.approved
    assert any("Insufficient cash" in v for v in res.violations)


def test_out_of_sample_randomized_market(tmp_path) -> None:
    df = generate_market_data(days=120, seed=9999)
    feed = MarketDataFeed(df)
    clients = generate_50_clients(seed=77)[:15]
    engine = SimulationEngine(clients=clients, feed=feed, output_dir=tmp_path)
    summary = engine.run()
    assert summary["executed_compliance_breaches"] == 0
    assert summary["total_final_aum"] > 0
    assert np.isfinite(summary["avg_sharpe_ratio"])


def test_custom_universe_and_unseen_tickers(tmp_path) -> None:
    import json
    import pandas as pd
    from src.market.universe import infer_universe_from_tickers, load_universe

    dates = pd.bdate_range("2025-01-01", periods=30).strftime("%Y-%m-%d")
    df = pd.DataFrame({
        "date": dates,
        "AAPL": np.linspace(200.0, 225.0, 30),
        "MSFT": np.linspace(400.0, 430.0, 30),
        "US10Y_BOND": np.linspace(100.0, 102.0, 30),
        "TBILL_LIQUID": np.linspace(100.0, 100.5, 30),
    })
    feed = MarketDataFeed(df)
    inferred = infer_universe_from_tickers(feed.tickers)
    assert inferred["US10Y_BOND"].asset_class.value == "BOND"
    assert inferred["TBILL_LIQUID"].asset_class.value == "CASH_EQUIVALENT"
    assert inferred["AAPL"].asset_class.value == "EQUITY"

    uni_path = tmp_path / "universe.json"
    uni_path.write_text(
        json.dumps([m.model_dump(mode="json") for m in inferred.values()]),
        encoding="utf-8",
    )
    loaded = load_universe(uni_path)
    clients = generate_50_clients(seed=42)[:5]
    engine = SimulationEngine(clients=clients, feed=feed, universe=loaded, output_dir=tmp_path)
    summary = engine.run()
    assert summary["executed_compliance_breaches"] == 0
    assert summary["total_orders_filled"] > 0


def test_compliance_ignores_non_finite_and_non_positive_valuation_prices() -> None:
    universe = get_universe_map()
    comp = ComplianceEngine(universe)

    # Tight sector/asset-class caps (0.30) so BUY of 40k on 100k portfolio (40%) breaches them
    tight_client = ClientProfile(
        client_id="C_VAL",
        name="Valuation Guard Test",
        initial_capital=100_000.0,
        risk_tolerance=RiskTolerance.MODERATE,
        investment_goal="balanced",
        max_single_asset_pct=0.60,
        max_sector_pct=0.30,
        equity_bounds=(0.0, 0.30),
        bond_bounds=(0.0, 0.30),
        min_cash_pct=0.05,
        max_portfolio_vol=0.25,
    )

    # 1. Equity BUY: INFY_EQ (same sector 'it', same asset_class 'EQUITY') has NaN/negative valuation price
    eq_pf = PortfolioState(client_id="C_VAL", cash=100_000.0, holdings={"INFY_EQ": 10.0})
    eq_order = ProposedOrder(
        order_id="ORD-EQ-NAN",
        client_id="C_VAL",
        date="2024-01-05",
        ticker="TCS_EQ",
        action=OrderAction.BUY,
        quantity=10.0,
        estimated_price=4000.0,
        reason="Test NaN valuation price guard for sector_val and eq_val",
    )
    for bad_price in (float("nan"), -100.0, 0.0):
        res = comp.validate(
            eq_order,
            tight_client,
            eq_pf,
            prices={"TCS_EQ": 4000.0},
            valuation_prices={"TCS_EQ": 4000.0, "INFY_EQ": bad_price},
        )
        assert not res.approved
        assert any("Sector cap breach" in v for v in res.violations)
        assert any("Equity ceiling breach" in v for v in res.violations)

    # 2. Bond BUY: CORP_AAA (same asset_class 'BOND') has NaN valuation price
    bd_pf = PortfolioState(client_id="C_VAL", cash=100_000.0, holdings={"CORP_AAA": 10.0})
    bd_order = ProposedOrder(
        order_id="ORD-BD-NAN",
        client_id="C_VAL",
        date="2024-01-05",
        ticker="GSEC_10Y",
        action=OrderAction.BUY,
        quantity=400.0,
        estimated_price=100.0,
        reason="Test NaN valuation price guard for bd_val",
    )
    res_bd = comp.validate(
        bd_order,
        tight_client,
        bd_pf,
        prices={"GSEC_10Y": 100.0},
        valuation_prices={"GSEC_10Y": 100.0, "CORP_AAA": float("nan")},
    )
    assert not res_bd.approved
    assert any("Bond ceiling breach" in v for v in res_bd.violations)

    # 3. Inf valuation price on another holding must not falsely trigger sector/equity/bond breaches
    loose_client = ClientProfile(
        client_id="C_VAL",
        name="Valuation Guard Loose",
        initial_capital=100_000.0,
        risk_tolerance=RiskTolerance.MODERATE,
        investment_goal="balanced",
        max_single_asset_pct=0.60,
        max_sector_pct=0.60,
        equity_bounds=(0.0, 0.60),
        bond_bounds=(0.0, 0.60),
        min_cash_pct=0.05,
        max_portfolio_vol=0.25,
    )
    res_eq_inf = comp.validate(
        eq_order,
        loose_client,
        eq_pf,
        prices={"TCS_EQ": 4000.0},
        valuation_prices={"TCS_EQ": 4000.0, "INFY_EQ": float("inf")},
    )
    assert res_eq_inf.approved

    res_bd_inf = comp.validate(
        bd_order,
        loose_client,
        bd_pf,
        prices={"GSEC_10Y": 100.0},
        valuation_prices={"GSEC_10Y": 100.0, "CORP_AAA": float("inf")},
    )
    assert res_bd_inf.approved
