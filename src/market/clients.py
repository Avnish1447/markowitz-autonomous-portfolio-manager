"""Deterministic generator and loader for 50 diverse client profiles."""

from __future__ import annotations

import json
import random
from pathlib import Path

from src.models import ClientProfile, RiskTolerance


_RESTRICTION_POOLS = [
    [],
    ["tobacco"],
    ["tobacco", "alcohol"],
    ["fossil_fuels"],
    ["weapons", "gambling"],
    ["tobacco", "alcohol", "gambling"],
    ["tobacco", "fossil_fuels"],
]

_TICKER_RESTRICTION_POOLS = [
    [],
    [],
    [],
    ["ITC_EQ"],
    ["RELI_EQ"],
    ["HAL_EQ", "DELT_EQ"],
]


def generate_50_clients(seed: int = 42) -> list[ClientProfile]:
    """Create 50 distinct client profiles spanning conservative, balanced, growth, and restricted mandates."""
    rng = random.Random(seed)
    clients: list[ClientProfile] = []

    tier_cycle = [
        RiskTolerance.LOW,
        RiskTolerance.MODERATE,
        RiskTolerance.HIGH,
    ]

    for idx in range(1, 51):
        cid = f"C{idx:03d}"
        tier = tier_cycle[(idx - 1) % 3]
        capital_lakhs = rng.choice([8, 10, 12, 15, 20, 25, 30, 40, 50])
        initial_capital = float(capital_lakhs * 100_000)

        restricted_sectors = _RESTRICTION_POOLS[(idx - 1) % len(_RESTRICTION_POOLS)]
        restricted_tickers = _TICKER_RESTRICTION_POOLS[(idx - 1) % len(_TICKER_RESTRICTION_POOLS)]

        if tier == RiskTolerance.LOW:
            goal = rng.choice(["capital_preservation", "steady_income"])
            equity_bounds = (0.15, 0.35)
            bond_bounds = (0.40, 0.65)
            min_cash_pct = 0.15
            max_single_asset_pct = 0.15
            max_sector_pct = 0.35
            max_portfolio_vol = 0.11
            drift_thresh = 0.04
        elif tier == RiskTolerance.MODERATE:
            goal = rng.choice(["balanced_growth", "wealth_accumulation"])
            equity_bounds = (0.40, 0.65)
            bond_bounds = (0.20, 0.45)
            min_cash_pct = 0.08
            max_single_asset_pct = 0.20
            max_sector_pct = 0.40
            max_portfolio_vol = 0.17
            drift_thresh = 0.05
        else:
            goal = rng.choice(["aggressive_growth", "capital_appreciation"])
            equity_bounds = (0.60, 0.85)
            bond_bounds = (0.05, 0.30)
            min_cash_pct = 0.05
            max_single_asset_pct = 0.25
            max_sector_pct = 0.45
            max_portfolio_vol = 0.26
            drift_thresh = 0.06

        clients.append(
            ClientProfile(
                client_id=cid,
                name=f"Client_{cid}_{tier.value.title()}",
                initial_capital=initial_capital,
                risk_tolerance=tier,
                investment_goal=goal,
                horizon_years=2,
                restricted_sectors=list(restricted_sectors),
                restricted_tickers=list(restricted_tickers),
                max_single_asset_pct=max_single_asset_pct,
                max_sector_pct=max_sector_pct,
                equity_bounds=equity_bounds,
                bond_bounds=bond_bounds,
                min_cash_pct=min_cash_pct,
                max_portfolio_vol=max_portfolio_vol,
                rebalance_drift_threshold=drift_thresh,
            )
        )

    return clients


def save_clients(clients: list[ClientProfile], path: str | Path) -> None:
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = [c.model_dump(mode="json") for c in clients]
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def load_clients(path: str | Path) -> list[ClientProfile]:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return [ClientProfile.model_validate(item) for item in raw]
