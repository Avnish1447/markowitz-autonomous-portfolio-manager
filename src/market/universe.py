"""Investable multi-asset universe with sector and compliance restriction tags."""

from __future__ import annotations

import json
from pathlib import Path

from src.models import AssetClass, AssetMetadata

DEFAULT_UNIVERSE: list[AssetMetadata] = [
    # Equities - Core Sectors
    AssetMetadata(
        ticker="TCS_EQ",
        name="Tata Consultancy Services",
        asset_class=AssetClass.EQUITY,
        sector="it",
        restricted_tags=[],
        annual_drift=0.13,
        annual_vol=0.20,
    ),
    AssetMetadata(
        ticker="INFY_EQ",
        name="Infosys Ltd",
        asset_class=AssetClass.EQUITY,
        sector="it",
        restricted_tags=[],
        annual_drift=0.12,
        annual_vol=0.22,
    ),
    AssetMetadata(
        ticker="HDFC_EQ",
        name="HDFC Bank Ltd",
        asset_class=AssetClass.EQUITY,
        sector="banking",
        restricted_tags=[],
        annual_drift=0.11,
        annual_vol=0.19,
    ),
    AssetMetadata(
        ticker="ICICI_EQ",
        name="ICICI Bank Ltd",
        asset_class=AssetClass.EQUITY,
        sector="banking",
        restricted_tags=[],
        annual_drift=0.14,
        annual_vol=0.23,
    ),
    AssetMetadata(
        ticker="SUNP_EQ",
        name="Sun Pharmaceutical",
        asset_class=AssetClass.EQUITY,
        sector="pharma",
        restricted_tags=[],
        annual_drift=0.11,
        annual_vol=0.21,
    ),
    AssetMetadata(
        ticker="HIND_EQ",
        name="Hindustan Unilever",
        asset_class=AssetClass.EQUITY,
        sector="fmcg",
        restricted_tags=[],
        annual_drift=0.09,
        annual_vol=0.16,
    ),
    AssetMetadata(
        ticker="RELI_EQ",
        name="Reliance Industries",
        asset_class=AssetClass.EQUITY,
        sector="energy",
        restricted_tags=["fossil_fuels"],
        annual_drift=0.13,
        annual_vol=0.24,
    ),
    AssetMetadata(
        ticker="ONGC_EQ",
        name="Oil & Natural Gas Corp",
        asset_class=AssetClass.EQUITY,
        sector="energy",
        restricted_tags=["fossil_fuels"],
        annual_drift=0.10,
        annual_vol=0.26,
    ),
    # Equities - Explicitly Restricted-Tag Industries (for compliance testing)
    AssetMetadata(
        ticker="ITC_EQ",
        name="ITC Limited",
        asset_class=AssetClass.EQUITY,
        sector="tobacco",
        restricted_tags=["tobacco"],
        annual_drift=0.12,
        annual_vol=0.18,
    ),
    AssetMetadata(
        ticker="VST_EQ",
        name="VST Industries",
        asset_class=AssetClass.EQUITY,
        sector="tobacco",
        restricted_tags=["tobacco"],
        annual_drift=0.10,
        annual_vol=0.22,
    ),
    AssetMetadata(
        ticker="UBBL_EQ",
        name="United Breweries",
        asset_class=AssetClass.EQUITY,
        sector="alcohol",
        restricted_tags=["alcohol"],
        annual_drift=0.11,
        annual_vol=0.23,
    ),
    AssetMetadata(
        ticker="HAL_EQ",
        name="Hindustan Aeronautics",
        asset_class=AssetClass.EQUITY,
        sector="defense",
        restricted_tags=["weapons", "defense"],
        annual_drift=0.16,
        annual_vol=0.28,
    ),
    AssetMetadata(
        ticker="DELT_EQ",
        name="Delta Corp",
        asset_class=AssetClass.EQUITY,
        sector="gambling",
        restricted_tags=["gambling"],
        annual_drift=0.08,
        annual_vol=0.32,
    ),
    # Fixed Income / Bonds
    AssetMetadata(
        ticker="GSEC_10Y",
        name="India 10Y Sovereign Bond ETF",
        asset_class=AssetClass.BOND,
        sector="sovereign_bond",
        restricted_tags=[],
        annual_drift=0.072,
        annual_vol=0.05,
    ),
    AssetMetadata(
        ticker="CORP_AAA",
        name="AAA Corporate Bond ETF",
        asset_class=AssetClass.BOND,
        sector="corporate_bond",
        restricted_tags=[],
        annual_drift=0.078,
        annual_vol=0.06,
    ),
    AssetMetadata(
        ticker="SDL_5Y",
        name="State Development Loan 5Y ETF",
        asset_class=AssetClass.BOND,
        sector="sovereign_bond",
        restricted_tags=[],
        annual_drift=0.074,
        annual_vol=0.045,
    ),
    # Cash Equivalents / T-Bills
    AssetMetadata(
        ticker="LIQUID_ETF",
        name="91-Day T-Bill Liquid ETF",
        asset_class=AssetClass.CASH_EQUIVALENT,
        sector="money_market",
        restricted_tags=[],
        annual_drift=0.064,
        annual_vol=0.01,
    ),
]


def get_universe_map() -> dict[str, AssetMetadata]:
    """Return mapping of ticker -> AssetMetadata."""
    return {asset.ticker: asset for asset in DEFAULT_UNIVERSE}


def load_universe(path: str | Path) -> dict[str, AssetMetadata]:
    """Load custom asset universe metadata from a JSON list of AssetMetadata."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    assets = [AssetMetadata.model_validate(item) for item in raw]
    return {a.ticker: a for a in assets}


def infer_universe_from_tickers(
    tickers: list[str],
    base_universe: dict[str, AssetMetadata] | None = None,
) -> dict[str, AssetMetadata]:
    """Merge known universe metadata with inferred metadata for unseen out-of-sample tickers."""
    known = dict(base_universe or get_universe_map())
    merged: dict[str, AssetMetadata] = {}
    for ticker in tickers:
        if ticker in known:
            merged[ticker] = known[ticker]
            continue
        upper = ticker.upper()
        if any(tok in upper for tok in ("LIQUID", "TBILL", "CASH", "MMF")):
            merged[ticker] = AssetMetadata(
                ticker=ticker,
                name=ticker,
                asset_class=AssetClass.CASH_EQUIVALENT,
                sector="money_market",
                annual_drift=0.064,
                annual_vol=0.01,
            )
        elif any(tok in upper for tok in ("BOND", "GSEC", "SDL", "TREASURY", "DEBT")):
            merged[ticker] = AssetMetadata(
                ticker=ticker,
                name=ticker,
                asset_class=AssetClass.BOND,
                sector="fixed_income",
                annual_drift=0.074,
                annual_vol=0.055,
            )
        else:
            merged[ticker] = AssetMetadata(
                ticker=ticker,
                name=ticker,
                asset_class=AssetClass.EQUITY,
                sector="general",
                annual_drift=0.11,
                annual_vol=0.22,
            )
    return merged
