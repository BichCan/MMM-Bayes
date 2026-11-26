"""ValueCleaner module for cleaning raw string and currency values before type casting."""

from __future__ import annotations

import logging
import re
from typing import Any

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

NULL_MARKERS = {
    "",
    "nan",
    "none",
    "null",
    "n/a",
    "na",
    "-",
    "--",
    "#n/a",
    "#na",
    "nil",
    "undefined",
    "?",
}

CURRENCY_PATTERN = re.compile(
    r"[\$€£¥₫]|\b(vnd|usd|eur|gbp|jpy)\b", re.IGNORECASE
)


class ValueCleaner:
    """Cleans string values, null markers, and currency formatting before type casting."""

    def __init__(self, null_markers: set[str] | None = None) -> None:
        """Initialise ValueCleaner with null markers set."""
        self.null_markers = {m.lower() for m in (null_markers or NULL_MARKERS)}

    @staticmethod
    def _deduplicate_columns(df: pd.DataFrame) -> pd.DataFrame:
        """Kiểm tra tên cột trùng; KHÔNG tự gộp (NO AUTO-FIX).

        Mapping hai tầng chỉ đổi tên cột khi một trường chỉ có một cột nguồn,
        nên trùng tên ở đây là lỗi cấu hình. Hàm báo lỗi để người dùng xử lý
        ở bước xác nhận mapping, thay vì cộng hoặc bỏ dữ liệu âm thầm.

        Raises:
            ValueError: nếu có tên cột trùng.
        """
        dup = df.columns[df.columns.duplicated()].unique().tolist()
        if dup:
            raise ValueError(
                f"Tên cột trùng sau mapping: {dup}. Mỗi trường schema chỉ được "
                "có một cột nguồn; kiểm tra bước xác nhận mapping."
            )
        return df


    def clean_dataframe(self, df: pd.DataFrame) -> pd.DataFrame:
        """Apply appropriate cleaning to each column based on content and dtype.

        Args:
            df: Raw mapped DataFrame.

        Returns:
            A new DataFrame with cleaned string and currency values.
        """
        # Guard: resolve duplicate column names before iterating
        df_clean = self._deduplicate_columns(df).copy()

        for col in df_clean.columns:
            series = df_clean[col]
            if not self._is_string_or_object_column(series):
                logger.debug("Column '%s' is already non-string dtype (%s), skipping string cleaning.", col, series.dtype)
                continue

            if self._is_currency_column(series):
                logger.debug("Cleaning currency formatting in column '%s'", col)
                cleaned = self._clean_currency_column(series)
                self._check_no_values_lost(col, series, cleaned)
                df_clean[col] = cleaned
            else:
                logger.debug("Cleaning string whitespace/null markers in column '%s'", col)
                df_clean[col] = self._clean_string_column(series)

        return df_clean

    def _is_string_or_object_column(self, series: pd.Series) -> bool:
        """Check if a series is object or string dtype."""
        return pd.api.types.is_object_dtype(series) or pd.api.types.is_string_dtype(series)

    def _is_currency_column(self, series: pd.Series) -> bool:
        """Check if any non-null values look like amounts with currency formatting.

        A value must contain both a currency symbol/code AND a digit (e.g.
        "£1,234", "1.000 VND"). A bare currency code such as "GBP" is a label,
        not an amount, so columns like ``currency`` are not treated as amounts.
        """
        sample_values = series.dropna().astype(str).head(50)
        for val in sample_values:
            if CURRENCY_PATTERN.search(val) and any(ch.isdigit() for ch in val):
                return True
        return False

    def _check_no_values_lost(
        self, col: str, original: pd.Series, cleaned: pd.Series
    ) -> None:
        """Raise if currency cleaning turned real values into NA (NO AUTO-FIX).

        Null markers ("", "n/a", ...) becoming NA is expected; any other value
        that cannot be parsed is reported instead of being silently dropped.
        """
        def _is_real(val: Any) -> bool:
            if pd.isna(val):
                return False
            return re.sub(r"\s+", " ", str(val).strip()).lower() not in self.null_markers

        lost = original.map(_is_real) & cleaned.isna()
        if lost.any():
            examples = original[lost].astype(str).unique()[:5].tolist()
            raise ValueError(
                f"Cột '{col}': {int(lost.sum())} giá trị không đọc được thành số "
                f"sau khi bỏ ký hiệu tiền tệ (ví dụ: {examples}). Không tự xóa "
                "dữ liệu; kiểm tra lại định dạng hoặc mapping của cột này."
            )

    def _clean_string_column(self, series: pd.Series) -> pd.Series:
        """Strip leading/trailing whitespace, collapse multiple spaces, replace null markers."""
        def _clean_val(val: Any) -> Any:
            if pd.isna(val):
                return pd.NA
            s = str(val).strip()
            # Collapse multiple spaces
            s = re.sub(r"\s+", " ", s)
            if s.lower() in self.null_markers:
                return pd.NA
            return s

        return series.apply(_clean_val)

    def _clean_currency_column(self, series: pd.Series) -> pd.Series:
        """Remove currency symbols, separators, and convert to numeric using pd.to_numeric."""
        def _clean_val(val: Any) -> Any:
            if pd.isna(val):
                return pd.NA
            s = str(val).strip()
            # Collapse multiple spaces
            s = re.sub(r"\s+", " ", s)
            if s.lower() in self.null_markers:
                return pd.NA

            # Remove currency symbols and currency codes
            s = CURRENCY_PATTERN.sub("", s).strip()

            # Remove spaces
            s = s.replace(" ", "")

            # If empty after removing currency
            if not s or s.lower() in self.null_markers:
                return pd.NA

            # Handle European vs US number formatting
            # Example: 1.234.567,89 -> 1234567.89
            # Example: 1,234,567.89 -> 1234567.89
            if "," in s and "." in s:
                first_comma = s.find(",")
                first_dot = s.find(".")
                if first_comma < first_dot:
                    # 1,234,567.89 -> US format
                    s = s.replace(",", "")
                else:
                    # 1.234.567,89 -> European format
                    s = s.replace(".", "").replace(",", ".")
            elif "," in s:
                # Could be 1,234,567 or 12,34
                parts = s.split(",")
                # If all parts after first are 3 digits, it's thousands separator
                if len(parts) > 1 and all(len(p) == 3 for p in parts[1:]):
                    s = "".join(parts)
                elif len(parts) == 2 and len(parts[1]) in (1, 2):
                    # Likely decimal comma like 12,50
                    s = parts[0] + "." + parts[1]
                else:
                    s = s.replace(",", "")
            elif "." in s:
                # Could be 1.234.567 (VND dot thousand sep) or 123.45 (decimal)
                parts = s.split(".")
                if len(parts) > 2:
                    # Multiple dots: definitely thousand separators
                    s = "".join(parts)
                elif len(parts) == 2 and len(parts[1]) == 3 and len(parts[0]) <= 3:
                    # e.g. 500.000 or 1.234 -> in VND context this is thousands
                    # But if float column, pd.to_numeric handles standard decimals
                    s = "".join(parts)

            try:
                num = float(s)
                return num
            except (ValueError, TypeError):
                return pd.NA

        cleaned_series = series.apply(_clean_val)
        return pd.to_numeric(cleaned_series, errors="coerce")
