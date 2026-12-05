"""FastAPI backend and web frontend endpoint tests."""

from __future__ import annotations

from pathlib import Path
from fastapi.testclient import TestClient

import src.api.app as api_app
from src.market.clients import generate_50_clients
from src.market.data_feed import MarketDataFeed
from src.market.generator import generate_market_data
from src.reporting.dashboard import generate_dashboard
from src.simulation.engine import SimulationEngine


def test_frontend_and_api_endpoints(tmp_path: Path, monkeypatch) -> None:
    df = generate_market_data(days=15, seed=11)
    feed = MarketDataFeed(df)
    clients = generate_50_clients(seed=42)
    engine = SimulationEngine(clients=clients, feed=feed, output_dir=tmp_path)
    summary = engine.run()
    generate_dashboard(tmp_path, summary)

    monkeypatch.setattr(api_app, "OUTPUT_DIR", tmp_path)
    client = TestClient(api_app.app)

    assert client.get("/health").status_code == 200

    res_ui = client.get("/")
    assert res_ui.status_code == 200
    assert "Autonomous Portfolio Management System" in res_ui.text

    res_summary = client.get("/summary")
    assert res_summary.status_code == 200
    assert res_summary.json()["num_clients"] == 50

    res_aum = client.get("/aum-curve")
    assert res_aum.status_code == 200
    assert len(res_aum.json()) == 15

    res_clients = client.get("/clients")
    assert res_clients.status_code == 200
    assert len(res_clients.json()) == 50

    res_events = client.get("/events?limit=10")
    assert res_events.status_code == 200
    assert len(res_events.json()) > 0

    res_c1 = client.get("/clients/C001/events?limit=10")
    assert res_c1.status_code == 200
    assert len(res_c1.json()) > 0

    # Verify limit bounds reject negative/excessive limits
    assert client.get("/events?limit=-1").status_code == 422
    assert client.get("/events?limit=5000").status_code == 422
