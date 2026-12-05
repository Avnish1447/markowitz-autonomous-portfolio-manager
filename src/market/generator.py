"""Multi-regime 2-year (504 trading days) market data generator."""

from __future__ import annotations

from pathlib import Path
import numpy as np
import pandas as pd

from src.market.universe import DEFAULT_UNIVERSE
from src.models import AssetClass


def generate_market_data(
    days: int = 504,
    start_date: str = "2024-01-01",
    seed: int = 2025,
    output_path: str | Path | None = None,
) -> pd.DataFrame:
    """
    Generate realistic correlated daily close prices across 4 market regimes:
      - Days 0..149:   Bull expansion
      - Days 150..249: Sideways / rate uncertainty
      - Days 250..309: Sharp market crash / drawdown stress (-22% equity shock)
      - Days 310..503: Recovery & moderate growth
    """
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range(start=start_date, periods=days)
    tickers = [a.ticker for a in DEFAULT_UNIVERSE]
    n_assets = len(tickers)

    # Build correlation matrix: equities correlated (~0.45), bonds mildly negative to equities (-0.15)
    corr = np.eye(n_assets)
    for i in range(n_assets):
        for j in range(i + 1, n_assets):
            ai, aj = DEFAULT_UNIVERSE[i], DEFAULT_UNIVERSE[j]
            if ai.asset_class == AssetClass.EQUITY and aj.asset_class == AssetClass.EQUITY:
                c = 0.65 if ai.sector == aj.sector else 0.40
            elif ai.asset_class == AssetClass.BOND and aj.asset_class == AssetClass.BOND:
                c = 0.75
            elif ai.asset_class == AssetClass.CASH_EQUIVALENT or aj.asset_class == AssetClass.CASH_EQUIVALENT:
                c = 0.05
            else:
                c = -0.15
            corr[i, j] = c
            corr[j, i] = c

    chol = np.linalg.cholesky(corr)
    prices = np.zeros((days, n_assets), dtype=float)
    # Initial prices in INR (between 250 and 3500)
    prices[0] = np.array([
        3800.0 if a.ticker == "TCS_EQ" else
        1550.0 if a.ticker == "INFY_EQ" else
        1620.0 if a.ticker == "HDFC_EQ" else
        1120.0 if a.ticker == "ICICI_EQ" else
        1480.0 if a.ticker == "SUNP_EQ" else
        2450.0 if a.ticker == "HIND_EQ" else
        2780.0 if a.ticker == "RELI_EQ" else
        260.0 if a.ticker == "ONGC_EQ" else
        460.0 if a.ticker == "ITC_EQ" else
        3400.0 if a.ticker == "VST_EQ" else
        1850.0 if a.ticker == "UBBL_EQ" else
        3200.0 if a.ticker == "HAL_EQ" else
        140.0 if a.ticker == "DELT_EQ" else
        100.0
        for a in DEFAULT_UNIVERSE
    ])

    dt = 1.0 / 252.0
    for t in range(1, days):
        z = chol @ rng.standard_normal(n_assets)
        # Regime multipliers
        if t < 150:
            eq_drift_mult, eq_vol_mult = 1.35, 0.90
        elif t < 250:
            eq_drift_mult, eq_vol_mult = 0.25, 1.05
        elif t < 310:
            eq_drift_mult, eq_vol_mult = -3.20, 1.85  # Crash stress regime
        else:
            eq_drift_mult, eq_vol_mult = 1.15, 1.00

        for i, asset in enumerate(DEFAULT_UNIVERSE):
            if asset.asset_class == AssetClass.EQUITY:
                mu = asset.annual_drift * eq_drift_mult
                sigma = asset.annual_vol * eq_vol_mult
            elif asset.asset_class == AssetClass.BOND:
                # Bonds rally slightly during equity crash (flight to safety)
                mu = asset.annual_drift * (1.4 if 250 <= t < 310 else 1.0)
                sigma = asset.annual_vol
            else:
                mu = asset.annual_drift
                sigma = asset.annual_vol

            ret = (mu - 0.5 * sigma**2) * dt + sigma * np.sqrt(dt) * z[i]
            prices[t, i] = max(1.0, prices[t - 1, i] * np.exp(ret))

    df = pd.DataFrame(np.round(prices, 2), columns=tickers)
    df.insert(0, "date", dates.strftime("%Y-%m-%d"))

    if output_path is not None:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(out, index=False)

    return df
