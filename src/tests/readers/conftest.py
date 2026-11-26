"""Shared pytest fixtures for readers test suite."""

import pytest
import pandas as pd


@pytest.fixture
def sample_df():
    """Return a standard sample DataFrame for testing."""
    return pd.DataFrame({
        "date": ["2024-01-01", "2024-01-08"],
        "sales": [1000.0, 1500.0],
        "spend": [200.0, 300.0],
    })


@pytest.fixture
def tmp_csv_utf8(tmp_path, sample_df):
    """Temporary CSV encoded in UTF-8."""
    path = tmp_path / "sample_utf8.csv"
    sample_df.to_csv(path, index=False, encoding="utf-8")
    return path


@pytest.fixture
def tmp_csv_bom(tmp_path, sample_df):
    """Temporary CSV encoded in UTF-8 with BOM signature."""
    path = tmp_path / "sample_bom.csv"
    sample_df.to_csv(path, index=False, encoding="utf-8-sig")
    return path


@pytest.fixture
def tmp_csv_latin1(tmp_path):
    """Temporary CSV encoded in Latin-1 with accented characters."""
    path = tmp_path / "sample_latin1.csv"
    content = "date,café_spend,münchen_sales\n2024-01-01,150.5,1200\n"
    path.write_bytes(content.encode("latin-1"))
    return path


@pytest.fixture
def tmp_csv_empty(tmp_path):
    """Temporary empty 0-byte CSV file."""
    path = tmp_path / "empty.csv"
    path.write_bytes(b"")
    return path


@pytest.fixture
def tmp_csv_header_only(tmp_path):
    """Temporary CSV file with header but 0 data rows."""
    path = tmp_path / "header_only.csv"
    path.write_text("date,sales,spend\n", encoding="utf-8")
    return path


@pytest.fixture
def tmp_csv_malformed(tmp_path):
    """Temporary malformed CSV file with conflicting delimiter tokens."""
    path = tmp_path / "malformed.csv"
    path.write_text("col1,col2\n1,2,3,4\n5\n", encoding="utf-8")
    return path


@pytest.fixture
def tmp_excel(tmp_path, sample_df):
    """Temporary multi-sheet Excel file (.xlsx)."""
    path = tmp_path / "sample.xlsx"
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        sample_df.to_csv # writing sheets
        sample_df.to_excel(writer, sheet_name="Sheet1", index=False)
        sample_df.to_excel(writer, sheet_name="Q4_Spend", index=False)
    return path


@pytest.fixture
def tmp_parquet(tmp_path, sample_df):
    """Temporary Parquet file (.parquet)."""
    path = tmp_path / "sample.parquet"
    sample_df.to_parquet(path, engine="pyarrow", index=False)
    return path
