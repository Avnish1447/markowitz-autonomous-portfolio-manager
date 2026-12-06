"""50-client x 2-year continuous simulation engine with quantitative metrics & invariant checks."""

from __future__ import annotations

import json
import math
import time
import uuid
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.agents.compliance import ComplianceEngine
from src.agents.coordinator import Coordinator
from src.agents.execution import ExecutionEngine
from src.agents.llm_client import GeminiClient
from src.agents.portfolio import PortfolioAgent
from src.agents.research import ResearchAgent
from src.agents.risk import RiskAgent
from src.market.data_feed import MarketDataFeed
from src.market.universe import get_universe_map
from src.models import (
    AssetMetadata,
    AuditEvent,
    ClientProfile,
    ExecutionStatus,
    PortfolioState,
)
from src.simulation.audit import AuditLedger


def compute_client_metrics(
    client: ClientProfile,
    nav_series: list[float],
    risk_free_annual: float = 0.06,
) -> dict[str, Any]:
    init_val = float(client.initial_capital)
    arr = np.concatenate(([init_val], np.array(nav_series, dtype=float)))
    final_val = float(arr[-1])
    total_return = (final_val / init_val) - 1.0

    rets = np.diff(arr) / np.maximum(arr[:-1], 1e-8)
    n_days = len(rets)
    cagr = (
        ((final_val / init_val) ** (252.0 / max(1, n_days))) - 1.0
        if final_val > 0
        else -1.0
    )
    ann_vol = float(np.std(rets, ddof=1) * np.sqrt(252.0)) if n_days > 1 else 0.0

    rf_daily = risk_free_annual / 252.0
    excess = rets - rf_daily
    sharpe = float((np.mean(excess) * 252.0) / ann_vol) if ann_vol > 1e-8 else 0.0

    downside_sq = np.minimum(0.0, excess) ** 2
    downside_vol = float(np.sqrt(np.mean(downside_sq)) * np.sqrt(252.0)) if n_days > 1 else 0.0
    sortino = float((np.mean(excess) * 252.0) / downside_vol) if downside_vol > 1e-8 else sharpe

    peaks = np.maximum.accumulate(arr)
    drawdowns = (peaks - arr) / np.maximum(peaks, 1e-8)
    max_drawdown = float(np.max(drawdowns))
    var_95 = float(np.percentile(rets, 5)) if n_days > 0 else 0.0

    return {
        "client_id": client.client_id,
        "risk_tolerance": client.risk_tolerance.value,
        "initial_capital": round(init_val, 2),
        "final_value": round(final_val, 2),
        "total_return_pct": round(total_return * 100.0, 2),
        "cagr_pct": round(cagr * 100.0, 2),
        "annualized_vol_pct": round(ann_vol * 100.0, 2),
        "sharpe_ratio": round(sharpe, 3),
        "sortino_ratio": round(sortino, 3),
        "max_drawdown_pct": round(max_drawdown * 100.0, 2),
        "var_95_daily_pct": round(var_95 * 100.0, 3),
    }


