"""Zero-look-ahead market data feed supporting bundled and out-of-sample CSVs."""

from __future__ import annotations

from pathlib import Path
import numpy as np
import pandas as pd

from src.models import MarketRegime, MarketSnapshot


class LookAheadBiasError(RuntimeError):
    """Raised if any component attempts to read market data beyond the active simulation cursor."""


class MarketDataFeed:
    """Strictly causal market data feed with `as_of(date)` isolation and missing-data resilience."""

    def __init__(self, df: pd.DataFrame) -> None:
        if "date" not in df.columns:
            raise ValueError("Market data CSV must contain a 'date' column.")
        clean = df.copy()
        clean["date"] = clean["date"].astype(str)
        clean = clean.sort_values("date").reset_index(drop=True)
        self._df = clean
        self._dates: list[str] = clean["date"].tolist()
        self._tickers: list[str] = [c for c in clean.columns if c != "date"]
        self._cursor_idx: int = 0

    @classmethod
    def from_csv(cls, path: str | Path) -> "MarketDataFeed":
        df = pd.read_csv(path)
        return cls(df)

    @property
    def dates(self) -> list[str]:
        return list(self._dates)

    @property
    def tickers(self) -> list[str]:
        return list(self._tickers)

    @property
    def current_date(self) -> str:
        return self._dates[self._cursor_idx]

    def set_cursor(self, idx: int) -> None:
        if idx < 0 or idx >= len(self._dates):
            raise IndexError(f"Cursor index {idx} out of range [0, {len(self._dates) - 1}]")
        self._cursor_idx = idx

    def history_as_of(self, date: str, lookback: int | None = None) -> pd.DataFrame:
        """Return historical DataFrame strictly <= `date` (and <= active cursor)."""
        if date > self.current_date:
            raise LookAheadBiasError(
                f"Look-ahead violation: requested {date} > active cursor {self.current_date}"
            )
        hist = self._df[self._df["date"] <= date]
        if lookback is not None and len(hist) > lookback:
            hist = hist.iloc[-lookback:]
        return hist.copy()

    def snapshot(self, idx: int) -> MarketSnapshot:
        """Advance cursor to `idx` and return the day's MarketSnapshot with missing-data detection."""
        self.set_cursor(idx)
        row = self._df.iloc[idx]
        date = str(row["date"])

        prices: dict[str, float] = {}
        missing_tickers: list[str] = []
        for t in self._tickers:
            val = row[t]
            if pd.isna(val) or float(val) <= 0:
                missing_tickers.append(t)
            else:
                prices[t] = float(val)

        daily_returns: dict[str, float] = {}
        if idx > 0:
            prev_row = self._df.iloc[idx - 1]
            for t in prices:
                prev_val = prev_row[t]
                if not pd.isna(prev_val) and float(prev_val) > 0:
                    daily_returns[t] = (prices[t] / float(prev_val)) - 1.0

        regime = self._detect_regime(idx)
        return MarketSnapshot(
            date=date,
            prices=prices,
            daily_returns=daily_returns,
            missing_tickers=missing_tickers,
            regime=regime,
        )

    def _detect_regime(self, idx: int) -> MarketRegime:
        if idx < 20:
            return MarketRegime.SIDEWAYS
        window = self._df.iloc[max(0, idx - 20) : idx + 1]
        eq_cols = [c for c in self._tickers if c.endswith("_EQ")]
        if not eq_cols:
            eq_cols = self._tickers
        eq_index = window[eq_cols].mean(axis=1, skipna=True)
        if len(eq_index) < 2 or eq_index.iloc[0] <= 0:
            return MarketRegime.SIDEWAYS
        ret_20d = float((eq_index.iloc[-1] / eq_index.iloc[0]) - 1.0)
        if ret_20d <= -0.08:
            return MarketRegime.CRASH
        if ret_20d <= -0.025:
            return MarketRegime.BEAR
        if ret_20d >= 0.025:
            return MarketRegime.BULL
        return MarketRegime.SIDEWAYS
