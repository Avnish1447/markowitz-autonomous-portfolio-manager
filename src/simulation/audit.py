"""Append-only SQLite + JSONL audit ledger for full decision explainability."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from src.models import AuditEvent


class AuditLedger:
    """Persists every agent decision, risk veto, compliance block, and execution receipt."""

    def __init__(self, output_dir: str | Path) -> None:
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.jsonl_path = self.output_dir / "audit.jsonl"
        self.db_path = self.output_dir / "audit.db"

        # Reset fresh files for each simulation run
        self.jsonl_path.write_text("", encoding="utf-8")
        if self.db_path.exists():
            self.db_path.unlink()

        self._conn = sqlite3.connect(self.db_path)
        self._conn.execute(
            """
            CREATE TABLE events (
                event_id TEXT PRIMARY KEY,
                sim_date TEXT NOT NULL,
                client_id TEXT NOT NULL,
                agent TEXT NOT NULL,
                event_type TEXT NOT NULL,
                payload_json TEXT NOT NULL
            )
            """
        )
        self._conn.execute(
            "CREATE INDEX idx_events_client_date ON events (client_id, sim_date)"
        )
        self._conn.commit()
        self._buffer: list[AuditEvent] = []

    def record(self, event: AuditEvent) -> None:
        self._buffer.append(event)
        if len(self._buffer) >= 500:
            self.flush()

    def record_many(self, events: list[AuditEvent]) -> None:
        self._buffer.extend(events)
        if len(self._buffer) >= 500:
            self.flush()

    def flush(self) -> None:
        if not self._buffer:
            return
        with self.jsonl_path.open("a", encoding="utf-8") as f:
            rows = []
            for ev in self._buffer:
                line = ev.model_dump_json()
                f.write(line + "\n")
                rows.append(
                    (
                        ev.event_id,
                        ev.sim_date,
                        ev.client_id,
                        ev.agent,
                        ev.event_type,
                        json.dumps(ev.payload),
                    )
                )
        self._conn.executemany(
            "INSERT OR IGNORE INTO events (event_id, sim_date, client_id, agent, event_type, payload_json) VALUES (?, ?, ?, ?, ?, ?)",
            rows,
        )
        self._conn.commit()
        self._buffer.clear()

    def close(self) -> None:
        self.flush()
        self._conn.close()

    def query_events(self, client_id: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        self.flush()
        cur = self._conn.cursor()
        if client_id:
            cur.execute(
                "SELECT event_id, sim_date, client_id, agent, event_type, payload_json FROM events WHERE client_id = ? ORDER BY sim_date DESC LIMIT ?",
                (client_id, limit),
            )
        else:
            cur.execute(
                "SELECT event_id, sim_date, client_id, agent, event_type, payload_json FROM events ORDER BY sim_date DESC LIMIT ?",
                (limit,),
            )
        return [
            {
                "event_id": r[0],
                "sim_date": r[1],
                "client_id": r[2],
                "agent": r[3],
                "event_type": r[4],
                "payload": json.loads(r[5]),
            }
            for r in cur.fetchall()
        ]
