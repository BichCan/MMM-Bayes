"""Tests for FeatureEngineeringPipeline and DateFeatureExtractor."""

from __future__ import annotations

from pathlib import Path
import numpy as np
import pandas as pd
import pytest

from src.pipeline.ingestion.feature_engineering.date_features import DateFeatureExtractor
from src.pipeline.ingestion.feature_engineering.exceptions import (
    FeatureEngineeringError,
    MissingDateColumnError,
)
from src.pipeline.ingestion.feature_engineering.feature_pipeline import (
    FeatureEngineeringPipeline,
)
from src.pipeline.ingestion.ingestion_pipeline import IngestionPipeline


# ===========================================================================
# 1. Happy path & Basic execution
# ===========================================================================


def test_extract_all_date_derivatives(df_weekly: pd.DataFrame) -> None:
    """Group A date derivative features are extracted with correct columns."""
    pipeline = FeatureEngineeringPipeline()
    result = pipeline.run(df_weekly)
    for col in ["day_of_week", "year", "day_of_month", "day_of_year"]:
        assert col in result.df.columns
        assert col in result.features_added


def test_extract_derived_features(df_weekly: pd.DataFrame) -> None:
    """Group B derived features (is_weekend, trend, days_since_start) are extracted."""
    pipeline = FeatureEngineeringPipeline()
    result = pipeline.run(df_weekly)
    for col in ["is_weekend", "trend", "days_since_start"]:
        assert col in result.df.columns
        assert col in result.features_added


def test_extract_cyclical_features(df_weekly: pd.DataFrame) -> None:
    """Group C cyclical features (sin/cos) are extracted."""
    pipeline = FeatureEngineeringPipeline()
    result = pipeline.run(df_weekly)
    for col in ["doy_sin", "doy_cos", "dow_sin", "dow_cos", "christmas_window", "black_friday_window"]:
        assert col in result.df.columns
        assert col in result.features_added


def test_features_added_list_correct(df_weekly: pd.DataFrame) -> None:
    """features_added contains the exact set of newly created columns."""
    pipeline = FeatureEngineeringPipeline()
    result = pipeline.run(df_weekly)
    assert len(result.features_added) >= 13
    for feat in result.features_added:
        assert feat in result.df.columns
        assert feat not in df_weekly.columns


def test_duration_logged(df_weekly: pd.DataFrame) -> None:
    """duration_seconds is recorded as a positive float."""
    pipeline = FeatureEngineeringPipeline()
    result = pipeline.run(df_weekly)
    assert result.duration_seconds >= 0.0


def test_original_df_not_modified(df_weekly: pd.DataFrame) -> None:
    """CRITICAL: Input DataFrame must NEVER be modified (read-only semantics)."""
    df_before = df_weekly.copy(deep=True)
    pipeline = FeatureEngineeringPipeline()
    pipeline.run(df_weekly)
    pd.testing.assert_frame_equal(df_weekly, df_before)


# ===========================================================================
# 2. Date derivatives correctness
# ===========================================================================


def test_day_of_week_values() -> None:
    """day_of_week correctly maps Monday=0 to Sunday=6."""
    dates = pd.date_range("2024-01-01", periods=7, freq="D")  # Mon Jan 1 -> Sun Jan 7
    df = pd.DataFrame({"date": dates})
    pipeline = FeatureEngineeringPipeline()
    result = pipeline.run(df)
    assert list(result.df["day_of_week"]) == [0, 1, 2, 3, 4, 5, 6]


def test_removed_calendar_features_not_generated() -> None:
    """month, quarter, week_of_year và cặp sin/cos của tháng/tuần đã bỏ khỏi pipeline."""
    dates = pd.date_range("2024-01-01", periods=60, freq="D")
    result = FeatureEngineeringPipeline().run(pd.DataFrame({"date": dates}))
    for col in ["month", "quarter", "week_of_year", "month_sin", "month_cos", "woy_sin", "woy_cos"]:
        assert col not in result.df.columns


def test_year_values() -> None:
    """year matches calendar year."""
    dates = pd.to_datetime(["2022-05-01", "2023-05-01", "2024-05-01"])
    df = pd.DataFrame({"date": dates})
    pipeline = FeatureEngineeringPipeline()
    result = pipeline.run(df)
    assert list(result.df["year"]) == [2022, 2023, 2024]


def test_is_weekend_correct() -> None:
    """is_weekend maps Mon-Fri -> 0, Sat-Sun -> 1."""
    dates = pd.date_range("2024-01-01", periods=7, freq="D")  # Mon to Sun
    df = pd.DataFrame({"date": dates})
    pipeline = FeatureEngineeringPipeline()
    result = pipeline.run(df)
    assert list(result.df["is_weekend"]) == [0, 0, 0, 0, 0, 1, 1]


