# Autonomous Portfolio Management System (Yubi Problem 5)

An autonomous, multi-agent portfolio management system engineered to continuously manage **50 distinct client accounts** over a **2-year (504-trading-day)** simulated horizon with **zero compliance breaches or unsuitable trades**.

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
  AuditLedger (SQLite + JSONL) + Interactive Plotly Dashboard (dashboard.html)
```

### Non-Negotiable Invariants
1. **Zero Look-Ahead Bias:** `MarketDataFeed.history_as_of(date)` raises `LookAheadBiasError` if any component queries beyond the active simulation cursor.
2. **Unbypassable Compliance Gate:** `ComplianceEngine` deterministically validates every `ProposedOrder` before `ExecutionEngine`—enforcing restricted sectors/tickers, single-asset caps, sector caps, asset-class ceilings, and cash/liquidity floors.
3. **Atomic Execution:** `ExecutionEngine` rejects any order without `ComplianceResult.approved == True` and guarantees `cash >= 0` and `holdings[t] >= 0`.
4. **Disagreement Resolution:** `RiskAgent` vetoes override `ResearchAgent` optimism by scaling down equity ceilings during volatility/drawdown/crash regimes.

## One-Command Execution (< 3 Minutes)

### Local (`make run`)
```bash
make install
make run
```
Runs the full `pytest` invariant & adversarial suite, executes the 50-client × 504-day simulation, prints quantitative metrics, and generates `output/dashboard.html`.

### Docker (`docker run`)
```bash
docker build -t yubi-portfolio-p5 .
docker run --rm -v $(pwd)/output:/app/output yubi-portfolio-p5
```

### Live Gemini Mode (Optional)
```bash
export GEMINI_API_KEY="your-key"
make run
```
When `GEMINI_API_KEY` is omitted, the system seamlessly runs in deterministic quantitative fallback mode with zero network dependencies.

### External Out-of-Sample Data
```bash
.venv/bin/python -m src.cli --market-data path/to/out_of_sample.csv --clients path/to/clients.json --universe path/to/universe.json --output output
```
If `--universe` is omitted, unseen tickers in `--market-data` automatically receive inferred asset-class metadata.

### Optional FastAPI Inspection Server
```bash
make serve
# Open http://localhost:8000/dashboard or http://localhost:8000/summary
```

## Project Structure

- `src/models.py` — Strict Pydantic v2 domain contracts
- `src/market/` — 50-client generator, 504-day multi-regime market generator, zero-look-ahead `MarketDataFeed`
- `src/agents/` — `ResearchAgent`, `RiskAgent`, `PortfolioAgent`, `ComplianceEngine`, `ExecutionEngine`, `Coordinator`, `GeminiClient`
- `src/simulation/` — `SimulationEngine`, `AuditLedger` (SQLite + JSONL)
- `src/reporting/` — Self-contained interactive Plotly HTML dashboard
- `src/api/app.py` — FastAPI inspection endpoints
- `tests/` — Unit, invariant, adversarial stress, and end-to-end simulation tests
