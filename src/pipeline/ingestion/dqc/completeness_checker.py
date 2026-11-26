"""Completeness checker for DQC module."""

from __future__ import annotations

import logging
from typing import Any

import pandas as pd

from .dqc_types import DQCIssue, DQCSectionResult

logger = logging.getLogger(__name__)


class CompletenessChecker:
    """Check missing values and completeness characteristics across DataFrame columns."""

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        """Initialise CompletenessChecker.

        Args:
            config: Dictionary containing completeness thresholds:
                - missing_warning_pct (default: 5.0)
                - missing_critical_pct (default: 20.0)
        """
        self.config = config or {}
        self.warning_pct = float(self.config.get("missing_warning_pct", 5.0))
        self.critical_pct = float(self.config.get("missing_critical_pct", 20.0))

    def check(self, df: pd.DataFrame) -> DQCSectionResult:
        """Analyze completeness of the DataFrame without mutating it.

        Args:
            df: Input DataFrame (read-only).

        Returns:
            DQCSectionResult with completeness score, metrics, and issues.
        """
        n_rows, n_cols = df.shape
        if n_rows == 0 or n_cols == 0:
            return DQCSectionResult(
                category="completeness",
                score=0.0,
                issues=[
                    DQCIssue(
                        severity="critical",
                        category="completeness",
                        field=None,
                        message="DataFrame is empty (0 rows or 0 columns) — cannot perform completeness check.",
                        recommendation="Verify data source produced valid non-empty output.",
                    )
                ],
                metrics={"total_missing_pct": 100.0, "n_columns_with_missing": 0},
            )

        total_cells = n_rows * n_cols
        total_missing = int(df.isna().sum().sum())
        total_missing_pct = round((total_missing / total_cells) * 100.0, 2)

        issues: list[DQCIssue] = []
        missing_per_column: dict[str, dict[str, Any]] = {}
        worst_column: str | None = None
        worst_column_pct: float = 0.0
        n_cols_with_missing = 0

        # 1. Per-column missing check and zero vs NaN separation
        for col in df.columns:
            series = df[col]
            n_nan = int(series.isna().sum())
            # Count zeros safely for numeric / boolean columns
            n_zeros = 0
            if pd.api.types.is_numeric_dtype(series) or pd.api.types.is_bool_dtype(series):
                n_zeros = int((series == 0).sum())

            pct = round((n_nan / n_rows) * 100.0, 2)
            missing_per_column[col] = {
                "n_missing": n_nan,
                "pct": pct,
                "n_zeros": n_zeros,
            }

            if n_nan > 0:
                n_cols_with_missing += 1
                if pct > worst_column_pct:
                    worst_column_pct = pct
                    worst_column = col

                if pct >= self.critical_pct:
                    issues.append(
                        DQCIssue(
                            severity="critical",
                            category="completeness",
                            field=col,
                            message=f"{pct}% missing ({n_nan}/{n_rows} rows)",
                            details={"n_missing": n_nan, "pct": pct, "threshold": self.critical_pct},
                            recommendation=f"Review data pipeline upstream or impute critical missing values in '{col}'.",
                        )
                    )
                elif pct >= self.warning_pct:
                    issues.append(
                        DQCIssue(
                            severity="warning",
                            category="completeness",
                            field=col,
                            message=f"{pct}% missing ({n_nan}/{n_rows} rows)",
                            details={"n_missing": n_nan, "pct": pct, "threshold": self.warning_pct},
                            recommendation=f"Review completeness of '{col}' column.",
                        )
                    )

        # 2. Missing by time (temporal concentration check)
        missing_by_month: dict[str, int] = {}
        date_col = next((c for c in ["date", "ds", "time"] if c in df.columns), None)
        if date_col is not None and n_cols_with_missing > 0:
            try:
                date_series = pd.to_datetime(df[date_col], errors="coerce")
                valid_date_mask = date_series.notna()
                if valid_date_mask.any():
                    month_periods = date_series[valid_date_mask].dt.to_period("M").astype(str)
                    for col in df.columns:
                        if col == date_col:
                            continue
                        col_nan_mask = df[col].isna() & valid_date_mask
                        col_nan_count = int(col_nan_mask.sum())
                        if col_nan_count >= 5:
                            counts_by_m = month_periods[col_nan_mask].value_counts()
                            if not counts_by_m.empty:
                                top_month = counts_by_m.index[0]
                                top_month_count = int(counts_by_m.iloc[0])
                                concentration_pct = (top_month_count / col_nan_count) * 100.0
                                if concentration_pct > 50.0:
                                    issues.append(
                                        DQCIssue(
                                            severity="warning",
                                            category="completeness",
                                            field=col,
                                            message=(
                                                f"Missing values temporally concentrated: {concentration_pct:.1f}% "
                                                f"({top_month_count}/{col_nan_count}) occurred in {top_month}"
                                            ),
                                            details={
                                                "month": top_month,
                                                "month_missing": top_month_count,
                                                "total_missing": col_nan_count,
                                                "concentration_pct": round(concentration_pct, 1),
                                            },
                                            recommendation=f"Investigate tracking outages or seasonal cutoff for '{col}' in {top_month}.",
                                        )
                                    )

                    # Compute overall missing count by month
                    row_nan_counts = df.isna().sum(axis=1)[valid_date_mask]
                    monthly_agg = row_nan_counts.groupby(month_periods).sum()
                    missing_by_month = {str(k): int(v) for k, v in monthly_agg.items()}
            except Exception as e:
                logger.debug("Failed temporal missing analysis: %s", e)

        # 3. Score calculation
        # Base: percentage of non-missing cells in [0, 100]
        base_score = 100.0 * (1.0 - (total_missing / total_cells))
        # Deduct penalties for flagged column severity
        crit_count = sum(1 for i in issues if i.severity == "critical")
        warn_count = sum(1 for i in issues if i.severity == "warning")
        score = max(0.0, min(100.0, base_score - (crit_count * 10.0) - (warn_count * 3.0)))

        metrics: dict[str, Any] = {
            "missing_per_column": missing_per_column,
            "total_missing_pct": total_missing_pct,
            "worst_column": worst_column,
            "worst_column_pct": worst_column_pct,
            "n_columns_with_missing": n_cols_with_missing,
        }
        if missing_by_month:
            metrics["missing_by_month"] = missing_by_month

        return DQCSectionResult(
            category="completeness",
            score=round(score, 2),
            issues=issues,
            metrics=metrics,
        )
