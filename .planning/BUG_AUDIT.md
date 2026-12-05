# Full-Project Bug & Security Audit (GSD Phase 1–4)

**Audit Date:** 2026-12-06
**Auditors:** `gsd-code-reviewer` (Phase 1–2 Auditor & Phase 3–4 Auditor)
**Summary:** **0 CRITICAL**, **9 HIGH**, **15 MEDIUM**, **8 LOW** (32 total findings).

---

## CRITICAL Severity
*(None found)*

---

## HIGH Severity

| ID | Phase | File & Lines | Finding | Status |
|----|-------|--------------|---------|--------|
| **BUG-H1** | 1–2 | `src/models.py:82-102`, `src/agents/risk.py:52-53`, `src/agents/compliance.py:126-134` | Missing-price held tickers are omitted from `snapshot.prices`, causing `holdings_value` to value them at `0.0` (phantom NAV drop + false Risk veto + `min_cash_pct` floor bypass). | FIXED (`valuation_prices` forward-fill) |
| **BUG-H2** | 2 | `src/agents/llm_client.py:38-41` | `GeminiClient` sends `GEMINI_API_KEY` in URL query string (`?key=...`) instead of `x-goog-api-key` header, risking secret exposure in logs/traces. | FIXED (`x-goog-api-key` header) |
| **BUG-H3** | 1 | `src/market/data_feed.py:19-28, 44-57` | Empty DataFrame (0 rows) initializes without error and raises unhandled `IndexError` on `current_date` / `snapshot(0)`. | FIXED (`ValueError` on empty df) |
| **BUG-H4** | 2 | `src/agents/portfolio.py:119-138` | Post-SLSQP upward rescaling (`s < investable`) can push weights above `max_single_asset_pct`/`max_sector_pct`/`eq_max`; fallback ignores `max_sector_pct`. | FIXED (downward-only rescale + sector-capped fallback) |
| **BUG-H5** | 2 | `src/agents/portfolio.py:180-231` | `propose_orders` ignores fee/slippage budget & skipped sells, and mutates `target_weights`/`last_rebalance_date` before Compliance/Execution. | FIXED (`propose_rebalance` + fee-aware sizing + Coordinator commit) |
| **BUG-H6** | 2 | `src/agents/compliance.py:32-38, 149, 163, 173` | Missing `order.client_id == client.client_id == portfolio.client_id` check and unguarded `self.universe[t]` lookup on held tickers. | FIXED (`client_id` match + `t in self.universe` guard + `math.isfinite`) |
| **BUG-H7** | 4 | `src/api/ui.html:796-805` | DOM-based XSS risk: `escapeHtml(c.client_id)` inside inline `onclick="selectClient('${cid}')"` is decoded by HTML parser before JS execution. | FIXED (delegated event listener + `data-client-id`) |
| **BUG-H8** | 4 | `src/api/app.py:82-89, 108-115` | SQLite connections in `/events` and `/clients/{id}/events` leak on exception and open in read-write mode instead of read-only URI mode. | FIXED (`contextlib.closing` + `mode=ro`) |
| **BUG-H9** | 3 | `src/simulation/engine.py:132, 206`, `src/simulation/audit.py:27-43, 81-83` | `AuditLedger` lacks context-manager (`try...finally`) cleanup, leaking SQLite connections and dropping buffered events on exception. | FIXED (`__enter__`/`__exit__` + `try...finally`) |

---

## MEDIUM Severity

