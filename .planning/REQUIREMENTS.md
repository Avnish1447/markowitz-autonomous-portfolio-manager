# Requirements: Autonomous Portfolio Management System

**Defined:** 2026-12-05
**Core Value:** Unbypassable deterministic compliance and invariant safety combined with specialized multi-agent reasoning across 50 client accounts over 2 years.

## v1 Requirements

### Data & Market Foundation

- [ ] **DATA-01**: 50 distinct client profiles with isolated state, risk tiers, restrictions, and caps
- [ ] **DATA-02**: 504-trading-day multi-asset dataset + pluggable external CSV (`--market-data`)
- [ ] **DATA-03**: Strict `as_of(date)` market cursor enforcing zero look-ahead bias

### Multi-Agent & Compliance Engine

- [ ] **AGENT-01**: Event-triggered Gemini `httpx` client with automatic deterministic quant fallback
- [ ] **AGENT-02**: Research, Risk, Portfolio, Compliance, Execution agents + Coordinator disagreement resolution
- [ ] **COMP-01**: Deterministic unbypassable `ComplianceEngine` (0 breaches invariant)
- [ ] **EXEC-01**: Atomic `ExecutionEngine` with slippage, fees, and cash/position invariants

### Simulation, Testing & Reporting

- [ ] **SIM-01**: Full 50-client × 504-day simulation with Sharpe, Sortino, Max Drawdown, VaR(95%)
- [ ] **SIM-02**: Append-only SQLite + JSONL audit ledger for full explainability
- [ ] **TEST-01**: Automated `pytest` invariant & adversarial stress suite

### Packaging & Documentation

- [ ] **OPS-01**: Pinned `Dockerfile`, `Makefile`, `README.md`, Plotly HTML dashboard, FastAPI endpoint, `SUBMISSION.md` (<=800 words)

## Traceability

| Requirement | Phase | Status |
|-------------|-------|--------|
| DATA-01 | Phase 1 | Pending |
| DATA-02 | Phase 1 | Pending |
| DATA-03 | Phase 1 | Pending |
| AGENT-01 | Phase 2 | Pending |
| AGENT-02 | Phase 2 | Pending |
| COMP-01 | Phase 2 | Pending |
| EXEC-01 | Phase 2 | Pending |
| SIM-01 | Phase 3 | Pending |
| SIM-02 | Phase 3 | Pending |
| TEST-01 | Phase 3 | Pending |
| OPS-01 | Phase 4 | Pending |

**Coverage:**
- v1 requirements: 11 total
- Mapped to phases: 11
- Unmapped: 0
