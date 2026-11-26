"""StatisticalValidator module for outlier detection, correlation checks, zero-inflation, and skewness."""

from __future__ import annotations

import logging
from typing import Any

import pandas as pd

from .validation_types import ValidationIssue

logger = logging.getLogger(__name__)


class StatisticalValidator:
    """Performs statistical health and distribution checks on numeric columns."""

    def __init__(self, config: dict[str, Any]) -> None:
        """Initialise StatisticalValidator.

        Args:
            config: Configuration dictionary loaded from validation_rules.yaml.
        """
        self.config = config

    def validate(self, df: pd.DataFrame, phase: str = "full") -> list[ValidationIssue]:
        """Perform statistical checks without modifying input DataFrame.

        Args:
            df: DataFrame to validate (read-only).
            phase: 'partial' or 'full'.

        Returns:
            List of ValidationIssue objects.
        """
        issues: list[ValidationIssue] = []
        thresholds = self.config.get("thresholds", {})

        numeric_df = df.select_dtypes(include="number")
        if numeric_df.empty:
            return issues

        # 1. Outlier detection (IQR method)
        iqr_multiplier = thresholds.get("outlier_iqr_multiplier", 3.0)
        for col in numeric_df.columns:
            s = numeric_df[col].dropna()
            if len(s) < 4:
                continue
            q1, q3 = s.quantile([0.25, 0.75])
            iqr = q3 - q1
            if iqr == 0:
                continue
            lower = q1 - iqr_multiplier * iqr
            upper = q3 + iqr_multiplier * iqr
            n_outliers = int(((s < lower) | (s > upper)).sum())
            if n_outliers > 0:
                issues.append(
                    ValidationIssue(
                        severity="warning",
                        category="statistical",
                        field=col,
                        message=f"{n_outliers} outliers outside IQR*{iqr_multiplier}",
                        details={"n_outliers": n_outliers, "lower": float(lower), "upper": float(upper)},
                    )
                )

        # 2. High correlation check
        corr_warn = thresholds.get("correlation_warning", 0.95)
        corr_error = thresholds.get("correlation_error", 0.99)
        numeric_cols = numeric_df.columns.tolist()

        if len(numeric_cols) >= 2:
            corr_matrix = numeric_df.corr().abs()
            seen_pairs: set[tuple[str, str]] = set()

            for i, c1 in enumerate(numeric_cols):
                for c2 in numeric_cols[i + 1 :]:
                    pair = (c1, c2)
                    if pair in seen_pairs:
                        continue
                    seen_pairs.add(pair)

                    corr = corr_matrix.loc[c1, c2]
                    if pd.isna(corr):
                        continue

                    if corr >= corr_error:
                        issues.append(
                            ValidationIssue(
                                severity="error",
                                category="statistical",
                                field=f"{c1}|{c2}",
                                message=f"Severe correlation between '{c1}' and '{c2}' = {corr:.3f} (>= {corr_error})",
                                details={"correlation": float(corr), "col1": c1, "col2": c2},
                            )
                        )
                    elif corr >= corr_warn:
                        issues.append(
                            ValidationIssue(
                                severity="warning",
                                category="statistical",
                                field=f"{c1}|{c2}",
                                message=f"High correlation between '{c1}' and '{c2}' = {corr:.3f} (>= {corr_warn})",
                                details={"correlation": float(corr), "col1": c1, "col2": c2},
                            )
                        )

        # 3. Zero-inflation check
        zero_threshold = thresholds.get("zero_inflation_warning", 80.0)
        for col in numeric_df.columns:
            s = numeric_df[col].dropna()
            if len(s) == 0:
                continue
            pct_zeros = float((s == 0).sum() / len(s) * 100.0)
            if pct_zeros >= zero_threshold:
                issues.append(
                    ValidationIssue(
                        severity="info",
                        category="statistical",
                        field=col,
                        message=f"{pct_zeros:.1f}% values are zero (zero-inflated)",
                        details={"pct_zeros": pct_zeros},
                    )
                )

        # 4. High skewness check
        skew_threshold = thresholds.get("skewness_warning", 5.0)
        for col in numeric_df.columns:
            s = numeric_df[col].dropna()
            if len(s) < 10:
                continue
            try:
                skew = float(s.skew())
            except Exception:
                continue
            if abs(skew) > skew_threshold:
                issues.append(
                    ValidationIssue(
                        severity="info",
                        category="statistical",
                        field=col,
                        message=f"Skewness = {skew:.2f} (|skew| > {skew_threshold})",
                        details={"skewness": skew},
                    )
                )

        return issues