| ID | Phase | File & Lines | Finding | Status |
|----|-------|--------------|---------|--------|
| **BUG-M1** | 1 | `src/market/data_feed.py:95-112` | `_detect_regime` averages raw prices instead of per-ticker returns, overweighting high-priced stocks and propagating `NaN`. | OPEN |
| **BUG-M2** | 1 | `src/market/data_feed.py:23-24, 54, 58, 73` | Raw string date sorting/comparison and unguarded `float(val)`/`inf` parsing in `snapshot()`. | OPEN |
| **BUG-M3** | 2 | `src/agents/research.py:38-49` | Non-positive historical prices can cause `ZeroDivisionError`/`inf`/`nan` in momentum & `pct_change()`. | OPEN |
| **BUG-M4** | 2 | `src/agents/research.py:54-85` | `ResearchReport.source` reports `"deterministic"` when reusing `_cached_llm_summary`. | OPEN |
| **BUG-M5** | 2 | `src/agents/risk.py:44-50` vs `portfolio.py:86` | `RiskAgent` ex-ante vol assumes 100% correlation (`sum(w*v)`) while `PortfolioAgent` assumes 0% (`sum((w*v)^2)`). | OPEN |
| **BUG-M6** | 2 | `src/agents/execution.py:92-93, 125, 134-139` | Unrounded `PortfolioState` updates vs rounded `ExecutionReceipt` values cause multi-day reconciliation drift. | OPEN |
| **BUG-M7** | 2 | `src/agents/coordinator.py:119-132` | `ExecutionStatus.FAILED` emits no `ORDER_FAILED` `AuditEvent`. | OPEN |
| **BUG-M8** | 3 | `src/simulation/audit.py:56-79` | Non-atomic dual-write (`audit.jsonl` written before SQLite commit) risks duplicate JSONL lines on DB failure. | OPEN |
| **BUG-M9** | 3 | `src/simulation/engine.py:46, 52-54` | Sortino uses `std(excess[excess < 0])` instead of target semi-deviation over all `n_days`; `ann_vol` uses `ddof=0` instead of `ddof=1`. | OPEN |
| **BUG-M10** | 3 | `src/simulation/engine.py:130, 152, 226-228` | Missing guards for empty `clients` or `rebalance_every_days < 1` (`ZeroDivisionError`/`KeyError`). | OPEN |
| **BUG-M11** | 4 | `src/api/app.py:64, 104` | Unbounded `limit` query parameter (`limit=-1` dumps entire SQLite table). | OPEN |
| **BUG-M12** | 4 | `src/api/app.py:41, 49, 57, 97, 123` | Unsanitized `NaN`/`Inf` in CSV-to-JSON responses and unguarded `json.loads`. | OPEN |
| **BUG-M13** | 4 | `src/api/ui.html:10`, `src/reporting/dashboard.py:98` | External Plotly CDN lacks SRI (`integrity`); `dashboard.py` uses CDN instead of `include_plotlyjs=True` for offline self-containment. | OPEN |
| **BUG-M14** | 4 | `Dockerfile:1-17` | Container runs as `root` and lacks `.dockerignore`. | OPEN |
| **BUG-M15** | 4 | `Makefile:16, 22` | `make serve` binds `0.0.0.0` by default; `$(pwd)` unquoted in `docker-run`. | OPEN |

---

## LOW Severity

| ID | Phase | File & Lines | Finding | Status |
|----|-------|--------------|---------|--------|
| **BUG-L1** | 2 | `src/agents/llm_client.py:56-67` | Empty `candidates`/`parts` raises `IndexError`; empty text doesn't increment `failures`. | OPEN |
| **BUG-L2** | 1 | `src/market/universe.py:188` | `base_universe or get_universe_map()` treats explicit `{}` as falsy. | OPEN |
| **BUG-L3** | 1 | `src/models.py:50-73, 105-115` | Missing cross-field sum check on `ClientProfile` bounds and `isfinite` check on `ProposedOrder`. | OPEN |
| **BUG-L4** | 1 | `src/market/generator.py:27, 50` | `generate_market_data(days <= 0)` raises `IndexError`. | OPEN |
| **BUG-L5** | 1 | `src/market/universe.py:176-180`, `clients.py:110-112` | `load_universe`/`load_clients` do not validate `isinstance(raw, list)`. | OPEN |
| **BUG-L6** | 4 | `src/api/ui.html:782-786` | `c.client_id.includes(q)` is case-sensitive against uppercase `q`. | OPEN |
| **BUG-L7** | 4 | `src/reporting/dashboard.py:21, 23, 86` | Hardcodes "50" clients in titles instead of `summary['num_clients']`. | OPEN |
| **BUG-L8** | 4 | `Dockerfile:1`, `requirements.txt:9-10` | Floating `python:3.12-slim` tag; dev test packages included in `requirements.txt`. | OPEN |
