---
phase: 04-packaging-docs
reviewed: 2026-12-06T01:30:00Z
depth: standard
files_reviewed: 11
files_reviewed_list:
  - src/api/app.py
  - src/api/ui.html
  - src/reporting/dashboard.py
  - src/cli.py
  - Dockerfile
  - .dockerignore
  - Makefile
  - requirements.txt
  - pyproject.toml
  - tests/test_api.py
  - tests/test_cli.py
findings:
  critical: 0
  warning: 2
  info: 5
  total: 7
  necessity: 0
status: issues_found
---

# Phase 4: Code Review Report

**Reviewed:** 2026-12-06T01:30:00Z
**Depth:** standard
**Files Reviewed:** 11
**Status:** issues_found

## Summary

Audited all Phase 4 packaging, FastAPI, frontend, reporting, CLI, and test files on the current working tree (including commit `499c2a4` and uncommitted changes in `src/api/app.py`, `src/api/ui.html`, and `src/cli.py`), and verified all 13 Phase 4 findings from `.planning/BUG_AUDIT.md`.

- **Verified FIXED (9):** `BUG-H7`, `BUG-H8`, `BUG-M11`, `BUG-M13` (uncommitted/commit `499c2a4` added SHA-384 SRI + `crossorigin="anonymous"` in `ui.html:10`), `BUG-M14`, `BUG-M15`, `BUG-M16` (uncommitted `src/cli.py:27-29` validates `args.days < 1`), `BUG-L6`, `BUG-L7`.
- **Still OPEN (4):** `BUG-M12` (partially fixed: uncommitted `src/api/app.py` catches `json.JSONDecodeError`, but `TypeError` on SQLite `NULL` `payload_json` remains unhandled), `BUG-L8`, `BUG-L9`, `BUG-L10`.
- **New Findings (2):** `BUG-L19` (commit `499c2a4` added `ORDER_FAILED` formatting and `<div class="payload">` in `ui.html`, but omitted `ORDER_FAILED` from `#event-type-filter`/`.pill.ORDER_FAILED` and left CSS selector as `pre.payload`), `BUG-L20` (`app.py:107, 125` lacks `rowid DESC` tiebreaker in `ORDER BY sim_date DESC`).
- **Test Gaps:** `TC-17` (`tests/test_cli.py`) and most of `TC-16` (`404`, `limit` bounds, malformed JSON `500`, SRI) are now covered; remaining gaps are `/events?agent=...&event_type=...` filtering (`TC-16`) and `dashboard.html` inline Plotly/`num_clients` assertions (`TC-18`).
- **Test Run:** `.venv/bin/pytest tests/test_api.py tests/test_cli.py -v` — 9 passed.

---

## Narrative Findings (AI reviewer)

## Warnings

### WR-01 (BUG-M12): `_parse_json` does not catch `TypeError` for `NULL` SQLite `payload_json`
**File:** `src/api/app.py:26-41, 111, 129`
**Severity:** MEDIUM (`OPEN` — partial fix: CSV `NaN`/`Inf` sanitized and `json.JSONDecodeError` handled in uncommitted `app.py`)
**Issue:** `_parse_json(raw: str, source: str)` only catches `json.JSONDecodeError`. If `payload_json` in SQLite `audit.db` is `NULL` (`None`), `json.loads(None)` raises an unhandled `TypeError` instead of a clean `HTTPException(status_code=500, ...)`.
**Fix:**
```python
def _parse_json(raw: str | None, source: str) -> Any:
    if raw is None:
        raise HTTPException(status_code=500, detail=f"Missing JSON in {source}.")
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError) as exc:
        raise HTTPException(status_code=500, detail=f"Malformed JSON in {source}.") from exc
```

