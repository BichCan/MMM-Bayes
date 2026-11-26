"""Tests for metadata-field guard in SchemaLoader, SchemaValidator, and IngestionPipeline."""

from __future__ import annotations

import logging
from pathlib import Path
import pandas as pd
import pytest

from src.pipeline.ingestion.schemas_mmm.schema_loader import SchemaLoader
from src.pipeline.ingestion.validation.schema_validator import SchemaValidator

SAMPLE_CSV = Path(__file__).resolve().parents[1] / "fixtures" / "mmm_dataset.csv"

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

SCHEMA_PATH = "src/pipeline/ingestion/schemas_mmm/schema.yaml"


@pytest.fixture(scope="module")
def loader() -> SchemaLoader:
    return SchemaLoader(SCHEMA_PATH)


@pytest.fixture(scope="module")
def validator(loader: SchemaLoader) -> SchemaValidator:
    return SchemaValidator(loader)


@pytest.fixture
def df_csv_only() -> pd.DataFrame:
    """Simulates a post-CSV, pre-metadata DataFrame (no DB columns)."""
    return pd.DataFrame(
        {
            "date": pd.to_datetime(["2024-01-01", "2024-01-08"]),
            "all_purchases": [1000.0, 1200.0],
        }
    )


@pytest.fixture
def df_with_metadata(df_csv_only: pd.DataFrame) -> pd.DataFrame:
    """Simulates a post-metadata-injection DataFrame."""
    df = df_csv_only.copy()
    df["organisation_id"] = pd.array(["1", "1"], dtype="string")
    df["vertical"] = pd.Categorical(["Retail", "Retail"])
    df["subvertical"] = pd.Categorical(["E-commerce", "E-commerce"])
    df["currency"] = pd.array(["USD", "USD"], dtype="string")
    return df


# ===========================================================================
# 1. SchemaLoader.get_required_after_metadata()
# ===========================================================================


def test_get_required_after_metadata_returns_4_fields(loader: SchemaLoader) -> None:
    """get_required_after_metadata() must return exactly the 4 DB-sourced fields."""
    result = loader.get_required_after_metadata()
    assert set(result) == {"organisation_id", "vertical", "subvertical", "currency"}


def test_get_required_after_metadata_does_not_overlap_required_fields(
    loader: SchemaLoader,
) -> None:
    """DB-sourced fields must NOT appear in get_required_fields() (not CSV-required)."""
    csv_required = set(loader.get_required_fields())
    meta_required = set(loader.get_required_after_metadata())
    overlap = csv_required & meta_required
    assert overlap == set(), f"Unexpected overlap: {overlap}"


# ===========================================================================
# 2. SchemaValidator — phase="partial"
# ===========================================================================


def test_partial_phase_allows_missing_metadata_columns(
    validator: SchemaValidator, df_csv_only: pd.DataFrame
) -> None:
    """phase='partial': DB-sourced fields may be absent — no error raised."""
    issues = validator.validate(df_csv_only, phase="partial")
    errors = [i for i in issues if i.severity == "error"]
    metadata_errors = [i for i in errors if "metadata" in i.message.lower()]
    assert metadata_errors == [], (
        f"Unexpected metadata error in partial phase: {metadata_errors}"
    )


def test_partial_phase_no_false_positives(
    validator: SchemaValidator, df_csv_only: pd.DataFrame
) -> None:
    """phase='partial': no error about missing organisation_id, vertical, etc."""
    issues = validator.validate(df_csv_only, phase="partial")
    error_msgs = [i.message for i in issues if i.severity == "error"]
    for field in ("organisation_id", "vertical", "subvertical", "currency"):
        assert not any(field in m for m in error_msgs), (
            f"Field '{field}' triggered error in partial phase unexpectedly"
        )


# ===========================================================================
# 3. SchemaValidator — phase="full"
# ===========================================================================


def test_full_phase_errors_when_metadata_missing(
    validator: SchemaValidator, df_csv_only: pd.DataFrame
) -> None:
    """phase='full': missing DB-sourced fields → severity='error'."""
    issues = validator.validate(df_csv_only, phase="full")
    errors = [i for i in issues if i.severity == "error"]
    assert any("metadata" in i.message.lower() for i in errors), (
        "Expected an error mentioning 'metadata' but got: "
        + str([i.message for i in errors])
    )


