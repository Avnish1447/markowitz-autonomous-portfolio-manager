---
phase: 01-financial-foundation
reviewed: 2026-12-05T19:48:30Z
depth: deep
files_reviewed: 5
files_reviewed_list:
  - src/models.py
  - src/market/clients.py
  - src/market/data_feed.py
  - src/market/generator.py
  - src/market/universe.py
findings:
  critical: 0
  warning: 0
  info: 9
  total: 9
  necessity: 0
status: issues_found
---

# Phase 1: Code Review Report

**Reviewed:** 2026-12-05T19:48:30Z
**Depth:** deep
**Files Reviewed:** 5
**Status:** issues_found

## Summary

Audited Phase 1 (Financial Foundation & Market Data) across `src/models.py`, `src/market/clients.py`, `src/market/data_feed.py`, `src/market/generator.py`, and `src/market/universe.py` on the current working tree (including uncommitted fixes in `src/market/data_feed.py` and `tests/test_market_feed.py`; full test suite `37 passed` via `.venv/bin/pytest -q`).

All HIGH and MEDIUM Phase 1 findings from `.planning/BUG_AUDIT.md` (`BUG-H1`, `BUG-H3`, `BUG-M1`, `BUG-M2`, `BUG-M17`, `BUG-M18`) are **FIXED**. Six LOW findings from `BUG_AUDIT.md` (`BUG-L2`, `BUG-L3`, `BUG-L4`, `BUG-L5`, `BUG-L11`, `BUG-L12`) remain **OPEN**, and three additional LOW validation/edge-case gaps (`NEW-L3`, `NEW-L4`, `NEW-L5`) were identified.

### BUG_AUDIT.md Phase 1 Verification

| ID | Severity | File & Lines | Description | Status |
|----|----------|--------------|-------------|--------|
| **BUG-H1** | HIGH | `src/models.py:82-102, 166`, `src/market/data_feed.py:33, 81-115, 129` | Missing-price held tickers omitted from `snapshot.prices`, causing `holdings_value` to value them at `0.0`. | **FIXED** (`valuation_prices` forward-fill) |
| **BUG-H3** | HIGH | `src/market/data_feed.py:22-23` | Empty DataFrame (0 rows) initialized without error and raised unhandled `IndexError`. | **FIXED** (`ValueError` on empty `df`) |
| **BUG-M1** | MEDIUM | `src/market/data_feed.py:135-156` | `_detect_regime` averaged raw prices instead of per-ticker returns, overweighting high-priced stocks and propagating `NaN`. | **FIXED** (per-ticker 20d returns + finite/positive filter) |
| **BUG-M2** | MEDIUM | `src/market/data_feed.py:25-26, 30-31, 58-79, 106` | Raw string date sorting/comparison and unguarded `float(val)`/`inf` parsing in `history_as_of(date)` and `snapshot()`. | **FIXED** (`pd.to_datetime` normalization/validation + `np.isfinite`; tested in `tests/test_market_feed.py`) |
| **BUG-M17** | MEDIUM | `src/market/data_feed.py:33-34, 81-98, 113-115` | Mutable `_last_known_prices` cache leaked future prices into `valuation_prices` if `snapshot(idx)` was called out-of-order / after rewinding cursor. | **FIXED** (`_last_snapshot_idx` + `_rebuild_last_known_prices` on rewind; tested in `tests/test_market_feed.py`) |
| **BUG-M18** | MEDIUM | `src/market/data_feed.py:60-61` | `history_as_of(..., lookback <= 0)` returned all rows for `lookback=0` or dropped leading rows for `lookback < 0`. | **FIXED** (`ValueError` on `lookback <= 0`; tested in `tests/test_market_feed.py`) |
| **BUG-L2** | LOW | `src/market/universe.py:188` | `base_universe or get_universe_map()` treats explicit `{}` as falsy. | **OPEN** |
| **BUG-L3** | LOW | `src/models.py:50-73, 77, 105-115` | Missing cross-field sum check on `ClientProfile` bounds and `allow_inf_nan=False` / `isfinite` check on `ProposedOrder`, `ClientProfile`, and `PortfolioState.cash`. | **OPEN** |
| **BUG-L4** | LOW | `src/market/generator.py:13-27, 48-50` | `generate_market_data(days <= 0)` raises unhandled `IndexError` / `ValueError`. | **OPEN** |
| **BUG-L5** | LOW | `src/market/universe.py:176-180`, `src/market/clients.py:110-112` | `load_universe` and `load_clients` do not validate `isinstance(raw, list)`. | **OPEN** |
| **BUG-L11** | LOW | `src/models.py:67-72` | `ClientProfile.check_bounds` allows `(nan, nan)` because `NaN` comparisons evaluate to `False`. | **OPEN** |
| **BUG-L12** | LOW | `src/market/data_feed.py:25-26` | `MarketDataFeed.__init__` silently converts `NaT`/missing dates into `NaN` floats in `self._dates`. | **OPEN** |

---

## Narrative Findings (AI reviewer)

## Info

### IN-01 (BUG-L2): `base_universe or get_universe_map()` treats explicit `{}` as falsy
**File:** `src/market/universe.py:188`
**Severity:** LOW
**Status:** OPEN
**Issue:** Passing `base_universe={}` to `infer_universe_from_tickers` falls back to `get_universe_map()` because `{}` is falsy in Python.
**Fix:**
```python
known = dict(base_universe if base_universe is not None else get_universe_map())
```

