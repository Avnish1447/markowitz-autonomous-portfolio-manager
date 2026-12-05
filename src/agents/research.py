"""ResearchAgent: causal market analysis, factor scoring, and event-triggered Gemini synthesis."""

from __future__ import annotations

import numpy as np

from src.agents.llm_client import GeminiClient
from src.market.data_feed import MarketDataFeed
from src.models import AssetMetadata, MarketRegime, MarketSnapshot, ResearchReport


class ResearchAgent:
    """Computes strictly causal asset scores and regime insights."""

    def __init__(
        self,
        universe: dict[str, AssetMetadata],
        llm: GeminiClient | None = None,
    ) -> None:
        self.universe = universe
        self.llm = llm or GeminiClient()
        self._last_regime: MarketRegime | None = None
        self._cached_llm_summary: str | None = None
        self._cached_sector_outlook: dict[str, str] = {}

    def analyze(self, feed: MarketDataFeed, snapshot: MarketSnapshot) -> ResearchReport:
        hist = feed.history_as_of(snapshot.date, lookback=60)
        asset_scores: dict[str, float] = {}

        for ticker, meta in self.universe.items():
            if ticker in snapshot.missing_tickers or ticker not in snapshot.prices:
                asset_scores[ticker] = -1.0
                continue
            if ticker not in hist.columns or len(hist) < 5:
                asset_scores[ticker] = meta.annual_drift
                continue

            series = hist[ticker].dropna().astype(float)
            series = series[series > 0]
            if len(series) < 5:
                asset_scores[ticker] = meta.annual_drift
                continue

            rets = series.pct_change().dropna()
            ann_vol = float(rets.std() * np.sqrt(252)) if len(rets) > 2 else meta.annual_vol
            mom_20 = float((series.iloc[-1] / series.iloc[max(0, len(series) - 21)]) - 1.0)
            mom_60 = float((series.iloc[-1] / series.iloc[0]) - 1.0)
            # Risk-adjusted momentum + prior drift
            raw_score = 0.5 * meta.annual_drift + 0.35 * mom_20 + 0.15 * mom_60 - 0.15 * ann_vol
            if not np.isfinite(raw_score):
                raw_score = meta.annual_drift
            asset_scores[ticker] = round(float(raw_score), 5)

        regime_changed = self._last_regime != snapshot.regime
        self._last_regime = snapshot.regime

        source = "deterministic"
        top_3 = sorted(asset_scores.items(), key=lambda x: x[1], reverse=True)[:3]
        top_str = ", ".join(f"{t} ({s:+.3f})" for t, s in top_3)
        market_summary = f"Top momentum/risk-adjusted assets: {top_str}"
        sector_outlook: dict[str, str] = {}

        if self.llm.is_enabled and (regime_changed or self._cached_llm_summary is None):
            sys_prompt = (
                "You are a quantitative Research Agent in an institutional portfolio system. "
                "Return JSON with keys: 'market_summary' (string, max 40 words) and "
                "'sector_outlook' (object mapping sector name to 'overweight'|'neutral'|'underweight')."
            )
            user_prompt = (
                f"Date: {snapshot.date}, Regime: {snapshot.regime.value}, "
                f"Missing tickers: {snapshot.missing_tickers}, "
                f"Top 5 asset scores: {sorted(asset_scores.items(), key=lambda x: x[1], reverse=True)[:5]}."
            )
            llm_out = self.llm.generate_json(sys_prompt, user_prompt)
            if isinstance(llm_out, dict) and "market_summary" in llm_out:
                self._cached_llm_summary = str(llm_out["market_summary"])
                raw_outlook = llm_out.get("sector_outlook", {})
                if isinstance(raw_outlook, dict):
                    self._cached_sector_outlook = {str(k): str(v) for k, v in raw_outlook.items()}
                source = "gemini"
            else:
                self._cached_llm_summary = None
                self._cached_sector_outlook = {}

        if self._cached_llm_summary:
            market_summary = self._cached_llm_summary
            sector_outlook = self._cached_sector_outlook
            if source == "deterministic":
                source = "gemini_cached"

        return ResearchReport(
            date=snapshot.date,
            regime=snapshot.regime,
            market_summary=market_summary,
            asset_scores=asset_scores,
            sector_outlook=sector_outlook,
            flagged_missing_tickers=list(snapshot.missing_tickers),
            source=source,
        )