# ===========================================================================
# 3. Trend and time features
# ===========================================================================


def test_trend_starts_at_zero(df_weekly: pd.DataFrame) -> None:
    """trend starts at 0 for the first row."""
    pipeline = FeatureEngineeringPipeline()
    result = pipeline.run(df_weekly)
    assert result.df["trend"].iloc[0] == 0


def test_trend_monotonic_increasing(df_weekly: pd.DataFrame) -> None:
    """trend is strictly monotonically increasing with step 1."""
    pipeline = FeatureEngineeringPipeline()
    result = pipeline.run(df_weekly)
    expected = list(range(len(df_weekly)))
    assert list(result.df["trend"]) == expected


def test_days_since_start_zero_at_first_row(df_weekly: pd.DataFrame) -> None:
    """days_since_start is 0 at the earliest observation."""
    pipeline = FeatureEngineeringPipeline()
    result = pipeline.run(df_weekly)
    assert result.df["days_since_start"].iloc[0] == 0


def test_days_since_start_correct_for_weekly(df_weekly: pd.DataFrame) -> None:
    """days_since_start increments by 7 each weekly period."""
    pipeline = FeatureEngineeringPipeline()
    result = pipeline.run(df_weekly)
    expected = [i * 7 for i in range(len(df_weekly))]
    assert list(result.df["days_since_start"]) == expected


# ===========================================================================
# 4. Cyclical features
# ===========================================================================


def test_doy_sin_cos_range(df_weekly: pd.DataFrame) -> None:
    """doy_sin và doy_cos nằm trong [-1, 1]."""
    result = FeatureEngineeringPipeline().run(df_weekly)
    for col in ["doy_sin", "doy_cos"]:
        assert result.df[col].min() >= -1.0 - 1e-6
        assert result.df[col].max() <= 1.0 + 1e-6


def test_doy_sin_cos_identity(df_weekly: pd.DataFrame) -> None:
    """sin² + cos² ≈ 1 cho mã hoá chu kỳ năm."""
    result = FeatureEngineeringPipeline().run(df_weekly)
    sin2_cos2 = result.df["doy_sin"] ** 2 + result.df["doy_cos"] ** 2
    np.testing.assert_allclose(sin2_cos2, 1.0, atol=1e-5)


def test_doy_repeats_each_year() -> None:
    """Cùng ngày trong năm ở hai năm không nhuận cho cùng giá trị doy_sin/doy_cos.

    Lưu ý: năm nhuận lệch doy đi 1 ngày sau 29/2 (chấp nhận được, sai số nhỏ).
    """
    dates = pd.to_datetime(["2022-03-15", "2023-03-15"])
    result = FeatureEngineeringPipeline().run(pd.DataFrame({"date": dates}))
    np.testing.assert_allclose(result.df["doy_sin"].iloc[0], result.df["doy_sin"].iloc[1], atol=1e-9)
    np.testing.assert_allclose(result.df["doy_cos"].iloc[0], result.df["doy_cos"].iloc[1], atol=1e-9)


def test_christmas_window_flags() -> None:
    """Giáng sinh: 1/12 đến 26/12 là 1, các ngày khác là 0."""
    dates = pd.to_datetime(["2024-11-30", "2024-12-01", "2024-12-26", "2024-12-27"])
    result = FeatureEngineeringPipeline().run(pd.DataFrame({"date": dates}))
    assert list(result.df["christmas_window"]) == [0, 1, 1, 0]


@pytest.mark.parametrize(
    "bf_monday, cyber_monday",
    [
        ("2024-11-25", "2024-12-02"),  # Black Friday 29/11/2024
        ("2025-11-24", "2025-12-01"),  # Black Friday 28/11/2025
    ],
)
def test_black_friday_window_flags(bf_monday: str, cyber_monday: str) -> None:
    """Cửa sổ Black Friday: từ Thứ Hai tuần BF đến Cyber Monday."""
    day_before = (pd.Timestamp(bf_monday) - pd.Timedelta(days=1))
    day_after = (pd.Timestamp(cyber_monday) + pd.Timedelta(days=1))
    dates = pd.to_datetime([day_before, bf_monday, cyber_monday, day_after])
    result = FeatureEngineeringPipeline().run(pd.DataFrame({"date": dates}))
    assert list(result.df["black_friday_window"]) == [0, 1, 1, 0]


def test_dow_sin_range(df_weekly: pd.DataFrame) -> None:
    """dow_sin is bounded within [-1.0, 1.0]."""
    pipeline = FeatureEngineeringPipeline()
    result = pipeline.run(df_weekly)
    assert result.df["dow_sin"].min() >= -1.0 - 1e-6
    assert result.df["dow_sin"].max() <= 1.0 + 1e-6


