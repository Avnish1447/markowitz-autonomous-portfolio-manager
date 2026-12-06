# Autonomous Multi-Agent Portfolio Management System (Yubi Problem 5)

An autonomous, multi-agent portfolio management system engineered to continuously manage **50 distinct client accounts** over a **2-year (504-trading-day)** simulated horizon with **zero compliance breaches or unsuitable trades**.

---

## Architecture & Agent Flow

```text
MarketDataFeed.as_of(t)  [Strict causal cursor — zero look-ahead bias]
        │
        ▼ (1x per trading day)
  ResearchAgent ────► [Event-triggered Gemini 2.5 Flash via httpx]
        │             [Automatic deterministic quant fallback when offline]
        ▼
  Coordinator (per client)
   ├──► RiskAgent         (Realized Vol, VaR 95%, Max Drawdown, Crash Veto)
   ├──► PortfolioAgent    (SciPy SLSQP Constrained Optimizer + Drift Bands)
   ├──► ComplianceEngine  (UNBYPASSABLE deterministic rule gate)
   └──► ExecutionEngine   (Atomic fills, slippage, fees, T+0 cash settlement)
        │
        ▼
  AuditLedger (SQLite + JSONL) + Interactive Plotly Dashboard + FastAPI Web UI
```

### Non-Negotiable Invariants
1. **Zero Look-Ahead Bias:** `MarketDataFeed.history_as_of(date)` raises `LookAheadBiasError` if any component queries beyond the active simulation cursor, and safely handles `NaN`/missing prices.
2. **Unbypassable Compliance Gate:** `ComplianceEngine` deterministically validates every `ProposedOrder` outside any LLM context before `ExecutionEngine`—enforcing restricted sectors/tickers, single-asset caps, sector caps, asset-class ceilings, and cash/liquidity floors.
3. **Atomic Execution:** `ExecutionEngine` rejects any order without `ComplianceResult.approved == True` and guarantees `cash >= 0` and `holdings[t] >= 0` (no shorting, 10 bps fee + 5 bps slippage).
4. **Disagreement Resolution:** `RiskAgent` vetoes override `ResearchAgent` optimism by scaling down equity ceilings during volatility, drawdown, or crash regimes.

---

## Quickstart

### Prerequisites
- **Python 3.12+**
- **[`uv`](https://docs.astral.sh/uv/)** (used by `make install`; or `pip install -r requirements.txt` in a virtualenv)
- **Docker** (optional, for containerized execution)

### 1. Local Setup & One-Command Run
```bash
make install
make run
```
`make run` executes the full `pytest` suite, runs the 50-client × 504-day simulation, prints JSON summary metrics, and writes all artifacts to `output/`.

### 2. Run Tests Only
```bash
make test
```

### 3. Docker Execution
```bash
make docker-build
make docker-run
```
Or directly with `docker`:
```bash
docker build -t yubi-portfolio-p5 .
docker run --rm -v "$(pwd)/output:/app/output" yubi-portfolio-p5
```

### 4. Live Gemini Mode (Optional)
```bash
export GEMINI_API_KEY="your-key"
make run
```
When `GEMINI_API_KEY` is omitted, the system automatically runs in deterministic quantitative fallback mode with zero network dependencies.

### 5. External Out-of-Sample Data
```bash
.venv/bin/python -m src.cli \
  --market-data path/to/out_of_sample.csv \
  --clients path/to/clients.json \
  --universe path/to/universe.json \
  --output output
```
If `--universe` is omitted, unseen tickers in `--market-data` automatically receive inferred asset-class metadata. Pass `--days N` to control the synthetic horizon when generating default data.

---

## Interactive Web UI & Inspection API

Start the FastAPI server after running a simulation:
```bash
make serve
# Opens on http://127.0.0.1:8000 (override host with HOST=0.0.0.0 make serve)
```

| Endpoint | Method | Description |
| :--- | :--- | :--- |
| `/` | `GET` | Interactive Web UI (simulation runner, compliance stress tester, client accounts, audit monitor) |
| `/dashboard` | `GET` | Self-contained Plotly HTML performance report (`output/dashboard.html`) |
| `/summary` | `GET` | Simulation summary metrics JSON |
| `/aum-curve` | `GET` | Daily aggregate AUM time series |
| `/clients` | `GET` | All 50 client reports and final portfolio metrics |
| `/clients/{client_id}/profile` | `GET` | Individual client mandate, restrictions, and holdings |
| `/events` | `GET` | Filterable audit ledger events |
| `/clients/{client_id}/events` | `GET` | Per-client decision, veto, block, and fill history |
| `/api/simulate` | `POST` | Trigger a custom simulation run from the UI |
| `/api/test-compliance` | `POST` | Run an interactive compliance rule check against a proposed trade |
| `/export/clients.csv` | `GET` | Download `client_reports.csv` |
| `/export/summary.json` | `GET` | Download `summary.json` |
| `/health` | `GET` | Service health check |

---

## Generated Artifacts (`output/`)

| File | Description |
| :--- | :--- |
| `summary.json` | Aggregate AUM, return, Sharpe, drawdown, compliance, and execution counts |
| `client_reports.csv` | Per-client final NAV, return, Sharpe ratio, max drawdown, and breach count |
| `aum_curve.csv` | Daily aggregate AUM across all 50 accounts |
| `audit.db` | SQLite audit ledger of every agent event, veto, compliance block, and fill |
| `audit.jsonl` | Line-delimited JSON mirror of the audit ledger |
| `dashboard.html` | Standalone interactive Plotly report |

---

## Project Structure

- `src/models.py` — Strict Pydantic v2 domain contracts
- `src/cli.py` — One-command CLI entrypoint for simulation, verification, and reporting
- `src/market/` — 50-client generator, 504-day multi-regime market generator, zero-look-ahead `MarketDataFeed`, asset universe
- `src/agents/` — `ResearchAgent`, `RiskAgent`, `PortfolioAgent`, `ComplianceEngine`, `ExecutionEngine`, `Coordinator`, `GeminiClient`
- `src/simulation/` — `SimulationEngine`, `AuditLedger` (SQLite + JSONL)
- `src/reporting/` — Self-contained interactive Plotly HTML dashboard
- `src/api/` — FastAPI server (`app.py`) and interactive web interface (`ui.html`)
- `tests/` — Unit, invariant, adversarial stress, API, audit, CLI, and end-to-end simulation tests (`test_invariants.py`, `test_adversarial.py`, `test_simulation.py`, `test_api.py`, `test_audit.py`, `test_cli.py`, `test_market_feed.py`)

## Additional Documentation

- [SUBMISSION.md](SUBMISSION.md) — Problem definition, empirical benchmarks, scalability trade-offs, and AI assistance audit log
- [PRODUCT.md](PRODUCT.md) — Product specification and user workflows
- [DESIGN.md](DESIGN.md) — Visual and UI design specification
