"""Coordinator: orchestrates Research -> Risk -> Portfolio -> Compliance -> Execution with disagreement rules."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from src.agents.compliance import ComplianceEngine
from src.agents.execution import ExecutionEngine
from src.agents.portfolio import PortfolioAgent
from src.agents.research import ResearchAgent
from src.agents.risk import RiskAgent
from src.models import (
    AuditEvent,
    ClientProfile,
    ExecutionReceipt,
    ExecutionStatus,
    MarketSnapshot,
    PortfolioState,
    ResearchReport,
    RiskAssessment,
)


@dataclass
class DayClientOutcome:
    client_id: str
    date: str
    nav: float
    risk: RiskAssessment
    receipts: list[ExecutionReceipt] = field(default_factory=list)
    compliance_blocks: int = 0
    risk_veto_triggered: bool = False
    events: list[AuditEvent] = field(default_factory=list)


class Coordinator:
    """
    Coordinates the 5 specialized agents.
    Disagreement resolution:
      1. RiskAgent veto overrides ResearchAgent optimism (scales down equity ceiling).
      2. ComplianceEngine is an unbypassable deterministic gate before ExecutionEngine.
    """

    def __init__(
        self,
        research_agent: ResearchAgent,
        risk_agent: RiskAgent,
        portfolio_agent: PortfolioAgent,
        compliance_engine: ComplianceEngine,
        execution_engine: ExecutionEngine,
    ) -> None:
        self.research = research_agent
        self.risk = risk_agent
        self.portfolio = portfolio_agent
        self.compliance = compliance_engine
        self.execution = execution_engine

    def process_client_day(
        self,
        client: ClientProfile,
        portfolio: PortfolioState,
        snapshot: MarketSnapshot,
        research_report: ResearchReport,
        nav_history: list[float],
        peak_nav: float,
        force_rebalance: bool = False,
    ) -> DayClientOutcome:
        events: list[AuditEvent] = []
        risk_assessment = self.risk.assess(client, portfolio, snapshot, nav_history, peak_nav)

        if risk_assessment.veto_risk_assets:
            events.append(
                AuditEvent(
                    event_id=f"EVT-{uuid.uuid4().hex[:10]}",
                    sim_date=snapshot.date,
                    client_id=client.client_id,
                    agent="RiskAgent",
                    event_type="RISK_VETO",
                    payload={
                        "breaches": risk_assessment.breaches,
                        "recommended_scale": risk_assessment.recommended_risk_scale,
                    },
                )
            )

        orders, proposed_targets = self.portfolio.propose_rebalance(
            client=client,
            portfolio=portfolio,
            research=research_report,
            risk=risk_assessment,
            snapshot=snapshot,
            force_rebalance=force_rebalance,
        )

        receipts: list[ExecutionReceipt] = []
        blocks = 0

        val_prices = snapshot.valuation_prices or snapshot.prices
        for order in orders:
            comp = self.compliance.validate(
                order, client, portfolio, snapshot.prices, valuation_prices=val_prices
            )
            if not comp.approved:
                blocks += 1
                events.append(
                    AuditEvent(
                        event_id=f"EVT-{uuid.uuid4().hex[:10]}",
                        sim_date=snapshot.date,
                        client_id=client.client_id,
                        agent="ComplianceEngine",
                        event_type="ORDER_BLOCKED",
                        payload={
                            "order_id": order.order_id,
                            "ticker": order.ticker,
                            "action": order.action.value,
                            "violations": comp.violations,
                        },
                    )
                )

            receipt = self.execution.execute(order, comp, portfolio, snapshot.prices)
            receipts.append(receipt)

            if receipt.status == ExecutionStatus.FILLED:
                events.append(
                    AuditEvent(
                        event_id=f"EVT-{uuid.uuid4().hex[:10]}",
                        sim_date=snapshot.date,
                        client_id=client.client_id,
                        agent="ExecutionEngine",
                        event_type="ORDER_FILLED",
                        payload=receipt.model_dump(mode="json"),
                    )
                )
            elif receipt.status == ExecutionStatus.FAILED:
                events.append(
                    AuditEvent(
                        event_id=f"EVT-{uuid.uuid4().hex[:10]}",
                        sim_date=snapshot.date,
                        client_id=client.client_id,
                        agent="ExecutionEngine",
                        event_type="ORDER_FAILED",
                        payload=receipt.model_dump(mode="json"),
                    )
                )

        if proposed_targets and (
            not orders or any(r.status == ExecutionStatus.FILLED for r in receipts)
        ):
            portfolio.target_weights = proposed_targets
            portfolio.last_rebalance_date = snapshot.date

        nav = portfolio.total_value(val_prices)
        return DayClientOutcome(
            client_id=client.client_id,
            date=snapshot.date,
            nav=round(nav, 2),
            risk=risk_assessment,
            receipts=receipts,
            compliance_blocks=blocks,
            risk_veto_triggered=risk_assessment.veto_risk_assets,
            events=events,
        )