class SimulationEngine:
    """Runs the 50-client autonomous portfolio simulation and verifies hard invariants."""

    def __init__(
        self,
        clients: list[ClientProfile],
        feed: MarketDataFeed,
        universe: dict[str, AssetMetadata] | None = None,
        output_dir: str | Path = "output",
        llm_client: GeminiClient | None = None,
    ) -> None:
        self.clients = clients
        self.feed = feed
        self.universe = universe if universe is not None else get_universe_map()
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

        self.llm = llm_client or GeminiClient()
        self.research = ResearchAgent(self.universe, llm=self.llm)
        self.risk = RiskAgent(self.universe)
        self.portfolio_agent = PortfolioAgent(self.universe)
        self.compliance = ComplianceEngine(self.universe)
        self.execution = ExecutionEngine()
        self.coordinator = Coordinator(
            self.research,
            self.risk,
            self.portfolio_agent,
            self.compliance,
            self.execution,
        )

    def _check_portfolio_invariants(
        self, client: ClientProfile, portfolio: PortfolioState
    ) -> list[str]:
        breaches: list[str] = []
        if not math.isfinite(portfolio.cash) or portfolio.cash < -1e-6:
            breaches.append(f"{client.client_id}: invalid/negative cash {portfolio.cash}")

        restricted_sectors = {s.lower() for s in client.restricted_sectors}
        for ticker, qty in portfolio.holdings.items():
            if not math.isfinite(qty) or qty < -1e-8:
                breaches.append(f"{client.client_id}: invalid/negative holding {ticker}={qty}")
            elif qty > 0:
                if ticker in client.restricted_tickers:
                    breaches.append(f"{client.client_id}: holds restricted ticker {ticker}")
                meta = self.universe.get(ticker)
                if meta:
                    tags = {meta.sector.lower(), *(t.lower() for t in meta.restricted_tags)}
                    if restricted_sectors & tags:
                        breaches.append(
                            f"{client.client_id}: holds restricted sector asset {ticker} ({tags & restricted_sectors})"
                        )
        return breaches

    def run(self, rebalance_every_days: int = 21) -> dict[str, Any]:
        if not self.clients:
            raise ValueError("SimulationEngine requires at least one client.")
        if rebalance_every_days < 1:
            raise ValueError("rebalance_every_days must be >= 1.")

        t0 = time.perf_counter()

        portfolios: dict[str, PortfolioState] = {
            c.client_id: PortfolioState(client_id=c.client_id, cash=c.initial_capital)
            for c in self.clients
        }
        nav_histories: dict[str, list[float]] = {c.client_id: [] for c in self.clients}
        peak_navs: dict[str, float] = {c.client_id: c.initial_capital for c in self.clients}
        aum_curve: list[dict[str, Any]] = []

        total_filled = 0
        total_blocked = 0
        total_failed = 0
        total_risk_vetoes = 0
        executed_compliance_breaches: list[str] = []

        n_days = len(self.feed.dates)
        with AuditLedger(self.output_dir) as ledger:
            for day_idx in range(n_days):
                snapshot = self.feed.snapshot(day_idx)
                research_report = self.research.analyze(self.feed, snapshot)
                force_rebal = (day_idx == 0) or (day_idx % rebalance_every_days == 0)

                ledger.record(
                    AuditEvent(
                        event_id=f"EVT-{uuid.uuid4().hex[:10]}",
                        sim_date=snapshot.date,
                        client_id="MARKET",
                        agent="ResearchAgent",
                        event_type="DAILY_RESEARCH",
                        payload={
                            "regime": research_report.regime.value,
                            "source": research_report.source,
                            "missing_tickers": research_report.flagged_missing_tickers,
                            "summary": research_report.market_summary,
                        },
                    )
                )

                day_aum = 0.0
                for client in self.clients:
                    pf = portfolios[client.client_id]
                    outcome = self.coordinator.process_client_day(
                        client=client,
                        portfolio=pf,
                        snapshot=snapshot,
                        research_report=research_report,
                        nav_history=nav_histories[client.client_id],
                        peak_nav=peak_navs[client.client_id],
                        force_rebalance=force_rebal,
                    )

                    nav_histories[client.client_id].append(outcome.nav)
                    peak_navs[client.client_id] = max(peak_navs[client.client_id], outcome.nav)
                    day_aum += outcome.nav

                    total_blocked += outcome.compliance_blocks
                    if outcome.risk_veto_triggered:
                        total_risk_vetoes += 1

                    for rec in outcome.receipts:
                        if rec.status == ExecutionStatus.FILLED:
                            total_filled += 1
                        elif rec.status == ExecutionStatus.FAILED:
                            total_failed += 1

                    executed_compliance_breaches.extend(
                        self._check_portfolio_invariants(client, pf)
                    )
                    ledger.record_many(outcome.events)

                aum_curve.append(
                    {"date": snapshot.date, "total_aum": round(day_aum, 2), "regime": snapshot.regime.value}
                )

        elapsed = round(time.perf_counter() - t0, 3)

        client_reports = [
            compute_client_metrics(c, nav_histories[c.client_id]) for c in self.clients
        ]
        reports_df = pd.DataFrame(client_reports)
        reports_df.to_csv(self.output_dir / "client_reports.csv", index=False)
        pd.DataFrame(aum_curve).to_csv(self.output_dir / "aum_curve.csv", index=False)

        total_init = sum(c.initial_capital for c in self.clients)
        total_final = sum(r["final_value"] for r in client_reports)
        summary = {
            "num_clients": len(self.clients),
            "num_trading_days": n_days,
            "elapsed_seconds": elapsed,
            "llm_mode": "gemini" if self.llm.is_enabled else "deterministic_fallback",
            "llm_calls_made": self.llm.calls_made,
            "total_initial_aum": round(total_init, 2),
            "total_final_aum": round(total_final, 2),
            "aggregate_return_pct": round(((total_final / total_init) - 1.0) * 100.0, 2),
            "avg_sharpe_ratio": round(float(reports_df["sharpe_ratio"].mean()), 3),
            "avg_max_drawdown_pct": round(float(reports_df["max_drawdown_pct"].mean()), 2),
            "total_orders_filled": total_filled,
            "total_orders_blocked_by_compliance": total_blocked,
            "total_orders_failed": total_failed,
            "total_risk_vetoes": total_risk_vetoes,
            "executed_compliance_breaches": len(executed_compliance_breaches),
            "breach_details": executed_compliance_breaches[:10],
        }
        (self.output_dir / "summary.json").write_text(
            json.dumps(summary, indent=2), encoding="utf-8"
        )
        return summary
