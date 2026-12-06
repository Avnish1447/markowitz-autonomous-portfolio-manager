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

    # Verify /dashboard returns 200 when generated
    res_dashboard = client.get("/dashboard")
    assert res_dashboard.status_code == 200
    assert "html" in res_dashboard.text.lower()

    # Verify limit bounds reject negative/excessive limits
    assert client.get("/events?limit=-1").status_code == 422
    assert client.get("/events?limit=5000").status_code == 422

    # Verify profile, CSV export, live compliance stress test, and live simulation endpoints
    res_prof = client.get("/clients/C001/profile")
    assert res_prof.status_code == 200
    assert res_prof.json()["client_id"] == "C001"

    res_csv = client.get("/export/clients.csv")
    assert res_csv.status_code == 200
    assert "client_id" in res_csv.text

    res_comp = client.post(
        "/api/test-compliance",
        json={"client_id": "C002", "ticker": "ITC_EQ", "action": "BUY", "quantity": 50},
    )
    assert res_comp.status_code == 200
    assert res_comp.json()["approved"] is False
    assert len(res_comp.json()["violations"]) >= 1

    res_sim = client.post(
        "/api/simulate",
        json={"days": 30, "rebalance_every_days": 10, "seed": 123},
    )
    assert res_sim.status_code == 200
    assert res_sim.json()["num_trading_days"] == 30
    assert res_sim.json()["executed_compliance_breaches"] == 0

    # Verify Gemini key check endpoint (mocked invalid & valid)
    monkeypatch.setattr(api_app.GeminiClient, "generate_json", lambda self, s, u: None)
    bad_key = client.post("/api/verify-gemini-key", json={"gemini_api_key": "invalid-key"})
    assert bad_key.status_code == 200
    assert bad_key.json()["valid"] is False

    monkeypatch.setattr(api_app.GeminiClient, "generate_json", lambda self, s, u: {"ok": True})
    good_key = client.post("/api/verify-gemini-key", json={"gemini_api_key": "valid-key"})
    assert good_key.status_code == 200
    assert good_key.json()["valid"] is True


def test_missing_output_returns_404(tmp_path: Path, monkeypatch) -> None:
    missing_dir = tmp_path / "missing_output"
    monkeypatch.setattr(api_app, "OUTPUT_DIR", missing_dir)
    client = TestClient(api_app.app)

    for endpoint in (
        "/summary",
        "/aum-curve",
        "/clients",
        "/events",
        "/clients/C001/events",
        "/dashboard",
    ):
        res = client.get(endpoint)
        assert res.status_code == 404


def test_malformed_json_returns_clean_500(tmp_path: Path, monkeypatch) -> None:
    import sqlite3

    (tmp_path / "summary.json").write_text("{not valid json", encoding="utf-8")

    db_path = tmp_path / "audit.db"
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE events (
                event_id TEXT PRIMARY KEY,
                sim_date TEXT,
                client_id TEXT,
                agent TEXT,
                event_type TEXT,
                payload_json TEXT
            )
            """
        )
        conn.execute(
            "INSERT INTO events VALUES (?, ?, ?, ?, ?, ?)",
            ("E001", "2025-01-01", "C001", "MarketAgent", "TICK", "{broken-json"),
        )
        conn.commit()

    monkeypatch.setattr(api_app, "OUTPUT_DIR", tmp_path)
    client = TestClient(api_app.app)

    res_summary = client.get("/summary")
    assert res_summary.status_code == 500
    assert res_summary.json() == {"detail": "Malformed JSON in summary.json."}

    res_events = client.get("/events")
    assert res_events.status_code == 500
    assert res_events.json() == {"detail": "Malformed JSON in event E001 payload."}

    res_client_events = client.get("/clients/C001/events")
    assert res_client_events.status_code == 500
    assert res_client_events.json() == {"detail": "Malformed JSON in event E001 payload."}


def test_ui_plotly_script_has_sri(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(api_app, "OUTPUT_DIR", tmp_path)
    client = TestClient(api_app.app)

    res_ui = client.get("/")
    assert res_ui.status_code == 200
    assert 'integrity="sha384-cCVCZkAjYNxaYKbM8lsArLznDF/SvMFr1jcZrvOpSTCa0W40ZAdLzHCEulnUa5i7"' in res_ui.text
    assert 'crossorigin="anonymous"' in res_ui.text
