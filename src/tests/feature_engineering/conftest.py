"""Pytest fixtures for Feature Engineering test suite."""

from __future__ import annotations

import pandas as pd
import pytest


@pytest.fixture
def df_weekly() -> pd.DataFrame:
    """Sample weekly DataFrame with a valid date column."""
    return pd.DataFrame(
        {
            "date": pd.date_range("2022-01-03", periods=52, freq="7D"),
            "all_purchases": list(range(52)),
            "google_total_spend": list(range(52)),
        }
    )


@pytest.fixture
def df_without_date() -> pd.DataFrame:
    """DataFrame without a date column."""
    return pd.DataFrame(
        {
            "all_purchases": [1000.0, 1100.0],
        }
    )


@pytest.fixture
def df_with_existing_feature() -> pd.DataFrame:
    """DataFrame with a pre-existing feature column to test conflict skipping."""
    return pd.DataFrame(
        {
            "date": pd.date_range("2022-01-03", periods=10, freq="7D"),
            "day_of_week": [999] * 10,  # Pre-existing column with distinctive value
        }
    )
