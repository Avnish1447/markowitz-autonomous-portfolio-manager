"""Deterministic, unbypassable ComplianceEngine enforcing client mandates and safety invariants."""

from __future__ import annotations

import math

from src.models import (
    AssetClass,
    AssetMetadata,
    ClientProfile,
    ComplianceResult,
    OrderAction,
    PortfolioState,
    ProposedOrder,
)


class ComplianceEngine:
    """
    Hard deterministic compliance gate.
    No LLM or PortfolioAgent output can bypass this layer before ExecutionEngine.
    """

    def __init__(
        self,
        universe: dict[str, AssetMetadata],
        fee_bps: float = 10.0,
        slippage_bps: float = 5.0,
    ) -> None:
        if (
            not math.isfinite(fee_bps)
            or fee_bps < 0
            or not math.isfinite(slippage_bps)
            or slippage_bps < 0
        ):
            raise ValueError(
                f"fee_bps and slippage_bps must be finite and non-negative, got fee_bps={fee_bps}, slippage_bps={slippage_bps}"
            )
        self.universe = universe
        self.fee_rate = fee_bps / 10_000.0
        self.slippage_rate = slippage_bps / 10_000.0

    def validate(
        self,
        order: ProposedOrder,
        client: ClientProfile,
        portfolio: PortfolioState,
        prices: dict[str, float],
        valuation_prices: dict[str, float] | None = None,
    ) -> ComplianceResult:
        violations: list[str] = []
        checked_rules: list[str] = [
            "CLIENT_PORTFOLIO_MATCH",
            "UNIVERSE_AND_PRICE",
            "RESTRICTED_TICKER",
            "RESTRICTED_SECTOR",
            "NO_SHORT_SELLING",
            "CASH_AND_LIQUIDITY_FLOOR",
            "SINGLE_ASSET_CAP",
            "SECTOR_CAP",
            "ASSET_CLASS_BOUNDS",
        ]

        if order.client_id != client.client_id or portfolio.client_id != client.client_id:
            violations.append(
                f"Client ID mismatch: order={order.client_id}, client={client.client_id}, portfolio={portfolio.client_id}."
            )
            return ComplianceResult(
                approved=False,
                order_id=order.order_id,
                client_id=client.client_id,
                violations=violations,
                checked_rules=checked_rules,
            )

        val_prices = valuation_prices if valuation_prices is not None else prices

        # 1. Universe & valid market price
        asset = self.universe.get(order.ticker)
        if asset is None:
            violations.append(f"Unknown ticker '{order.ticker}' not in approved universe.")
            return ComplianceResult(
                approved=False,
                order_id=order.order_id,
                client_id=client.client_id,
                violations=violations,
                checked_rules=checked_rules,
            )

        price = prices.get(order.ticker, 0.0)
        if not math.isfinite(price) or price <= 0 or not math.isfinite(order.quantity) or order.quantity <= 0:
            violations.append(f"Missing, non-finite, or non-positive market price/quantity for '{order.ticker}'.")
            return ComplianceResult(
                approved=False,
                order_id=order.order_id,
                client_id=client.client_id,
                violations=violations,
                checked_rules=checked_rules,
            )

        # 2. Restricted ticker check (applies to BUY; SELL is allowed to exit restricted holdings)
        if order.action == OrderAction.BUY and order.ticker in client.restricted_tickers:
            violations.append(
                f"Ticker '{order.ticker}' is explicitly restricted for client {client.client_id}."
            )

        # 3. Restricted sector / tag check (applies to BUY)
        if order.action == OrderAction.BUY:
            client_restricted = {s.lower() for s in client.restricted_sectors}
            asset_tags = {asset.sector.lower(), *(t.lower() for t in asset.restricted_tags)}
            overlap = client_restricted & asset_tags
            if overlap:
                violations.append(
                    f"Asset '{order.ticker}' violates restricted sectors/tags {sorted(overlap)}."
                )

        # 4. No short selling / sufficient holdings for SELL
        current_qty = portfolio.holdings.get(order.ticker, 0.0)
        if order.action == OrderAction.SELL and order.quantity > current_qty + 1e-8:
            violations.append(
                f"Insufficient holdings to SELL {order.quantity:.4f} of '{order.ticker}' (held: {current_qty:.4f})."
            )

        # Simulate post-trade portfolio state
        total_val = portfolio.total_value(val_prices)
        if total_val <= 0:
            violations.append("Portfolio total value is non-positive.")
            return ComplianceResult(
                approved=False,
                order_id=order.order_id,
                client_id=client.client_id,
                violations=violations,
                checked_rules=checked_rules,
            )

        gross = order.quantity * price
        est_cost = gross * (self.fee_rate + self.slippage_rate)

        post_holdings = dict(portfolio.holdings)
        if order.action == OrderAction.BUY:
            post_cash = portfolio.cash - (gross + est_cost)
            post_holdings[order.ticker] = current_qty + order.quantity
        else:
            post_cash = portfolio.cash + (gross - est_cost)
            post_holdings[order.ticker] = max(0.0, current_qty - order.quantity)

        # 5. Cash sufficiency & liquidity floor
        if post_cash < -1e-6:
            violations.append(
                f"Insufficient cash: order requires {gross + est_cost:.2f}, available {portfolio.cash:.2f}."
            )

        post_total = post_cash + sum(
            q * val_prices[t]
            for t, q in post_holdings.items()
            if q > 0 and t in val_prices and math.isfinite(val_prices[t]) and val_prices[t] > 0
        )
        if post_total > 0 and order.action == OrderAction.BUY:
            post_cash_pct = post_cash / post_total
            if post_cash_pct + 1e-6 < client.min_cash_pct:
                violations.append(
                    f"Post-trade cash {post_cash_pct:.2%} below liquidity floor {client.min_cash_pct:.2%}."
                )

        # 6. Single-asset concentration cap (on BUY)
        if post_total > 0 and order.action == OrderAction.BUY:
            post_asset_pct = (post_holdings.get(order.ticker, 0.0) * price) / post_total
            if post_asset_pct > client.max_single_asset_pct + 1e-4:
                violations.append(
                    f"Single-asset cap breach for '{order.ticker}': {post_asset_pct:.2%} > {client.max_single_asset_pct:.2%}."
                )

        # 7. Sector concentration cap (on BUY)
        if post_total > 0 and order.action == OrderAction.BUY:
            sector_val = sum(
                q * val_prices[t]
                for t, q in post_holdings.items()
                if q > 0 and t in val_prices and t in self.universe and self.universe[t].sector == asset.sector
            )
            post_sector_pct = sector_val / post_total
            if post_sector_pct > client.max_sector_pct + 1e-4:
                violations.append(
                    f"Sector cap breach for '{asset.sector}': {post_sector_pct:.2%} > {client.max_sector_pct:.2%}."
                )

        # 8. Asset-class ceiling check (on BUY)
        if post_total > 0 and order.action == OrderAction.BUY:
            if asset.asset_class == AssetClass.EQUITY:
                eq_val = sum(
                    q * val_prices[t]
                    for t, q in post_holdings.items()
                    if q > 0 and t in val_prices and t in self.universe and self.universe[t].asset_class == AssetClass.EQUITY
                )
                if (eq_val / post_total) > client.equity_bounds[1] + 1e-4:
                    violations.append(
                        f"Equity ceiling breach: {eq_val / post_total:.2%} > {client.equity_bounds[1]:.2%}."
                    )
            elif asset.asset_class == AssetClass.BOND:
                bd_val = sum(
                    q * val_prices[t]
                    for t, q in post_holdings.items()
                    if q > 0 and t in val_prices and t in self.universe and self.universe[t].asset_class == AssetClass.BOND
                )
                if (bd_val / post_total) > client.bond_bounds[1] + 1e-4:
                    violations.append(
                        f"Bond ceiling breach: {bd_val / post_total:.2%} > {client.bond_bounds[1]:.2%}."
                    )

        return ComplianceResult(
            approved=len(violations) == 0,
            order_id=order.order_id,
            client_id=client.client_id,
            violations=violations,
            checked_rules=checked_rules,
        )
