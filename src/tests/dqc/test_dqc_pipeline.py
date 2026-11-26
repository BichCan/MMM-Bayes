"""Tests for DQCPipeline orchestrator, end-to-end integration, and immutability guarantees."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from src.pipeline.ingestion.dqc.dqc_pipeline import DQCPipeline
from src.pipeline.ingestion.dqc.exceptions import DQCError
from src.pipeline.ingestion.ingestion_pipeline import IngestionPipeline


def test_pipeline_runs_all_checkers(clean_df: pd.DataFrame) -> None:
    """DQCPipeline runs completeness, consistency, and distribution checkers."""
    pipeline = DQCPipeline()
    report = pipeline.run(clean_df)
    assert "completeness" in report.sections
    assert "consistency" in report.sections
    assert "distribution" in report.sections
    assert report.overall_score >= 80.0
    assert report.passed()


def test_overall_score_weighted(clean_df: pd.DataFrame) -> None:
    """Overall score matches weighted average of section scores."""
    pipeline = DQCPipeline()
    report = pipeline.run(clean_df)
    weights = pipeline.config["scoring"]["weights"]
    expected = (
        report.sections["completeness"].score * weights["completeness"]
        + report.sections["consistency"].score * weights["consistency"]
        + report.sections["distribution"].score * weights["distribution"]
    )
    assert abs(report.overall_score - round(expected, 1)) <= 0.2


def test_dqc_does_not_modify_input(df_with_missing: pd.DataFrame) -> None:
    """CRITICAL: DQCPipeline must NEVER modify the input DataFrame (read-only)."""
    df_before = df_with_missing.copy(deep=True)
    pipeline = DQCPipeline()
    pipeline.run(df_with_missing)
    pd.testing.assert_frame_equal(df_with_missing, df_before)


def test_handles_missing_date_column_gracefully() -> None:
    """DataFrame with no date column runs without crashing."""
    df = pd.DataFrame({"sales": [10.0, 20.0, 30.0], "spend": [5.0, 10.0, 15.0]})
    pipeline = DQCPipeline()
    report = pipeline.run(df)
    assert report.overall_score > 0.0
    assert "consistency" in report.sections


def test_empty_df_returns_zero_score() -> None:
    """Empty DataFrame returns score 0.0 and fails passed()."""
    df = pd.DataFrame()
    pipeline = DQCPipeline()
    report = pipeline.run(df)
    assert report.overall_score == 0.0
    assert not report.passed()
    assert any(i.severity == "critical" for i in report.critical_issues)


def test_invalid_weights_raise_error(tmp_path: Path) -> None:
    """Scoring weights that do not sum to 1.0 raise DQCError."""
    config_file = tmp_path / "bad_weights.yaml"
    config_file.write_text(
        """
scoring:
  weights:
    completeness: 0.50
    consistency: 0.50
    distribution: 0.50
""",
        encoding="utf-8",
    )
    with pytest.raises(DQCError, match="must sum to 1.0"):
        DQCPipeline(config_path=config_file)


def test_checker_failure_does_not_crash_pipeline(monkeypatch: pytest.MonkeyPatch, clean_df: pd.DataFrame) -> None:
    """If an individual checker raises an exception, the pipeline isolates it and continues."""
    pipeline = DQCPipeline()

    def buggy_check(df: pd.DataFrame):
        raise ValueError("Simulated unexpected bug inside checker")

    monkeypatch.setattr(pipeline.checkers["completeness"], "check", buggy_check)
    report = pipeline.run(clean_df)

    assert "completeness" in report.sections
    assert report.sections["completeness"].score == 0.0
    assert any("Simulated unexpected bug" in i.message for i in report.critical_issues)
    assert "consistency" in report.sections
    assert report.sections["consistency"].score > 0.0


def test_summary_output_readable(clean_df: pd.DataFrame) -> None:
    """report.summary() outputs the formatted report with headers and bars."""
    pipeline = DQCPipeline()
    report = pipeline.run(clean_df)
    summary_text = report.summary()
    assert "DATA QUALITY REPORT" in summary_text
    assert "OVERALL SCORE:" in summary_text
    assert "Completeness" in summary_text
    assert "Consistency" in summary_text
    assert "Distribution" in summary_text
    assert "RECOMMENDATIONS:" in summary_text


def test_to_dict_serializable(clean_df: pd.DataFrame) -> None:
    """report.to_dict() must be completely JSON-serializable."""
    pipeline = DQCPipeline()
    report = pipeline.run(clean_df)
    d = report.to_dict()
    assert isinstance(d, dict)
    # Ensure serializable without error
    json_str = json.dumps(d)
    assert len(json_str) > 0


def test_pipeline_integration(tmp_path: Path) -> None:
    """IngestionPipeline runs with DQC enabled, returning valid dqc_report without blocking."""
    csv = tmp_path / "test.csv"
    csv.write_text("date,all_purchases\n2024-01-01,1000\n2024-01-08,1100\n", encoding="utf-8")
    pipeline = IngestionPipeline(strict_mode=False, validate_data=False)
    result = pipeline.run(csv_path=csv, organisation_id=1)
    assert result.dqc_report is not None
    assert 0.0 <= result.dqc_report.overall_score <= 100.0
    assert "completeness" in result.dqc_report.sections
