"""PortfolioAgent: constrained SciPy optimization and drift-band rebalancing."""

from __future__ import annotations

import math
import uuid
import numpy as np
from scipy.optimize import minimize

from src.models import (
    AssetClass,
    AssetMetadata,
    ClientProfile,
    MarketSnapshot,
    OrderAction,
    PortfolioState,
    ProposedOrder,
    ResearchReport,
    RiskAssessment,
)


class PortfolioAgent:
    """Computes constrained target weights and generates rebalance orders when drift exceeds threshold."""

    def __init__(
        self,
        universe: dict[str, AssetMetadata],
        fee_bps: float = 10.0,
        slippage_bps: float = 5.0,
    ) -> None:
        self.universe = universe
        self.fee_rate = fee_bps / 10_000.0
        self.slippage_rate = slippage_bps / 10_000.0

    def compute_target_weights(
        self,
        client: ClientProfile,
        research: ResearchReport,
        risk: RiskAssessment,
        snapshot: MarketSnapshot,
    ) -> dict[str, float]:
        client_restricted_sectors = {s.lower() for s in client.restricted_sectors}
        eligible: list[str] = []
        for t, meta in self.universe.items():
            if t in snapshot.missing_tickers or t not in snapshot.prices:
                continue
            if t in client.restricted_tickers:
                continue
            tags = {meta.sector.lower(), *(tag.lower() for tag in meta.restricted_tags)}
            if client_restricted_sectors & tags:
                continue
            eligible.append(t)

        if not eligible:
            return {}

        n = len(eligible)
        scores = np.array([research.asset_scores.get(t, 0.0) for t in eligible], dtype=float)
        vols = np.array([self.universe[t].annual_vol for t in eligible], dtype=float)

        # Risk aversion parameter
        risk_aversion = (
            6.0 if client.risk_tolerance.value == "LOW"
            else 3.0 if client.risk_tolerance.value == "MODERATE"
            else 1.5
        )
        if risk.veto_risk_assets:
            risk_aversion *= 2.0

        # Investable weight budget (leaving at least min_cash_pct + 1% fee/drift buffer)
        cash_buffer = min(0.50, client.min_cash_pct + 0.015)
        investable = 1.0 - cash_buffer

        eq_idx = [i for i, t in enumerate(eligible) if self.universe[t].asset_class == AssetClass.EQUITY]
        bd_idx = [i for i, t in enumerate(eligible) if self.universe[t].asset_class == AssetClass.BOND]

        eq_min, eq_max = client.equity_bounds
        if risk.veto_risk_assets:
            eq_max = max(eq_min, eq_max * risk.recommended_risk_scale)
        eq_min = min(eq_min, investable)
        eq_max = min(eq_max, investable)

        bd_min, bd_max = client.bond_bounds
        bd_min = min(bd_min, investable)
        bd_max = min(bd_max, investable)

        # Bounds per asset (respecting single-asset cap minus small safety margin)
        cap = max(0.01, client.max_single_asset_pct - 0.005)
        bounds = [(0.0, cap) for _ in range(n)]

        def objective(w: np.ndarray) -> float:
            port_ret = float(np.dot(w, scores))
            port_var = float(np.sum((w * vols) ** 2))
            return -(port_ret - 0.5 * risk_aversion * port_var)

        constraints: list[dict] = [
            {"type": "eq", "fun": lambda w: np.sum(w) - investable},
        ]
        if eq_idx:
            constraints.append({"type": "ineq", "fun": lambda w, idx=eq_idx: np.sum(w[idx]) - eq_min})
            constraints.append({"type": "ineq", "fun": lambda w, idx=eq_idx: eq_max - np.sum(w[idx])})
        if bd_idx:
            constraints.append({"type": "ineq", "fun": lambda w, idx=bd_idx: np.sum(w[idx]) - bd_min})
            constraints.append({"type": "ineq", "fun": lambda w, idx=bd_idx: bd_max - np.sum(w[idx])})

        # Sector caps
        sectors: dict[str, list[int]] = {}
        for i, t in enumerate(eligible):
            sectors.setdefault(self.universe[t].sector, []).append(i)
        sec_cap = max(0.05, client.max_sector_pct - 0.01)
        for sec_indices in sectors.values():
            constraints.append(
                {"type": "ineq", "fun": lambda w, idx=sec_indices: sec_cap - np.sum(w[idx])}
            )

        x0 = np.full(n, investable / n)
        res = minimize(
            objective,
            x0,
            method="SLSQP",
            bounds=bounds,
            constraints=constraints,
            options={"maxiter": 25, "ftol": 1e-4},
        )

        if res.success and np.all(np.isfinite(res.x)):
            raw_w = np.clip(res.x, 0.0, cap)
            s = float(np.sum(raw_w))
            if s > investable and s > 0:
                raw_w = raw_w * (investable / s)
            return {t: round(float(raw_w[i]), 5) for i, t in enumerate(eligible) if raw_w[i] > 0.005}

        # Fallback: feasible equal-weight within equity/bond/sector caps
        fallback: dict[str, float] = {}
        eq_target = 0.5 * (eq_min + eq_max) if eq_idx else 0.0
        bd_target = min(bd_max, max(bd_min, investable - eq_target)) if bd_idx else 0.0
        sector_used: dict[str, float] = {}
        if eq_idx and eq_target > 0:
            per_eq = min(cap, eq_target / len(eq_idx))
            for i in eq_idx:
                sec = self.universe[eligible[i]].sector
                avail_sec = max(0.0, sec_cap - sector_used.get(sec, 0.0))
                w_val = min(per_eq, avail_sec)
                if w_val > 0.005:
                    fallback[eligible[i]] = round(w_val, 5)
                    sector_used[sec] = sector_used.get(sec, 0.0) + w_val
        if bd_idx and bd_target > 0:
            per_bd = min(cap, bd_target / len(bd_idx))
            for i in bd_idx:
                sec = self.universe[eligible[i]].sector
                avail_sec = max(0.0, sec_cap - sector_used.get(sec, 0.0))
                w_val = min(per_bd, avail_sec)
                if w_val > 0.005:
                    fallback[eligible[i]] = round(w_val, 5)
                    sector_used[sec] = sector_used.get(sec, 0.0) + w_val
        return fallback

    def propose_rebalance(
        self,
        client: ClientProfile,
        portfolio: PortfolioState,
        research: ResearchReport,
        risk: RiskAssessment,
        snapshot: MarketSnapshot,
        force_rebalance: bool = False,
    ) -> tuple[list[ProposedOrder], dict[str, float] | None]:
        """Compute proposed rebalance orders and target weights without mutating portfolio."""
        prices = snapshot.prices
        val_prices = snapshot.valuation_prices or snapshot.prices
        total_val = portfolio.total_value(val_prices)
        if total_val <= 0:
            return [], None

        current_w = portfolio.current_weights(val_prices)
        is_initial = len(portfolio.holdings) == 0

        # Avoid redundant daily SLSQP solves during sustained CRASH/veto regimes once already de-risked
        eq_weight = sum(
            current_w.get(t, 0.0)
            for t in current_w
            if t != "CASH" and t in self.universe and self.universe[t].asset_class == AssetClass.EQUITY
        )
        derisk_needed = risk.veto_risk_assets and (
            eq_weight > client.equity_bounds[0] + 0.03
        )

        if not is_initial and not force_rebalance and not derisk_needed:
            # Check max drift against existing target_weights
            max_drift = max(
                (abs(current_w.get(t, 0.0) - portfolio.target_weights.get(t, 0.0))
                 for t in set(current_w) | set(portfolio.target_weights) if t != "CASH"),
                default=0.0,
            )
            if max_drift < client.rebalance_drift_threshold:
                return [], None

        target_w = self.compute_target_weights(client, research, risk, snapshot)
        if not target_w:
            return [], None

        sells: list[ProposedOrder] = []
        buys: list[ProposedOrder] = []
        min_trade_val = max(1000.0, total_val * 0.005)

        all_tickers = set(portfolio.holdings.keys()) | set(target_w.keys())
        for t in sorted(all_tickers):
            if t not in prices or prices[t] <= 0:
                continue
            price = prices[t]
            curr_val = portfolio.holdings.get(t, 0.0) * price
            tgt_val = target_w.get(t, 0.0) * total_val
            diff = tgt_val - curr_val

            if abs(diff) < min_trade_val:
                continue

            if diff < 0:
                qty = min(portfolio.holdings.get(t, 0.0), abs(diff) / price)
                if qty > 1e-4:
                    sells.append(
                        ProposedOrder(
                            order_id=f"ORD-{uuid.uuid4().hex[:10]}",
                            client_id=client.client_id,
                            date=snapshot.date,
                            ticker=t,
                            action=OrderAction.SELL,
                            quantity=round(qty, 4),
                            estimated_price=price,
                            reason="Rebalance trim / risk reduction" if risk.veto_risk_assets else "Rebalance trim",
                        )
                    )
            else:
                qty = diff / price
                if qty > 1e-4:
                    buys.append(
                        ProposedOrder(
                            order_id=f"ORD-{uuid.uuid4().hex[:10]}",
                            client_id=client.client_id,
                            date=snapshot.date,
                            ticker=t,
                            action=OrderAction.BUY,
                            quantity=round(qty, 4),
                            estimated_price=price,
                            reason="Initial allocation" if is_initial else "Rebalance target alignment",
                        )
                    )

        # Size BUY orders against projected cash after actual proposed SELLs and est. fees+slippage
        cost_rate = self.fee_rate + self.slippage_rate
        if buys:
            sell_gross = sum(o.quantity * o.estimated_price for o in sells)
            sell_cost = sell_gross * cost_rate
            avail_cash = portfolio.cash + sell_gross - sell_cost
            post_sell_total = total_val - sell_cost

            denom = 1.0 + cost_rate * (1.0 - client.min_cash_pct)
            max_buy_gross = max(0.0, (avail_cash - client.min_cash_pct * post_sell_total) / denom)
            total_buy_gross = sum(o.quantity * o.estimated_price for o in buys)

            if total_buy_gross > max_buy_gross:
                if max_buy_gross <= 0.0:
                    buys = []
                else:
                    scale = (max_buy_gross / total_buy_gross) * (1.0 - 1e-6)
                    scaled_buys: list[ProposedOrder] = []
                    for o in buys:
                        scaled_qty = math.floor(o.quantity * scale * 10_000.0) / 10_000.0
                        if scaled_qty > 1e-4:
                            scaled_buys.append(o.model_copy(update={"quantity": scaled_qty}))
                    buys = scaled_buys

        # Always execute SELLs before BUYs to free cash cleanly
        return sells + buys, target_w

    def propose_orders(
        self,
        client: ClientProfile,
        portfolio: PortfolioState,
        research: ResearchReport,
        risk: RiskAssessment,
        snapshot: MarketSnapshot,
        force_rebalance: bool = False,
    ) -> list[ProposedOrder]:
        orders, _ = self.propose_rebalance(
            client=client,
            portfolio=portfolio,
            research=research,
            risk=risk,
            snapshot=snapshot,
            force_rebalance=force_rebalance,
        )
        return orders
