"""TypeCaster module for converting cleaned columns into schema-defined dtypes."""

from __future__ import annotations

from dataclasses import dataclass, field
import logging
import re
from typing import Any

import numpy as np
import pandas as pd

from .exceptions import TypeCastError

logger = logging.getLogger(__name__)

DATE_FORMAT_CANDIDATES = [
    "%Y-%m-%d",
    "%d-%m-%Y",
    "%m-%d-%Y",
    "%d/%m/%Y",
    "%Y/%m/%d",
    "%d.%m.%Y",
    "%Y.%m.%d",
    "%Y-%m-%d %H:%M:%S",
    "%d/%m/%Y %H:%M:%S",
]

TRUE_VALUES = {"true", "yes", "1", "y", "t", "1.0", "dung", "co"}
FALSE_VALUES = {"false", "no", "0", "n", "f", "0.0", "sai", "khong"}


@dataclass
class CastResult:
    """Result of DataFrame type casting.

    Attributes:
        df: Type-cast DataFrame.
        errors: List of casting failure dicts.
        warnings: List of warning messages.
    """

    df: pd.DataFrame
    errors: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


class TypeCaster:
    """Casts DataFrame columns to target schema types."""

    def __init__(self, schema: dict, boolean_as_int: bool = True) -> None:
        """Initialise TypeCaster with schema.

        Args:
            schema: Full schema dictionary from schema.yaml.
            boolean_as_int: If True, cast boolean fields to nullable Int64 (0/1).
                If False, cast to pandas nullable 'boolean' (True/False).
        """
        self.schema = schema
        self.boolean_as_int = boolean_as_int
        self.fields = schema.get("fields", {})

    def cast_dataframe(self, df: pd.DataFrame) -> CastResult:
        """Cast each column in df to its schema-defined type.

        Columns not present in the schema are passed through unchanged.

        Args:
            df: Cleaned input DataFrame.

        Returns:
            CastResult containing the typed DataFrame and errors/warnings.

        Raises:
            TypeCastError: If >20% of non-null values in any column fail to cast.
        """
        df_typed = df.copy()
        errors: list[dict[str, Any]] = []
        warnings: list[str] = []

        for col in df_typed.columns:
            if col not in self.fields:
                logger.debug("Column '%s' not in schema; leaving unchanged.", col)
                continue

            field_info = self.fields[col]
            target_type = field_info.get("type", "").lower()
            if not target_type:
                continue

            series = df_typed[col]
            casted_series, n_failed, total_valid = self._cast_column(series, col, field_info)

            if total_valid > 0:
                failure_pct = n_failed / total_valid
                if failure_pct > 0.20:
                    msg = (
                        f"Column '{col}' failed casting to '{target_type}': "
                        f"{n_failed}/{total_valid} values failed ({failure_pct:.1%}), "
                        f"exceeding the 20% tolerance threshold."
                    )
                    logger.error(msg)
                    raise TypeCastError(
                        column=col,
                        target_type=target_type,
                        n_failed=n_failed,
                        total_rows=total_valid,
                        pct_failed=failure_pct,
                        message=msg,
                    )
                elif n_failed > 0:
                    warn_msg = (
                        f"Column '{col}' had {n_failed}/{total_valid} values ({failure_pct:.1%}) "
                        f"fail casting to '{target_type}'. Converted to null."
                    )
                    logger.warning(warn_msg)
                    warnings.append(warn_msg)
                    errors.append(
                        {
                            "column": col,
                            "target_type": target_type,
                            "n_failed": n_failed,
                            "total_valid": total_valid,
                            "pct_failed": failure_pct,
                        }
                    )

            df_typed[col] = casted_series

        return CastResult(df=df_typed, errors=errors, warnings=warnings)

    def _cast_column(
        self, series: pd.Series, col_name: str, field_info: dict
    ) -> tuple[pd.Series, int, int]:
        """Cast a single column to its target type and count failures."""
        target_type = field_info.get("type", "").lower()

        # Identify initially valid (non-null and non-empty) entries
        valid_mask = series.notna() & (series != "") & (series != pd.NA)
        total_valid = int(valid_mask.sum())

        if target_type == "date":
            hint_format = field_info.get("format")
            casted = self._cast_date(series, hint_format)
        elif target_type in ("float", "decimal", "numeric"):
            casted = self._cast_float(series)
        elif target_type in ("integer", "int"):
            casted = self._cast_integer(series)
        elif target_type in ("boolean", "bool"):
            casted = self._cast_boolean(series)
        elif target_type == "string":
            casted = self._cast_string(series)
        elif target_type == "category":
            casted = self._cast_category(series)
        else:
            logger.warning("Unknown target type '%s' for column '%s'. Skipping cast.", target_type, col_name)
            return series, 0, total_valid

        # Count how many previously valid entries became NaN / NaT / pd.NA
        failed_mask = valid_mask & casted.isna()
        n_failed = int(failed_mask.sum())

        return casted, n_failed, total_valid

    def _cast_date(self, series: pd.Series, hint_format: str | None = None) -> pd.Series:
        """Cast series to datetime64[ns] trying formats in sequence."""
        if len(series) == 0:
            return pd.to_datetime(series).astype("datetime64[ns]")

        formats_to_try = []
        if hint_format:
            # Convert "YYYY-MM-DD" to "%Y-%m-%d"
            fmt_py = (
                hint_format.replace("YYYY", "%Y")
                .replace("MM", "%m")
                .replace("DD", "%d")
                .replace("HH", "%H")
                .replace("mm", "%M")
                .replace("ss", "%S")
            )
            formats_to_try.append(fmt_py)

        for candidate in DATE_FORMAT_CANDIDATES:
            if candidate not in formats_to_try:
                formats_to_try.append(candidate)

        # First, check if series is already datetime
        if pd.api.types.is_datetime64_any_dtype(series):
            return pd.to_datetime(series).dt.tz_localize(None).astype("datetime64[ns]")

        # Convert to string series for consistent parsing
        str_series = series.astype(str).str.strip()
        str_series = str_series.replace({"<NA>": np.nan, "nan": np.nan, "None": np.nan, "": np.nan})

        # Try formats in order
        best_parsed = None
        min_na_count = len(str_series) + 1

        for fmt in formats_to_try:
            try:
                parsed = pd.to_datetime(str_series, format=fmt, errors="coerce")
                na_count = int(parsed.isna().sum())
                if na_count < min_na_count:
                    min_na_count = na_count
                    best_parsed = parsed
                if na_count == 0:
                    break
            except Exception:
                continue

        if best_parsed is None or min_na_count == len(str_series):
            # Fallback to general pd.to_datetime
            best_parsed = pd.to_datetime(str_series, errors="coerce")

        if pd.api.types.is_datetime64_any_dtype(best_parsed):
            return best_parsed.dt.tz_localize(None).astype("datetime64[ns]")
        return pd.to_datetime(best_parsed).astype("datetime64[ns]")

    def _cast_float(self, series: pd.Series) -> pd.Series:
        """Cast series to float64."""
        if pd.api.types.is_float_dtype(series):
            return series.astype("float64")

        # Clean any commas or spaces if object
        if pd.api.types.is_object_dtype(series) or pd.api.types.is_string_dtype(series):
            cleaned = series.astype(str).str.replace(",", "", regex=False).str.strip()
            return pd.to_numeric(cleaned, errors="coerce").astype("float64")

        return pd.to_numeric(series, errors="coerce").astype("float64")

    def _cast_integer(self, series: pd.Series) -> pd.Series:
        """Cast series to nullable Int64."""
        if pd.api.types.is_integer_dtype(series):
            return series.astype("Int64")

        if pd.api.types.is_object_dtype(series) or pd.api.types.is_string_dtype(series):
            cleaned = series.astype(str).str.replace(",", "", regex=False).str.strip()
            num = pd.to_numeric(cleaned, errors="coerce")
        else:
            num = pd.to_numeric(series, errors="coerce")

        # Round/cast to nullable Int64
        return num.round().astype("Int64")

    def _cast_boolean(self, series: pd.Series) -> pd.Series:
        """Cast series to nullable boolean or Int64."""
        def _map_bool(val: Any) -> Any:
            if pd.isna(val) or val is pd.NA:
                return pd.NA
            if isinstance(val, (bool, np.bool_)):
                return 1 if self.boolean_as_int else bool(val)
            s = str(val).strip().lower()
            if s in TRUE_VALUES:
                return 1 if self.boolean_as_int else True
            if s in FALSE_VALUES:
                return 0 if self.boolean_as_int else False
            return pd.NA

        mapped = series.apply(_map_bool)
        if self.boolean_as_int:
            return mapped.astype("Int64")
        return mapped.astype("boolean")

    def _cast_string(self, series: pd.Series) -> pd.Series:
        """Cast series to pandas string dtype."""
        return series.astype("string")

    def _cast_category(self, series: pd.Series) -> pd.Series:
        """Cast series to pandas category dtype."""
        return series.astype("category")
