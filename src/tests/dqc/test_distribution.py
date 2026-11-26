"""Tests for DistributionChecker."""

from __future__ import annotations

import pandas as pd
import pytest

from src.pipeline.ingestion.dqc.distribution_checker import DistributionChecker


def test_normal_distribution_high_score(clean_df: pd.DataFrame) -> None:
    """Relatively uniform/normal numeric distributions receive score >= 90."""
    checker = DistributionChecker()
    res = checker.check(clean_df)
    assert res.score >= 90.0
    assert len(res.critical_issues) == 0
    stats = res.metrics["per_column_stats"]
    assert "all_purchases" in stats
    assert "google_total_spend" in stats


def test_high_skew_creates_warning_or_critical(df_with_high_skew: pd.DataFrame) -> None:
    """Extreme positive skewness triggers warning or critical issue."""
    checker = DistributionChecker({"skewness_warning": 3.0, "skewness_critical": 5.0})
    res = checker.check(df_with_high_skew)
    assert any("skewness" in i.message.lower() and i.severity in ("warning", "critical") for i in res.issues)
    assert res.score < 100.0


def test_zero_inflation_warning(df_with_zero_inflation: pd.DataFrame) -> None:
    """Unrecognized numeric column with 95% zeros flags zero-inflation issue."""
    checker = DistributionChecker()
    res = checker.check(df_with_zero_inflation)
    assert any("zero-inflated" in i.message.lower() and i.field == "unknown_promo" for i in res.issues)


def test_known_zero_inflated_field_is_info_not_warning(clean_df: pd.DataFrame) -> None:
    """Known zero-inflated column ('holiday') flags zero-inflation as 'info', not warning or critical."""
    checker = DistributionChecker({"known_zero_inflated_fields": ["holiday"]})
    res = checker.check(clean_df)
    zero_inf_issues = [
        i for i in res.issues
        if i.field == "holiday" and "zero-inflated" in i.message.lower()
    ]
    assert len(zero_inf_issues) == 1
    assert zero_inf_issues[0].severity == "info"


def test_non_numeric_columns_skipped() -> None:
    """String and datetime columns are excluded from distribution statistics."""
    df = pd.DataFrame(
        {
            "category_col": ["Retail", "Retail", "Ecommerce"],
            "date_col": pd.date_range("2024-01-01", periods=3),
            "spend": [10.0, 20.0, 30.0],
        }
    )
    checker = DistributionChecker()
    res = checker.check(df)
    stats = res.metrics["per_column_stats"]
    assert "spend" in stats
    assert "category_col" not in stats
    assert "date_col" not in stats


def test_empty_df_distribution() -> None:
    """Empty DataFrame returns score 0.0 with critical issue."""
    checker = DistributionChecker()
    res = checker.check(pd.DataFrame())
    assert res.score == 0.0
    assert len(res.critical_issues) == 1