# ===========================================================================
# 5. Existing columns & conflict handling
# ===========================================================================


def test_existing_feature_skipped(df_with_existing_feature: pd.DataFrame) -> None:
    """Pre-existing feature is registered in features_skipped."""
    pipeline = FeatureEngineeringPipeline()
    result = pipeline.run(df_with_existing_feature)
    assert "day_of_week" in result.features_skipped
    assert "day_of_week" not in result.features_added


def test_existing_feature_not_overwritten(df_with_existing_feature: pd.DataFrame) -> None:
    """Pre-existing values are preserved without being overwritten."""
    pipeline = FeatureEngineeringPipeline()
    result = pipeline.run(df_with_existing_feature)
    assert (result.df["day_of_week"] == 999).all()


def test_features_skipped_list_correct(df_with_existing_feature: pd.DataFrame) -> None:
    """features_skipped lists precisely the conflicts encountered."""
    pipeline = FeatureEngineeringPipeline()
    result = pipeline.run(df_with_existing_feature)
    assert result.features_skipped == ["day_of_week"]


# ===========================================================================
# 6. Edge cases & Error Handling
# ===========================================================================


def test_missing_date_column_raises(df_without_date: pd.DataFrame) -> None:
    """Missing date column raises MissingDateColumnError under default 'error' mode."""
    pipeline = FeatureEngineeringPipeline()
    with pytest.raises(MissingDateColumnError, match="date"):
        pipeline.run(df_without_date)


def test_missing_date_column_with_skip_mode(tmp_path: Path, df_without_date: pd.DataFrame) -> None:
    """Missing date column with on_missing_date='skip_all' outputs warning without raising."""
    config_file = tmp_path / "skip_config.yaml"
    config_file.write_text(
        """
date_column: "date"
on_missing_date: "skip_all"
features:
  month: true
""",
        encoding="utf-8",
    )
    pipeline = FeatureEngineeringPipeline(config_path=config_file)
    result = pipeline.run(df_without_date)
    assert result.features_added == []
    assert len(result.warnings) == 1
    assert "not found" in result.warnings[0].lower()


def test_datetime_with_nat() -> None:
    """NaT values in date series propagate as <NA> in derived integer features."""
    df = pd.DataFrame(
        {
            "date": pd.to_datetime(["2024-01-01", None, "2024-01-15"]),
            "val": [1, 2, 3],
        }
    )
    pipeline = FeatureEngineeringPipeline()
    result = pipeline.run(df)
    assert pd.isna(result.df["day_of_week"].iloc[1])
    assert pd.isna(result.df["day_of_month"].iloc[1])
    assert pd.isna(result.df["is_weekend"].iloc[1])
    # Non-NaT rows still compute properly
    assert result.df["day_of_month"].iloc[0] == 1
    assert result.df["day_of_month"].iloc[2] == 15


def test_all_nat_dates_handle_gracefully() -> None:
    """All NaT dates do not crash min_date subtraction; days_since_start is all NA."""
    df = pd.DataFrame(
        {
            "date": pd.to_datetime([None, None, None]),
            "all_purchases": [1, 2, 3],
        }
    )
    pipeline = FeatureEngineeringPipeline()
    result = pipeline.run(df)
    assert result.df["days_since_start"].isna().all()


def test_single_row_df() -> None:
    """Single row DataFrame runs cleanly with trend=0 and days_since_start=0."""
    df = pd.DataFrame({"date": pd.to_datetime(["2024-01-01"])})
    pipeline = FeatureEngineeringPipeline()
    result = pipeline.run(df)
    assert result.df["trend"].iloc[0] == 0
    assert result.df["days_since_start"].iloc[0] == 0


def test_empty_df_handled() -> None:
    """Empty DataFrame returns empty DataFrame with feature columns without crashing."""
    df = pd.DataFrame({"date": pd.to_datetime([])})
    pipeline = FeatureEngineeringPipeline()
    result = pipeline.run(df)
    assert result.df.empty
    assert "doy_sin" in result.df.columns


def test_date_column_not_datetime_raises() -> None:
    """Non-datetime date column raises FeatureEngineeringError."""
    df = pd.DataFrame({"date": ["2024-01-01", "2024-01-02"]})  # String dtype
    pipeline = FeatureEngineeringPipeline()
    with pytest.raises(FeatureEngineeringError, match="must be datetime64"):
        pipeline.run(df)


# ===========================================================================
# 7. Integration with IngestionPipeline
# ===========================================================================


