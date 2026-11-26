"""Tests for CompletenessChecker."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.pipeline.ingestion.dqc.completeness_checker import CompletenessChecker


def test_no_missing_full_score(clean_df: pd.DataFrame) -> None:
    """Clean DataFrame with 0 missing cells yields a 100 score."""
    checker = CompletenessChecker()
    res = checker.check(clean_df)
    assert res.score == 100.0
    assert len(res.critical_issues) == 0
    assert len(res.warnings) == 0
    assert res.metrics["total_missing_pct"] == 0.0


def test_10pct_missing_creates_warning(clean_df: pd.DataFrame) -> None:
    """10% missing in a column creates a warning issue (between 5% and 20%)."""
    df = clean_df.copy()
    df.loc[0:1, "google_total_spend"] = np.nan  # 2 / 20 = 10%
    checker = CompletenessChecker({"missing_warning_pct": 5.0, "missing_critical_pct": 20.0})
    res = checker.check(df)
    assert any(i.severity == "warning" and i.field == "google_total_spend" for i in res.issues)
    assert not any(i.severity == "critical" for i in res.issues)


def test_25pct_missing_creates_critical(df_with_critical_missing: pd.DataFrame) -> None:
    """25% missing in a column creates a critical issue (>= 20%)."""
    checker = CompletenessChecker({"missing_warning_pct": 5.0, "missing_critical_pct": 20.0})
    res = checker.check(df_with_critical_missing)
    assert any(i.severity == "critical" and i.field == "google_total_spend" for i in res.issues)


def test_worst_column_in_metrics(clean_df: pd.DataFrame) -> None:
    """Metrics must track the worst column and its missing percentage."""
    df = clean_df.copy()
    df.loc[0:2, "google_total_spend"] = np.nan  # 15%
    df.loc[0:0, "all_purchases"] = np.nan       # 5%
    checker = CompletenessChecker()
    res = checker.check(df)
    assert res.metrics["worst_column"] == "google_total_spend"
    assert res.metrics["worst_column_pct"] == 15.0
    assert res.metrics["n_columns_with_missing"] == 2


def test_zero_counted_separately(clean_df: pd.DataFrame) -> None:
    """Zeros are counted under n_zeros and not counted as missing NaNs."""
    df = clean_df.copy()
    checker = CompletenessChecker()
    res = checker.check(df)
    stats = res.metrics["missing_per_column"]["holiday"]
    assert stats["n_zeros"] == 19
    assert stats["n_missing"] == 0


def test_empty_df_completeness() -> None:
    """Empty DataFrame returns score 0.0 with critical issue."""
    checker = CompletenessChecker()
    res = checker.check(pd.DataFrame())
    assert res.score == 0.0
    assert len(res.critical_issues) == 1
