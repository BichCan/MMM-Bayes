"""Tests for ParquetReader (reading columnar data, projection, empty files)."""

import pytest
import pandas as pd
from src.pipeline.ingestion.readers import ParquetReader, EmptyFileError


def test_read_parquet(tmp_parquet):
    reader = ParquetReader(tmp_parquet)
    df = reader.read()
    assert len(df) == 2
    assert list(df.columns) == ["date", "sales", "spend"]


def test_read_specific_columns(tmp_parquet):
    reader = ParquetReader(tmp_parquet)
    df = reader.read(columns=["date", "spend"])
    assert list(df.columns) == ["date", "spend"]
    assert len(df) == 2


def test_read_empty_parquet(tmp_path):
    empty_df = pd.DataFrame(columns=["date", "sales"])
    path = tmp_path / "empty_df.parquet"
    empty_df.to_parquet(path, engine="pyarrow", index=False)

    reader = ParquetReader(path)
    with pytest.raises(EmptyFileError):
        reader.read()
