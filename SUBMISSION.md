**Submission Header:** Problem 5 – Autonomous Portfolio Management System
**Candidate Name:** Avnish Agrawal
**Institution & Roll Identifier:** VIT | 23BAI10628
**GitHub Repository Link:** https://github.com/Avnish1447/markowitz-autonomous-portfolio-manager
**Target Commit Hash:** `8b804f732ecdb2fe5f733d0159fbcbd57cdf8fa6`

## 1. Problem Definition
Manage 50 heterogeneous client accounts simultaneously over a two-year (504-trading-day) simulated market horizon. Each account has isolated capital, risk tolerance (`LOW`, `MODERATE`, `HIGH`), sector/ticker restrictions, concentration limits, and liquidity floors. The system must autonomously research markets, assess risk, rebalance portfolios, and execute trades with **zero compliance breaches or unsuitable trades**.

## 2. Solution Approach & Use Case
- **Client Onboarding:** Load 50 isolated `ClientProfile` mandates (`data/clients_50.json`) and a 17-asset multi-sector universe (equities including restricted tobacco/alcohol/weapons/gambling/fossil-fuel tags, sovereign/corporate bonds, and T-bill liquid ETFs).
- **Daily Autonomous Loop:**
  1. `MarketDataFeed` advances one trading day with strict causal slicing.
  2. `ResearchAgent` scores assets once per market day (event-triggered Gemini 2.5 Flash on regime shifts, with automatic deterministic quant fallback).
  3. `Coordinator` dispatches per-client `RiskAgent` -> `PortfolioAgent` -> `ComplianceEngine` -> `ExecutionEngine`.
  4. `AuditLedger` records every decision, veto, block, and fill to SQLite + JSONL; `reporting/dashboard.py` generates an interactive Plotly HTML report.
- **Key Trade-off:** Event-triggered LLM calls (market-level regime shifts only) + deterministic fallback rather than per-client daily LLM calls. This avoids 125,000+ slow/costly API calls, ensures keyless Docker reproducibility, and keeps 50-client × 504-day execution under 40 seconds.

## 3. User Interface Design
- **One-Command CLI (`make run` / `docker run`):** Runs `pytest` invariants + full 2-year simulation and prints JSON benchmarks.
- **Interactive Web App (`make serve` at `/`):** Full multi-tab FastAPI UI (`src/api/ui.html`) with live simulation runner (`POST /api/simulate`), interactive compliance stress tester (`POST /api/test-compliance`), client account mandate explorer, and audit monitor.
- **Interactive Plotly Dashboard (`output/dashboard.html` / `/dashboard`):** Visualizes aggregate AUM curve, risk-return scatter by tier, return distribution, and max drawdown boxplots.
- **Inspection & Export API:** Exposes `/summary`, `/aum-curve`, `/clients`, `/clients/{id}/profile`, `/events`, `/clients/{id}/events`, `/export/clients.csv`, and `/export/summary.json`.

## 4. System Architecture & Technical Approach
- **Zero Look-Ahead Data Feed:** `MarketDataFeed.history_as_of(date)` enforces `date <= current_cursor`, raising `LookAheadBiasError` on future queries, and flags `NaN`/missing prices safely.
- **Optimization:** `PortfolioAgent` solves a constrained mean-variance objective (`scipy.optimize.minimize` SLSQP) maximizing risk-adjusted momentum score subject to restricted-asset exclusions, single-asset caps, sector caps, asset-class bounds, and liquidity buffers, with `SELL`-before-`BUY` order sequencing.
- **Unbypassable Compliance:** `ComplianceEngine` runs deterministic Python checks outside any LLM context before `ExecutionEngine` can touch cash or holdings.

## 5. Invariants, Concurrency & Edge Conditions
Guaranteed invariants verified in `tests/test_invariants.py` and `tests/test_adversarial.py`:
- **0 Compliance Breaches:** Restricted sectors/tickers, single-asset/sector caps, and equity ceilings are deterministically blocked.
- **Cash & Position Non-Negativity:** `cash >= 0` and `holdings[t] >= 0` (no shorting, atomic settlement with 10 bps fee + 5 bps slippage).
- **Zero Look-Ahead Bias:** Strict causal cursor isolation.
- **Edge/Adversarial Cases:** -30% flash-crash risk vetoes, `NaN`/zero-price day handling, insufficient-cash order rejection, and out-of-sample randomized market runs.

## 6. Empirical Benchmarks & Performance Metrics
Measured locally (Python 3.12, deterministic fallback mode, 50 clients × 504 trading days, 4-regime synthetic Cholesky market data, recorded in `output/summary.json`):
- **Execution Time:** `20.864s` simulation runtime (`37` tests across `tests/`).
- **Aggregate AUM:** ₹114,300,000 → ₹136,107,407.74 (**+19.08%** total return).
- **Risk Metrics:** Avg Sharpe Ratio `0.246` (6% risk-free baseline); Avg Max Drawdown `8.49%`.
- **Execution & Compliance:** `13,907` orders filled, `632` orders blocked by `ComplianceEngine`, `500` `RiskAgent` vetoes, `0` failed orders, **`0` executed compliance breaches**.

## 7. Trade-Off Analysis & Scalability Limits
- **Trade-off:** Single-process SQLite + in-memory vectorized NumPy/SciPy prioritizes zero-ops reproducibility and <3-minute container execution over distributed workers.
- **10× Scale Bottleneck (500+ clients):** Sequential per-client SLSQP optimization (~35s at 50 clients) would scale linearly to ~350s. **Remediation:** Parallelize per-client `Coordinator` evaluation across `ProcessPoolExecutor` / Ray workers (clients are embarrassingly parallel once `ResearchReport` is computed) and warm-start SLSQP from prior target weights.

## 8. AI Assistance Audit Log (Mandatory)
- **Tools Used:** Antigravity (Gemini 4 Hydrogen) + GSD workflow orchestration for scaffolding, code generation, and test verification.
- **Diagnosed AI-Generated Bug & Fix:** Initial `PortfolioAgent.propose_orders` triggered a full SciPy SLSQP solve for every client on every consecutive day of a sustained `CRASH` regime because `risk.veto_risk_assets` remained `True` after portfolios were already de-risked—causing the 50-client × 504-day test to fail the 60s SLA (`65.93s`). Diagnosed via test timing, added an equity-ceiling de-risking guard (`eq_weight > equity_bounds[0] + 0.03`) plus `maxiter=40`, cutting full simulation runtime to `35.09s`.
