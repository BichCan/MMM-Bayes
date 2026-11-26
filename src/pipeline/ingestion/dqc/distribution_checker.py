"""Distribution checker for DQC module."""

from __future__ import annotations

import logging
from typing import Any

import numpy as np
import pandas as pd

from .dqc_types import DQCIssue, DQCSectionResult

logger = logging.getLogger(__name__)


class DistributionChecker:
    """Check statistical distribution characteristics of numeric columns."""

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        """Initialise DistributionChecker.

        Args:
            config: Distribution threshold configuration dictionary.
        """
        self.config = config or {}
        self.skewness_warning = float(self.config.get("skewness_warning", 3.0))
        self.skewness_critical = float(self.config.get("skewness_critical", 5.0))
        self.zero_inflation_warning = float(self.config.get("zero_inflation_warning", 80.0))
        self.zero_inflation_critical = float(self.config.get("zero_inflation_critical", 95.0))
        self.cv_warning = float(self.config.get("cv_warning", 3.0))
        self.known_zero_inflated = set(
            self.config.get("known_zero_inflated_fields", ["holiday", "promotion_flag"])
        )

    def check(self, df: pd.DataFrame) -> DQCSectionResult:
        """Analyze numerical column distributions without modifying the DataFrame.

        Args:
            df: Input DataFrame (read-only).

        Returns:
            DQCSectionResult containing distribution metrics, issues, and score.
        """
        n_rows, n_cols = df.shape
        if n_rows == 0 or n_cols == 0:
            return DQCSectionResult(
                category="distribution",
                score=0.0,
                issues=[
                    DQCIssue(
                        severity="critical",
                        category="distribution",
                        field=None,
                        message="DataFrame is empty (0 rows) — cannot perform distribution checks.",
                        recommendation="Verify data source produced valid non-empty output.",
                    )
                ],
                metrics={"per_column_stats": {}},
            )

        issues: list[DQCIssue] = []
        per_column_stats: dict[str, dict[str, Any]] = {}

        # Filter strictly numeric columns (skipping bool, datetime, string, object, category)
        numeric_cols = [
            c
            for c in df.columns
            if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])
        ]

        if not numeric_cols:
            return DQCSectionResult(
                category="distribution",
                score=100.0,
                issues=[
                    DQCIssue(
                        severity="info",
                        category="distribution",
                        field=None,
                        message="No numeric columns found in DataFrame for distribution analysis.",
                    )
                ],
                metrics={"per_column_stats": {}},
            )

        for col in numeric_cols:
            series = df[col].dropna()

            # Skip all-NaN columns (cannot compute distribution statistics meaningfully)
            if series.empty:
                logger.debug("DistributionChecker: column '%s' has 0 non-null values; skipping.", col)
                continue

            # 1. Descriptive stats
            mean_val = float(series.mean())
            std_val = float(series.std(ddof=1)) if len(series) > 1 else 0.0
            min_val = float(series.min())
            max_val = float(series.max())
            median_val = float(series.median())
            q1_val = float(series.quantile(0.25))
            q3_val = float(series.quantile(0.75))

            # 2. Skewness
            skew_val: float | None = None
            if len(series) >= 3 and std_val > 1e-9:
                skew_val = float(series.skew())
                abs_skew = abs(skew_val)
                if abs_skew >= self.skewness_critical:
                    issues.append(
                        DQCIssue(
                            severity="critical",
                            category="distribution",
                            field=col,
                            message=f"skewness = {skew_val:.2f} (critical asymmetry)",
                            details={"skewness": round(skew_val, 2), "threshold": self.skewness_critical},
                            recommendation=f"Consider log/Box-Cox transform on '{col}' before MMM fitting.",
                        )
                    )
                elif abs_skew >= self.skewness_warning:
                    issues.append(
                        DQCIssue(
                            severity="warning",
                            category="distribution",
                            field=col,
                            message=f"skewness = {skew_val:.2f} (high asymmetry)",
                            details={"skewness": round(skew_val, 2), "threshold": self.skewness_warning},
                            recommendation=f"Evaluate non-linear transformations for '{col}'.",
                        )
                    )
                else:
                    issues.append(
                        DQCIssue(
                            severity="info",
                            category="distribution",
                            field=col,
                            message=f"skewness = {skew_val:.2f} (mild/moderate)",
                            details={"skewness": round(skew_val, 2)},
                        )
                    )

            # 3. Zero-inflation
            n_total_rows = len(df[col])
            n_zeros = int((series == 0).sum())
            pct_zeros = round((n_zeros / n_total_rows) * 100.0, 2) if n_total_rows > 0 else 0.0

            if col in self.known_zero_inflated:
                if pct_zeros >= self.zero_inflation_warning:
                    issues.append(
                        DQCIssue(
                            severity="info",
                            category="distribution",
                            field=col,
                            message=f"{pct_zeros}% zero-inflated ({col} indicator — expected)",
                            details={"pct_zeros": pct_zeros, "is_known_flag": True},
                        )
                    )
            else:
                if pct_zeros >= self.zero_inflation_critical:
                    issues.append(
                        DQCIssue(
                            severity="critical",
                            category="distribution",
                            field=col,
                            message=f"{pct_zeros}% zero-inflated (extremely sparse data)",
                            details={"pct_zeros": pct_zeros, "threshold": self.zero_inflation_critical},
                            recommendation=f"Investigate high sparsity in '{col}' or model as hurdle/zero-inflated feature.",
                        )
                    )
                elif pct_zeros >= self.zero_inflation_warning:
                    issues.append(
                        DQCIssue(
                            severity="warning",
                            category="distribution",
                            field=col,
                            message=f"{pct_zeros}% zero-inflated (sparse variable)",
                            details={"pct_zeros": pct_zeros, "threshold": self.zero_inflation_warning},
                            recommendation=f"Verify if zeros in '{col}' represent inactive periods or missing data.",
                        )
                    )

            # 4. Coefficient of Variation (CV = std / |mean|)
            cv_val: float | None = None
            if abs(mean_val) > 1e-6 and len(series) > 1:
                cv_val = float(std_val / abs(mean_val))
                if cv_val > self.cv_warning:
                    issues.append(
                        DQCIssue(
                            severity="warning",
                            category="distribution",
                            field=col,
                            message=f"high coefficient of variation: CV = {cv_val:.2f}",
                            details={"cv": round(cv_val, 2), "threshold": self.cv_warning},
                            recommendation=f"Check '{col}' for heavy tails or regime shifts causing extreme volatility.",
                        )
                    )

            per_column_stats[col] = {
                "mean": round(mean_val, 4),
                "std": round(std_val, 4),
                "min": round(min_val, 4),
                "max": round(max_val, 4),
                "median": round(median_val, 4),
                "q1": round(q1_val, 4),
                "q3": round(q3_val, 4),
                "skewness": round(skew_val, 4) if skew_val is not None else None,
                "pct_zeros": pct_zeros,
                "cv": round(cv_val, 4) if cv_val is not None else None,
            }

        # 5. Score calculation
        score = 100.0
        crit_count = sum(1 for i in issues if i.severity == "critical")
        warn_count = sum(1 for i in issues if i.severity == "warning")
        score = max(0.0, score - (crit_count * 8.0) - (warn_count * 3.0))

        return DQCSectionResult(
            category="distribution",
            score=round(score, 2),
            issues=issues,
            metrics={"per_column_stats": per_column_stats},
        )
