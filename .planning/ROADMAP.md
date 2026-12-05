# Roadmap: Autonomous Portfolio Management System

## Overview

Build a production-grade, reproducible multi-agent portfolio management system for 50 distinct clients over a 2-year (504-trading-day) simulated horizon with zero compliance breaches, empirical invariant verification, interactive Plotly reporting, and a <3-minute `docker run` / `make run` workflow.

## Phases

- [ ] **Phase 1: Financial Foundation & Market Data** - Pydantic schemas, 50 client profiles, 2-year multi-asset dataset, zero-look-ahead `MarketDataFeed`
- [ ] **Phase 2: Multi-Agent System & Compliance Gate** - Gemini `httpx` + quant fallback, 5 specialized agents, unbypassable `ComplianceEngine`, atomic `ExecutionEngine`, Coordinator
- [ ] **Phase 3: Simulation, Audit Trail & Verification** - 50-client × 504-day simulation engine, SQLite/JSONL audit ledger, Plotly HTML dashboard, invariant & adversarial `pytest` suite
- [ ] **Phase 4: Packaging, FastAPI & Submission Docs** - Pinned `Dockerfile`, `Makefile`, `README.md`, `SUBMISSION.md` (<=800 words), final end-to-end verification

## Phase Details

### Phase 1: Financial Foundation & Market Data
**Goal**: Establish strict domain schemas, isolated 50-client profiles, and a zero-look-ahead multi-asset market feed.
**Depends on**: Nothing (first phase)
**Requirements**: DATA-01, DATA-02, DATA-03
**Success Criteria** (what must be TRUE):
  1. 50 distinct client profiles load with varied risk tiers, capital, sector/ticker restrictions, and concentration caps.
  2. 504-day multi-asset dataset (equities across sectors, bonds, T-bills) loads from CSV and supports external CSV overrides.
  3. `MarketDataFeed.as_of(t)` physically prevents access to any data `> t`.
**Plans**: 2 plans

Plans:
- [ ] 01-01: Domain models (`src/models.py`) and 50-client profile generator (`src/market/clients.py`)
- [ ] 01-02: Market data generator & zero-look-ahead feed (`src/market/generator.py`, `src/market/data_feed.py`)

### Phase 2: Multi-Agent System & Compliance Gate
**Goal**: Implement the 5 specialized agents, event-triggered Gemini + deterministic fallback, unbypassable compliance gate, and atomic execution.
**Depends on**: Phase 1
**Requirements**: AGENT-01, AGENT-02, COMP-01, EXEC-01
**Success Criteria** (what must be TRUE):
  1. `ComplianceEngine` deterministically blocks prohibited sectors/tickers, concentration breaches, risk-tier violations, and insufficient cash.
  2. `ExecutionEngine` atomically settles trades with slippage/fees and never permits negative cash or negative holdings.
  3. Coordinator orchestrates Research, Risk, Portfolio, Compliance, and Execution with explicit Risk-veto and Compliance-block precedence.
**Plans**: 2 plans

Plans:
- [ ] 02-01: Gemini `httpx` + quant fallback (`src/agents/llm_client.py`), `ComplianceEngine` (`src/agents/compliance.py`), `ExecutionEngine` (`src/agents/execution.py`)
- [ ] 02-02: Research, Risk, Portfolio agents & Coordinator (`src/agents/research.py`, `risk.py`, `portfolio.py`, `coordinator.py`)

### Phase 3: Simulation, Audit Trail & Verification
**Goal**: Run the 50-client × 504-day simulation, persist the immutable audit ledger, generate the interactive Plotly dashboard, and prove all invariants via `pytest`.
**Depends on**: Phase 2
**Requirements**: SIM-01, SIM-02, TEST-01
**Success Criteria** (what must be TRUE):
  1. Full 50-client × 504-day simulation completes in <30s offline with 0 compliance breaches.
  2. SQLite + JSONL audit trail records every decision, veto, block, and fill.
  3. All unit, invariant, and adversarial stress tests pass via `pytest`.
**Plans**: 2 plans

Plans:
- [ ] 03-01: Simulation engine, metrics, SQLite/JSONL audit ledger, and Plotly HTML dashboard (`src/simulation/`, `src/reporting/`)
- [ ] 03-02: Comprehensive invariant, adversarial, and end-to-end test suite (`tests/`)

### Phase 4: Packaging, FastAPI & Submission Docs
**Goal**: Package reproducible Docker + Makefile execution, optional FastAPI server, `README.md`, and <=800-word `SUBMISSION.md`.
**Depends on**: Phase 3
**Requirements**: OPS-01
**Success Criteria** (what must be TRUE):
  1. `make run` and `docker run` build and execute end-to-end within 3 minutes.
  2. `README.md` and `SUBMISSION.md` satisfy all Yubi Challenge mandates.
**Plans**: 1 plan

Plans:
- [ ] 04-01: FastAPI server (`src/api/app.py`), `Dockerfile`, `Makefile`, `README.md`, `SUBMISSION.md`, and full verification

## Progress

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Financial Foundation & Market Data | 0/2 | Not started | - |
| 2. Multi-Agent System & Compliance Gate | 0/2 | Not started | - |
| 3. Simulation, Audit Trail & Verification | 0/2 | Not started | - |
| 4. Packaging, FastAPI & Submission Docs | 0/1 | Not started | - |
