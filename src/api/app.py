"""FastAPI inspection API & interactive web frontend for simulation results and agent audit events."""

from __future__ import annotations

import contextlib
import json
import sqlite3
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field

from src.agents.compliance import ComplianceEngine
from src.agents.llm_client import GeminiClient
from src.market.clients import generate_50_clients, load_clients, save_clients
from src.market.data_feed import MarketDataFeed
from src.market.generator import generate_market_data
from src.market.universe import get_universe_map, infer_universe_from_tickers
from src.models import OrderAction, PortfolioState, ProposedOrder
from src.reporting.dashboard import generate_dashboard
from src.simulation.engine import SimulationEngine

OUTPUT_DIR = Path("output")
DATA_DIR = Path("data")
UI_PATH = Path(__file__).parent / "ui.html"


class SimulateRequest(BaseModel):
    days: int = Field(default=504, ge=30, le=756)
    rebalance_every_days: int = Field(default=21, ge=1, le=63)
    seed: int = Field(default=2025, ge=1, le=999999)
    gemini_api_key: str | None = Field(default=None, repr=False)


class ComplianceTestRequest(BaseModel):
    client_id: str = "C002"
    ticker: str = "ITC_EQ"
    action: OrderAction = OrderAction.BUY
    quantity: float = Field(default=50.0, gt=0)


class VerifyKeyRequest(BaseModel):
    gemini_api_key: str = Field(min_length=1, repr=False)

app = FastAPI(
    title="Autonomous Portfolio Management System",
    version="1.0.0",
    description="Yubi Problem 5 — 50-Client Multi-Agent Portfolio & Compliance Engine",
)


def _parse_json(raw: str, source: str) -> Any:
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=500, detail=f"Malformed JSON in {source}.") from exc


def _row_to_event(row: tuple[Any, ...]) -> dict[str, Any]:
    return {
        "event_id": row[0],
        "sim_date": row[1],
        "client_id": row[2],
        "agent": row[3],
        "event_type": row[4],
        "payload": _parse_json(row[5], f"event {row[0]} payload"),
    }


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    if not UI_PATH.exists():
        raise HTTPException(status_code=404, detail="Frontend UI not found.")
    return UI_PATH.read_text(encoding="utf-8")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/summary")
def get_summary() -> dict[str, Any]:
    path = OUTPUT_DIR / "summary.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Simulation not run yet. Execute `make run`.")
    return _parse_json(path.read_text(encoding="utf-8"), "summary.json")


@app.get("/aum-curve")
def get_aum_curve() -> list[dict[str, Any]]:
    path = OUTPUT_DIR / "aum_curve.csv"
    if not path.exists():
        raise HTTPException(status_code=404, detail="AUM curve not found.")
    df = pd.read_csv(path).replace({np.nan: None, np.inf: None, -np.inf: None})
    return df.to_dict(orient="records")


@app.get("/clients")
def list_clients() -> list[dict[str, Any]]:
    path = OUTPUT_DIR / "client_reports.csv"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Client reports not found.")
    df = pd.read_csv(path).replace({np.nan: None, np.inf: None, -np.inf: None})
    return df.to_dict(orient="records")


@app.get("/events")
def list_events(
    agent: str | None = None,
    event_type: str | None = None,
    limit: int = Query(default=100, ge=1, le=1000),
) -> list[dict[str, Any]]:
    db_path = OUTPUT_DIR / "audit.db"
    if not db_path.exists():
        raise HTTPException(status_code=404, detail="Audit DB not found.")

    clauses: list[str] = []
    params: list[Any] = []
    if agent:
        clauses.append("agent = ?")
        params.append(agent)
    if event_type:
        clauses.append("event_type = ?")
        params.append(event_type)

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(limit)

    with contextlib.closing(sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)) as conn:
        cur = conn.cursor()
        cur.execute(
            f"SELECT event_id, sim_date, client_id, agent, event_type, payload_json FROM events {where} ORDER BY sim_date DESC LIMIT ?",
            params,
        )
        rows = cur.fetchall()
    return [_row_to_event(r) for r in rows]


@app.get("/clients/{client_id}/events")
def get_client_events(
    client_id: str,
    limit: int = Query(default=50, ge=1, le=1000),
) -> list[dict[str, Any]]:
    db_path = OUTPUT_DIR / "audit.db"
    if not db_path.exists():
        raise HTTPException(status_code=404, detail="Audit DB not found.")
    with contextlib.closing(sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)) as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT event_id, sim_date, client_id, agent, event_type, payload_json FROM events WHERE client_id = ? ORDER BY sim_date DESC LIMIT ?",
            (client_id, limit),
        )
        rows = cur.fetchall()
    return [_row_to_event(r) for r in rows]