### WR-02 (Test Gaps): Remaining Phase 4 coverage gaps for `TC-16` and `TC-18`
**File:** `tests/test_api.py:45-57`, `tests/test_simulation.py:25-39`
**Severity:** MEDIUM (`OPEN` — test gap)
**Issue:**
- `TC-16` (Partial): `tests/test_api.py` does not test `/events?agent=...&event_type=...` query filtering.
- `TC-18` (GAP): No automated test asserts that `dashboard.html` embeds Plotly inline (`include_plotlyjs=True`, no `cdn.plot.ly` script reference) and renders dynamic `num_clients` titles.
**Fix:** Add assertions in `tests/test_api.py` for `/events?agent=ResearchAgent&event_type=DAILY_RESEARCH`, and assert `"cdn.plot.ly" not in dash.read_text()` and `f"{summary['num_clients']} Accounts"` in `tests/test_simulation.py` or `tests/test_api.py`.

## Info

### IN-01 (BUG-L8): Floating `python:3.12-slim` base image and dev packages in `requirements.txt`
**File:** `Dockerfile:1`, `requirements.txt:9-10`
**Severity:** LOW (`OPEN`)
**Issue:** `Dockerfile:1` uses floating `python:3.12-slim` rather than a patch-pinned or digest-pinned image, and `requirements.txt:9-10` includes `pytest==8.3.4` and `pytest-cov==6.0.0` (used by `Dockerfile:22` `CMD` running `pytest -q`).
**Fix:** Pin the base image to an explicit patch/digest (e.g., `python:3.12.8-slim`) and split dev dependencies into `requirements-dev.txt` or `pip install .[dev]`.

### IN-02 (BUG-L9): Null numeric formatting and unguarded `Plotly.Plots.resize()` in `ui.html`
**File:** `src/api/ui.html:666-668, 743-746, 875-879`
**Severity:** LOW (`OPEN`)
**Issue:** Since `/clients` sanitizes `NaN`/`Inf` to `null`, `fmtINR(null)` renders `"₹0"` and `${escapeHtml(c.total_return_pct)}%` renders `"null%"`. Additionally, switching back to the Overview tab when `init()` failed calls `Plotly.Plots.resize("chart-aum")` on an unplotted element.
**Fix:** Guard `n == null || !Number.isFinite(Number(n))` in `fmtINR` and table cell formatters to render `"—"`; track a `chartsReady` boolean before calling `Plotly.Plots.resize(...)`.

### IN-03 (BUG-L10): Hardcoded "50" client counts in static `ui.html` headings
**File:** `src/api/ui.html:512, 524, 550, 556`
**Severity:** LOW (`OPEN`)
**Issue:** Static markup in `ui.html` hardcodes `"50 Accounts · 2-Year Horizon"`, `"50 Client Accounts"`, `"50 Clients · 504 Trading Days"`, and `"Risk-Return Profile Across 50 Accounts"` instead of updating from `/summary` (`summary.num_clients`, `summary.num_trading_days`).
**Fix:** Assign IDs to those elements and populate them in `init()` from `summary.num_clients` and `summary.num_trading_days`.

### IN-04 (BUG-L19): Missing `ORDER_FAILED` filter/pill style and stale `pre.payload` CSS selector in `ui.html`
**File:** `src/api/ui.html:439-467, 627-633, 923, 959`
**Severity:** LOW (`OPEN` — new finding from commit `499c2a4`)
**Issue:** Commit `499c2a4` added `ORDER_FAILED` payload formatting (`ui.html:711-716`) and changed `<pre class="payload">` to `<div class="payload">` (`ui.html:923, 959`), but:
1. `<select id="event-type-filter">` (`ui.html:627-633`) omits `<option value="ORDER_FAILED">ORDER_FAILED</option>`.
2. `.pill.ORDER_FAILED` CSS style is missing (`ui.html:439-458`), leaving failed-order badges unstyled.
3. The CSS rule at `ui.html:460` still targets `pre.payload` instead of `.payload`, dropping `font-size`, `line-height`, `color`, and `word-break` styling on `<div class="payload">`.
**Fix:** Add `.pill.ORDER_FAILED`, change `pre.payload` to `.payload` (removing `white-space: pre-wrap` or keeping it only for fallback JSON), and add `<option value="ORDER_FAILED">ORDER_FAILED</option>` to `#event-type-filter`.

