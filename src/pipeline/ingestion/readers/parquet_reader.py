"""Reader for Apache Parquet columnar files."""

from __future__ import annotations

import logging
from typing import Any

import pandas as pd

from .base_reader import BaseReader
from .exceptions import ParseError, ReaderError

logger = logging.getLogger(__name__)


class ParquetReader(BaseReader):
    """Reader for Apache Parquet files powered by pyarrow."""

    def read(
        self,
        columns: list[str] | None = None,
        **kwargs: Any,
    ) -> pd.DataFrame:
        """Read Parquet file into a pandas DataFrame.

        Args:
            columns: Specific column names to read for memory and I/O efficiency.
            **kwargs: Extra parameters passed to pd.read_parquet.

        Returns:
            Processed and cleaned pandas DataFrame.

        Raises:
            ReaderError: If pyarrow dependency is missing.
            ParseError: If parquet file cannot be parsed.
            EmptyFileError: If file has no data rows.
        """
        if "engine" not in kwargs:
            kwargs["engine"] = "pyarrow"

        logger.info(
            "Reading Parquet file '%s' (columns=%s)",
            self.file_path.name,
            columns,
        )
        try:
            df = pd.read_parquet(self.file_path, columns=columns, **kwargs)
        except ImportError as exc:
            logger.error("Missing parquet engine: %s", exc)
            raise ReaderError(f"Parquet engine 'pyarrow' is required to read '{self.file_path}': {exc}") from exc
        except Exception as exc:
            logger.error("Failed to parse Parquet file '%s': %s", self.file_path, exc)
            raise ParseError(f"Failed to parse Parquet file '{self.file_path}': {exc}") from exc

        return self._post_process(df)