### IN-02 (BUG-L3): Missing cross-field feasibility check on `ClientProfile` and `allow_inf_nan=False` on float fields
**File:** `src/models.py:50-73, 77, 105-115`
**Severity:** LOW
**Status:** OPEN
**Issue:** `ClientProfile` does not validate that `equity_bounds[0] + bond_bounds[0] + min_cash_pct <= 1.0` (an infeasible mandate passes construction). Additionally, `ProposedOrder.quantity`, `ProposedOrder.estimated_price`, `ClientProfile.initial_capital`, `ClientProfile.max_single_asset_pct`, `ClientProfile.max_sector_pct`, `ClientProfile.min_cash_pct`, `ClientProfile.max_portfolio_vol`, `ClientProfile.rebalance_drift_threshold`, and `PortfolioState.cash` use `Field(gt=0)` / `Field(ge=0.0)` without `allow_inf_nan=False`, so `float('inf')` passes Pydantic validation.
**Fix:** Add `allow_inf_nan=False` on `Field(...)` for finite float fields and add a `@model_validator(mode="after")` on `ClientProfile` checking `self.equity_bounds[0] + self.bond_bounds[0] + self.min_cash_pct <= 1.0 + 1e-9`.

### IN-03 (BUG-L4): `generate_market_data(days <= 0)` raises unhandled `IndexError` / `ValueError`
**File:** `src/market/generator.py:13-27, 48-50`
**Severity:** LOW
**Status:** OPEN
**Issue:** Calling `generate_market_data(days=0)` creates an empty `bdate_range` and raises `IndexError` at `prices[0] = ...` (and `days < 0` raises `ValueError` from `bdate_range`/`np.zeros`).
**Fix:** Add `if days < 1: raise ValueError(f"days must be >= 1, got {days}")` at the start of `generate_market_data`.

### IN-04 (BUG-L5): `load_universe` and `load_clients` do not validate `isinstance(raw, list)`
**File:** `src/market/universe.py:176-180`, `src/market/clients.py:110-112`
**Severity:** LOW
**Status:** OPEN
**Issue:** If the loaded JSON root is not a list (e.g., a JSON object `{}` or `null`), iterating `raw` yields string keys or raises `TypeError` instead of a clear `ValueError`.
**Fix:** Add `if not isinstance(raw, list): raise ValueError("Expected a JSON array")` before iterating `raw`.

### IN-05 (BUG-L11): `ClientProfile.check_bounds` allows `NaN` tuples
**File:** `src/models.py:67-72`
**Severity:** LOW
**Status:** OPEN
**Issue:** `if v[0] < 0 or v[1] > 1.0 or v[0] > v[1]:` evaluates to `False` when `v[0]` or `v[1]` is `float('nan')`, allowing `(nan, nan)` to pass validation.
**Fix:** Check `if not (math.isfinite(v[0]) and math.isfinite(v[1])) or v[0] < 0 or v[1] > 1.0 or v[0] > v[1]:`.

### IN-06 (BUG-L12): `MarketDataFeed.__init__` silently converts `NaT` dates to `NaN` floats
**File:** `src/market/data_feed.py:25-26`
**Severity:** LOW
**Status:** OPEN
**Issue:** `pd.to_datetime(clean["date"]).dt.strftime("%Y-%m-%d")` turns missing/null date entries into `NaN` floats in `self._dates`, violating the `list[str]` / `str` type contract and causing `TypeError` on `norm_date > self.current_date`.
**Fix:** Parse `parsed = pd.to_datetime(clean["date"])` and raise `ValueError` if `parsed.isna().any()`.

### IN-07 (NEW-L3): `PortfolioState.holdings_value` and `current_weights` do not guard against `inf`
**File:** `src/models.py:82-102`
**Severity:** LOW
**Status:** OPEN
**Issue:** `holdings_value` and `current_weights` check `qty > 0` and `prices[t] > 0`, which evaluate to `True` for `float('inf')`. If `inf` is present in `prices` or `holdings`, `holdings_value` returns `inf` and `current_weights` produces `nan` (`inf / inf`).
**Fix:** Guard with `math.isfinite(qty)` and `math.isfinite(prices[t])`.

### IN-08 (NEW-L4): `MarketDataFeed.history_as_of` accepts numeric inputs as epoch nanoseconds
**File:** `src/market/data_feed.py:62-70`
**Severity:** LOW
**Status:** OPEN
**Issue:** `history_as_of` rejects sequence types, `None`, and unparseable strings, but `pd.to_datetime(0)` or `pd.to_datetime(20240101)` succeeds by interpreting integers/floats as nanoseconds since `1970-01-01`, silently returning an empty DataFrame instead of raising `ValueError`.
**Fix:** Reject non-string/non-date inputs (e.g., `if isinstance(date, (int, float, bool))` or `if not isinstance(date, (str, pd.Timestamp, datetime.date))`) with `ValueError`.

### IN-09 (NEW-L5): `AssetMetadata` lacks validation on `annual_drift` and `annual_vol`
**File:** `src/models.py:46-47`
**Severity:** LOW
**Status:** OPEN
**Issue:** `AssetMetadata.annual_drift` and `AssetMetadata.annual_vol` have no `Field(allow_inf_nan=False)` or `ge=0` constraint on `annual_vol`, allowing negative volatility or `NaN`/`Inf` from custom universe JSON files.
**Fix:** Use `annual_drift: float = Field(default=0.08, allow_inf_nan=False)` and `annual_vol: float = Field(default=0.15, ge=0.0, allow_inf_nan=False)`.

---

_Reviewed: 2026-12-05T19:48:30Z_
_Reviewer: the agent (gsd-code-reviewer)_
_Depth: deep_
