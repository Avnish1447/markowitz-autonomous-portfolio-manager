---
phase: 03-simulation-verification
verified: 2026-12-05T11:20:00Z
status: gaps_found
score: 4/6 must-haves verified
covered_files:
  - "src/cli.py"
  - "src/reporting/dashboard.py"
  - "src/simulation/audit.py"
  - "src/simulation/engine.py"
  - "tests/test_adversarial.py"
  - "tests/test_invariants.py"
  - "tests/test_simulation.py"
covered_digest: "v4:sha256:7a4ba673b043f275381564602326b5a750f8dd0a8fb6724becda7c8c0018dd0c"
behavior_unverified: 0
overrides_applied: 0
gaps:
  - truth: "Full 50-client x 504-day simulation completes in <30s offline with 0 compliance breaches (ROADMAP SC 1)"
    status: partial
    reason: "0 compliance breaches is verified, but observed runtime in output/summary.json is 35.093s (and pytest suite runtime is 36.92s), exceeding the <30s ROADMAP target."
    artifacts:
      - path: "src/simulation/engine.py"
        issue: "SimulationEngine.run() completes in 35.093s (> 30s)"
      - path: "tests/test_simulation.py"
        issue: "Assertion relaxed to elapsed_seconds < 60.0 instead of < 30.0"
    missing:
      - "Optimize SimulationEngine / PortfolioAgent (e.g., scipy SLSQP calls or per-day overhead) to complete under 30s, or update ROADMAP.md target if 35s is accepted."
  - truth: "output/client_reports.csv and output/summary.json are numerically consistent"
    status: failed
    reason: "compute_client_metrics() uses arr[0] (day-0 post-trade EOD NAV) as initial_capital in client_reports.csv (sum = 114,165,520.75), which differs by 134,479.25 from summary.json total_initial_aum (114,300,000.0)."
    artifacts:
      - path: "src/simulation/engine.py"
        issue: "Line 39 uses arr[0] instead of client.initial_capital for init_val, total_return, cagr, and initial_capital output"
    missing:
      - "Use client.initial_capital as init_val (or prepend client.initial_capital to nav_series) in compute_client_metrics() so client_reports.csv initial_capital, total_return_pct, and cagr_pct reflect true initial capital."
---

# Phase 3: Simulation, Audit Trail & Verification Report

**Phase Goal:** Run the 50-client x 504-day simulation, persist the immutable audit ledger, generate the interactive Plotly dashboard, and prove all invariants via `pytest`.
**Verified:** 2026-12-05T11:20:00Z
**Status:** gaps_found
**Re-verification:** No — initial verification

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
| --- | --- | --- | --- |
| 1 | `SimulationEngine` computes total return, CAGR, annualized vol, Sharpe, Sortino, Max Drawdown, VaR(95%), and enforces 0 compliance breaches | ✓ VERIFIED | `compute_client_metrics` in `src/simulation/engine.py` (L33-73) computes all 7 metrics; `_check_portfolio_invariants` (L107-128) + `summary.json` confirm `executed_compliance_breaches: 0`. |
| 2 | `AuditLedger` writes both `audit.jsonl` and `audit.db` (SQLite) with indexed events for daily research, risk veto, compliance block, and execution fill | ✓ VERIFIED | `src/simulation/audit.py` creates `events` table + `idx_events_client_date` index on `(client_id, sim_date)`. `output/audit.jsonl` (16,077 lines) matches `output/audit.db` (16,077 rows: 13,767 `ORDER_FILLED`, 1,056 `RISK_VETO`, 750 `ORDER_BLOCKED`, 504 `DAILY_RESEARCH`). |
| 3 | `output/dashboard.html`, `summary.json`, `client_reports.csv`, `aum_curve.csv`, `audit.jsonl`, `audit.db` exist | ✓ VERIFIED | All 6 files exist in `output/` and are non-empty (`dashboard.html` 24,638 B with Plotly CDN; `aum_curve.csv` 504 rows; `client_reports.csv` 50 rows). |
| 4 | All 10 unit, invariant, and adversarial stress tests pass via `.venv/bin/pytest -v` | ✓ VERIFIED | Executed `.venv/bin/pytest -v`: `10 passed, 6 warnings in 36.92s`. |
| 5 | Full 50-client x 504-day simulation completes in `<30s` offline with 0 compliance breaches (ROADMAP SC 1) | ✗ FAILED | `0` breaches verified, but `output/summary.json` records `elapsed_seconds: 35.093` (> 30s) and `test_simulation.py` asserts `< 60.0`. |
| 6 | Output artifacts (`client_reports.csv` and `summary.json`) are internally consistent | ✗ FAILED | `client_reports.csv` `initial_capital` sums to `114,165,520.75` (day-0 post-trade EOD NAV `arr[0]`), whereas `summary.json` `total_initial_aum` is `114,300,000.0` (diff `134,479.25`). `total_final_aum` (`134,042,525.66`), `avg_sharpe_ratio` (`0.182`), and `avg_max_drawdown_pct` (`8.93`) match. |

