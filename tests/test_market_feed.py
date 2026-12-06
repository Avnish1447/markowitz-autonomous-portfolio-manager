"""Unit and regression tests for MarketDataFeed (BUG-M2, BUG-M17, BUG-M18)."""

import numpy as np
import pandas as pd
import pytest

from src.market.data_feed import LookAheadBiasError, MarketDataFeed


def _make_sample_feed() -> MarketDataFeed:
    df = pd.DataFrame(
        {
            "date": [
                "2024-01-02",
                "2024-01-03",
                "2024-01-04",
                "2024-01-05",
                "2024-01-08",
            ],
            "AAA_EQ": [100.0, 101.0, 102.0, 103.0, 104.0],
            "BBB_EQ": [200.0, np.nan, np.nan, 220.0, 250.0],
            "CCC_EQ": [np.nan, np.nan, np.nan, np.nan, 300.0],
        }
    )
    return MarketDataFeed(df)


def test_history_as_of_normalizes_and_validates_dates() -> None:
    """BUG-M2: Non-ISO date strings are normalized; invalid dates raise ValueError."""
    feed = _make_sample_feed()
    feed.set_cursor(3)  # 2024-01-05

    # Unnormalized past date that would fail naive string comparison ("2024-1-03" > "2024-01-05")
    hist_slash = feed.history_as_of("2024/1/3")
    assert hist_slash["date"].tolist() == ["2024-01-02", "2024-01-03"]

    hist_dash = feed.history_as_of("2024-1-03")
    assert hist_dash["date"].tolist() == ["2024-01-02", "2024-01-03"]

    hist_ts = feed.history_as_of("2024-01-04T15:30:00")
    assert hist_ts["date"].tolist() == ["2024-01-02", "2024-01-03", "2024-01-04"]

    # Unnormalized future date still triggers LookAheadBiasError
    with pytest.raises(LookAheadBiasError):
        feed.history_as_of("2024/1/8")

    # Invalid / empty / None dates raise ValueError
    for bad_date in ("not-a-date", "", None):
        with pytest.raises(ValueError):
            feed.history_as_of(bad_date)  # type: ignore[arg-type]


def test_snapshot_rewind_does_not_leak_future_prices() -> None:
    """BUG-M17: Rewinding cursor or calling snapshot out-of-order never leaks future prices."""
    feed = _make_sample_feed()

    # Advance to the last day where BBB_EQ=250.0 and CCC_EQ=300.0
    snap_future = feed.snapshot(4)
    assert snap_future.valuation_prices["BBB_EQ"] == 250.0
    assert snap_future.valuation_prices["CCC_EQ"] == 300.0

    # Rewind to idx 2 (2024-01-04): BBB_EQ is NaN (last valid at idx 0 was 200.0), CCC_EQ never valid
    snap_rewound = feed.snapshot(2)
    assert snap_rewound.date == "2024-01-04"
    assert snap_rewound.valuation_prices["AAA_EQ"] == 102.0
    assert snap_rewound.valuation_prices["BBB_EQ"] == 200.0
    assert "CCC_EQ" not in snap_rewound.valuation_prices

    # Jump forward to idx 3 (2024-01-05): BBB_EQ=220.0, CCC_EQ still absent
    snap_idx3 = feed.snapshot(3)
    assert snap_idx3.valuation_prices["BBB_EQ"] == 220.0
    assert "CCC_EQ" not in snap_idx3.valuation_prices


def test_history_as_of_rejects_non_positive_lookback() -> None:
    """BUG-M18: lookback <= 0 raises ValueError; positive lookback slices tail."""
    feed = _make_sample_feed()
    feed.set_cursor(3)  # 2024-01-05

    with pytest.raises(ValueError):
        feed.history_as_of("2024-01-05", lookback=0)

    with pytest.raises(ValueError):
        feed.history_as_of("2024-01-05", lookback=-1)

    with pytest.raises(ValueError):
        feed.history_as_of("2024-01-05", lookback=-5)

    # Positive lookback bounds work as expected
    assert feed.history_as_of("2024-01-05", lookback=1)["date"].tolist() == ["2024-01-05"]
    assert feed.history_as_of("2024-01-05", lookback=2)["date"].tolist() == [
        "2024-01-04",
        "2024-01-05",
    ]
