# GSD Test Case & Audit Plan

**Last Updated:** 2026-12-06
**Baseline:** `499c2a4` (`HEAD` on `main`) + working tree (`37 passed` in `.venv/bin/pytest -q`)
**Scope:** Phases 1–4 (`src/models.py`, `src/market/`, `src/agents/`, `src/simulation/`, `src/reporting/`, `src/api/`, `src/cli.py`, `Dockerfile`, `Makefile`, `requirements.txt`)

---

## 1. Phase-by-Phase Test Case Matrix

### Phase 1: Financial Foundation & Market Data (`DATA-01`, `DATA-02`, `DATA-03`)
| ID | Title | Target Module(s) | Verification Criteria | Existing Test Coverage |
|----|-------|------------------|-----------------------|------------------------|
| **TC-01** | Client Isolation & Diversity | `src/market/clients.py`, `src/models.py` | 50 unique clients (`C001`–`C050`), valid bounds, varied risk tiers, zero cross-client state leakage. | `tests/test_invariants.py::test_50_client_account_isolation` |
| **TC-02** | Zero Look-Ahead Bias & Date Normalization | `src/market/data_feed.py` | `history_as_of(date)` raises `LookAheadBiasError` for `date > current_date`, normalizes dates, rejects `lookback <= 0`, and never leaks future rows on `snapshot()` rewind. | `tests/test_invariants.py::test_zero_look_ahead_bias`, `tests/test_market_feed.py::test_history_as_of_normalizes_and_validates_dates`, `test_snapshot_rewind_does_not_leak_future_prices`, `test_history_as_of_rejects_non_positive_lookback` |
| **TC-03** | Empty / Malformed CSV Handling | `src/market/data_feed.py` | Empty CSV (0 rows) or missing `date` column raises explicit `ValueError`, never unhandled `IndexError`. | `tests/test_invariants.py::test_empty_market_data_raises_value_error` |
| **TC-04** | Custom Universe & Unseen Tickers | `src/market/universe.py` | `load_universe()` and `infer_universe_from_tickers()` handle custom out-of-sample tickers (`EQUITY`, `BOND`, `CASH_EQUIVALENT`), including empty `{}`. | `tests/test_adversarial.py::test_custom_universe_and_unseen_tickers` |
| **TC-05** | Generator & Schema Edge Cases | `src/market/generator.py`, `src/models.py` | `generate_market_data(days <= 0)` and invalid `ClientProfile` / `ProposedOrder` / `AssetMetadata` bounds (`NaN`, `Inf`, `sum(min) > 1.0`, `annual_vol < 0`) fail cleanly with `ValueError`/`ValidationError`. | **GAP** |

### Phase 2: Multi-Agent System & Compliance Gate (`AGENT-01`, `AGENT-02`, `COMP-01`, `EXEC-01`)
| ID | Title | Target Module(s) | Verification Criteria | Existing Test Coverage |
|----|-------|------------------|-----------------------|------------------------|
| **TC-06** | Restricted Sector & Ticker Blocking | `src/agents/compliance.py` | `ComplianceEngine` blocks `BUY` orders for restricted sectors and explicit `restricted_tickers`, and validates `client_id` match. | `tests/test_invariants.py::test_compliance_blocks_restricted_sector_and_ticker` |
| **TC-07** | Concentration & Asset-Class Ceilings | `src/agents/compliance.py`, `src/agents/portfolio.py` | `ComplianceEngine` blocks `BUY` orders exceeding `max_single_asset_pct`, `max_sector_pct`, `equity_bounds[1]`, or `bond_bounds[1]`. | `tests/test_invariants.py::test_compliance_blocks_concentration_and_equity_ceiling` |
| **TC-08** | No Shorting & Cash/Liquidity Floor | `src/agents/compliance.py`, `src/agents/execution.py` | Blocks `SELL` > held quantity, `BUY` > available cash, or `BUY` breaching `min_cash_pct` (including with forward-filled `valuation_prices`). | Partial (`tests/test_adversarial.py::test_insufficient_cash_buy_blocked`) |
| **TC-09** | Unbypassable Execution & Replay Guard | `src/agents/execution.py`, `src/agents/coordinator.py`, `src/agents/portfolio.py` | `ExecutionEngine` rejects unapproved `ComplianceResult`s and mismatched `order_id`/`client_id`; rejected orders do not mutate `target_weights`; receipt cash reconciles; `propose_rebalance` uses `valuation_prices`. | `tests/test_invariants.py::test_execution_refuses_unapproved_and_preserves_cash_invariant`, `test_rejected_orders_do_not_mutate_portfolio_targets`, `test_receipt_to_cash_reconciliation`, `test_propose_rebalance_uses_valuation_prices_on_missing_price_day` |
| **TC-10** | LLM Client Fallback & Regime Caching | `src/agents/llm_client.py`, `src/agents/research.py` | `GeminiClient` falls back cleanly on missing key, HTTP 429/500, or invalid JSON; uses `x-goog-api-key` header; `ResearchAgent` clears stale LLM cache on fallback. | **GAP** |
| **TC-11** | RiskAgent Veto Precedence | `src/agents/risk.py`, `src/agents/coordinator.py` | `-30%` flash crash triggers `RiskAgent.veto_risk_assets == True` and overrides `ResearchAgent` optimism. | `tests/test_adversarial.py::test_flash_crash_triggers_risk_veto` |

