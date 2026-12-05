"""Generates a self-contained interactive Plotly HTML dashboard from simulation outputs."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots


def generate_dashboard(output_dir: str | Path, summary: dict[str, Any]) -> Path:
    out = Path(output_dir)
    aum_df = pd.read_csv(out / "aum_curve.csv")
    clients_df = pd.read_csv(out / "client_reports.csv")

    num_clients = summary.get("num_clients", len(clients_df))
    fig = make_subplots(
        rows=2,
        cols=2,
        subplot_titles=(
            f"Aggregate AUM Across {num_clients} Accounts (2-Year Horizon)",
            "Risk-Return Profile by Client Tier",
            f"Total Return Distribution (%) Across {num_clients} Clients",
            "Max Drawdown (%) by Risk Tolerance",
        ),
        vertical_spacing=0.14,
        horizontal_spacing=0.10,
    )

    # 1. AUM Curve
    fig.add_trace(
        go.Scatter(
            x=aum_df["date"],
            y=aum_df["total_aum"],
            mode="lines",
            name="Total AUM (INR)",
            line=dict(color="#2563eb", width=2.5),
        ),
        row=1,
        col=1,
    )

    # 2. Risk-Return Scatter
    tier_colors = {"LOW": "#10b981", "MODERATE": "#f59e0b", "HIGH": "#ef4444"}
    for tier in ["LOW", "MODERATE", "HIGH"]:
        sub = clients_df[clients_df["risk_tolerance"] == tier]
        fig.add_trace(
            go.Scatter(
                x=sub["annualized_vol_pct"],
                y=sub["cagr_pct"],
                mode="markers",
                name=f"{tier} Risk",
                text=sub["client_id"],
                marker=dict(size=10, color=tier_colors[tier], opacity=0.85),
            ),
            row=1,
            col=2,
        )

    # 3. Return Histogram
    fig.add_trace(
        go.Histogram(
            x=clients_df["total_return_pct"],
            nbinsx=15,
            name="Client Returns",
            marker_color="#6366f1",
        ),
        row=2,
        col=1,
    )

    # 4. Max Drawdown Boxplot by Tier
    for tier in ["LOW", "MODERATE", "HIGH"]:
        sub = clients_df[clients_df["risk_tolerance"] == tier]
        fig.add_trace(
            go.Box(
                y=sub["max_drawdown_pct"],
                name=f"{tier} MDD",
                marker_color=tier_colors[tier],
            ),
            row=2,
            col=2,
        )

    title_text = (
        f"Autonomous Portfolio Management System ({num_clients} Clients | {summary['num_trading_days']} Days) — "
        f"Return: {summary['aggregate_return_pct']}% | Avg Sharpe: {summary['avg_sharpe_ratio']} | "
        f"Compliance Breaches: {summary['executed_compliance_breaches']}"
    )
    fig.update_layout(
        title_text=title_text,
        height=850,
        template="plotly_white",
        showlegend=True,
    )

    dashboard_path = out / "dashboard.html"
    fig.write_html(str(dashboard_path), include_plotlyjs=True)
    return dashboard_path
