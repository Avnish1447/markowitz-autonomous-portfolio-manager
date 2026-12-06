---
phase: 03-simulation-verification
reviewed: 2026-12-05T19:48:30Z
depth: deep
files_reviewed: 9
files_reviewed_list:
  - src/simulation/engine.py
  - src/simulation/audit.py
  - tests/test_adversarial.py
  - tests/test_api.py
  - tests/test_audit.py
  - tests/test_cli.py
  - tests/test_invariants.py
  - tests/test_market_feed.py
  - tests/test_simulation.py
findings:
  critical: 0
  warning: 2
  info: 5
  total: 7
  necessity: 0
status: issues_found
---

# Phase 3: Code Review Report

**Reviewed:** 2026-12-05T19:48:30Z
**Depth:** deep
**Files Reviewed:** 9
**Status:** issues_found
**Test Run:** `.venv/bin/pytest -q` — **37 passed, 4 warnings in 26.09s**

## Summary

Audited Phase 3 (`src/simulation/engine.py`, `src/simulation/audit.py`) and the full `tests/` suite against `.planning/BUG_AUDIT.md` and `.planning/TEST_PLAN.md` (including all uncommitted working-tree changes).

- **Prior `BUG_AUDIT.md` Phase 3 Findings (7 FIXED, 1 OPEN):**
  - **BUG-H9** (`AuditLedger` context-manager / `try...finally` cleanup): **FIXED** (`src/simulation/audit.py:28-56, 109-116`, `src/simulation/engine.py:158`).
  - **BUG-M8** (Non-atomic SQLite + JSONL dual-write): **FIXED** (`_jsonl_pending` + seek/truncate rollback in `src/simulation/audit.py:68-107`, verified by `tests/test_audit.py:111-215`).
  - **BUG-M9** (`ann_vol` `ddof=1` & Sortino target semi-deviation): **FIXED** (`src/simulation/engine.py:51, 57-59`).
  - **BUG-M10** (Empty `clients` / `rebalance_every_days < 1` guards): **FIXED** (`src/simulation/engine.py:136-139`).
  - **BUG-M20** (`_check_portfolio_invariants` `math.isfinite` checks): **FIXED** (`src/simulation/engine.py:116-122`, verified by `tests/test_simulation.py:51-71`).
  - **BUG-L16** (`universe if universe is not None else get_universe_map()`): **FIXED** (`src/simulation/engine.py:94`, verified by `tests/test_simulation.py:74-78`).
  - **BUG-L17** (`AuditLedger.query_events` `limit >= 1` & `rowid DESC` tiebreaker): **OPEN (partial)** — `limit < 1` validation is fixed (`src/simulation/audit.py:119-120`), but `ORDER BY sim_date DESC` still lacks `, rowid DESC` (`src/simulation/audit.py:126, 131`).
  - **BUG-L18** (`compute_client_metrics` CAGR on non-positive `final_val`): **FIXED** (`src/simulation/engine.py:46-50`, verified by `tests/test_simulation.py:81-85`).
- **New Findings & Test Gaps:** 1 new `MEDIUM` invariant gap (`SimulationEngine.run` duplicate `client_id` aliasing), 2 new `LOW` issues (`json.dumps` `allow_nan=False` and `AuditLedger` post-close guard), plus remaining `tests/` assertion/coverage gaps (`TC-08`, `TC-12`, `engine.py` unit tests, `aum_curve.csv` parity).
- **Necessity:** 0 findings (`necessity: 0`).

---

## Narrative Findings (AI reviewer)

## Warnings

### WR-01: NEW-M2 (OPEN) — Duplicate `client_id` in `SimulationEngine.run()` silently aliases client state

**File:** `src/simulation/engine.py:143-148, 181-195`
**Severity:** MEDIUM
**Issue:** `SimulationEngine.run()` constructs `portfolios`, `nav_histories`, and `peak_navs` as dicts keyed by `c.client_id`. If `self.clients` contains two `ClientProfile` entries with the same `client_id`, the dict comprehensions silently overwrite the first client's `PortfolioState`, and the daily loop (`for client in self.clients:`) mutates the shared `PortfolioState` and appends twice per day to `nav_histories[client.client_id]`. Meanwhile, `total_init` sums `initial_capital` across all entries in `self.clients`, corrupting account isolation, `nav_histories` length, and `aggregate_return_pct`.
**Fix:**
```python
if len({c.client_id for c in self.clients}) != len(self.clients):
    raise ValueError("Duplicate client_id found in clients; client_ids must be unique.")
```

### WR-02: TEST-GAP-1 (OPEN) — `tests/test_simulation.py` & `tests/test_adversarial.py` missing `TC-08`, `TC-12` E2E, and `engine.py` unit assertions

