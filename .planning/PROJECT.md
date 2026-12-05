# Autonomous Portfolio Management System (Yubi Problem 5)

## What This Is

An autonomous multi-agent portfolio management system engineered for the Yubi Engineering Campus Challenge (Problem 5). It continuously manages 50 distinct client accounts over a simulated two-year (504-trading-day) horizon with zero compliance breaches or unsuitable trades.

## Core Value

Unbypassable deterministic compliance and invariant safety combined with specialized multi-agent reasoning (Research, Risk, Portfolio, Compliance, Execution) that generalizes to out-of-sample market data and stress regimes.

## Requirements

### Validated

(None yet — ship to validate)

### Active

- [ ] **DATA-01**: 50 distinct client profiles with isolated holdings, cash, risk tolerance, investment goals, horizon, sector/ticker restrictions, and concentration caps.
- [ ] **DATA-02**: 2-year (504-trading-day) multi-asset market dataset (equities across sectors including restricted industries, bonds, T-bills/cash) plus pluggable external CSV support via CLI/env.
- [ ] **DATA-03**: Strict zero-look-ahead `MarketDataFeed.as_of(date)` cursor preventing any future price leakage.
- [ ] **AGENT-01**: Event-triggered Gemini (`GEMINI_API_KEY` via `httpx`) + deterministic quantitative fallback so keyless `docker run` completes in <30s.
- [ ] **AGENT-02**: Five specialized agents (Research, Risk, Portfolio, Compliance, Execution) orchestrated by a Coordinator with explicit disagreement-resolution rules.
- [ ] **COMP-01**: Deterministic, unbypassable `ComplianceEngine` enforcing restricted sectors/tickers, single-stock concentration limits, asset-class bounds, risk-tier suitability, and cash/fee sufficiency.
- [ ] **EXEC-01**: Atomic `ExecutionEngine` applying slippage, transaction fees, and T+0 cash/holding settlement with zero negative cash or fractional-invariant violations.
- [ ] **SIM-01**: 50-client × 504-day continuous simulation computing total return, annualized volatility, Sharpe, Sortino, Max Drawdown, VaR(95%), and compliance breach count (must equal 0).
- [ ] **SIM-02**: Immutable append-only SQLite + JSONL audit trail tracing every proposal, risk check, compliance decision, and execution.
- [ ] **TEST-01**: Automated `pytest` suite covering unit, invariant, and adversarial/stress scenarios (-30% flash crash, missing/NaN data, restricted-asset injection, agent disagreement, insufficient cash, out-of-sample data).
- [ ] **OPS-01**: Pinned `Dockerfile`, `Makefile`, `README.md` (1-command execution <3 min), interactive Plotly HTML dashboard, optional FastAPI server, and `SUBMISSION.md` (<=800 words).

### Out of Scope

- Real brokerage connectivity or live-money trading — strictly simulated environment.
- Local LLM weights inside Docker — violates image-size and 3-minute build+run budget.
- Separate Next.js + Postgres multi-container setup — unnecessary operational overhead for single-command evaluation.

## Context

- **Deadline:** Sunday, 5:00 PM IST (frozen Git commit SHA).
- **Evaluation Pillars:** Correctness & Invariants (35%), Software Engineering Rigor (25%), Performance & Quant Depth (20%), Technical Defense (20%).

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Event-triggered Gemini via `httpx` + deterministic quant fallback | Zero SDK bloat, <15s keyless `docker run`, real LLM traces when key set | — Pending |
| Lean single-container Python 3.12 + SQLite + Plotly HTML + optional FastAPI | Reproducible <3 min build+run, visual dashboard for live defense | — Pending |
| Deterministic `ComplianceEngine` separate from LLM/Portfolio | Guarantees 0 compliance breaches even under adversarial proposals | — Pending |

---
*Last updated: 2026-12-05 after GSD initialization*