def test_pipeline_integration_with_ingestion(tmp_path: Path) -> None:
    """IngestionPipeline runs feature engineering and includes result in PipelineResult."""
    csv = tmp_path / "test.csv"
    csv.write_text("date,all_purchases\n2024-01-01,1000\n2024-01-08,1100\n", encoding="utf-8")
    pipeline = IngestionPipeline(strict_mode=False, validate_data=False)
    result = pipeline.run(csv_path=csv, organisation_id=1)
    assert result.feature_engineering_result is not None
    assert len(result.feature_engineering_result.features_added) >= 13
    assert "trend" in result.df.columns
    assert "doy_sin" in result.df.columns


def test_pipeline_result_contains_feature_result(tmp_path: Path) -> None:
    """PipelineResult.summary() works on FeatureEngineeringResult."""
    csv = tmp_path / "test.csv"
    csv.write_text("date,all_purchases\n2024-01-01,1000\n2024-01-08,1100\n", encoding="utf-8")
    pipeline = IngestionPipeline(strict_mode=False, validate_data=False)
    result = pipeline.run(csv_path=csv, organisation_id=1)
    summary_text = result.feature_engineering_result.summary()
    assert "FEATURE ENGINEERING SUMMARY" in summary_text
    assert "Features Added" in summary_text


# ── Per-series time origins (train → val/test share one time axis) ───────────────────────────

def _two_series(start_a: str, start_b: str, n: int = 6) -> pd.DataFrame:
    a = pd.DataFrame({"timeseries_id": "A", "date": pd.date_range(start_a, periods=n, freq="D")})
    b = pd.DataFrame({"timeseries_id": "B", "date": pd.date_range(start_b, periods=n, freq="D")})
    return pd.concat([a, b], ignore_index=True)


def _extractor() -> DateFeatureExtractor:
    return DateFeatureExtractor({"series_column": "timeseries_id", "features": {"trend": True, "days_since_start": True, "weeks_since_start": True}})


def test_time_features_start_at_zero_for_every_series() -> None:
    df = _two_series("2024-01-01", "2024-03-01")
    out, *_ = _extractor().extract(df)
    firsts = out.groupby("timeseries_id")[["trend", "days_since_start", "weeks_since_start"]].first()
    assert (firsts == 0).all().all()
    assert out.groupby("timeseries_id")["trend"].apply(lambda s: list(s)).tolist() == [[0, 1, 2, 3, 4, 5]] * 2


def test_reference_origins_continue_the_training_time_axis() -> None:
    ex = _extractor()
    train = _two_series("2024-01-01", "2024-03-01")
    ex.extract(train)
    origins = ex.last_time_origins
    assert origins["A"] == {"start": "2024-01-01", "step_days": 1}
    val = _two_series("2024-01-07", "2024-03-07")
    out, _, _, warnings = ex.extract(val, origins)
    a = out[out.timeseries_id == "A"]
    assert a["days_since_start"].tolist() == [6, 7, 8, 9, 10, 11]
    assert a["trend"].tolist() == [6, 7, 8, 9, 10, 11]
    assert a["weeks_since_start"].tolist() == [0, 1, 1, 1, 1, 1]
    assert not warnings


def test_trend_uses_the_training_step_for_regular_weekly_data() -> None:
    ex = _extractor()
    weekly = lambda start: pd.DataFrame({"timeseries_id": "W", "date": pd.date_range(start, periods=4, freq="7D")})  # noqa: E731
    ex.extract(weekly("2024-01-01"))
    out, *_ = ex.extract(weekly("2024-02-05"), ex.last_time_origins)
    assert out["trend"].tolist() == [5, 6, 7, 8]
    assert out["days_since_start"].tolist() == [35, 42, 49, 56]


def test_series_missing_from_reference_falls_back_with_a_warning() -> None:
    ex = _extractor()
    ex.extract(_two_series("2024-01-01", "2024-03-01"))
    reference = {k: v for k, v in ex.last_time_origins.items() if k == "A"}
    out, _, _, warnings = ex.extract(_two_series("2024-01-07", "2024-03-07"), reference)
    assert out[out.timeseries_id == "B"]["days_since_start"].tolist() == [0, 1, 2, 3, 4, 5]
    assert any("not in the reference origins" in w for w in warnings)


def test_without_series_column_the_whole_frame_is_one_series() -> None:
    ex = DateFeatureExtractor({"features": {"trend": True, "days_since_start": True}})
    df = pd.DataFrame({"date": pd.date_range("2024-01-03", periods=3, freq="D")})
    out, *_ = ex.extract(df)
    assert out["trend"].tolist() == [0, 1, 2]
    assert ex.last_time_origins == {"__all__": {"start": "2024-01-03", "step_days": 1}}
