"""End-to-end 50-client x 504-day simulation and reporting verification."""

from __future__ import annotations

from pathlib import Path

from src.market.clients import generate_50_clients
from src.market.data_feed import MarketDataFeed
from src.market.generator import generate_market_data
from src.reporting.dashboard import generate_dashboard
from src.simulation.engine import SimulationEngine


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
    assert summary["elapsed_seconds"] < 60.0

    assert (tmp_path / "summary.json").exists()
    assert (tmp_path / "client_reports.csv").exists()
    assert (tmp_path / "aum_curve.csv").exists()
    assert (tmp_path / "audit.jsonl").exists()
    assert (tmp_path / "audit.db").exists()
    assert dash.exists()
