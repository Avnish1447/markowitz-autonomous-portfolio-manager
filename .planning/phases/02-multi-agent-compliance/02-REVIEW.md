---
phase: 02-multi-agent-compliance
reviewed: 2026-12-05T19:48:00Z
depth: deep
files_reviewed: 7
files_reviewed_list:
  - src/agents/llm_client.py
  - src/agents/compliance.py
  - src/agents/execution.py
  - src/agents/research.py
  - src/agents/risk.py
  - src/agents/portfolio.py
  - src/agents/coordinator.py
findings:
  critical: 0
  warning: 0
  info: 4
  total: 4
  necessity: 0
status: issues_found
---

# Phase 2: Code Review Report

**Reviewed:** 2026-12-05T19:48:00Z
**Depth:** deep
**Files Reviewed:** 7
**Status:** issues_found

## Summary

Deep adversarial review of Phase 2 (Multi-Agent System & Compliance Gate) on the current working tree (including uncommitted changes in `src/agents/compliance.py` and `src/agents/portfolio.py`), and verification of all 16 Phase 2 findings from `.planning/BUG_AUDIT.md`.

- **All 13 HIGH/MEDIUM/LOW prior fixes are verified FIXED** in the current working tree, including the two newly fixed uncommitted items:
  - **BUG-H10** (`src/agents/portfolio.py:170-175`): `propose_rebalance` now uses `val_prices = snapshot.valuation_prices or snapshot.prices` for `total_val` and `current_w`.
  - **BUG-M19** (`src/agents/compliance.py:153-157, 175-208`): `ComplianceEngine.validate` now builds `valid_holdings` with `math.isfinite(val_prices[t]) and val_prices[t] > 0` and reuses it across `post_total`, `sector_val`, `eq_val`, and `bd_val`.
- **No CRITICAL or HIGH/MEDIUM issues remain.**
- **4 LOW/Info issues remain OPEN** (3 tracked in `.planning/BUG_AUDIT.md` as `BUG-L13`, `BUG-L14`, `BUG-L15`, plus 1 new defensive hardening item `IN-04`).
- **Necessity assessment:** 0 findings (`ComplianceEngine` and `ExecutionEngine` redundant checks are intentional defense-in-depth at the execution gate).

---

## Prior `.planning/BUG_AUDIT.md` Phase 2 Verification

| ID | Severity | File & Lines | Description | Status |
|----|----------|--------------|-------------|--------|
| **BUG-H1** | HIGH | `src/models.py:166`, `src/agents/risk.py:34,56`, `src/agents/compliance.py:49,76,125,154`, `src/agents/coordinator.py:99,154` | Missing-price held tickers omitted from `snapshot.prices` caused phantom NAV drop / false veto / cash floor bypass. | **FIXED** (`valuation_prices` forward-fill used across Risk, Compliance, Portfolio, Coordinator) |
| **BUG-H2** | HIGH | `src/agents/llm_client.py:38-42` | `GeminiClient` sent `GEMINI_API_KEY` in URL query string instead of `x-goog-api-key` header. | **FIXED** (`headers = {"x-goog-api-key": self.api_key}`) |
| **BUG-H4** | HIGH | `src/agents/portfolio.py:127-157` | Post-SLSQP upward rescaling could breach caps; fallback ignored `max_sector_pct`. | **FIXED** (downward-only rescale `if s > investable`; fallback tracks `sector_used`) |
| **BUG-H5** | HIGH | `src/agents/portfolio.py:159-273`, `src/agents/coordinator.py:148-152` | `propose_orders` ignored fee/slippage budget & skipped sells, and mutated `target_weights`/`last_rebalance_date` before Compliance/Execution. | **FIXED** (`propose_rebalance` is pure + fee-aware BUY sizing; `Coordinator` commits on execution) |
| **BUG-H6** | HIGH | `src/agents/compliance.py:64-74,156,178,192,202` | Missing `order/client/portfolio` `client_id` match and unguarded `self.universe[t]` lookup on held tickers. | **FIXED** (`CLIENT_PORTFOLIO_MATCH` check + `t in self.universe` guards) |
| **BUG-H10** | HIGH | `src/agents/portfolio.py:170-175,209-212,255` | `propose_rebalance` used `snapshot.prices` instead of `valuation_prices` for `total_val`, `current_w`, and `post_sell_total`. | **FIXED** (`val_prices = snapshot.valuation_prices or snapshot.prices` in working tree) |
| **BUG-M3** | MEDIUM | `src/agents/research.py:38-52` | Non-positive historical prices could cause `ZeroDivisionError`/`inf`/`nan` in momentum & `pct_change()`. | **FIXED** (`series = series[series > 0]` and `if not np.isfinite(raw_score)` fallback) |
| **BUG-M4** | MEDIUM | `src/agents/research.py:86-90` | `ResearchReport.source` reported `"deterministic"` when reusing `_cached_llm_summary`. | **FIXED** (`source = "gemini_cached"` when reusing cached summary) |
| **BUG-M5** | MEDIUM | `src/agents/risk.py:46-53` | `RiskAgent` ex-ante vol assumed 100% correlation (`sum(w*v)`) while `PortfolioAgent` assumed 0% (`sum((w*v)^2)`). | **FIXED** (`RiskAgent` uses diagonal variance `math.sqrt(sum((w * annual_vol) ** 2))`) |
| **BUG-M6** | MEDIUM | `src/agents/execution.py:80,103,122-126,150-158` | Unrounded `PortfolioState` updates vs rounded `ExecutionReceipt` values caused multi-day reconciliation drift. | **FIXED** (`qty = round(..., 6)`, `total_debit`/`net_credit = round(..., 2)`) |
| **BUG-M7** | MEDIUM | `src/agents/coordinator.py:136-146` | `ExecutionStatus.FAILED` emitted no `ORDER_FAILED` `AuditEvent`. | **FIXED** (`ORDER_FAILED` `AuditEvent` emitted on `ExecutionStatus.FAILED`) |
| **BUG-M19** | MEDIUM | `src/agents/compliance.py:153-157,175-208` | `sector_val`, `eq_val`, and `bd_val` loops omitted `math.isfinite(val_prices[t]) and val_prices[t] > 0` guard present in `post_total`. | **FIXED** (`valid_holdings` filter reused across all loops in working tree) |
| **BUG-L1** | LOW | `src/agents/llm_client.py:57-62` | Empty `candidates`/`parts` raised `IndexError`; empty text did not increment `failures`. | **FIXED** (guarded `candidates`/`parts` indexing; `if not text: self.failures += 1`) |
| **BUG-L13** | LOW | `src/agents/llm_client.py:23` | `GeminiClient.__init__` does not `.strip()` explicitly passed `api_key`. | **OPEN** |
| **BUG-L14** | LOW | `src/agents/research.py:76-90` | Empty or `None` `market_summary` from LLM is converted to `"None"` or sets `source="gemini"` while falling back to deterministic text. | **OPEN** |
| **BUG-L15** | LOW | `src/agents/execution.py:103-105,122,157` | Zero-tolerance `portfolio.cash < round(..., 2)` check can fail orders approved by `ComplianceEngine` (`1e-6` tolerance on unrounded `post_cash`) at half-cent boundaries; `portfolio.cash` is not rounded after `+=`/`-=`. | **OPEN** |

