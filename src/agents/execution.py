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

        if order.action == OrderAction.BUY:
            fill_price = market_price * (1.0 + self.slippage_rate)
            gross = order.quantity * market_price
            slippage_cost = order.quantity * (fill_price - market_price)
            fee = gross * self.fee_rate
            total_debit = gross + slippage_cost + fee

            if portfolio.cash + 1e-6 < total_debit:
                return ExecutionReceipt(
                    order_id=order.order_id,
                    client_id=order.client_id,
                    date=order.date,
                    ticker=order.ticker,
                    action=order.action,
                    quantity=order.quantity,
                    fill_price=fill_price,
                    gross_amount=gross,
                    fee=fee,
                    slippage_cost=slippage_cost,
                    net_cash_delta=0.0,
                    status=ExecutionStatus.FAILED,
                    reason="Atomic cash check failed",
                )

            portfolio.cash = max(0.0, portfolio.cash - total_debit)
            portfolio.holdings[order.ticker] = portfolio.holdings.get(order.ticker, 0.0) + order.quantity
            net_cash_delta = -total_debit
        else:
            held = portfolio.holdings.get(order.ticker, 0.0)
            if held + 1e-8 < order.quantity:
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
                    reason="Atomic holdings check failed",
                )

            fill_price = market_price * (1.0 - self.slippage_rate)
            gross = order.quantity * market_price
            slippage_cost = order.quantity * (market_price - fill_price)
            fee = gross * self.fee_rate
            net_credit = gross - slippage_cost - fee

            remaining = held - order.quantity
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
            quantity=round(order.quantity, 6),
            fill_price=round(fill_price, 4),
            gross_amount=round(gross, 2),
            fee=round(fee, 2),
            slippage_cost=round(slippage_cost, 2),
            net_cash_delta=round(net_cash_delta, 2),
            status=ExecutionStatus.FILLED,
            reason="Executed",
        )