### Phase 3: Simulation, Audit Trail & Verification (`SIM-01`, `SIM-02`, `TEST-01`)
| ID | Title | Target Module(s) | Verification Criteria | Existing Test Coverage |
|----|-------|------------------|-----------------------|------------------------|
| **TC-12** | Missing / NaN Price Resilience | `src/models.py`, `src/agents/compliance.py`, `src/simulation/engine.py` | `NaN` or `<= 0` prices flag `missing_tickers`, prevent buys/sells on those tickers, and keep portfolio NAV finite via forward-fill across full simulation runs. | `tests/test_adversarial.py::test_missing_nan_market_data_handled_safely`, `test_compliance_ignores_non_finite_and_non_positive_valuation_prices`, `tests/test_invariants.py::test_nan_price_cannot_bypass_compliance_or_corrupt_execution` (E2E NaN run: **Partial**) |
| **TC-13** | 50-Client × 504-Day Full Run & Accounting Parity | `src/simulation/engine.py`, `src/simulation/audit.py` | Full simulation finishes `< 30s`, `executed_compliance_breaches == 0`, `client_reports.csv` `initial_capital` / `final_value` sum to `summary.json` / `aum_curve.csv`, duplicate `client_id` rejected, and `AuditLedger` SQLite + JSONL row counts match. | Partial (`tests/test_simulation.py::test_full_50_client_504_day_simulation`, `test_check_portfolio_invariants_rejects_non_finite`, `test_simulation_engine_preserves_empty_universe`, `test_compute_client_metrics_non_positive_final_value`) |
| **TC-14** | Out-of-Sample Randomized Market | `src/simulation/engine.py`, `src/market/generator.py` | Randomized seed/regime dataset runs with `0` compliance breaches and finite positive AUM. | `tests/test_adversarial.py::test_out_of_sample_randomized_market` |
| **TC-15** | AuditLedger Context-Manager & Atomic Dual-Write | `src/simulation/audit.py` | `AuditLedger` closes SQLite connection cleanly on exception via `__enter__`/`__exit__`, auto-flushes at 500, prevents duplicate/partial JSONL lines on I/O failure, and supports filtered `query_events`. | `tests/test_audit.py` (5 tests; negative `limit` test still **GAP**) |

### Phase 4: Packaging, FastAPI & Frontend (`OPS-01`)
| ID | Title | Target Module(s) | Verification Criteria | Existing Test Coverage |
|----|-------|------------------|-----------------------|------------------------|
| **TC-16** | FastAPI & Frontend Endpoints | `src/api/app.py`, `src/api/ui.html` | `/`, `/health`, `/summary`, `/aum-curve`, `/clients`, `/events`, `/clients/{id}/events`, and `/dashboard` return `200 OK` (and `404` when `output/` is absent, `500` on malformed JSON, `422` on invalid `limit`); SQLite opens read-only; Plotly CDN has SRI. | Partial (`tests/test_api.py` 4 tests; `/events?agent=...&event_type=...` & `NULL` `payload_json` still **GAP**) |
| **TC-17** | CLI Exit Code & Argument Validation | `src/cli.py` | CLI exits `0` on clean run, `1` if `executed_compliance_breaches > 0`, and `2` on `--days <= 0` or invalid arguments. | `tests/test_cli.py` (4 tests) |
| **TC-18** | Dashboard Self-Containment & Packaging | `src/reporting/dashboard.py`, `Dockerfile`, `Makefile` | `dashboard.html` embeds Plotly (`include_plotlyjs=True`) and uses dynamic `num_clients` titles; `Dockerfile` builds and `make run` completes `< 3 min`. | **GAP** |
| **TC-19** | UI Event Monitor Formatting & XSS Safety | `src/api/ui.html` | Event Monitor formats `AGENT_DECISION`, `COMPLIANCE_CHECK`, `ORDER_FILLED`, `ORDER_REJECTED`, `ORDER_FAILED`, and `RISK_VETO` payloads safely without XSS and filters all event types cleanly. | **GAP** |

---

## 2. Phased Audit Protocol

Each phase is audited independently by `gsd-code-reviewer` against the current codebase on `HEAD` + working tree:
1. **Phase 1 Audit:** `src/models.py`, `src/market/clients.py`, `src/market/data_feed.py`, `src/market/generator.py`, `src/market/universe.py` → [01-REVIEW.md](phases/01-financial-foundation/01-REVIEW.md)
2. **Phase 2 Audit:** `src/agents/llm_client.py`, `src/agents/compliance.py`, `src/agents/execution.py`, `src/agents/research.py`, `src/agents/risk.py`, `src/agents/portfolio.py`, `src/agents/coordinator.py` → [02-REVIEW.md](phases/02-multi-agent-compliance/02-REVIEW.md)
3. **Phase 3 Audit:** `src/simulation/engine.py`, `src/simulation/audit.py`, `tests/` → [03-REVIEW.md](phases/03-simulation-verification/03-REVIEW.md)
4. **Phase 4 Audit:** `src/api/app.py`, `src/api/ui.html`, `src/reporting/dashboard.py`, `src/cli.py`, `Dockerfile`, `.dockerignore`, `Makefile`, `requirements.txt`, `pyproject.toml` → [04-REVIEW.md](phases/04-packaging-docs/04-REVIEW.md)

All findings are consolidated in `.planning/BUG_AUDIT.md` with severity (`CRITICAL`, `HIGH`, `MEDIUM`, `LOW`) and verified status (`FIXED`, `OPEN`).
