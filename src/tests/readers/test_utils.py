"""Tests for reader utilities (detect_encoding, clean_column_names, get_file_info)."""

import pandas as pd
import pytest
from src.pipeline.ingestion.readers.utils import (
    clean_column_names,
    detect_encoding,
    get_file_info,
)


def test_detect_encoding_utf8(tmp_csv_utf8):
    encoding = detect_encoding(tmp_csv_utf8)
    assert encoding.lower() in ("utf-8", "ascii")


def test_detect_encoding_latin1(tmp_csv_latin1):
    encoding = detect_encoding(tmp_csv_latin1)
    # chardet can identify variants of iso-8859, latin-1, or windows-1252 on short samples
    assert any(sub in encoding.lower() for sub in ["iso-8859", "iso8859", "latin", "windows-1252", "cp1252"])


def test_clean_column_names_strips_whitespace():
    df = pd.DataFrame(columns=[" date ", "  spend\t", "revenue  "])
    cleaned = clean_column_names(df)
    assert list(cleaned.columns) == ["date", "spend", "revenue"]


def test_clean_column_names_handles_bom():
    df = pd.DataFrame(columns=["\ufeffdate", "\ufeffspend"])
    cleaned = clean_column_names(df)
    assert list(cleaned.columns) == ["date", "spend"]


def test_clean_column_names_handles_empty_names():
    df = pd.DataFrame(columns=["date", "  ", "", "spend"])
    cleaned = clean_column_names(df)
    assert list(cleaned.columns) == ["date", "unnamed_0", "unnamed_1", "spend"]


def test_get_file_info(tmp_csv_utf8):
    info = get_file_info(tmp_csv_utf8)
    assert info["exists"] is True
    assert info["name"] == "sample_utf8.csv"
    assert info["extension"] == ".csv"
    assert info["size_bytes"] > 0
