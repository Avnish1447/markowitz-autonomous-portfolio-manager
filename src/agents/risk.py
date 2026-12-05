"""RiskAgent: portfolio volatility, VaR(95%), drawdown, concentration, and veto authority."""

from __future__ import annotations

import math

import numpy as np

from src.models import (
    AssetClass,
    AssetMetadata,
    ClientProfile,
    MarketRegime,
    MarketSnapshot,
    PortfolioState,
    RiskAssessment,
)


class RiskAgent:
    """Evaluates per-client portfolio risk and issues de-risking vetoes when limits are breached."""

    def __init__(self, universe: dict[str, AssetMetadata]) -> None:
        self.universe = universe

    def assess(
        self,
        client: ClientProfile,
        portfolio: PortfolioState,
        snapshot: MarketSnapshot,
        nav_history: list[float],
        peak_nav: float,
    ) -> RiskAssessment:
        prices = snapshot.valuation_prices or snapshot.prices
        weights = portfolio.current_weights(prices)
        non_cash_weights = {k: v for k, v in weights.items() if k != "CASH"}
        max_conc = max(non_cash_weights.values(), default=0.0)

        # Realized portfolio volatility & VaR(95%) from client NAV history
        if len(nav_history) >= 10:
            nav_arr = np.array(nav_history[-60:], dtype=float)
            rets = np.diff(nav_arr) / np.maximum(nav_arr[:-1], 1e-8)
            ann_vol = float(np.std(rets, ddof=1) * np.sqrt(252))
            var_95 = float(np.percentile(rets, 5))
        else:
            # Estimate ex-ante vol from asset metadata (diagonal variance matching PortfolioAgent)
            ann_vol = math.sqrt(
                sum(
                    (w * self.universe[t].annual_vol) ** 2
                    for t, w in non_cash_weights.items()
                    if t in self.universe
                )
            )
            var_95 = -1.645 * (ann_vol / np.sqrt(252))

        current_nav = portfolio.total_value(prices)
        drawdown = max(0.0, (peak_nav - current_nav) / peak_nav) if peak_nav > 0 else 0.0

        breaches: list[str] = []
        veto_risk_assets = False
        recommended_scale = 1.0

        if ann_vol > client.max_portfolio_vol:
            breaches.append(
                f"Realized vol {ann_vol:.2%} > ceiling {client.max_portfolio_vol:.2%}"
            )
            veto_risk_assets = True
            recommended_scale = min(recommended_scale, 0.6)

        max_dd_limit = 0.10 if client.risk_tolerance.value == "LOW" else 0.18 if client.risk_tolerance.value == "MODERATE" else 0.28
        if drawdown > max_dd_limit:
            breaches.append(f"Drawdown {drawdown:.2%} > limit {max_dd_limit:.2%}")
            veto_risk_assets = True
            recommended_scale = min(recommended_scale, 0.5)

        if snapshot.regime == MarketRegime.CRASH:
            breaches.append("Market regime CRASH active")
            veto_risk_assets = True
            recommended_scale = min(recommended_scale, 0.65)

        if max_conc > client.max_single_asset_pct + 0.02:
            breaches.append(
                f"Single-asset drift concentration {max_conc:.2%} > {client.max_single_asset_pct:.2%}"
            )

        # Check if equity exposure drifted above ceiling
        eq_weight = sum(
            w for t, w in non_cash_weights.items()
            if t in self.universe and self.universe[t].asset_class == AssetClass.EQUITY
        )
        if eq_weight > client.equity_bounds[1] + 0.02:
            breaches.append(f"Equity weight {eq_weight:.2%} > ceiling {client.equity_bounds[1]:.2%}")
            veto_risk_assets = True
            recommended_scale = min(recommended_scale, 0.85)

        return RiskAssessment(
            client_id=client.client_id,
            date=snapshot.date,
            annualized_vol=round(ann_vol, 5),
            var_95_daily=round(var_95, 5),
            current_drawdown=round(drawdown, 5),
            max_concentration_pct=round(max_conc, 5),
            breaches=breaches,
            veto_risk_assets=veto_risk_assets,
            recommended_risk_scale=recommended_scale,
        )
