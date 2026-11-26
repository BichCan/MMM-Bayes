"""Readers package for ingestion pipeline."""

from __future__ import annotations

from .base_reader import BaseReader, FileInfo
from .csv_reader import CSVReader
from .excel_reader import ExcelReader
from .exceptions import (
    EmptyFileError,
    EncodingError,
    FileNotFoundReaderError,
    InvalidFileError,
    ParseError,
    ReaderError,
    UnsupportedFormatError,
)
from .factory import READER_REGISTRY, get_reader, supported_extensions
from .parquet_reader import ParquetReader
from .utils import clean_column_names, detect_encoding, get_file_info

__all__ = [
    "BaseReader",
    "FileInfo",
    "CSVReader",
    "ExcelReader",
    "ParquetReader",
    "get_reader",
    "supported_extensions",
    "READER_REGISTRY",
    "ReaderError",
    "FileNotFoundReaderError",
    "InvalidFileError",
    "EmptyFileError",
    "UnsupportedFormatError",
    "ParseError",
    "EncodingError",
    "detect_encoding",
    "clean_column_names",
    "get_file_info",
]
