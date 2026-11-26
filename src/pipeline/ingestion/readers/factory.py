"""Factory for instantiating format-specific readers based on file extensions."""

from __future__ import annotations

import logging
from pathlib import Path

from .base_reader import BaseReader
from .csv_reader import CSVReader
from .excel_reader import ExcelReader
from .exceptions import UnsupportedFormatError
from .parquet_reader import ParquetReader

logger = logging.getLogger(__name__)

# Registry: extension -> reader class
READER_REGISTRY: dict[str, type[BaseReader]] = {
    ".csv": CSVReader,
    ".tsv": CSVReader,
    ".txt": CSVReader,
    ".xlsx": ExcelReader,
    ".parquet": ParquetReader,
}


def get_reader(file_path: str | Path) -> BaseReader:
    """Factory function returning the appropriate reader for a given file extension.

    Args:
        file_path: Target file path (string or Path object).

    Returns:
        Instance of a BaseReader subclass.

    Raises:
        UnsupportedFormatError: If file extension is unsupported or legacy (.xls).
    """
    path = Path(file_path).resolve()
    ext = path.suffix.lower()

    if ext == ".xls":
        msg = "Legacy .xls format is not supported. Please convert to .xlsx first."
        logger.error(msg)
        raise UnsupportedFormatError(
            extension=ext,
            supported=list(READER_REGISTRY.keys()),
            message=msg,
        )

    if ext not in READER_REGISTRY:
        logger.error("Unsupported file extension '%s' for '%s'", ext, path.name)
        raise UnsupportedFormatError(
            extension=ext,
            supported=list(READER_REGISTRY.keys()),
        )

    reader_class = READER_REGISTRY[ext]
    logger.info("Selected %s for '%s'", reader_class.__name__, path.name)
    return reader_class(path)


def supported_extensions() -> list[str]:
    """Return a list of supported file extensions."""
    return list(READER_REGISTRY.keys())
