"""Unit tests for MetadataInjector (happy path, overwrite, error handling, edge cases, logging)."""

import logging
import pytest
import pandas as pd

from src.pipeline.ingestion.metadata import (
    InjectedMetadata,
    MetadataInjectionError,
    MetadataInjector,
    OrganisationNotFoundError,
)


# ===========================================================================
# 1. HAPPY PATH TESTS
# ===========================================================================

def test_inject_adds_4_columns(injector, sample_df):
    df_out, meta = injector.inject(sample_df, organisation_id=1)
    expected_cols = ["organisation_id", "vertical", "subvertical", "currency"]
    for col in expected_cols:
        assert col in df_out.columns


def test_inject_returns_correct_values(injector, sample_df):
    df_out, meta = injector.inject(sample_df, organisation_id=1)
    assert meta.organisation_id == 1
    assert meta.vertical == "Retail"
    assert meta.subvertical == "E-commerce"
    assert meta.currency == "USD"
    assert meta.country == "VN"

    # organisation_id is cast to pandas string type per schema.yaml
    assert (df_out["organisation_id"].astype(str) == "1").all()
    assert (df_out["vertical"] == "Retail").all()
    assert (df_out["subvertical"] == "E-commerce").all()
    assert (df_out["currency"] == "USD").all()


def test_inject_returns_metadata_object(injector, sample_df):
    _, meta = injector.inject(sample_df, organisation_id=1)
    assert isinstance(meta, InjectedMetadata)
    assert meta.to_dict()["vertical"] == "Retail"


def test_original_df_not_modified(injector, sample_df):
    original_cols = list(sample_df.columns)
    df_out, _ = injector.inject(sample_df, organisation_id=1)

    # original df untouched
    assert list(sample_df.columns) == original_cols
    assert "vertical" not in sample_df.columns
    # df_out has new columns
    assert "vertical" in df_out.columns


def test_all_rows_have_same_metadata(injector, sample_df):
    df_out, _ = injector.inject(sample_df, organisation_id=1)
    assert df_out["vertical"].nunique() == 1
    assert df_out["organisation_id"].nunique() == 1


def test_columns_appended_at_end(injector, sample_df):
    original_cols = list(sample_df.columns)
    df_out, _ = injector.inject(sample_df, organisation_id=1)
    injected_cols = ["organisation_id", "vertical", "subvertical", "currency"]

    expected_order = original_cols + injected_cols
    assert list(df_out.columns) == expected_order


# ===========================================================================
# 2. OVERWRITE BEHAVIOR
# ===========================================================================

def test_overwrites_existing_vertical_column(injector, sample_df):
    # Prepare df with conflicting vertical value
    sample_df["vertical"] = "Old_Incorrect_Industry"
    sample_df["currency"] = "EUR"

    df_out, meta = injector.inject(sample_df, organisation_id=1)
    # Overwritten with authoritative DB values
    assert (df_out["vertical"] == "Retail").all()
    assert (df_out["currency"] == "USD").all()


# ===========================================================================
# 3. ERROR CASES
# ===========================================================================

def test_organisation_not_found_raises(injector, sample_df):
    with pytest.raises(OrganisationNotFoundError) as exc_info:
        injector.inject(sample_df, organisation_id=999)
    assert "Organisation 999 not found" in str(exc_info.value)


def test_organisation_not_found_includes_available_ids(injector, sample_df):
    with pytest.raises(OrganisationNotFoundError) as exc_info:
        injector.inject(sample_df, organisation_id=999)
    assert "Available IDs (first 10): [1]" in str(exc_info.value)


def test_error_message_when_db_empty(in_memory_db_empty, sample_df):
    empty_injector = MetadataInjector(db=in_memory_db_empty)
    with pytest.raises(OrganisationNotFoundError) as exc_info:
        empty_injector.inject(sample_df, organisation_id=999)
    assert "Database has no organisations yet" in str(exc_info.value)
    assert "setup_database --seed" in str(exc_info.value)


def test_db_error_raises_metadata_injection_error(injector, sample_df, monkeypatch):
    def bad_query(*args, **kwargs):
        raise RuntimeError("Forced SQLite query failure")

    monkeypatch.setattr(injector.org_repo, "get_by_id", bad_query)
    with pytest.raises(MetadataInjectionError) as exc_info:
        injector.inject(sample_df, organisation_id=1)
    assert "Failed to fetch organisation" in str(exc_info.value)


# ===========================================================================
# 4. EDGE CASES & UTILITIES
# ===========================================================================

def test_inject_into_empty_df(injector):
    empty_df = pd.DataFrame(columns=["date", "sales"])
    df_out, meta = injector.inject(empty_df, organisation_id=1)
    assert len(df_out) == 0
    assert "organisation_id" in df_out.columns
    assert "vertical" in df_out.columns


def test_inject_into_df_with_1_row(injector):
    one_row = pd.DataFrame({"date": ["2024-01-01"], "sales": [100.0]})
    df_out, meta = injector.inject(one_row, organisation_id=1)
    assert len(df_out) == 1
    assert df_out.iloc[0]["vertical"] == "Retail"


def test_inject_from_metadata_skips_db_query(injector, sample_df, monkeypatch):
    meta = InjectedMetadata(
        organisation_id=42,
        vertical="Automotive",
        subvertical="EV",
        currency="EUR"
    )

    def fail_if_called(*args, **kwargs):
        raise AssertionError("Database should not have been queried!")

    monkeypatch.setattr(injector.org_repo, "get_by_id", fail_if_called)
    df_out = injector.inject_from_metadata(sample_df, meta)
    assert (df_out["vertical"] == "Automotive").all()
    assert (df_out["currency"] == "EUR").all()


def test_list_available_organisations_returns_list(injector):
    orgs = injector.list_available_organisations()
    assert isinstance(orgs, list)
    assert len(orgs) == 1
    assert orgs[0]["organisation_id"] == 1
    assert orgs[0]["name"] == "Acme Fashion"
    assert orgs[0]["vertical"] == "Retail"


# ===========================================================================
# 5. LOGGING TESTS
# ===========================================================================

def test_logs_info_on_success(injector, sample_df, caplog):
    with caplog.at_level(logging.INFO):
        injector.inject(sample_df, organisation_id=1)

    assert any("Fetching metadata for organisation 1" in m for m in caplog.messages)
    assert any("Injected Retail / E-commerce for org 'Acme Fashion'" in m for m in caplog.messages)


def test_pipeline_warning_when_organisation_id_is_none(tmp_path, caplog):
    from src.pipeline.ingestion.ingestion_pipeline import IngestionPipeline

    csv = tmp_path / "spend.csv"
    csv.write_text("date,sales\n2024-01-01,1000\n", encoding="utf-8")

    pipeline = IngestionPipeline(strict_mode=False, validate_data=False)
    with caplog.at_level(logging.WARNING):
        result = pipeline.run(csv, organisation_id=None)

    assert result.injected_metadata is None
    assert any("organisation_id not provided" in m for m in caplog.messages)
