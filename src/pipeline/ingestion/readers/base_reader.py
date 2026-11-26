"""Abstract base class for all file readers."""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from .exceptions import EmptyFileError, FileNotFoundReaderError, InvalidFileError
from .utils import clean_column_names

logger = logging.getLogger(__name__)


@dataclass
class FileInfo:
    """Metadata about a file."""

    path: Path
    name: str
    size_bytes: int
    extension: str
    exists: bool


class BaseReader(ABC):
    """Abstract base class for all file readers."""

    def __init__(self, file_path: str | Path):
        """Initialize and validate the target file.

        Args:
            file_path: Path to the file to read.

        Raises:
            FileNotFoundReaderError: If file does not exist.
            InvalidFileError: If path is not a file (e.g. is a directory).
            EmptyFileError: If file size is 0 bytes.
        """
        self.file_path = Path(file_path).resolve()
        self._validate_file()
        self._df: pd.DataFrame | None = None

    def _validate_file(self) -> None:
        """Validate that the file exists, is a regular file, and is non-empty."""
        if not self.file_path.exists():
            logger.error("File not found: %s", self.file_path)
            raise FileNotFoundReaderError(f"File not found: '{self.file_path}'")

        if not self.file_path.is_file():
            logger.error("Path is not a valid regular file: %s", self.file_path)
            raise InvalidFileError(f"Path is not a regular file: '{self.file_path}'")

        if self.file_path.stat().st_size == 0:
            logger.error("File is 0 bytes: %s", self.file_path)
            raise EmptyFileError(f"File is 0 bytes (empty): '{self.file_path}'")

    @property
    def file_info(self) -> FileInfo:
        """Return structured metadata about the file."""
        return FileInfo(
            path=self.file_path,
            name=self.file_path.name,
            size_bytes=self.file_path.stat().st_size,
            extension=self.file_path.suffix.lower(),
            exists=self.file_path.exists(),
        )

    @abstractmethod
    def read(self, **kwargs: Any) -> pd.DataFrame:
        """Read the file and return a DataFrame.

        Must be implemented by subclasses.

        Args:
            **kwargs: Format-specific parser keyword arguments.

        Returns:
            Processed pandas DataFrame.
        """
        pass

    def read_cached(self, **kwargs: Any) -> pd.DataFrame:
        """Read the file with memory caching.

        Avoids re-reading and re-parsing identical disk files when invoked
        multiple times on the same reader instance.

        Args:
            **kwargs: Keyword arguments forwarded to read().

        Returns:
            Cached pandas DataFrame.
        """
        if self._df is None:
            self._df = self.read(**kwargs)
        return self._df

    def _post_process(self, df: pd.DataFrame) -> pd.DataFrame:
        """Common post-processing: clean column names and verify non-empty data.

        Args:
            df: Raw parsed DataFrame.

        Returns:
            Cleaned DataFrame.

        Raises:
            EmptyFileError: If DataFrame has 0 rows or 0 columns.
        """
        df_clean = clean_column_names(df)

        if df_clean.shape[1] == 0:
            logger.error("Parsed DataFrame has 0 columns: %s", self.file_path)
            raise EmptyFileError(f"File has 0 columns (empty structure): '{self.file_path}'")

        if df_clean.empty or len(df_clean) == 0:
            logger.error("Parsed DataFrame has 0 rows: %s", self.file_path)
            raise EmptyFileError(f"File has 0 data rows (empty): '{self.file_path}'")

        n_rows, n_cols = df_clean.shape
        logger.info(
            "Loaded %d rows x %d columns from %s",
            n_rows,
            n_cols,
            self.file_path.name,
        )
        return df_clean