@app.get("/dashboard", response_class=HTMLResponse)
def view_dashboard() -> str:
    path = OUTPUT_DIR / "dashboard.html"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Dashboard not generated yet.")
    return path.read_text(encoding="utf-8")


@app.get("/clients/{client_id}/profile")
def get_client_profile(client_id: str) -> dict[str, Any]:
    clients_path = DATA_DIR / "clients_50.json"
    if not clients_path.exists():
        clients = generate_50_clients()
    else:
        clients = load_clients(clients_path)
    for c in clients:
        if c.client_id == client_id:
            return c.model_dump(mode="json")
    raise HTTPException(status_code=404, detail=f"Client '{client_id}' not found.")


@app.get("/export/clients.csv")
def export_clients_csv() -> FileResponse:
    path = OUTPUT_DIR / "client_reports.csv"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Client reports CSV not found.")
    return FileResponse(path, media_type="text/csv", filename="client_reports.csv")


@app.get("/export/summary.json")
def export_summary_json() -> FileResponse:
    path = OUTPUT_DIR / "summary.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Summary JSON not found.")
    return FileResponse(path, media_type="application/json", filename="summary.json")


@app.post("/api/verify-gemini-key")
def verify_gemini_key(req: VerifyKeyRequest) -> dict[str, Any]:
    key = req.gemini_api_key.strip()
    if not key:
        return {"valid": False, "detail": "API key is empty."}
    client = GeminiClient(api_key=key, timeout_s=5.0)
    res = client.generate_json(
        'Return JSON {"ok": true}.',
        "Verify API key connectivity.",
    )
    if res is not None:
        return {"valid": True, "detail": "Gemini API key verified."}
    return {"valid": False, "detail": "Key verification failed (invalid key, quota, or network error)."}


@app.post("/api/simulate")
def run_simulation_api(req: SimulateRequest) -> dict[str, Any]:
    clients_path = DATA_DIR / "clients_50.json"
    if not clients_path.exists():
        clients = generate_50_clients()
        save_clients(clients, clients_path)
    else:
        clients = load_clients(clients_path)

    df = generate_market_data(days=req.days, seed=req.seed)
    feed = MarketDataFeed(df)
    universe = infer_universe_from_tickers(feed.tickers, get_universe_map())

    llm_client = (
        GeminiClient(api_key=req.gemini_api_key.strip())
        if req.gemini_api_key and req.gemini_api_key.strip()
        else None
    )
    engine = SimulationEngine(
        clients=clients,
        feed=feed,
        universe=universe,
        output_dir=OUTPUT_DIR,
        llm_client=llm_client,
    )
    summary = engine.run(rebalance_every_days=req.rebalance_every_days)
    generate_dashboard(OUTPUT_DIR, summary)
    return summary


@app.post("/api/test-compliance")
def test_compliance_api(req: ComplianceTestRequest) -> dict[str, Any]:
    clients_path = DATA_DIR / "clients_50.json"
    clients = load_clients(clients_path) if clients_path.exists() else generate_50_clients()
    client = next((c for c in clients if c.client_id == req.client_id), None)
    if client is None:
        raise HTTPException(status_code=404, detail=f"Client '{req.client_id}' not found.")

    universe = get_universe_map()
    market_path = DATA_DIR / "market_data.csv"
    if market_path.exists():
        feed = MarketDataFeed.from_csv(market_path)
        snap = feed.snapshot(len(feed.dates) - 1)
        prices = snap.prices
        date_str = snap.date
    else:
        prices = {t: 500.0 for t in universe}
        date_str = "2025-12-04"

    est_price = prices.get(req.ticker, 500.0)
    pf = PortfolioState(client_id=client.client_id, cash=client.initial_capital)
    order = ProposedOrder(
        order_id="ORD-LIVE-TEST",
        client_id=client.client_id,
        date=date_str,
        ticker=req.ticker,
        action=req.action,
        quantity=req.quantity,
        estimated_price=est_price,
        reason="Interactive UI compliance stress test",
    )
    comp = ComplianceEngine(universe).validate(order, client, pf, prices)
    return {
        "approved": comp.approved,
        "violations": comp.violations,
        "checked_rules": comp.checked_rules,
        "order": order.model_dump(mode="json"),
        "client_restrictions": {
            "risk_tolerance": client.risk_tolerance.value,
            "restricted_sectors": client.restricted_sectors,
            "restricted_tickers": client.restricted_tickers,
            "max_single_asset_pct": client.max_single_asset_pct,
            "equity_bounds": client.equity_bounds,
            "min_cash_pct": client.min_cash_pct,
        },
    }
