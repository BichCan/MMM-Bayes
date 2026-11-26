"""Tests for ExcelReader (.xlsx sheets, listing, and error handling)."""

import pytest
from src.pipeline.ingestion.readers import ExcelReader, ParseError


def test_read_xlsx(tmp_excel):
    reader = ExcelReader(tmp_excel)
    df = reader.read()
    assert len(df) == 2
    assert list(df.columns) == ["date", "sales", "spend"]


def test_read_specific_sheet(tmp_excel):
    reader = ExcelReader(tmp_excel)
    df = reader.read(sheet_name="Q4_Spend")
    assert len(df) == 2


def test_list_sheets(tmp_excel):
    reader = ExcelReader(tmp_excel)
    sheets = reader.list_sheets()
    assert "Sheet1" in sheets
    assert "Q4_Spend" in sheets


def test_nonexistent_sheet_raises(tmp_excel):
    reader = ExcelReader(tmp_excel)
    with pytest.raises(ParseError):
        reader.read(sheet_name="NonExistentSheet")
