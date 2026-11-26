"""Tests for ConsistencyChecker."""

from __future__ import annotations

import pandas as pd
import pytest

from src.pipeline.ingestion.dqc.consistency_checker import ConsistencyChecker


def test_regular_dates_pass(clean_df: pd.DataFrame) -> None:
    """Continuously sequenced weekly dates produce 100 consistency score."""
    checker = ConsistencyChecker()
    res = checker.check(clean_df)
    assert res.score == 100.0
    assert res.metrics["n_gaps"] == 0
    assert any(i.severity == "info" and "continuity confirmed" in i.message.lower() for i in res.issues)


def test_date_gap_creates_warning(df_with_date_gap: pd.DataFrame) -> None:
    """21-day gap (> expected 7 * 1.5 = 10.5 days) flags an issue and reduces score."""
    checker = ConsistencyChecker()
    res = checker.check(df_with_date_gap)
    assert res.metrics["n_gaps"] >= 1
    assert any("date gap" in i.message.lower() for i in res.issues)
    assert res.score < 100.0


def test_date_out_of_range() -> None:
    """Dates earlier than min bound or later than max bound create critical issues."""
    df = pd.DataFrame(
        {
            "date": pd.to_datetime(["2010-01-01", "2010-01-08"]),  # Before 2015-01-01
            "all_purchases": [1000.0, 1100.0],
        }
    )
    checker = ConsistencyChecker({"date_range": {"min": "2015-01-01", "max": "2030-12-31"}})
    res = checker.check(df)
    assert any(i.severity == "critical" and "precedes" in i.message for i in res.issues)


def test_negative_spend_creates_critical(df_with_negative_spend: pd.DataFrame) -> None:
    """Negative spend in *_spend column creates critical issue via cross-column rule."""
    rules = [
        {"name": "non_negative_spend", "field_pattern": "*_spend", "condition": ">= 0", "severity": "critical"}
    ]
    checker = ConsistencyChecker({"cross_column_rules": rules})
    res = checker.check(df_with_negative_spend)
    assert any(i.severity == "critical" and "violat" in i.message for i in res.issues)
    assert res.metrics["violations"]["non_negative_spend"] == 1


def test_metrics_include_date_range(clean_df: pd.DataFrame) -> None:
    """Metrics properly report date_min and date_max strings."""
    checker = ConsistencyChecker()
    res = checker.check(clean_df)
    assert "date_min" in res.metrics
    assert "date_max" in res.metrics
    assert res.metrics["date_min"] == "2024-01-01"


def test_empty_df_consistency() -> None:
    """Empty DataFrame produces score 0.0 with critical issue."""
    checker = ConsistencyChecker()
    res = checker.check(pd.DataFrame())
    assert res.score == 0.0
    assert len(res.critical_issues) == 1
