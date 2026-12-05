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
from fastapi.responses import HTMLResponse

OUTPUT_DIR = Path("output")
UI_PATH = Path(__file__).parent / "ui.html"

app = FastAPI(
    title="Autonomous Portfolio Management System",
    version="1.0.0",
    description="Yubi Problem 5 — 50-Client Multi-Agent Portfolio & Compliance Engine",
)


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
    return json.loads(path.read_text(encoding="utf-8"))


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
    return [
        {
            "event_id": r[0],
            "sim_date": r[1],
            "client_id": r[2],
            "agent": r[3],
            "event_type": r[4],
            "payload": json.loads(r[5]),
        }
        for r in rows
    ]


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
    return [
        {
            "event_id": r[0],
            "sim_date": r[1],
            "client_id": r[2],
            "agent": r[3],
            "event_type": r[4],
            "payload": json.loads(r[5]),
        }
        for r in rows
    ]


@app.get("/dashboard", response_class=HTMLResponse)
def view_dashboard() -> str:
    path = OUTPUT_DIR / "dashboard.html"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Dashboard not generated yet.")
    return path.read_text(encoding="utf-8")
