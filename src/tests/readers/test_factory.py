"""Tests for readers factory (get_reader and extension validation)."""

import pytest
from pathlib import Path
from src.pipeline.ingestion.readers import (
    CSVReader,
    ExcelReader,
    ParquetReader,
    UnsupportedFormatError,
    get_reader,
    supported_extensions,
)


def test_get_reader_csv(tmp_csv_utf8):
    reader = get_reader(tmp_csv_utf8)
    assert isinstance(reader, CSVReader)


def test_get_reader_excel(tmp_excel):
    reader = get_reader(tmp_excel)
    assert isinstance(reader, ExcelReader)


def test_get_reader_parquet(tmp_parquet):
    reader = get_reader(tmp_parquet)
    assert isinstance(reader, ParquetReader)


def test_unsupported_extension_raises(tmp_path):
    bad_file = tmp_path / "data.xyz"
    bad_file.write_text("dummy", encoding="utf-8")
    with pytest.raises(UnsupportedFormatError) as exc_info:
        get_reader(bad_file)
    assert ".xyz" in str(exc_info.value)


def test_legacy_xls_raises_specific_message(tmp_path):
    xls_file = tmp_path / "old.xls"
    xls_file.write_text("dummy", encoding="utf-8")
    with pytest.raises(UnsupportedFormatError) as exc_info:
        get_reader(xls_file)
    assert "Legacy .xls format is not supported" in str(exc_info.value)


def test_supported_extensions():
    exts = supported_extensions()
    assert ".csv" in exts
    assert ".xlsx" in exts
    assert ".parquet" in exts
    assert ".xls" not in exts
