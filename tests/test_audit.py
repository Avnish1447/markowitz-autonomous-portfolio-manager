"""Unit tests for AuditLedger (TC-15 & BUG-M8 resilience)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from src.models import AuditEvent
from src.simulation.audit import AuditLedger


def _make_event(
    event_id: str,
    sim_date: str = "2025-01-01",
    client_id: str = "c1",
    agent: str = "risk",
    event_type: str = "DECISION",
    payload: dict | None = None,
) -> AuditEvent:
    return AuditEvent(
        event_id=event_id,
        sim_date=sim_date,
        client_id=client_id,
        agent=agent,
        event_type=event_type,
        payload=payload or {"ok": True},
    )


def test_context_manager_flushes_and_closes_on_exception(tmp_path: Path) -> None:
    """TC-15: __enter__/__exit__ flushes buffered events and closes SQLite on exception."""
    with pytest.raises(RuntimeError, match="simulated failure"):
        with AuditLedger(tmp_path) as ledger:
            ledger.record(_make_event("ev-1", sim_date="2025-01-01", client_id="c1"))
            ledger.record(_make_event("ev-2", sim_date="2025-01-02", client_id="c2"))
            raise RuntimeError("simulated failure")

    # Connection must be closed after __exit__
    with pytest.raises(sqlite3.ProgrammingError):
        ledger._conn.execute("SELECT 1")

    # Calling close() again is idempotent
    ledger.close()

    # Both SQLite and JSONL must contain the 2 flushed events
    conn = sqlite3.connect(tmp_path / "audit.db")
    try:
        rows = conn.execute("SELECT event_id FROM events ORDER BY event_id").fetchall()
    finally:
        conn.close()
    assert [r[0] for r in rows] == ["ev-1", "ev-2"]

    lines = (tmp_path / "audit.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert [json.loads(line)["event_id"] for line in lines] == ["ev-1", "ev-2"]


def test_flush_and_auto_flush_at_500(tmp_path: Path) -> None:
    """TC-15: record_many auto-flushes at 500 events and explicit flush persists remainder."""
    with AuditLedger(tmp_path) as ledger:
        batch = [_make_event(f"ev-{i:03d}") for i in range(500)]
        ledger.record_many(batch)
        # Auto-flushed immediately at 500
        assert ledger._buffer == []
        assert len((tmp_path / "audit.jsonl").read_text(encoding="utf-8").splitlines()) == 500

        ledger.record(_make_event("ev-500"))
        assert len(ledger._buffer) == 1
        ledger.flush()
        assert ledger._buffer == []

        # Empty flush is a safe no-op
        ledger.flush()

    conn = sqlite3.connect(tmp_path / "audit.db")
    try:
        (db_count,) = conn.execute("SELECT COUNT(*) FROM events").fetchone()
    finally:
        conn.close()
    jsonl_lines = (tmp_path / "audit.jsonl").read_text(encoding="utf-8").splitlines()
    assert db_count == 501
    assert len(jsonl_lines) == 501


def test_query_events_filtering_ordering_and_limit(tmp_path: Path) -> None:
    """TC-15: query_events flushes pending events, filters by client_id, and respects limit."""
    with AuditLedger(tmp_path) as ledger:
        ledger.record_many(
            [
                _make_event("e1", sim_date="2025-01-01", client_id="c1", payload={"seq": 1}),
                _make_event("e2", sim_date="2025-01-03", client_id="c1", payload={"seq": 2}),
                _make_event("e3", sim_date="2025-01-02", client_id="c2", payload={"seq": 3}),
            ]
        )

        # Should auto-flush before querying
        c1_events = ledger.query_events(client_id="c1", limit=10)
        assert [e["event_id"] for e in c1_events] == ["e2", "e1"]
        assert c1_events[0]["payload"] == {"seq": 2}

        top_two = ledger.query_events(limit=2)
        assert [e["event_id"] for e in top_two] == ["e2", "e3"]

        with pytest.raises(ValueError, match="limit must be >= 1"):
            ledger.query_events(limit=0)


def test_no_duplicate_jsonl_on_open_failure_and_retry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """BUG-M8: transient JSONL open/write failure must not duplicate lines on retry."""
    ledger = AuditLedger(tmp_path)
    ledger.record_many(
        [
            _make_event("e1", sim_date="2025-01-01"),
            _make_event("e2", sim_date="2025-01-02"),
            _make_event("e3", sim_date="2025-01-03"),
        ]
    )

    real_open = Path.open
    attempts = {"count": 0}

    def flaky_open(self: Path, *args, **kwargs):
        if self == ledger.jsonl_path and args and args[0] == "a":
            attempts["count"] += 1
            if attempts["count"] == 1:
                raise OSError("transient disk error")
        return real_open(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", flaky_open)

    with pytest.raises(OSError, match="transient disk error"):
        ledger.flush()

    # Retry via close() (same path as __exit__)
    ledger.close()

    conn = sqlite3.connect(tmp_path / "audit.db")
    try:
        rows = conn.execute("SELECT event_id FROM events ORDER BY event_id").fetchall()
    finally:
        conn.close()
    assert [r[0] for r in rows] == ["e1", "e2", "e3"]

    lines = (tmp_path / "audit.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 3
    assert [json.loads(line)["event_id"] for line in lines] == ["e1", "e2", "e3"]


def test_no_partial_or_duplicate_jsonl_on_partial_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """BUG-M8: partial JSONL write followed by OSError rolls back cleanly and retries without duplicates."""
    ledger = AuditLedger(tmp_path)
    ledger.record(_make_event("e1", sim_date="2025-01-01"))
    ledger.flush()

    ledger.record_many(
        [
            _make_event("e2", sim_date="2025-01-02"),
            _make_event("e3", sim_date="2025-01-03"),
        ]
    )

    real_open = Path.open
    attempts = {"count": 0}

    class PartialWriteFile:
        def __init__(self, inner) -> None:
            self._inner = inner

        def __enter__(self):
            self._inner.__enter__()
            return self

        def __exit__(self, *args):
            return self._inner.__exit__(*args)

        def write(self, data: str) -> int:
            # Simulate partial write of first 15 chars before failing
            self._inner.write(data[:15])
            self._inner.flush()
            raise OSError("disk full mid-write")

        def __getattr__(self, name: str):
            return getattr(self._inner, name)

    def partial_open(self: Path, *args, **kwargs):
        f = real_open(self, *args, **kwargs)
        if self == ledger.jsonl_path and args and args[0] == "a":
            attempts["count"] += 1
            if attempts["count"] == 1:
                return PartialWriteFile(f)
        return f

    monkeypatch.setattr(Path, "open", partial_open)

    with pytest.raises(OSError, match="disk full mid-write"):
        ledger.flush()

    # Partial write must have been truncated back to only e1
    mid_lines = (tmp_path / "audit.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(mid_lines) == 1
    assert json.loads(mid_lines[0])["event_id"] == "e1"

    # Retry succeeds and writes e2, e3 cleanly
    ledger.close()

    final_lines = (tmp_path / "audit.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(final_lines) == 3
    assert [json.loads(line)["event_id"] for line in final_lines] == ["e1", "e2", "e3"]