**Score:** 4/6 must-haves verified

### Required Artifacts

| Artifact | Expected | Status | Details |
| --- | --- | --- | --- |
| `src/simulation/engine.py` | Simulation loop, metrics, invariant checks | ⚠️ PARTIAL | Substantive & wired; `compute_client_metrics` uses `arr[0]` instead of `client.initial_capital`, runtime `35.093s` > `30s` target |
| `src/simulation/audit.py` | Dual SQLite + JSONL audit ledger | ✓ VERIFIED | Indexed SQLite `events` table + JSONL append/flush |
| `src/reporting/dashboard.py` | Interactive Plotly HTML dashboard | ✓ VERIFIED | Generates 2x2 subplot `output/dashboard.html` |
| `src/cli.py` | One-command CLI entrypoint | ✓ VERIFIED | Wires data loading, `SimulationEngine`, `generate_dashboard`, and breach exit code |
| `tests/test_invariants.py` | Core invariant tests (5 tests) | ✓ VERIFIED | All 5 pass |
| `tests/test_adversarial.py` | Adversarial stress tests (4 tests) | ✓ VERIFIED | All 4 pass |
| `tests/test_simulation.py` | End-to-end 50x504 simulation test (1 test) | ✓ VERIFIED | Passes (with `< 60.0`s threshold) |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
| --- | --- | --- | --- |
| Full pytest suite | `.venv/bin/pytest -v` | `10 passed, 6 warnings in 36.92s` | ✓ PASS |
| Output artifact consistency | Python inspection of `output/*` | `audit.jsonl` (16,077) == `audit.db` (16,077); `aum_curve.csv` (504 rows) final AUM matches `summary.json`; `client_reports.csv` `initial_capital` sum mismatches `summary.json` by `134,479.25` | ✗ FAIL |

### Anti-Patterns Found

None (`TBD`, `FIXME`, `XXX`, `TODO`, `HACK`, `PLACEHOLDER` scan across `src/simulation/`, `src/reporting/`, `src/cli.py`, `tests/` returned 0 matches).

### Gaps Summary

1. **Performance Target (`<30s`):** `SimulationEngine.run()` took `35.093s` in `output/summary.json`, exceeding ROADMAP.md Phase 3 Success Criterion 1 (`<30s` offline).
2. **`initial_capital` Consistency:** `compute_client_metrics()` in `src/simulation/engine.py` (line 39) sets `init_val = float(arr[0])` (day-0 EOD NAV after day-0 trades/fees) instead of `client.initial_capital`, causing `client_reports.csv` `initial_capital` sum (`114,165,520.75`) to diverge from `summary.json` `total_initial_aum` (`114,300,000.0`).

---

_Verified: 2026-12-05T11:20:00Z_
_Verifier: the agent (gsd-verifier)_