---

## Narrative Findings (AI reviewer)

## Info

### IN-01 (BUG-L13): `GeminiClient.__init__` does not strip explicitly passed `api_key` (LOW)

**File:** `src/agents/llm_client.py:23`
**Issue:** `os.getenv("GEMINI_API_KEY", "").strip()` is stripped, but an explicitly passed `api_key` (e.g., `GeminiClient(api_key="  ")`) is not stripped, causing `is_enabled` to return `True` and sending whitespace in `x-goog-api-key`.
**Fix:**
```python
self.api_key = (api_key if api_key is not None else os.getenv("GEMINI_API_KEY", "")).strip()
```

### IN-02 (BUG-L14): `ResearchAgent.analyze` mishandles empty or `None` `market_summary` from LLM (LOW)

**File:** `src/agents/research.py:76-90`
**Issue:** `if isinstance(llm_out, dict) and "market_summary" in llm_out:` converts `None` to `"None"` via `str(...)` and sets `source = "gemini"` even if `market_summary` is `""` (empty string), in which case `if self._cached_llm_summary:` is `False` and the deterministic summary is returned with `source="gemini"`.
**Fix:**
```python
raw_summary = llm_out.get("market_summary") if isinstance(llm_out, dict) else None
if isinstance(raw_summary, str) and raw_summary.strip():
    self._cached_llm_summary = raw_summary.strip()
    ...
    source = "gemini"
```

### IN-03 (BUG-L15): Rounding boundary mismatch and unrounded `portfolio.cash` updates in `ExecutionEngine` (LOW)

**File:** `src/agents/execution.py:103-105, 122, 157`
**Issue:** `ComplianceEngine` checks `post_cash < -1e-6` using unrounded `gross + est_cost`, while `ExecutionEngine` computes `total_debit = round(gross + slippage_cost + fee, 2)` and checks `if portfolio.cash < total_debit:` with zero tolerance. At exact cash boundaries (e.g., `portfolio.cash == 1000.005` and `gross + est_cost == 1000.005`), Compliance approves (`post_cash == 0.0`) while Execution fails (`1000.005 < 1000.01`). Additionally, `portfolio.cash -= total_debit` and `portfolio.cash += net_credit` do not round `portfolio.cash` to 2 decimal places, allowing IEEE-754 float dust (e.g., `-1e-13`) to accumulate across trades.
**Fix:**
```python
if portfolio.cash + 1e-6 < total_debit:
    ...
portfolio.cash = max(0.0, round(portfolio.cash - total_debit, 2))
```
and on SELL:
```python
portfolio.cash = round(portfolio.cash + net_credit, 2)
```

### IN-04: `ComplianceEngine.validate` lacks `math.isfinite` guard on `total_val` and `post_cash` (LOW)

**File:** `src/agents/compliance.py:125-127, 148`
**Issue:** If `portfolio.cash` is `NaN` or `inf` (e.g., from an unvalidated `PortfolioState`), `total_val <= 0` (`NaN <= 0`) and `post_cash < -1e-6` (`NaN < -1e-6`) evaluate to `False`, and all subsequent `post_total > 0` concentration/floor checks are skipped, causing `ComplianceEngine.validate` to return `approved=True`.
**Fix:**
```python
if not math.isfinite(total_val) or total_val <= 0:
    ...
if not math.isfinite(post_cash) or post_cash < -1e-6:
    ...
```

---

_Reviewed: 2026-12-05T19:48:00Z_
_Reviewer: the agent (gsd-code-reviewer)_
_Depth: deep_
