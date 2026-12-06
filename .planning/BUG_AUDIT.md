# Full-Project Bug & Security Audit (GSD Phases 1–4)

**Audit Date:** 2026-12-06
**Baseline:** `499c2a4` (`HEAD` on `main`) + working tree (`37 passed` in `.venv/bin/pytest -q`)
**Auditors:** 4 parallel `gsd-code-reviewer` subagents (Phases 1–4)
**Phase Reports:**
- Phase 1: [01-REVIEW.md](phases/01-financial-foundation/01-REVIEW.md)
- Phase 2: [02-REVIEW.md](phases/02-multi-agent-compliance/02-REVIEW.md)
- Phase 3: [03-REVIEW.md](phases/03-simulation-verification/03-REVIEW.md)
- Phase 4: [04-REVIEW.md](phases/04-packaging-docs/04-REVIEW.md)

**Summary:** **57 total findings** (**34 FIXED**, **23 OPEN**)
- **CRITICAL:** 0
- **HIGH:** 10 (**10 FIXED**, 0 OPEN)
- **MEDIUM:** 21 (**19 FIXED**, **2 OPEN**)
- **LOW:** 26 (**5 FIXED**, **21 OPEN**)

---

## CRITICAL Severity
*(None found)*

---

## HIGH Severity (10 total: 10 FIXED, 0 OPEN)

| ID | Phase | File & Lines | Finding | Status |
|----|-------|--------------|---------|--------|
| **BUG-H1** | 1–2 | `src/models.py:82-102, 166`, `src/agents/risk.py:34, 56`, `src/agents/compliance.py:49, 76, 125, 154` | Missing-price held tickers were omitted from `snapshot.prices`, causing `holdings_value` to value them at `0.0` (phantom NAV drop + false Risk veto + `min_cash_pct` floor bypass). | **FIXED** (`valuation_prices` forward-fill) |
| **BUG-H2** | 2 | `src/agents/llm_client.py:38-42` | `GeminiClient` sent `GEMINI_API_KEY` in URL query string (`?key=...`) instead of `x-goog-api-key` header, risking secret exposure in logs/traces. | **FIXED** (`x-goog-api-key` header) |
| **BUG-H3** | 1 | `src/market/data_feed.py:22-23` | Empty DataFrame (0 rows) initialized without error and raised unhandled `IndexError` on `current_date` / `snapshot(0)`. | **FIXED** (`ValueError` on empty df) |
| **BUG-H4** | 2 | `src/agents/portfolio.py:127-157` | Post-SLSQP upward rescaling (`s < investable`) could push weights above `max_single_asset_pct`/`max_sector_pct`/`eq_max`; fallback ignored `max_sector_pct`. | **FIXED** (downward-only rescale + sector-capped fallback) |
| **BUG-H5** | 2 | `src/agents/portfolio.py:159-273`, `src/agents/coordinator.py:148-152` | `propose_orders` ignored fee/slippage budget & skipped sells, and mutated `target_weights`/`last_rebalance_date` before Compliance/Execution. | **FIXED** (`propose_rebalance` + fee-aware sizing + Coordinator commit) |
| **BUG-H6** | 2 | `src/agents/compliance.py:64-74, 156, 178, 192, 202` | Missing `order.client_id == client.client_id == portfolio.client_id` check and unguarded `self.universe[t]` lookup on held tickers. | **FIXED** (`client_id` match + `t in self.universe` guard + `math.isfinite`) |
| **BUG-H7** | 4 | `src/api/ui.html:863-897` | DOM-based XSS risk: `escapeHtml(c.client_id)` inside inline `onclick="selectClient('${cid}')"` decoded by HTML parser before JS execution. | **FIXED** (delegated event listener + `data-client-id`) |
| **BUG-H8** | 4 | `src/api/app.py:104-111, 122-129` | SQLite connections in `/events` and `/clients/{id}/events` leaked on exception and opened in read-write mode instead of read-only URI mode. | **FIXED** (`contextlib.closing` + `mode=ro`) |
| **BUG-H9** | 3 | `src/simulation/engine.py:158`, `src/simulation/audit.py:28-56, 109-116` | `AuditLedger` lacked context-manager (`try...finally`) cleanup, leaking SQLite connections and dropping buffered events on exception. | **FIXED** (`__enter__`/`__exit__` + `try...finally`) |
| **BUG-H10** | 2 | `src/agents/portfolio.py:170-175, 209-212, 255` | `propose_rebalance` used `snapshot.prices` instead of `valuation_prices` for `total_val`, `current_w`, and `post_sell_total`, causing phantom NAV drop and mis-sized trades on missing-price days. | **FIXED** (`valuation_prices` + `tests/test_invariants.py`) |

