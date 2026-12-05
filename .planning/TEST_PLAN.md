# GSD Test Case & Audit Plan

## 1. Phase-by-Phase Test Case Matrix

### Phase 1: Financial Foundation & Market Data (`DATA-01`, `DATA-02`, `DATA-03`)
- **TC-01 (Client Isolation & Diversity):** Verify 50 unique clients (`C001`–`C050`), valid bounds, varied risk tiers, and zero cross-client state leakage.
- **TC-02 (Zero Look-Ahead Bias):** `MarketDataFeed.history_as_of(date)` raises `LookAheadBiasError` for any `date > current_date` and never leaks future rows.
- **TC-03 (Edge Case — Empty / Malformed CSV):** Empty CSV (0 rows) or missing `date` column raises explicit `ValueError`, never unhandled `IndexError`.
- **TC-04 (Custom Universe & Unseen Tickers):** `load_universe()` and `infer_universe_from_tickers()` handle custom out-of-sample tickers (`EQUITY`, `BOND`, `CASH_EQUIVALENT`).

### Phase 2: Multi-Agent System & Compliance Gate (`AGENT-01`, `AGENT-02`, `COMP-01`, `EXEC-01`)
- **TC-05 (Restricted Sector & Ticker Blocking):** `ComplianceEngine` blocks `BUY` orders for restricted sectors (`tobacco`, `alcohol`, `weapons`, `gambling`, `fossil_fuels`) and explicit `restricted_tickers`.
- **TC-06 (Concentration & Asset-Class Ceilings):** `ComplianceEngine` blocks `BUY` orders exceeding `max_single_asset_pct`, `max_sector_pct`, `equity_bounds[1]`, or `bond_bounds[1]`.
- **TC-07 (No Shorting & Cash/Liquidity Floor):** `ComplianceEngine` blocks `SELL` > held quantity, `BUY` > available cash, or `BUY` breaching `min_cash_pct`.
- **TC-08 (Unbypassable Execution & Replay Guard):** `ExecutionEngine` rejects unapproved `ComplianceResult`s and mismatched `order_id` / `client_id` replays, preserving `cash >= 0` and `holdings >= 0`.
- **TC-09 (LLM Client Fallback & Regime Caching):** `GeminiClient` falls back cleanly on missing key, HTTP 429/500, or invalid JSON; `ResearchAgent` clears stale LLM cache on fallback.
- **TC-10 (RiskAgent Veto Precedence):** `-30%` flash crash triggers `RiskAgent.veto_risk_assets == True` and overrides `ResearchAgent` optimism.

### Phase 3: Simulation, Audit Trail & Verification (`SIM-01`, `SIM-02`, `TEST-01`)
- **TC-11 (Missing / NaN Price Resilience):** `NaN` or `<= 0` prices flag `missing_tickers`, prevent buys/sells on those tickers, and keep portfolio NAV finite.
- **TC-12 (50-Client × 504-Day Full Run & Accounting Parity):** Full simulation finishes `< 30s`, `executed_compliance_breaches == 0`, `client_reports.csv` `initial_capital` sums to `summary.json` `total_initial_aum`, and `AuditLedger` SQLite + JSONL row counts match.
- **TC-13 (Out-of-Sample Randomized Market):** Randomized seed/regime dataset runs with `0` compliance breaches and finite positive AUM.

### Phase 4: Packaging, FastAPI & Frontend (`OPS-01`)
- **TC-14 (FastAPI & Frontend Endpoints):** `/`, `/health`, `/summary`, `/aum-curve`, `/clients`, `/events`, `/clients/{id}/events`, and `/dashboard` return `200 OK` with valid schemas (and `404` when `output/` is absent).
- **TC-15 (CLI Exit Code on Breach / Missing Args):** CLI exits `0` on clean run and `1` if `executed_compliance_breaches > 0`.
