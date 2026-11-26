"""Reader for Microsoft Excel (.xlsx) workbooks."""

from __future__ import annotations

import logging
from typing import Any

import pandas as pd

from .base_reader import BaseReader
from .exceptions import ParseError

logger = logging.getLogger(__name__)


class ExcelReader(BaseReader):
    """Reader for modern Excel files (.xlsx) powered by openpyxl."""

    def read(
        self,
        sheet_name: str | int = 0,
        **kwargs: Any,
    ) -> pd.DataFrame:
        """Read an Excel workbook sheet into a pandas DataFrame.

        Args:
            sheet_name: Sheet index (0-based) or string title. Default 0.
            **kwargs: Extra parameters passed to pd.read_excel.

        Returns:
            Processed and cleaned pandas DataFrame.

        Raises:
            ParseError: If workbook is corrupted or requested sheet does not exist.
            EmptyFileError: If sheet contains no data rows.
        """
        if "engine" not in kwargs:
            kwargs["engine"] = "openpyxl"

        logger.info(
            "Reading Excel file '%s' (sheet='%s')",
            self.file_path.name,
            sheet_name,
        )
        try:
            df = pd.read_excel(self.file_path, sheet_name=sheet_name, **kwargs)
        except ValueError as exc:
            logger.error("ValueError reading Excel sheet from '%s': %s", self.file_path, exc)
            raise ParseError(f"Error reading Excel sheet from '{self.file_path}': {exc}") from exc
        except Exception as exc:
            logger.error("Failed to parse Excel file '%s': %s", self.file_path, exc)
            raise ParseError(f"Failed to parse Excel file '{self.file_path}': {exc}") from exc

        return self._post_process(df)

    def list_sheets(self) -> list[str]:
        """List all worksheet names available in the Excel workbook.

        Returns:
            List of sheet names as strings.

        Raises:
            ParseError: If workbook cannot be inspected.
        """
        try:
            excel_file = pd.ExcelFile(self.file_path, engine="openpyxl")
            return list(excel_file.sheet_names)
        except Exception as exc:
            logger.error("Failed to list sheets for '%s': %s", self.file_path, exc)
            raise ParseError(f"Failed to inspect sheets in '{self.file_path}': {exc}") from exc
