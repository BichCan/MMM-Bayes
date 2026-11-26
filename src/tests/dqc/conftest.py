"""Pytest fixtures for DQC test suite."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest


@pytest.fixture
def clean_df() -> pd.DataFrame:
    """Well-formed DataFrame — no issues expected."""
    np.random.seed(42)
    return pd.DataFrame(
        {
            "date": pd.date_range("2024-01-01", periods=20, freq="7D"),
            "all_purchases": np.random.uniform(1000, 2000, 20),
            "google_total_spend": np.random.uniform(100, 200, 20),
            "holiday": [0] * 19 + [1],
        }
    )


@pytest.fixture
def df_with_missing(clean_df: pd.DataFrame) -> pd.DataFrame:
    """DataFrame with ~15% missing values in spend column."""
    df = clean_df.copy()
    df.loc[0:2, "google_total_spend"] = np.nan  # 3 / 20 = 15%
    return df


@pytest.fixture
def df_with_critical_missing(clean_df: pd.DataFrame) -> pd.DataFrame:
    """DataFrame with 25% missing values in spend column."""
    df = clean_df.copy()
    df.loc[0:4, "google_total_spend"] = np.nan  # 5 / 20 = 25%
    return df


@pytest.fixture
def df_with_date_gap() -> pd.DataFrame:
    """DataFrame with a 21-day discontinuity gap."""
    dates = pd.to_datetime(
        [
            "2024-01-01",
            "2024-01-08",
            "2024-01-15",
            "2024-02-05",  # 21-day gap
            "2024-02-12",
        ]
    )
    return pd.DataFrame(
        {
            "date": dates,
            "all_purchases": [1000.0, 1100.0, 1200.0, 1300.0, 1400.0],
            "facebook_spend": [100.0, 120.0, 130.0, 140.0, 150.0],
        }
    )


@pytest.fixture
def df_with_negative_spend() -> pd.DataFrame:
    """DataFrame with negative spend violating cross-column constraint."""
    return pd.DataFrame(
        {
            "date": pd.date_range("2024-01-01", periods=5, freq="7D"),
            "all_purchases": [1000.0] * 5,
            "google_total_spend": [100.0, 150.0, -50.0, 120.0, 110.0],
        }
    )


@pytest.fixture
def df_with_high_skew() -> pd.DataFrame:
    """DataFrame with an extreme outlier inducing high positive skewness."""
    return pd.DataFrame(
        {
            "date": pd.date_range("2024-01-01", periods=50, freq="7D"),
            "all_purchases": [1000.0] * 49 + [100000.0],
        }
    )


@pytest.fixture
def df_with_zero_inflation() -> pd.DataFrame:
    """DataFrame with 95% zero-inflated promo flag (not in known list)."""
    return pd.DataFrame(
        {
            "date": pd.date_range("2024-01-01", periods=100, freq="7D"),
            "unknown_promo": [0.0] * 95 + [1.0] * 5,  # 95% zeros
        }
    )
