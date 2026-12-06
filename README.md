<div align="center">

# Markowitz: Autonomous Portfolio Manager

**Multi-agent quantitative portfolio management for 50 client accounts over a 504-trading-day horizon — with zero look-ahead bias and unbypassable deterministic compliance.**

[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![SciPy SLSQP](https://img.shields.io/badge/Optimizer-SciPy%20SLSQP-8CAAE6?style=for-the-badge&logo=scipy&logoColor=white)](https://scipy.org/)
[![Docker Ready](https://img.shields.io/badge/Docker-Ready-2496ED?style=for-the-badge&logo=docker&logoColor=white)](Dockerfile)
[![Compliance Breaches](https://img.shields.io/badge/Executed%20Breaches-0-10B981?style=for-the-badge)](#empirical-benchmarks)

[Architecture](#architecture--agent-flow) · [Invariants](#non-negotiable-invariants) · [Benchmarks](#empirical-benchmarks) · [Quickstart](#quickstart) · [Web UI & API](#interactive-web-ui--api) · [Structure](#project-structure)

</div>

---

## Overview

**Markowitz** (`Yubi Problem 5`) is an autonomous, multi-agent portfolio management system designed to continuously manage **50 heterogeneous client mandates** (`LOW`, `MODERATE`, and `HIGH` risk tiers) across a **2-year (504-trading-day)** multi-regime market simulation.

Each client operates with isolated capital, custom sector/ticker restrictions, concentration ceilings, and liquidity floors. Every trading day, the system researches market regimes, computes risk-adjusted targets via constrained mean-variance optimization, enforces hard deterministic compliance rules outside any LLM context, and settles trades atomically.

> [!IMPORTANT]
> **Key Design Choice:** `ResearchAgent` uses **event-triggered** Gemini 2.5 Flash calls only on market-level regime shifts—with an automatic **deterministic quantitative fallback** when offline or keyless. This avoids 125,000+ redundant LLM calls, guarantees keyless Docker reproducibility, and executes the full 50-client × 504-day simulation in **~18 seconds**.

---

## Empirical Benchmarks

Measured locally on Python 3.12 in deterministic fallback mode (`50` clients × `504` trading days, 4-regime synthetic Cholesky market data):

| Metric | Measured Result |
| :--- | :--- |
| **Simulation Runtime** | `18.053s` |
| **Aggregate AUM** | `₹114,300,000` → `₹136,107,407.74` (**+19.08%** total return) |
| **Average Sharpe Ratio** | `0.246` *(6% risk-free baseline)* |
| **Average Max Drawdown** | `8.49%` |
| **Orders Filled** | `13,907` |
| **Orders Blocked by Compliance** | `632` |
| **RiskAgent Crash/Vol Vetoes** | `500` |
| **Failed Orders** | `0` |
| **Executed Compliance Breaches** | **`0`** |

---

## Architecture & Agent Flow

```mermaid
flowchart TD
    Feed["MarketDataFeed.as_of(t) — Strict Causal Cursor"] --> Research["ResearchAgent (1x / trading day)"]
    Research -->|"Regime shift (optional)"| Gemini["Gemini 2.5 Flash via httpx"]
    Research -->|"Offline / keyless"| Quant["Deterministic Quant Fallback"]
    Gemini --> Coord["Coordinator (Per-Client Dispatch)"]
    Quant --> Coord

    Coord --> Risk["RiskAgent: Realized Vol, VaR 95%, Max Drawdown, Crash Veto"]
    Risk --> Port["PortfolioAgent: SciPy SLSQP Optimizer + Drift Bands"]
    Port --> Comp["ComplianceEngine: Unbypassable Deterministic Rule Gate"]
    Comp -->|"Approved"| Exec["ExecutionEngine: Atomic Fills, Slippage, Fees, T+0"]
    Comp -->|"Rejected"| Audit["AuditLedger (SQLite + JSONL)"]
    Exec --> Audit

    Audit --> Dash["Plotly HTML Report (dashboard.html)"]
    Audit --> UI["FastAPI Interactive Web UI + API"]
```

---

## Non-Negotiable Invariants

1. **Zero Look-Ahead Bias** — `MarketDataFeed.history_as_of(date)` strictly enforces `date <= current_cursor`, raising `LookAheadBiasError` on any future query and safely handling `NaN` or missing-price days.
2. **Unbypassable Compliance Gate** — `ComplianceEngine` deterministically validates every `ProposedOrder` in pure Python before `ExecutionEngine` can touch capital—enforcing restricted sectors/tickers, single-asset caps, sector caps, asset-class ceilings, and cash/liquidity floors.
3. **Atomic Execution & Non-Negativity** — `ExecutionEngine` rejects any order without `ComplianceResult.approved == True`, sequences `SELL` orders before `BUY` orders, applies realistic transaction costs (`10 bps` fee + `5 bps` slippage), and guarantees `cash >= 0` and `holdings[t] >= 0`.
4. **Risk Veto Override** — `RiskAgent` vetoes override `ResearchAgent` optimism by scaling down equity ceilings during high-volatility, drawdown, or crash regimes.

---

## Quickstart

### Prerequisites
- **Python 3.12+**
- **[`uv`](https://docs.astral.sh/uv/)** *(used by `make install`; or `pip install -r requirements.txt` inside a virtualenv)*
- **Docker** *(optional, for containerized runs)*

### 1. Local Setup & One-Command Run
```bash
make install
make run
```
`make run` runs the full `pytest` invariant & adversarial suite, executes the 50-client × 504-day simulation, prints JSON metrics to stdout, and writes all artifacts to `output/`.

### 2. Run Verification Suite Only
```bash
make test
```

### 3. Docker Execution (Keyless & Reproducible)
```bash
make docker-build
make docker-run
```
Or invoke Docker directly:
```bash
docker build -t yubi-portfolio-p5 .
docker run --rm -v "$(pwd)/output:/app/output" yubi-portfolio-p5
```

### 4. Live Gemini Mode *(Optional)*
```bash
export GEMINI_API_KEY="your-key"
make run
```
Omit `GEMINI_API_KEY` to run in deterministic quantitative fallback mode with zero network dependencies.

### 5. Custom / Out-of-Sample Data
```bash
.venv/bin/python -m src.cli \
  --market-data path/to/out_of_sample.csv \
  --clients path/to/clients.json \
  --universe path/to/universe.json \
  --output output
```
> **Tip:** If `--universe` is omitted, unseen tickers in `--market-data` automatically receive inferred asset-class metadata. Pass `--days N` to customize the horizon when generating default synthetic market data.

---

## Interactive Web UI & API

Launch the FastAPI server after running a simulation:
```bash
make serve
# Serves at http://127.0.0.1:8000 (override with HOST=0.0.0.0 make serve)
```

- **Web App (`/`):** Interactive simulation runner, compliance stress tester, client mandate explorer, and live audit monitor.
- **Plotly Report (`/dashboard`):** Standalone multi-panel HTML performance dashboard (`output/dashboard.html`).

<details>
<summary><strong>Full FastAPI Endpoint Reference (13 Endpoints)</strong></summary>

| Endpoint | Method | Description |
| :--- | :--- | :--- |
| `/` | `GET` | Interactive Web UI (`src/api/ui.html`) |
| `/dashboard` | `GET` | Self-contained Plotly HTML report (`output/dashboard.html`) |
| `/summary` | `GET` | Aggregate simulation metrics JSON |
| `/aum-curve` | `GET` | Daily aggregate AUM time series |
| `/clients` | `GET` | All 50 client reports and final portfolio metrics |
| `/clients/{client_id}/profile` | `GET` | Client mandate, restrictions, and current holdings |
| `/events` | `GET` | Filterable audit ledger events |
| `/clients/{client_id}/events` | `GET` | Per-client decision, veto, compliance block, and fill log |
| `/api/simulate` | `POST` | Trigger a custom simulation run from the UI |
| `/api/test-compliance` | `POST` | Stress-test compliance rules against a proposed trade |
| `/export/clients.csv` | `GET` | Download `client_reports.csv` |
| `/export/summary.json` | `GET` | Download `summary.json` |
| `/health` | `GET` | Service health check |

</details>

---

## Generated Artifacts (`output/`)

| Artifact | Format | Purpose |
| :--- | :--- | :--- |
| `summary.json` | JSON | Aggregate AUM, return, Sharpe, drawdown, compliance, and execution counts |
| `client_reports.csv` | CSV | Per-client final NAV, return, Sharpe ratio, max drawdown, and breach count |
| `aum_curve.csv` | CSV | Daily aggregate AUM across all 50 accounts |
| `audit.db` | SQLite | Queryable audit ledger of every agent event, veto, block, and fill |
| `audit.jsonl` | JSONL | Line-delimited JSON mirror of the audit ledger |
| `dashboard.html` | HTML | Standalone interactive Plotly performance dashboard |

---

## Project Structure

```text
.
├── src/
│   ├── models.py                 # Strict Pydantic v2 domain contracts
│   ├── cli.py                    # One-command CLI entrypoint
│   ├── market/                   # 50-client generator, 504-day market generator, causal MarketDataFeed
│   ├── agents/                   # Research, Risk, Portfolio (SLSQP), Compliance, Execution, Coordinator
│   ├── simulation/               # SimulationEngine + AuditLedger (SQLite & JSONL)
│   ├── reporting/                # Self-contained Plotly HTML dashboard generator
│   └── api/                      # FastAPI server (app.py) & interactive Web UI (ui.html)
├── tests/                        # Invariant, adversarial, simulation, API, audit, CLI & feed tests
├── Makefile                      # install, test, run, serve, docker-build, docker-run
├── Dockerfile                    # Keyless reproducible container build (Python 3.12-slim)
└── requirements.txt              # Pinned runtime & test dependencies
```

---

## Additional Documentation

- **[SUBMISSION.md](SUBMISSION.md)** — Problem definition, empirical benchmarks, 10× scalability trade-offs, and AI assistance audit log
- **[PRODUCT.md](PRODUCT.md)** — Product specification and user workflows
- **[DESIGN.md](DESIGN.md)** — Visual and UI design specification
