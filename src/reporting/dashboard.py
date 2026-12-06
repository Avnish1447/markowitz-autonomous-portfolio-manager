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
        column_widths=[0.6, 0.4],
        subplot_titles=(
            f"Aggregate AUM Across {num_clients} Accounts",
            "Risk-Return Profile",
            "Total Return Distribution (%)",
            "Max Drawdown (%) by Risk Tier",
        ),
        vertical_spacing=0.14,
        horizontal_spacing=0.08,
    )

    # 1. AUM Curve
    fig.add_trace(
        go.Scatter(
            x=aum_df["date"],
            y=aum_df["total_aum"],
            mode="lines",
            name="Total AUM",
            line=dict(color="#1F2A44", width=2.4),
            fill="tozeroy",
            fillcolor="rgba(198, 167, 94, 0.16)",
            hovertemplate="%{x}<br><b>₹%{y:,.0f}</b><extra></extra>",
        ),
        row=1,
        col=1,
    )

    # 2. Risk-Return Scatter
    tier_meta = {
        "LOW": {"label": "Low risk", "color": "#0F766E", "line": "#FCF9F4"},
        "MODERATE": {"label": "Moderate risk", "color": "#C6A75E", "line": "#7D5E1E"},
        "HIGH": {"label": "High risk", "color": "#B91C1C", "line": "#FCF9F4"},
    }
    for tier, meta in tier_meta.items():
        sub = clients_df[clients_df["risk_tolerance"] == tier]
        fig.add_trace(
            go.Scatter(
                x=sub["annualized_vol_pct"],
                y=sub["cagr_pct"],
                mode="markers",
                name=meta["label"],
                legendgroup=tier,
                text=sub["client_id"],
                marker=dict(
                    size=9,
                    color=meta["color"],
                    opacity=0.9,
                    line=dict(width=1, color=meta["line"]),
                ),
                hovertemplate="<b>%{text}</b><br>Vol: %{x:.2f}%<br>CAGR: %{y:.2f}%<extra></extra>",
            ),
            row=1,
            col=2,
        )

    # 3. Return Histogram
    fig.add_trace(
        go.Histogram(
            x=clients_df["total_return_pct"],
            nbinsx=15,
            name="Client returns",
            showlegend=False,
            marker=dict(color="#1F2A44", line=dict(color="#FCF9F4", width=1)),
        ),
        row=2,
        col=1,
    )

    # 4. Max Drawdown Boxplot by Tier
    for tier, meta in tier_meta.items():
        sub = clients_df[clients_df["risk_tolerance"] == tier]
        fig.add_trace(
            go.Box(
                y=sub["max_drawdown_pct"],
                name=meta["label"],
                legendgroup=tier,
                showlegend=False,
                marker_color=meta["color"],
            ),
            row=2,
            col=2,
        )

    title_text = (
        f"Autonomous Portfolio Management System<br>"
        f"<span style='font-size:13px;color:#505D75;font-weight:400;'>"
        f"{num_clients} accounts · {summary['num_trading_days']} trading days · "
        f"Return {summary['aggregate_return_pct']}% · Avg Sharpe {summary['avg_sharpe_ratio']} · "
        f"{summary['executed_compliance_breaches']} breaches</span>"
    )
    fig.update_layout(
        title=dict(text=title_text, font=dict(size=20, color="#1F2A44")),
        height=840,
        paper_bgcolor="#F4EFE6",
        plot_bgcolor="#FCF9F4",
        font=dict(
            family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
            color="#505D75",
            size=12,
        ),
        margin=dict(t=96, r=32, b=48, l=64),
        bargap=0.08,
        showlegend=True,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )
    fig.update_xaxes(gridcolor="#E7DEC9", zeroline=False, linecolor="#D9CEBC")
    fig.update_yaxes(gridcolor="#E7DEC9", zeroline=False, linecolor="#D9CEBC")
    fig.update_yaxes(tickprefix="₹", row=1, col=1)
    fig.update_annotations(font=dict(size=14, color="#1F2A44"))

    dashboard_path = out / "dashboard.html"
    fig.write_html(
        str(dashboard_path),
        include_plotlyjs=True,
        config={"displayModeBar": False, "responsive": True},
    )
    return dashboard_path
