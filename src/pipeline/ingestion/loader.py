"""Deprecated: use src.pipeline.ingestion.readers instead.

Migration Guide:
    Replace:
        from src.pipeline.ingestion.loader import load_csv
        df = load_csv("path/to/data.csv")

    With:
        from src.pipeline.ingestion.readers import CSVReader
        df = CSVReader("path/to/data.csv").read()

    Or via the factory:
        from src.pipeline.ingestion.readers import get_reader
        df = get_reader("path/to/data.csv").read()
"""

from __future__ import annotations

import warnings
from pathlib import Path
from typing import Union

import pandas as pd

from .readers import CSVReader, detect_encoding as _detect_encoding

warnings.warn(
    "loader.py is deprecated. Use src.pipeline.ingestion.readers instead.",
    DeprecationWarning,
    stacklevel=2,
)


def detect_encoding(file_path: Union[str, Path]) -> str:
    """Deprecated: use src.pipeline.ingestion.readers.detect_encoding instead."""
    warnings.warn(
        "detect_encoding() in loader.py is deprecated. Use src.pipeline.ingestion.readers.detect_encoding.",
        DeprecationWarning,
        stacklevel=2,
    )
    return _detect_encoding(file_path)


def load_csv(file_path: Union[str, Path]) -> pd.DataFrame:
    """Deprecated: use CSVReader(file_path).read() instead."""
    warnings.warn(
        "load_csv() is deprecated. Use CSVReader(file_path).read() from src.pipeline.ingestion.readers instead.",
        DeprecationWarning,
        stacklevel=2,
    )
    return CSVReader(file_path).read()