---

## MEDIUM Severity (21 total: 19 FIXED, 2 OPEN)

| ID | Phase | File & Lines | Finding | Status |
|----|-------|--------------|---------|--------|
| **BUG-M1** | 1 | `src/market/data_feed.py:135-156` | `_detect_regime` averaged raw prices instead of per-ticker returns, overweighting high-priced stocks and propagating `NaN`. | **FIXED** (per-ticker 20d returns) |
| **BUG-M2** | 1 | `src/market/data_feed.py:25-26, 30-31, 58-79, 106` | Raw string date sorting/comparison and unguarded `float(val)`/`inf` parsing in `history_as_of(date)`. | **FIXED** (`pd.to_datetime` normalization + `tests/test_market_feed.py`) |
| **BUG-M3** | 2 | `src/agents/research.py:38-52` | Non-positive historical prices could cause `ZeroDivisionError`/`inf`/`nan` in momentum & `pct_change()`. | **FIXED** |
| **BUG-M4** | 2 | `src/agents/research.py:86-90` | `ResearchReport.source` reported `"deterministic"` when reusing `_cached_llm_summary`. | **FIXED** |
| **BUG-M5** | 2 | `src/agents/risk.py:46-53` | `RiskAgent` ex-ante vol assumed 100% correlation (`sum(w*v)`) while `PortfolioAgent` assumed 0% (`sum((w*v)^2)`). | **FIXED** |
| **BUG-M6** | 2 | `src/agents/execution.py:80, 103, 122-126, 150-158` | Unrounded `PortfolioState` updates vs rounded `ExecutionReceipt` values caused multi-day reconciliation drift. | **FIXED** |
| **BUG-M7** | 2 | `src/agents/coordinator.py:136-146` | `ExecutionStatus.FAILED` emitted no `ORDER_FAILED` `AuditEvent`. | **FIXED** |
| **BUG-M8** | 3 | `src/simulation/audit.py:68-107` | Non-atomic dual-write (`_conn.commit()` before `audit.jsonl` append; `_buffer.clear()` at end) risked duplicate JSONL lines on I/O failure. | **FIXED** (`_jsonl_pending` + truncate rollback + `tests/test_audit.py`) |
| **BUG-M9** | 3 | `src/simulation/engine.py:51, 57-59` | Sortino used `std(excess[excess < 0])` instead of target semi-deviation over all `n_days`; `ann_vol` used `ddof=0` instead of `ddof=1`. | **FIXED** |
| **BUG-M10** | 3 | `src/simulation/engine.py:136-139` | Missing guards for empty `clients` or `rebalance_every_days < 1` (`ZeroDivisionError`/`KeyError`). | **FIXED** |
| **BUG-M11** | 4 | `src/api/app.py:86, 117` | Unbounded `limit` query parameter (`limit=-1` dumped entire SQLite table). | **FIXED** (`Query(..., ge=1, le=1000)`) |
| **BUG-M12** | 4 | `src/api/app.py:26-41, 61, 69, 78, 111, 129` | CSV `NaN`/`Inf` & `json.JSONDecodeError` fixed, but `_parse_json` still catches only `json.JSONDecodeError` and raises unhandled `TypeError` (500) if SQLite `payload_json` is `NULL`. | **OPEN** (partial) |
| **BUG-M13** | 4 | `src/api/ui.html:10`, `src/reporting/dashboard.py:99` | `dashboard.py` uses `include_plotlyjs=True`; `ui.html` Plotly CDN `<script>` lacked SRI `integrity`. | **FIXED** (SHA-384 `integrity` + `crossorigin="anonymous"` + `tests/test_api.py`) |
| **BUG-M14** | 4 | `Dockerfile:16-20`, `.dockerignore` | Container ran as `root` and lacked `.dockerignore`. | **FIXED** (non-root `appuser` + `.dockerignore`) |
| **BUG-M15** | 4 | `Makefile:15-18, 24` | `make serve` bound `0.0.0.0` by default; `$(pwd)` unquoted in `docker-run`. | **FIXED** (`127.0.0.1` + quoted `$$(pwd)`) |
| **BUG-M16** | 4 | `src/cli.py:27-29` | `--days <= 0` not validated before `generate_market_data` (caused `IndexError`). | **FIXED** (`args.days < 1` validation + `tests/test_cli.py`) |
| **BUG-M17** | 1 | `src/market/data_feed.py:33-34, 81-98, 113-115` | Mutable `_last_known_prices` cache leaked future prices into `valuation_prices` if `snapshot(idx)` was called out-of-order / after rewinding cursor. | **FIXED** (`_rebuild_last_known_prices` on rewind + `tests/test_market_feed.py`) |
| **BUG-M18** | 1 | `src/market/data_feed.py:60-61` | `history_as_of(..., lookback <= 0)` returned all rows for `lookback=0` (`iloc[-0:]`) or dropped leading rows for `lookback < 0`. | **FIXED** (`ValueError` on `lookback <= 0` + `tests/test_market_feed.py`) |
| **BUG-M19** | 2 | `src/agents/compliance.py:153-157, 175-208` | `sector_val`, `eq_val`, and `bd_val` loops omitted `math.isfinite(val_prices[t]) and val_prices[t] > 0` guard present in `post_total`. | **FIXED** (`valid_holdings` filter + `tests/test_adversarial.py`) |
| **BUG-M20** | 3 | `src/simulation/engine.py:116-122` | `_check_portfolio_invariants` lacked `math.isfinite()` checks on `portfolio.cash` and `qty`. | **FIXED** (`math.isfinite` checks + `tests/test_simulation.py`) |
| **BUG-M21** | 3 | `src/simulation/engine.py:143-148, 181-195` | Duplicate `client_id` in `SimulationEngine.run()` silently aliases `PortfolioState`, `nav_histories`, and `peak_navs` across clients. | **OPEN** |

