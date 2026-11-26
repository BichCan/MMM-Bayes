"""Extract date-derived features from a 'date' column."""

from __future__ import annotations

import logging
from typing import Any

import numpy as np
import pandas as pd

from .exceptions import FeatureEngineeringError, MissingDateColumnError

logger = logging.getLogger(__name__)

# Mùa vụ chỉ dùng chu kỳ năm (doy) và chu kỳ tuần (dow); không bao giờ sinh chu kỳ ngày-trong-tháng.
FORBIDDEN_FEATURES = ("dom_sin", "dom_cos")


class DateFeatureExtractor:
    """Extract deterministic date features from a DataFrame."""

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        """Initialise DateFeatureExtractor.

        Args:
            config: Configuration dictionary specifying:
                - date_column: Name of the date column (default: "date").
                - features: Dict of feature toggles.
                - on_conflict: "skip" | "overwrite" | "error" (default: "skip").
                - on_missing_date: "error" | "skip_all" (default: "error").
        """
        self.config = config or {}
        self.date_col = self.config.get("date_column", "date")
        self.features_config = self.config.get("features", {})
        self.on_conflict = self.config.get("on_conflict", "skip")
        self.on_missing_date = self.config.get("on_missing_date", "error")
        self.series_col = self.config.get("series_column")
        # Time origin (start date and step in days) used per series by the last extract() call.
        self.last_time_origins: dict[str, dict[str, Any]] = {}

    def extract(
        self,
        df: pd.DataFrame,
        reference_origins: dict[str, dict[str, Any]] | None = None,
    ) -> tuple[pd.DataFrame, list[str], list[str], list[str]]:
        """Extract date features without mutating the input DataFrame.

        Args:
            df: Input DataFrame with date column.
            reference_origins: ``{series_id: {"start": "YYYY-MM-DD", "step_days": int}}`` taken
                from the training set. When given, ``trend``, ``days_since_start`` and
                ``weeks_since_start`` are measured from these origins, so validation and test
                sets share the training time axis. Series missing from it fall back to their
                own first date (with a warning). Without it each series starts at its own first date.

        Returns:
            Tuple of (df_with_features, features_added, features_skipped, warnings).

        Raises:
            MissingDateColumnError: If date column is missing and on_missing_date="error".
            FeatureEngineeringError: If date column is not datetime64.
        """
        warnings: list[str] = []
        features_added: list[str] = []
        features_skipped: list[str] = []

        # 1. Date column presence check
        if self.date_col not in df.columns:
            if self.on_missing_date == "error":
                raise MissingDateColumnError(
                    f"Required date column '{self.date_col}' not found in DataFrame."
                )
            else:
                warn_msg = f"Date column '{self.date_col}' not found — all feature engineering skipped"
                logger.warning(warn_msg)
                warnings.append(warn_msg)
                return df.copy(), [], [], warnings

        # 2. Type validation
        date_series = df[self.date_col]
        if not (
            pd.api.types.is_datetime64_any_dtype(date_series)
            or str(date_series.dtype).startswith("datetime64")
        ):
            raise FeatureEngineeringError(
                f"Date column '{self.date_col}' must be datetime64, got '{date_series.dtype}'."
            )

        out_df = df.copy()

        # Helper to assign feature adhering to conflict rules
        def _try_add(feat_name: str, values: pd.Series) -> None:
            if not self.features_config.get(feat_name, False):
                return

            if feat_name in out_df.columns:
                if self.on_conflict == "error":
                    raise FeatureEngineeringError(
                        f"Feature column '{feat_name}' already exists in DataFrame."
                    )
                elif self.on_conflict == "skip":
                    logger.warning("Column '%s' already exists — skipping", feat_name)
                    features_skipped.append(feat_name)
                    return
                # if overwrite, proceed to set

            out_df[feat_name] = values
            features_added.append(feat_name)

        # ── Group A: Date Derivatives ───────────────────────────────────────
        if self._is_group_needed(["day_of_week", "year", "day_of_month", "day_of_year"]):
            dt = date_series.dt
            if self.features_config.get("day_of_week", False):
                _try_add("day_of_week", dt.dayofweek.astype("Int64"))
            if self.features_config.get("year", False):
                _try_add("year", dt.year.astype("Int64"))
            if self.features_config.get("day_of_month", False):
                _try_add("day_of_month", dt.day.astype("Int64"))
            if self.features_config.get("day_of_year", False):
                _try_add("day_of_year", dt.dayofyear.astype("Int64"))

        # ── Group B: Derived Features ─────────────────────────────────────────
        if self.features_config.get("is_weekend", False):
            # Safe calculation preserving NaT as <NA>
            dow = date_series.dt.dayofweek
            is_wknd = pd.Series(pd.NA, index=out_df.index, dtype="Int64")
            valid_mask = dow.notna()
            is_wknd[valid_mask] = (dow[valid_mask] >= 5).astype(int)
            _try_add("is_weekend", is_wknd)

        origin, step = self._time_origins(df, date_series, reference_origins, warnings)
        elapsed_days = (date_series - origin).dt.days.astype("Int64")

        if self.features_config.get("trend", False):
            # Period index since the series origin (0, 1, 2, ... for regular data), not a row counter.
            _try_add("trend", (elapsed_days // step).astype("Int64"))

        if self.features_config.get("days_since_start", False):
            _try_add("days_since_start", elapsed_days)

        if self.features_config.get("weeks_since_start", False):
            _try_add("weeks_since_start", (elapsed_days // 7).astype("Int64"))

        # ── Group C: Cyclical Features ───────────────────────────────────────
        dt = date_series.dt
        # Chu kỳ năm: 365.25 ngày, mùa vụ lặp lại hàng năm.
        if self.features_config.get("doy_sin", False) or self.features_config.get("doy_cos", False):
            doy = dt.dayofyear.astype(float)
            if self.features_config.get("doy_sin", False):
                _try_add("doy_sin", np.sin(2.0 * np.pi * doy / 365.25))
            if self.features_config.get("doy_cos", False):
                _try_add("doy_cos", np.cos(2.0 * np.pi * doy / 365.25))

        if self.features_config.get("dow_sin", False) or self.features_config.get("dow_cos", False):
            d = dt.dayofweek.astype(float)
            if self.features_config.get("dow_sin", False):
                _try_add("dow_sin", np.sin(2.0 * np.pi * d / 7.0))
            if self.features_config.get("dow_cos", False):
                _try_add("dow_cos", np.cos(2.0 * np.pi * d / 7.0))

        # ── Group D: Sự kiện (cờ 0/1) ───────────────────────────────────────
        if self.features_config.get("christmas_window", False):
            _try_add("christmas_window", self._christmas_window(date_series, out_df.index))

        if self.features_config.get("black_friday_window", False):
            _try_add("black_friday_window", self._black_friday_window(date_series, out_df.index))

        banned = [c for c in FORBIDDEN_FEATURES if c in out_df.columns]
        if banned:
            out_df = out_df.drop(columns=banned)
            features_added = [f for f in features_added if f not in banned]
            warnings.append(f"Removed forbidden cyclical features: {banned}")

        return out_df, features_added, features_skipped, warnings

    def _time_origins(
        self,
        df: pd.DataFrame,
        dates: pd.Series,
        reference: dict[str, dict[str, Any]] | None,
        warnings: list[str],
    ) -> tuple[pd.Series, pd.Series]:
        """Per-row origin date and step (days); records the origins used in ``last_time_origins``."""
        if self.series_col and self.series_col in df.columns:
            keys = df[self.series_col].astype(str)
        else:
            keys = pd.Series("__all__", index=df.index)
        origin = pd.Series(pd.NaT, index=df.index, dtype="datetime64[ns]")
        step = pd.Series(1, index=df.index, dtype="int64")
        used: dict[str, dict[str, Any]] = {}
        fallback: list[str] = []
        for key, idx in keys.groupby(keys).groups.items():
            d = dates.loc[idx].dropna().sort_values()
            ref = (reference or {}).get(key)
            if ref is not None:
                start, step_days = pd.Timestamp(ref["start"]), int(ref["step_days"])
            else:
                if reference:
                    fallback.append(key)
                start = d.min() if len(d) else pd.NaT
                gaps = d.diff().dropna().dt.days
                step_days = int(gaps.mode().iloc[0]) if len(gaps) and gaps.mode().iloc[0] > 0 else 1
            origin.loc[idx] = start
            step.loc[idx] = step_days
            if pd.notna(start):
                used[key] = {"start": start.date().isoformat(), "step_days": step_days}
        if fallback:
            msg = f"{len(fallback)} series not in the reference origins; their own first date was used: {fallback[:5]}"
            logger.warning(msg)
            warnings.append(msg)
        self.last_time_origins = used
        return origin, step

    @staticmethod
    def _christmas_window(dates: pd.Series, index: pd.Index) -> pd.Series:
        """1 từ 1/12 đến 26/12, 0 otherwise; NaT giữ NA."""
        in_window = (dates.dt.month == 12) & (dates.dt.day <= 26)
        return _to_flag(in_window, dates, index)

    @staticmethod
    def _black_friday_window(dates: pd.Series, index: pd.Index) -> pd.Series:
        """1 từ Thứ Hai của tuần Black Friday đến Cyber Monday, 0 otherwise.

        Black Friday = thứ Sáu sau Lễ Tạ ơn (Thứ Năm thứ tư của tháng 11).
        Cyber Monday = Black Friday + 3 ngày.
        """
        flags = pd.Series(pd.NA, index=index, dtype="Int64")
        valid = dates.notna()
        years = sorted(dates[valid].dt.year.unique())
        in_window = pd.Series(False, index=index)
        for year in years:
            # Thứ Năm thứ tư của tháng 11 (Thanksgiving, Mỹ)
            nov1 = pd.Timestamp(year=year, month=11, day=1)
            first_thu = nov1 + pd.Timedelta(days=(3 - nov1.dayofweek) % 7)
            thanksgiving = first_thu + pd.Timedelta(weeks=3)
            black_friday = thanksgiving + pd.Timedelta(days=1)
            monday = black_friday - pd.Timedelta(days=4)
            cyber_monday = black_friday + pd.Timedelta(days=3)
            in_window |= (dates >= monday) & (dates <= cyber_monday)
        return _to_flag(in_window, dates, index, flags)

    def _is_group_needed(self, feature_names: list[str]) -> bool:
        """Check if at least one feature in the list is enabled."""
        return any(self.features_config.get(f, False) for f in feature_names)


def _to_flag(
    mask: pd.Series,
    dates: pd.Series,
    index: pd.Index,
    flags: pd.Series | None = None,
) -> pd.Series:
    """Chuyển mask boolean thành cờ Int64 0/1, giữ NA cho ngày NaT."""
    if flags is None:
        flags = pd.Series(pd.NA, index=index, dtype="Int64")
    valid = dates.notna()
    flags[valid] = mask[valid].astype(int)
    return flags

    def _is_group_needed(self, feature_names: list[str]) -> bool:
        """Check if at least one feature in the list is enabled."""
        return any(self.features_config.get(f, False) for f in feature_names)
