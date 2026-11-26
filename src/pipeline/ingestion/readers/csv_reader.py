"""Reader for delimiter-separated files (CSV, TSV, TXT) with automatic encoding detection."""

from __future__ import annotations

import logging
from typing import Any

import pandas as pd

from .base_reader import BaseReader
from .exceptions import EmptyFileError, EncodingError, ParseError
from .utils import detect_encoding

logger = logging.getLogger(__name__)


class CSVReader(BaseReader):
    """Reader for CSV/TSV/TXT files with multi-stage encoding fallback."""

    def read(
        self,
        encoding: str | None = None,
        sep: str = ",",
        **kwargs: Any,
    ) -> pd.DataFrame:
        """Read CSV file into a pandas DataFrame.

        If encoding is not provided, attempts automatic detection with chardet
        followed by a fallback cascade: [detected, 'utf-8', 'utf-8-sig', 'latin-1'].

        Args:
            encoding: Explicit encoding to use (e.g. 'utf-8', 'latin-1').
                If None, auto-detects.
            sep: Column delimiter. Default ','.
            **kwargs: Extra parameters passed to pd.read_csv.

        Returns:
            Processed and cleaned pandas DataFrame.

        Raises:
            EncodingError: If file cannot be decoded with any candidate encoding.
            ParseError: If file cannot be parsed as valid delimited data.
            EmptyFileError: If file has no rows or columns.
        """
        # Ensure low_memory defaults to False to prevent dtype inference warnings
        if "low_memory" not in kwargs:
            kwargs["low_memory"] = False

        if encoding is not None:
            # Force explicit encoding
            candidate_encodings = [encoding]
        else:
            # Auto-detect + fallback cascade
            detected = detect_encoding(self.file_path)
            candidate_encodings = []
            for enc in [detected, "utf-8", "utf-8-sig", "latin-1"]:
                if enc and enc.lower() not in [c.lower() for c in candidate_encodings]:
                    candidate_encodings.append(enc)

        df: pd.DataFrame | None = None
        attempted_encodings: list[str] = []

        for candidate in candidate_encodings:
            attempted_encodings.append(candidate)
            logger.info(
                "Attempting to read '%s' using encoding '%s' (sep='%s')",
                self.file_path.name,
                candidate,
                sep,
            )
            try:
                df = pd.read_csv(self.file_path, encoding=candidate, sep=sep, **kwargs)
                break
            except UnicodeDecodeError as exc:
                logger.info(
                    "Failed to decode '%s' with encoding '%s': %s",
                    self.file_path.name,
                    candidate,
                    exc,
                )
                continue
            except pd.errors.EmptyDataError as exc:
                logger.error("EmptyDataError reading '%s': %s", self.file_path, exc)
                raise EmptyFileError(f"File '{self.file_path}' contains no data") from exc
            except pd.errors.ParserError as exc:
                logger.error("ParserError reading '%s': %s", self.file_path, exc)
                raise ParseError(f"Malformed delimited file '{self.file_path}': {exc}") from exc
            except Exception as exc:
                logger.error("Unexpected error parsing CSV '%s': %s", self.file_path, exc)
                raise ParseError(f"Error parsing '{self.file_path}': {exc}") from exc

        if df is None:
            err_msg = (
                f"Failed to decode file '{self.file_path}' with attempted encodings: "
                f"{attempted_encodings}"
            )
            logger.error(err_msg)
            raise EncodingError(err_msg)

        return self._post_process(df)
