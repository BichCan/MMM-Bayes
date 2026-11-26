"""Tests for CSVReader (encoding auto-detection, BOM, fallbacks, error handling)."""

import pytest
from src.pipeline.ingestion.readers import (
    CSVReader,
    EmptyFileError,
    FileNotFoundReaderError,
    InvalidFileError,
    ParseError,
)


def test_read_simple_csv(tmp_csv_utf8):
    reader = CSVReader(tmp_csv_utf8)
    df = reader.read()
    assert len(df) == 2
    assert list(df.columns) == ["date", "sales", "spend"]


def test_read_utf8_bom(tmp_csv_bom):
    reader = CSVReader(tmp_csv_bom)
    df = reader.read()
    assert len(df) == 2
    # Ensure BOM (\ufeff) stripped from column names
    assert df.columns[0] == "date"
    assert "\ufeff" not in "".join(df.columns)


def test_read_with_encoding_override(tmp_csv_latin1):
    reader = CSVReader(tmp_csv_latin1)
    df = reader.read(encoding="latin-1")
    assert len(df) == 1
    assert "café_spend" in df.columns


def test_column_names_stripped(tmp_path):
    csv = tmp_path / "whitespace_cols.csv"
    csv.write_text("  date  ,  sales \n2024-01-01,100\n", encoding="utf-8")
    reader = CSVReader(csv)
    df = reader.read()
    assert list(df.columns) == ["date", "sales"]


def test_empty_file_raises(tmp_csv_empty):
    with pytest.raises(EmptyFileError):
        CSVReader(tmp_csv_empty)


def test_empty_dataframe_raises(tmp_csv_header_only):
    reader = CSVReader(tmp_csv_header_only)
    with pytest.raises(EmptyFileError):
        reader.read()


def test_nonexistent_file_raises(tmp_path):
    with pytest.raises(FileNotFoundReaderError):
        CSVReader(tmp_path / "does_not_exist.csv")


def test_directory_as_file_raises(tmp_path):
    with pytest.raises(InvalidFileError):
        CSVReader(tmp_path)


def test_read_cached_returns_same_df(tmp_csv_utf8):
    reader = CSVReader(tmp_csv_utf8)
    df1 = reader.read_cached()
    df2 = reader.read_cached()
    assert df1 is df2