---

## LOW Severity (26 total: 5 FIXED, 21 OPEN)

| ID | Phase | File & Lines | Finding | Status |
|----|-------|--------------|---------|--------|
| **BUG-L1** | 2 | `src/agents/llm_client.py:57-62` | Empty `candidates`/`parts` raised `IndexError`; empty text didn't increment `failures`. | **FIXED** |
| **BUG-L2** | 1 | `src/market/universe.py:188` | `base_universe or get_universe_map()` treats explicit `{}` as falsy. | **OPEN** |
| **BUG-L3** | 1 | `src/models.py:50-73, 77, 105-115` | Missing cross-field sum check (`equity_bounds[0] + bond_bounds[0] + min_cash_pct <= 1.0`) on `ClientProfile` and `allow_inf_nan=False` on float fields (`ProposedOrder`, `ClientProfile`, `PortfolioState.cash`). | **OPEN** |
| **BUG-L4** | 1 | `src/market/generator.py:13-27, 48-50` | `generate_market_data(days <= 0)` raises unhandled `IndexError` / `ValueError`. | **OPEN** |
| **BUG-L5** | 1 | `src/market/universe.py:176-180`, `src/market/clients.py:110-112` | `load_universe`/`load_clients` do not validate `isinstance(raw, list)`. | **OPEN** |
| **BUG-L6** | 4 | `src/api/ui.html:850-854` | `c.client_id.includes(q)` was case-sensitive against uppercase `q`. | **FIXED** |
| **BUG-L7** | 4 | `src/reporting/dashboard.py:17, 22, 24, 87` | Hardcoded "50" clients in titles instead of `summary['num_clients']`. | **FIXED** |
| **BUG-L8** | 4 | `Dockerfile:1`, `requirements.txt:9-10` | Floating `python:3.12-slim` tag; dev test packages (`pytest`, `pytest-cov`) included in `requirements.txt`. | **OPEN** |
| **BUG-L9** | 4 | `src/api/ui.html:666-668, 743-746, 875-879` | `fmtINR(null)` renders `₹0`, `null` metrics render `null%`/`null`, and `Plotly.Plots.resize()` is unguarded when `init()` fails. | **OPEN** |
| **BUG-L10** | 4 | `src/api/ui.html:512, 524, 550, 556` | Static HTML headings/tabs still hardcode `50` clients / `504` trading days. | **OPEN** |
| **BUG-L11** | 1 | `src/models.py:67-72` | `ClientProfile.check_bounds` allows `(nan, nan)` because `NaN` comparisons evaluate to `False`. | **OPEN** |
| **BUG-L12** | 1 | `src/market/data_feed.py:25-26` | `MarketDataFeed.__init__` silently converts `NaT`/missing dates into `NaN` floats in `self._dates`. | **OPEN** |
| **BUG-L13** | 2 | `src/agents/llm_client.py:23` | `GeminiClient.__init__` does not `.strip()` explicitly passed `api_key`. | **OPEN** |
| **BUG-L14** | 2 | `src/agents/research.py:76-90` | Empty or `None` `market_summary` from LLM is converted to `"None"` or sets `source="gemini"` while falling back to deterministic text. | **OPEN** |
| **BUG-L15** | 2 | `src/agents/execution.py:103-105, 122, 157` | Zero-tolerance `portfolio.cash < round(..., 2)` check can fail orders approved by `ComplianceEngine` at half-cent boundaries; `portfolio.cash` is not rounded after `+=`/`-=`. | **OPEN** |
| **BUG-L16** | 3 | `src/simulation/engine.py:94` | `universe or get_universe_map()` treated explicit `{}` as falsy. | **FIXED** (`universe if universe is not None else ...`) |
| **BUG-L17** | 3 | `src/simulation/audit.py:119-120, 126, 131` | `limit >= 1` validated, but `ORDER BY sim_date DESC` still lacks `, rowid DESC` tiebreaker. | **OPEN** (partial) |
| **BUG-L18** | 3 | `src/simulation/engine.py:46-50` | `compute_client_metrics` CAGR raised `TypeError` on negative `final_val` (complex exponentiation). | **FIXED** (`-1.0` when `final_val <= 0`) |
| **BUG-L19** | 4 | `src/api/ui.html:439-467, 627-633, 923, 959` | `ORDER_FAILED` missing from `#event-type-filter` & `.pill.ORDER_FAILED` CSS; `pre.payload` CSS selector no longer matches `<div class="payload">`. | **OPEN** |
| **BUG-L20** | 4 | `src/api/app.py:107, 125` | Missing `rowid DESC` tiebreaker in `ORDER BY sim_date DESC` SQLite queries for `/events` and `/clients/{id}/events`. | **OPEN** |
| **BUG-L21** | 1 | `src/models.py:82-102` | `PortfolioState.holdings_value` and `current_weights` lack `math.isfinite` checks on `qty` and `prices[t]`, allowing `inf`/`nan` propagation. | **OPEN** |
| **BUG-L22** | 1 | `src/market/data_feed.py:62-70` | `history_as_of` accepts numeric inputs (`0`, `20240101`) as epoch nanoseconds via `pd.to_datetime` instead of raising `ValueError`. | **OPEN** |
| **BUG-L23** | 1 | `src/models.py:46-47` | `AssetMetadata` lacks `ge=0.0` on `annual_vol` and `allow_inf_nan=False` on `annual_drift`/`annual_vol`. | **OPEN** |
| **BUG-L24** | 2 | `src/agents/compliance.py:125-127, 148` | `ComplianceEngine.validate` lacks `math.isfinite` guard on `total_val` and `post_cash`, allowing `NaN` cash/`total_val` to bypass checks and return `approved=True`. | **OPEN** |
| **BUG-L25** | 3 | `src/simulation/engine.py:245-247` | `summary.json` serialized with `json.dumps(..., allow_nan=True)` default, permitting invalid JSON `NaN`/`Infinity`. | **OPEN** |
| **BUG-L26** | 3 | `src/simulation/audit.py:58-69, 118-121` | `AuditLedger` lacks `if self._closed` guard on `record`/`record_many`/`flush`/`query_events`. | **OPEN** |

---

## Remaining Test Coverage Gaps (vs. `.planning/TEST_PLAN.md`)

- **TC-05 (GAP):** `generate_market_data(days <= 0)` and invalid `ClientProfile` / `ProposedOrder` / `AssetMetadata` bounds.
- **TC-08 (Partial):** `SELL > held` and `min_cash_pct` floor not explicitly asserted in `tests/`.
- **TC-10 (GAP):** `GeminiClient` fallback (missing key, HTTP 429/500, invalid JSON, `x-goog-api-key` header) and `ResearchAgent` cache clearing.
- **TC-12 / TC-13 (Partial):** End-to-end `NaN` simulation run, `aum_curve.csv`/`final_value` sum parity, and duplicate `client_id` guard.
- **TC-15 / TC-16 (Partial):** Negative `limit` in `AuditLedger.query_events`, `/events?agent=...&event_type=...` filtering, and `NULL` `payload_json` handling.
- **TC-18 (GAP):** `dashboard.html` self-containment (`include_plotlyjs=True`) and dynamic `num_clients` titles.
- **TC-19 (GAP):** UI Event Monitor formatting and `ORDER_FAILED` filter/pill rendering.