**File:** `tests/test_simulation.py:18-49`, `tests/test_adversarial.py:63-112`
**Severity:** MEDIUM
**Issue:**
- `tests/test_simulation.py::test_full_50_client_504_day_simulation` now verifies `client_reports.csv` `initial_capital` parity and `audit.db`/`audit.jsonl` count equality (`TC-13`), but does not assert `aum_curve.csv` row count (`504`) or final-day `total_aum == summary["total_final_aum"]`, nor `round(float(reports_df["final_value"].sum()), 2) == summary["total_final_aum"]`.
- `tests/test_simulation.py` has no unit tests for `SimulationEngine.run()` `ValueError` guards (`clients=[]`, `rebalance_every_days=0`), or `compute_client_metrics` mathematical behavior (`ddof=1` `annualized_vol_pct`, target semi-deviation `sortino_ratio`, empty `nav_series=[]`).
- `tests/test_adversarial.py` still lacks `TC-08` assertions for `SELL > held` (no-shorting) and `min_cash_pct` floor enforcement, and `TC-12` end-to-end `SimulationEngine`/`Coordinator` execution with `NaN` prices verifying finite NAV via forward-fill.
**Fix:** Add targeted assertions to `test_full_50_client_504_day_simulation` and unit/integration tests for `compute_client_metrics`, `SimulationEngine.run()` guards, `TC-08`, and `TC-12`.

---

## Info

### IN-01: BUG-L17 (OPEN, partial) — `AuditLedger.query_events` lacks deterministic `rowid DESC` tiebreaker

**File:** `src/simulation/audit.py:126, 131`
**Severity:** LOW
**Issue:** `limit < 1` validation is now present (`src/simulation/audit.py:119-120`), but both SQL queries still use `ORDER BY sim_date DESC LIMIT ?` without `, rowid DESC`. When multiple events share the same `sim_date` (e.g., `DAILY_RESEARCH`, `RISK_VETO`, `ORDER_FILLED` on the same simulation day), SQLite returns same-day rows in unspecified order, and `tests/test_audit.py::test_query_events_filtering_ordering_and_limit` only inserts distinct `sim_date` values.
**Fix:** Change both queries in `query_events` to `ORDER BY sim_date DESC, rowid DESC LIMIT ?` and add a same-date ordering assertion in `tests/test_audit.py`.

### IN-02: NEW-L4 (OPEN) — `summary.json` serialized with `allow_nan=True`

**File:** `src/simulation/engine.py:245-247`
**Severity:** LOW
**Issue:** `(self.output_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")` uses Python's default `allow_nan=True`. If any client NAV or metric becomes `NaN`/`Inf`, `summary.json` will contain non-standard `NaN`/`Infinity` literals that fail strict JSON parsers (including `src/api/app.py` and browsers).
**Fix:** Pass `allow_nan=False` to `json.dumps(summary, indent=2, allow_nan=False)` so non-finite summary values fail loudly at write time.

### IN-03: NEW-L5 (OPEN) — `AuditLedger` lacks post-close state guard on `record`/`flush`/`query_events`

**File:** `src/simulation/audit.py:58-69, 118-121`
**Severity:** LOW
**Issue:** After `AuditLedger.close()` sets `self._closed = True` and closes `self._conn`, calling `record()`/`record_many()` silently buffers events until the 500-event auto-flush threshold, and `flush()`/`query_events()` raise raw `sqlite3.ProgrammingError: Cannot operate on a closed database`.
**Fix:** Guard `record()`, `record_many()`, `flush()`, and `query_events()` with `if self._closed: raise RuntimeError("AuditLedger is closed")`.

### IN-04: TEST-GAP-2 (OPEN) — `tests/test_audit.py` missing negative `limit` and `AuditLedger` context-manager coverage in `BUG-M8` tests

**File:** `tests/test_audit.py:107-108, 115, 158`
**Severity:** LOW
**Issue:** `test_query_events_filtering_ordering_and_limit` tests `limit=0` but not negative `limit` (e.g., `limit=-1`). Additionally, `test_no_duplicate_jsonl_on_open_failure_and_retry` and `test_no_partial_or_duplicate_jsonl_on_partial_write` instantiate `AuditLedger(tmp_path)` without a `try...finally` / `with` block, so an early assertion failure would leave the SQLite connection open until GC.
**Fix:** Parametrize `limit` validation with `(0, -1, -100)` and wrap `ledger` cleanup in `try...finally: ledger.close()`.

### IN-05: TEST-GAP-3 (OPEN) — Cross-phase `TEST_PLAN.md` gaps (`TC-05`, `TC-10`, `TC-18`) remain

**File:** `.planning/TEST_PLAN.md:17, 26, 42`
**Severity:** LOW
**Issue:** Outside Phase 3 modules, `.planning/TEST_PLAN.md` still has `GAP` status for `TC-05` (`generate_market_data(days <= 0)` and invalid `ClientProfile`/`ProposedOrder` bounds), `TC-10` (`GeminiClient` HTTP fallback & `ResearchAgent` cache clearing), and `TC-18` (`dashboard.html` self-containment & dynamic `num_clients` titles).
**Fix:** Add tests covering `TC-05`, `TC-10`, and `TC-18` in the respective test modules.

---

_Reviewed: 2026-12-05T19:48:30Z_
_Reviewer: the agent (gsd-code-reviewer)_
_Depth: deep_