def test_full_phase_error_names_missing_fields(
    validator: SchemaValidator, df_csv_only: pd.DataFrame
) -> None:
    """Error message must list the specific missing fields."""
    issues = validator.validate(df_csv_only, phase="full")
    error = next(
        (i for i in issues if i.severity == "error" and "metadata" in i.message.lower()),
        None,
    )
    assert error is not None
    assert "missing_metadata_fields" in (error.details or {})
    missing = error.details["missing_metadata_fields"]
    assert set(missing) == {"organisation_id", "vertical", "subvertical", "currency"}


def test_full_phase_passes_when_metadata_present(
    validator: SchemaValidator, df_with_metadata: pd.DataFrame
) -> None:
    """phase='full' with all metadata columns present → no metadata error."""
    issues = validator.validate(df_with_metadata, phase="full")
    metadata_errors = [
        i for i in issues
        if i.severity == "error" and "metadata" in i.message.lower()
    ]
    assert metadata_errors == []


def test_full_phase_partial_metadata_triggers_error(
    validator: SchemaValidator, df_csv_only: pd.DataFrame
) -> None:
    """phase='full' with only some metadata columns → still an error (partial)."""
    df = df_csv_only.copy()
    df["organisation_id"] = pd.array(["1", "1"], dtype="string")
    # vertical, subvertical, currency still missing
    issues = validator.validate(df, phase="full")
    errors = [i for i in issues if i.severity == "error"]
    meta_err = next(
        (i for i in errors if "metadata" in i.message.lower()), None
    )
    assert meta_err is not None
    missing = meta_err.details["missing_metadata_fields"]
    assert "vertical" in missing
    assert "subvertical" in missing
    assert "currency" in missing
    assert "organisation_id" not in missing


# ===========================================================================
# 4. End-to-end: IngestionPipeline
# ===========================================================================


def test_pipeline_with_org_id_passes_validation() -> None:
    """Full pipeline with organisation_id=1 → validation_post_metadata.passed=True."""
    from src.pipeline.ingestion import IngestionPipeline

    pipeline = IngestionPipeline()
    result = pipeline.run(csv_path=str(SAMPLE_CSV), organisation_id=1)

    assert result.validation_post_metadata is not None
    assert result.validation_post_metadata.passed, (
        "Expected PASSED but got errors: "
        + str([e.message for e in result.validation_post_metadata.errors])
    )


def test_pipeline_without_org_id_fails_validation() -> None:
    """Full pipeline with organisation_id=None → validation_post_metadata.passed=False."""
    from src.pipeline.ingestion import IngestionPipeline

    pipeline = IngestionPipeline()
    result = pipeline.run(csv_path=str(SAMPLE_CSV), organisation_id=None)

    assert result.validation_post_metadata is not None
    assert not result.validation_post_metadata.passed, (
        "Expected FAILED but validation unexpectedly passed"
    )
    error_msgs = [e.message for e in result.validation_post_metadata.errors]
    assert any("metadata" in m.lower() for m in error_msgs), (
        f"Expected a metadata-related error. Got: {error_msgs}"
    )


def test_pipeline_without_org_id_emits_warning(caplog: pytest.LogCaptureFixture) -> None:
    """Pipeline with organisation_id=None emits a WARNING log about missing DB columns."""
    from src.pipeline.ingestion import IngestionPipeline

    pipeline = IngestionPipeline()
    with caplog.at_level(logging.WARNING):
        pipeline.run(csv_path=str(SAMPLE_CSV), organisation_id=None)

    assert any(
        "db metadata columns" in m.lower() or "metadata injection" in m.lower()
        for m in caplog.messages
    ), f"No expected WARNING found. Messages: {caplog.messages}"


def test_pipeline_df_has_no_metadata_when_org_id_is_none() -> None:
    """result.df must NOT contain metadata columns when organisation_id=None."""
    from src.pipeline.ingestion import IngestionPipeline

    pipeline = IngestionPipeline()
    result = pipeline.run(csv_path=str(SAMPLE_CSV), organisation_id=None)

    assert result.df is not None
    for col in ("organisation_id", "vertical", "subvertical", "currency"):
        assert col not in result.df.columns, (
            f"Column '{col}' should not be in df when organisation_id=None"
        )
