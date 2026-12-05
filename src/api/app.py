"""FastAPI inspection API for simulation results, client metrics, and agent audit events."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse

OUTPUT_DIR = Path("output")

app = FastAPI(
    title="Autonomous Portfolio Management System",
    version="1.0.0",
    description="Yubi Problem 5 — 50-Client Multi-Agent Portfolio & Compliance Engine",
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/summary")
def get_summary() -> dict[str, Any]:
    path = OUTPUT_DIR / "summary.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Simulation not run yet. Execute `make run`.")
    return json.loads(path.read_text(encoding="utf-8"))


@app.get("/clients")
def list_clients() -> list[dict[str, Any]]:
    path = OUTPUT_DIR / "client_reports.csv"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Client reports not found.")
    return pd.read_csv(path).to_dict(orient="records")


@app.get("/clients/{client_id}/events")
def get_client_events(client_id: str, limit: int = 50) -> list[dict[str, Any]]:
    db_path = OUTPUT_DIR / "audit.db"
    if not db_path.exists():
        raise HTTPException(status_code=404, detail="Audit DB not found.")
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute(
        "SELECT event_id, sim_date, client_id, agent, event_type, payload_json FROM events WHERE client_id = ? ORDER BY sim_date DESC LIMIT ?",
        (client_id, limit),
    )
    rows = cur.fetchall()
    conn.close()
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