### IN-05 (BUG-L20): Missing `rowid DESC` tiebreaker in `app.py` SQLite event queries
**File:** `src/api/app.py:107, 125`
**Severity:** LOW (`OPEN` — new finding)
**Issue:** `/events` and `/clients/{client_id}/events` order by `ORDER BY sim_date DESC LIMIT ?` without a secondary `rowid DESC` tiebreaker, so same-day events have nondeterministic order.
**Fix:** Change `ORDER BY sim_date DESC` to `ORDER BY sim_date DESC, rowid DESC` at `src/api/app.py:107` and `src/api/app.py:125`.

---

## BUG_AUDIT.md Phase 4 Verification Table

| ID | Severity | File & Lines | Description | Status |
|----|----------|--------------|-------------|--------|
| **BUG-H7** | HIGH | `src/api/ui.html:863-897` | DOM-based XSS via inline `onclick` | **FIXED** |
| **BUG-H8** | HIGH | `src/api/app.py:104-111, 122-129` | SQLite connection leak & RW mode | **FIXED** |
| **BUG-M11** | MEDIUM | `src/api/app.py:86, 117` | Unbounded `limit` query parameter | **FIXED** |
| **BUG-M12** | MEDIUM | `src/api/app.py:26-41, 61, 69, 78, 111, 129` | CSV `NaN`/`Inf` & `JSONDecodeError` fixed; `TypeError` on `NULL` `payload_json` open | **OPEN** (partial) |
| **BUG-M13** | MEDIUM | `src/api/ui.html:10`, `src/reporting/dashboard.py:99` | `dashboard.py` inline Plotly + `ui.html` SHA-384 SRI & `crossorigin` | **FIXED** |
| **BUG-M14** | MEDIUM | `Dockerfile:16-20`, `.dockerignore` | Non-root `appuser` & `.dockerignore` | **FIXED** |
| **BUG-M15** | MEDIUM | `Makefile:15-18, 24` | `make serve` `127.0.0.1` bind & quoted `$$(pwd)` | **FIXED** |
| **BUG-M16** | MEDIUM | `src/cli.py:27-29` | `--days < 1` validation (`exit 2`) | **FIXED** |
| **BUG-L6** | LOW | `src/api/ui.html:850-854` | Case-insensitive client ID search | **FIXED** |
| **BUG-L7** | LOW | `src/reporting/dashboard.py:17, 22, 24, 87` | Dynamic `num_clients` in dashboard titles | **FIXED** |
| **BUG-L8** | LOW | `Dockerfile:1`, `requirements.txt:9-10` | Floating `python:3.12-slim` tag & dev deps in `requirements.txt` | **OPEN** |
| **BUG-L9** | LOW | `src/api/ui.html:666-668, 743-746, 875-879` | Null numeric formatting & unguarded `Plotly.Plots.resize()` | **OPEN** |
| **BUG-L10** | LOW | `src/api/ui.html:512, 524, 550, 556` | Hardcoded "50" client counts in static `ui.html` labels | **OPEN** |
| **BUG-L19** | LOW | `src/api/ui.html:439-467, 627-633, 923, 959` | Missing `ORDER_FAILED` filter/pill style & stale `pre.payload` CSS selector (`499c2a4`) | **OPEN** |
| **BUG-L20** | LOW | `src/api/app.py:107, 125` | Missing `rowid DESC` tiebreaker in `ORDER BY sim_date DESC` | **OPEN** |

---

_Reviewed: 2026-12-06T01:30:00Z_
_Reviewer: the agent (gsd-code-reviewer)_
_Depth: standard_
