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
        try:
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
        except Exception:
            self._conn.close()
            raise
        self._buffer: list[AuditEvent] = []
        self._jsonl_pending: list[AuditEvent] = []
        self._closed: bool = False

    def __enter__(self) -> "AuditLedger":
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()

    def record(self, event: AuditEvent) -> None:
        self._buffer.append(event)
        if len(self._buffer) >= 500:
            self.flush()

    def record_many(self, events: list[AuditEvent]) -> None:
        self._buffer.extend(events)
        if len(self._buffer) >= 500:
            self.flush()

    def flush(self) -> None:
        if not self._buffer and not self._jsonl_pending:
            return
        if self._buffer:
            batch = list(self._buffer)
            rows = [
                (
                    ev.event_id,
                    ev.sim_date,
                    ev.client_id,
                    ev.agent,
                    ev.event_type,
                    json.dumps(ev.payload),
                )
                for ev in batch
            ]
            with self._conn:
                self._conn.executemany(
                    "INSERT OR IGNORE INTO events (event_id, sim_date, client_id, agent, event_type, payload_json) VALUES (?, ?, ?, ?, ?, ?)",
                    rows,
                )
            self._jsonl_pending.extend(batch)
            self._buffer.clear()

        if self._jsonl_pending:
            lines = "".join(ev.model_dump_json() + "\n" for ev in self._jsonl_pending)
            start_pos = self.jsonl_path.stat().st_size if self.jsonl_path.exists() else 0
            with self.jsonl_path.open("a", encoding="utf-8") as f:
                try:
                    f.write(lines)
                    f.flush()
                except Exception:
                    try:
                        f.seek(start_pos)
                        f.truncate(start_pos)
                        f.flush()
                    except Exception:
                        pass
                    raise
            self._jsonl_pending.clear()

    def close(self) -> None:
        if self._closed:
            return
        try:
            self.flush()
        finally:
            self._conn.close()
            self._closed = True

    def query_events(self, client_id: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        if limit < 1:
            raise ValueError("limit must be >= 1")
        self.flush()
        cur = self._conn.cursor()
        try:
            if client_id is not None:
                cur.execute(
                    "SELECT event_id, sim_date, client_id, agent, event_type, payload_json FROM events WHERE client_id = ? ORDER BY sim_date DESC LIMIT ?",
                    (client_id, limit),
                )
            else:
                cur.execute(
                    "SELECT event_id, sim_date, client_id, agent, event_type, payload_json FROM events ORDER BY sim_date DESC LIMIT ?",
                    (limit,),
                )
            rows = cur.fetchall()
        finally:
            cur.close()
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
