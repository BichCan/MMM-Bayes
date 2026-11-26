"""Utility functions for file inspection, encoding detection, and column cleaning."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import chardet
import pandas as pd

from .exceptions import EncodingError

logger = logging.getLogger(__name__)


def detect_encoding(file_path: str | Path, sample_size: int = 100_000) -> str:
    """Detect file encoding using chardet on a sample byte buffer.

    Args:
        file_path: Path to the file.
        sample_size: Maximum number of bytes to inspect (default 100,000).

    Returns:
        Detected encoding string, falling back to 'utf-8'.

    Raises:
        EncodingError: If the file cannot be read.
    """
    path = Path(file_path)
    try:
        with open(path, "rb") as f:
            raw = f.read(sample_size)
    except Exception as exc:
        logger.error("Failed to read file '%s' for encoding detection: %s", path, exc)
        raise EncodingError(f"Cannot read file '{path}' for encoding detection: {exc}") from exc

    if not raw:
        return "utf-8"

    detected = chardet.detect(raw)
    encoding = detected.get("encoding") or "utf-8"
    confidence = detected.get("confidence", 0.0)
    logger.debug(
        "Detected encoding '%s' with confidence %.2f for '%s'",
        encoding,
        confidence,
        path.name,
    )
    return encoding


def clean_column_names(df: pd.DataFrame) -> pd.DataFrame:
    """Clean column names of a DataFrame without in-place mutation.

    Transformations:
    1. Strip leading and trailing whitespace.
    2. Strip UTF-8 Byte Order Mark (\\ufeff).
    3. Replace empty or all-whitespace column names with 'unnamed_0', 'unnamed_1', etc.

    Args:
        df: Input DataFrame.

    Returns:
        A new DataFrame with cleaned column names.
    """
    df_clean = df.copy()
    new_cols: list[str] = []
    unnamed_counter = 0

    for col in df_clean.columns:
        col_str = str(col)
        # Strip BOM
        col_str = col_str.replace("\ufeff", "")
        # Strip whitespace
        col_str = col_str.strip()

        if not col_str:
            new_cols.append(f"unnamed_{unnamed_counter}")
            unnamed_counter += 1
        else:
            new_cols.append(col_str)

    df_clean.columns = new_cols
    return df_clean


def get_file_info(file_path: str | Path) -> dict[str, Any]:
    """Get metadata for a given file path.

    Args:
        file_path: Path to the target file.

    Returns:
        Dict containing path, name, size_bytes, extension, and exists flag.
    """
    path = Path(file_path).resolve()
    exists = path.exists()
    size_bytes = path.stat().st_size if exists and path.is_file() else 0
    return {
        "path": path,
        "name": path.name,
        "size_bytes": size_bytes,
        "extension": path.suffix.lower(),
        "exists": exists,
    }
