"""IntegrityValidator module for validating key uniqueness, date continuity, and date bounds."""

from __future__ import annotations

import logging
from typing import Any

import pandas as pd

from .validation_types import ValidationIssue

logger = logging.getLogger(__name__)


class IntegrityValidator:
    """Validates structural data integrity including keys and temporal continuity."""

    def __init__(
        self,
        key_config: dict[str, Any] | list[str] | None = None,
        date_column: str = "date",
        date_min: str = "2015-01-01",
        date_max: str = "2030-12-31",
        expected_interval_days: int = 7,
        gap_tolerance_multiplier: float = 1.5,
    ) -> None:
        """Initialise IntegrityValidator.

        Args:
            key_config: Dict with 'full', 'partial', 'missing_key_behavior' or a list of column names.
            date_column: Name of the date column.
            date_min: Earliest allowed date.
            date_max: Latest allowed date.
            expected_interval_days: Typical interval between observations (default 7 for weekly).
            gap_tolerance_multiplier: Threshold multiplier before flagging a gap (default 1.5).
        """
        if isinstance(key_config, list):
            self.key_full = key_config
            self.key_partial = [c for c in key_config if c != "organisation_id"] or key_config
            self.missing_key_behavior = "skip_with_warning"
        elif isinstance(key_config, dict):
            self.key_full = key_config.get("full", ["organisation_id", "date"])
            self.key_partial = key_config.get("partial", ["date"])
            self.missing_key_behavior = key_config.get("missing_key_behavior", "skip_with_warning")
        else:
            self.key_full = ["organisation_id", "date"]
            self.key_partial = ["date"]
            self.missing_key_behavior = "skip_with_warning"

        self.date_column = date_column
        self.date_min = date_min
        self.date_max = date_max
        self.expected_interval_days = expected_interval_days
        self.gap_tolerance_multiplier = gap_tolerance_multiplier

    def validate(self, df: pd.DataFrame, phase: str = "full") -> list[ValidationIssue]:
        """Validate integrity constraints.

        Args:
            df: DataFrame to inspect (read-only).
            phase: 'partial' (pre-metadata) or 'full' (post-metadata).

        Returns:
            List of ValidationIssue objects.
        """
        issues: list[ValidationIssue] = []

        # 1. Unique Key check (phase-aware)
        target_keys = self.key_partial if phase == "partial" else self.key_full
        missing_keys = [k for k in target_keys if k not in df.columns]

        if missing_keys:
            if self.missing_key_behavior == "error":
                issues.append(
                    ValidationIssue(
                        severity="error",
                        category="integrity",
                        field=None,
                        message=f"Missing key columns: {missing_keys}",
                        details={"missing_keys": missing_keys, "phase": phase},
                    )
                )
            else:
                issues.append(
                    ValidationIssue(
                        severity="warning",
                        category="integrity",
                        field=None,
                        message=f"Missing key columns {missing_keys}; skipping uniqueness check in phase '{phase}'",
                        details={"missing_keys": missing_keys, "phase": phase},
                    )
                )
        else:
            n_dup = int(df.duplicated(subset=target_keys, keep=False).sum())
            if n_dup > 0:
                issues.append(
                    ValidationIssue(
                        severity="error",
                        category="integrity",
                        field=None,
                        message=f"{n_dup} duplicate rows on key {target_keys}",
                        details={"n_duplicates": n_dup, "key_columns": target_keys, "phase": phase},
                    )
                )

        # 2. Date checks (continuity and range)
        if self.date_column in df.columns:
            # Parse dates without mutating input DataFrame
            parsed_dates = pd.to_datetime(df[self.date_column], errors="coerce").dropna()
            if not parsed_dates.empty:
                unique_dates = pd.Series(parsed_dates.sort_values().unique())

                # Continuity check
                if len(unique_dates) >= 2:
                    diffs = unique_dates.diff().dt.days.dropna()
                    threshold = self.expected_interval_days * self.gap_tolerance_multiplier
                    gaps = diffs[diffs > threshold]
                    if len(gaps) > 0:
                        issues.append(
                            ValidationIssue(
                                severity="warning",
                                category="integrity",
                                field=self.date_column,
                                message=f"{len(gaps)} date gaps detected (expected ~{self.expected_interval_days} days apart)",
                                details={"n_gaps": int(len(gaps)), "max_gap_days": float(diffs.max())},
                            )
                        )

                # Date range check
                min_d = parsed_dates.min()
                max_d = parsed_dates.max()
                if min_d < pd.Timestamp(self.date_min) or max_d > pd.Timestamp(self.date_max):
                    issues.append(
                        ValidationIssue(
                            severity="warning",
                            category="integrity",
                            field=self.date_column,
                            message=f"Date range {min_d.date()} to {max_d.date()} outside expected bounds",
                            details={
                                "min_date": str(min_d.date()),
                                "max_date": str(max_d.date()),
                                "allowed_min": self.date_min,
                                "allowed_max": self.date_max,
                            },
                        )
                    )

        return issues
