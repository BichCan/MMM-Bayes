"""Tests: cột mã tiền tệ không bị xóa trắng; giá trị không đọc được thì báo lỗi."""

from __future__ import annotations

import pandas as pd
import pytest

from src.pipeline.ingestion.normalization.value_cleaner import ValueCleaner


def test_currency_code_column_is_kept() -> None:
    """Lỗi cũ: "GBP", "USD" bị coi là số tiền và bị xóa thành NA."""
    codes = ["GBP", "USD", "EUR", "AUD", "CAD"]
    df = pd.DataFrame({"currency": codes})
    out = ValueCleaner().clean_dataframe(df)
    assert out["currency"].tolist() == codes


def test_currency_code_column_whitespace_and_null_markers_cleaned() -> None:
    df = pd.DataFrame({"currency": [" GBP ", "n/a", "USD"]})
    out = ValueCleaner().clean_dataframe(df)
    assert out["currency"].iloc[0] == "GBP"
    assert pd.isna(out["currency"].iloc[1])
    assert out["currency"].iloc[2] == "USD"


def test_amount_column_with_symbols_still_parsed() -> None:
    df = pd.DataFrame({"spend": ["£1,234.50", "$20", "1.000.000 VND", "n/a"]})
    out = ValueCleaner().clean_dataframe(df)
    assert out["spend"].tolist()[:3] == [1234.5, 20.0, 1000000.0]
    assert pd.isna(out["spend"].iloc[3])


def test_unparseable_amount_raises_instead_of_silent_na() -> None:
    df = pd.DataFrame({"spend": ["£1,234", "abc", "$5"]})
    with pytest.raises(ValueError, match="spend"):
        ValueCleaner().clean_dataframe(df)
