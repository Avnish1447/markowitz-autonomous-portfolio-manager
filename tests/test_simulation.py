"""End-to-end 50-client x 504-day simulation and reporting verification."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd

from src.market.clients import generate_50_clients
from src.market.data_feed import MarketDataFeed
from src.market.generator import generate_market_data
from src.models import PortfolioState
from src.reporting.dashboard import generate_dashboard
from src.simulation.engine import SimulationEngine, compute_client_metrics


def test_full_50_client_504_day_simulation(tmp_path: Path) -> None:
    df = generate_market_data(days=504, seed=2025)
    feed = MarketDataFeed(df)
    clients = generate_50_clients(seed=42)

    engine = SimulationEngine(clients=clients, feed=feed, output_dir=tmp_path)
    summary = engine.run()
    dash = generate_dashboard(tmp_path, summary)

    assert summary["num_clients"] == 50
    assert summary["num_trading_days"] == 504
    assert summary["executed_compliance_breaches"] == 0
    assert summary["total_orders_filled"] > 0
    assert summary["elapsed_seconds"] < 120.0

    assert (tmp_path / "summary.json").exists()
    assert (tmp_path / "client_reports.csv").exists()
    assert (tmp_path / "aum_curve.csv").exists()
    assert (tmp_path / "audit.jsonl").exists()
    assert (tmp_path / "audit.db").exists()
    assert dash.exists()

    # TC-13: Accounting parity & audit DB/JSONL count equality
    reports_df = pd.read_csv(tmp_path / "client_reports.csv")
    assert round(float(reports_df["initial_capital"].sum()), 2) == summary["total_initial_aum"]

    jsonl_lines = (tmp_path / "audit.jsonl").read_text(encoding="utf-8").splitlines()
    with sqlite3.connect(tmp_path / "audit.db") as conn:
        db_count = conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
    assert db_count > 0
    assert db_count == len(jsonl_lines)


def test_check_portfolio_invariants_rejects_non_finite(tmp_path: Path) -> None:
    client = generate_50_clients(seed=42)[0]
    feed = MarketDataFeed(generate_market_data(days=5, seed=1))
    engine = SimulationEngine(clients=[client], feed=feed, universe={}, output_dir=tmp_path)

    for bad_cash in (float("nan"), float("inf"), float("-inf")):
        pf = PortfolioState(client_id=client.client_id, cash=1000.0)
        pf.cash = bad_cash
        breaches = engine._check_portfolio_invariants(client, pf)
        assert len(breaches) == 1
        assert "invalid/negative cash" in breaches[0]

    for bad_qty in (float("nan"), float("inf"), float("-inf")):
        pf = PortfolioState(client_id=client.client_id, cash=1000.0)
        pf.holdings["AAPL"] = bad_qty
        breaches = engine._check_portfolio_invariants(client, pf)
        assert len(breaches) == 1
        assert "invalid/negative holding" in breaches[0]

    valid_pf = PortfolioState(client_id=client.client_id, cash=1000.0, holdings={"AAPL": 5.0})
    assert engine._check_portfolio_invariants(client, valid_pf) == []


def test_simulation_engine_preserves_empty_universe(tmp_path: Path) -> None:
    client = generate_50_clients(seed=42)[0]
    feed = MarketDataFeed(generate_market_data(days=5, seed=1))
    engine = SimulationEngine(clients=[client], feed=feed, universe={}, output_dir=tmp_path)
    assert engine.universe == {}


def test_compute_client_metrics_non_positive_final_value() -> None:
    client = generate_50_clients(seed=42)[0]
    for final_val in (-100.0, 0.0):
        metrics = compute_client_metrics(client, [final_val])
        assert metrics["cagr_pct"] == -100.0
