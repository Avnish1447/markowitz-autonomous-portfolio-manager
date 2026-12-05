"""Atomic simulated ExecutionEngine with slippage, transaction fees, and strict invariants."""

from __future__ import annotations

import math

from src.models import (
    ComplianceResult,
    ExecutionReceipt,
    ExecutionStatus,
    OrderAction,
    PortfolioState,
    ProposedOrder,
)


class ExecutionEngine:
    """Executes only compliance-approved orders atomically."""

    def __init__(self, fee_bps: float = 10.0, slippage_bps: float = 5.0) -> None:
        if (
            not math.isfinite(fee_bps)
            or fee_bps < 0
            or not math.isfinite(slippage_bps)
            or slippage_bps < 0
        ):
            raise ValueError(
                f"fee_bps and slippage_bps must be finite and non-negative, got fee_bps={fee_bps}, slippage_bps={slippage_bps}"
            )
        self.fee_rate = fee_bps / 10_000.0
        self.slippage_rate = slippage_bps / 10_000.0

    def execute(
        self,
        order: ProposedOrder,
        compliance: ComplianceResult,
        portfolio: PortfolioState,
        prices: dict[str, float],
    ) -> ExecutionReceipt:
        if (
            not compliance.approved
            or compliance.order_id != order.order_id
            or compliance.client_id != order.client_id
            or portfolio.client_id != order.client_id
        ):
            return ExecutionReceipt(
                order_id=order.order_id,
                client_id=order.client_id,
                date=order.date,
                ticker=order.ticker,
                action=order.action,
                quantity=order.quantity,
                fill_price=0.0,
                gross_amount=0.0,
                fee=0.0,
                slippage_cost=0.0,
                net_cash_delta=0.0,
                status=ExecutionStatus.REJECTED,
                reason="; ".join(compliance.violations) or "Compliance rejected or mismatched order",
            )

        market_price = prices.get(order.ticker, 0.0)
        if not math.isfinite(market_price) or market_price <= 0 or not math.isfinite(order.quantity) or order.quantity <= 0:
            return ExecutionReceipt(
                order_id=order.order_id,
                client_id=order.client_id,
                date=order.date,
                ticker=order.ticker,
                action=order.action,
                quantity=order.quantity,
                fill_price=0.0,
                gross_amount=0.0,
                fee=0.0,
                slippage_cost=0.0,
                net_cash_delta=0.0,
                status=ExecutionStatus.FAILED,
                reason=f"Missing or non-finite market price/quantity for {order.ticker}",
            )

        qty = round(order.quantity, 6)
        if qty <= 0:
            return ExecutionReceipt(
                order_id=order.order_id,
                client_id=order.client_id,
                date=order.date,
                ticker=order.ticker,
                action=order.action,
                quantity=qty,
                fill_price=0.0,
                gross_amount=0.0,
                fee=0.0,
                slippage_cost=0.0,
                net_cash_delta=0.0,
                status=ExecutionStatus.FAILED,
                reason=f"Order quantity rounds to zero for {order.ticker}",
            )

        if order.action == OrderAction.BUY:
            fill_price = market_price * (1.0 + self.slippage_rate)
            gross = qty * market_price
            slippage_cost = qty * (fill_price - market_price)
            fee = gross * self.fee_rate
            total_debit = round(gross + slippage_cost + fee, 2)

            if portfolio.cash < total_debit:
                return ExecutionReceipt(
                    order_id=order.order_id,
                    client_id=order.client_id,
                    date=order.date,
                    ticker=order.ticker,
                    action=order.action,
                    quantity=qty,
                    fill_price=round(fill_price, 4),
                    gross_amount=round(gross, 2),
                    fee=round(fee, 2),
                    slippage_cost=round(slippage_cost, 2),
                    net_cash_delta=0.0,
                    status=ExecutionStatus.FAILED,
                    reason="Atomic cash check failed",
                )

            portfolio.cash -= total_debit
            portfolio.holdings[order.ticker] = round(
                portfolio.holdings.get(order.ticker, 0.0) + qty, 6
            )
            net_cash_delta = -total_debit
        else:
            held = portfolio.holdings.get(order.ticker, 0.0)
            if held + 1e-8 < qty:
                return ExecutionReceipt(
                    order_id=order.order_id,
                    client_id=order.client_id,
                    date=order.date,
                    ticker=order.ticker,
                    action=order.action,
                    quantity=qty,
                    fill_price=0.0,
                    gross_amount=0.0,
                    fee=0.0,
                    slippage_cost=0.0,
                    net_cash_delta=0.0,
                    status=ExecutionStatus.FAILED,
                    reason="Atomic holdings check failed",
                )

            fill_price = market_price * (1.0 - self.slippage_rate)
            gross = qty * market_price
            slippage_cost = qty * (market_price - fill_price)
            fee = gross * self.fee_rate
            net_credit = round(gross - slippage_cost - fee, 2)

            remaining = round(held - qty, 6)
            if remaining <= 1e-8:
                portfolio.holdings.pop(order.ticker, None)
            else:
                portfolio.holdings[order.ticker] = remaining
            portfolio.cash += net_credit
            net_cash_delta = net_credit

        return ExecutionReceipt(
            order_id=order.order_id,
            client_id=order.client_id,
            date=order.date,
            ticker=order.ticker,
            action=order.action,
            quantity=qty,
            fill_price=round(fill_price, 4),
            gross_amount=round(gross, 2),
            fee=round(fee, 2),
            slippage_cost=round(slippage_cost, 2),
            net_cash_delta=net_cash_delta,
            status=ExecutionStatus.FILLED,
            reason="Executed",
        )
