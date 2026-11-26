"""BusinessValidator module for validating business logic, spend positivity, and aggregate consistency."""

from __future__ import annotations

import fnmatch
import logging
from typing import TYPE_CHECKING, Any

import pandas as pd

from .validation_types import ValidationIssue

if TYPE_CHECKING:
    from ..schemas_mmm.schema_loader import SchemaLoader

logger = logging.getLogger(__name__)


class BusinessValidator:
    """Validates business rules, constraints, and accounting consistency."""

    def __init__(self, schema_loader: SchemaLoader, config: dict[str, Any]) -> None:
        """Initialise BusinessValidator.

        Args:
            schema_loader: SchemaLoader instance.
            config: Configuration dictionary loaded from validation_rules.yaml.
        """
        self.schema_loader = schema_loader
        self.config = config

    def validate(self, df: pd.DataFrame, phase: str = "full") -> list[ValidationIssue]:
        """Validate business constraints without mutating input DataFrame.

        Args:
            df: DataFrame to validate (read-only).
            phase: 'partial' or 'full'.

        Returns:
            List of ValidationIssue objects.
        """
        issues: list[ValidationIssue] = []
        n_rows = len(df)
        if n_rows == 0:
            return issues

        thresholds = self.config.get("thresholds", {})
        business_rules = self.config.get("business_rules", {})

        # 1. Missing values in required fields
        max_missing_pct_req = thresholds.get("max_missing_pct_required", 5.0)
        for field_name in self.schema_loader.get_required_fields():
            if field_name not in df.columns:
                continue
            n_missing = int(df[field_name].isna().sum())
            if n_missing > 0:
                pct = (n_missing / n_rows) * 100.0
                severity = "error" if pct > max_missing_pct_req else "warning"
                issues.append(
                    ValidationIssue(
                        severity=severity,
                        category="business",
                        field=field_name,
                        message=f"{n_missing} missing values ({pct:.1f}%) in required field",
                        details={"n_missing": n_missing, "pct": pct, "threshold": max_missing_pct_req},
                    )
                )

        # 2. Non-negative fields (e.g. *_spend, all_purchases)
        non_neg_patterns = business_rules.get("non_negative_fields", ["*_spend", "all_purchases"])
        matched_cols = self._match_field_patterns(df.columns, non_neg_patterns)
        for col in matched_cols:
            if not pd.api.types.is_numeric_dtype(df[col]):
                continue
            series = df[col].dropna()
            n_neg = int((series < 0).sum())
            if n_neg > 0:
                issues.append(
                    ValidationIssue(
                        severity="error",
                        category="business",
                        field=col,
                        message=f"{n_neg} negative values (< 0)",
                        details={"n_negative": n_neg, "min_value": float(series.min())},
                    )
                )

        # 3. Positive fields (e.g. all_purchases must be > 0)
        positive_fields = business_rules.get("positive_fields", ["all_purchases"])
        for col in positive_fields:
            if col not in df.columns or not pd.api.types.is_numeric_dtype(df[col]):
                continue
            series = df[col].dropna()
            n_non_pos = int((series <= 0).sum())
            if n_non_pos > 0:
                issues.append(
                    ValidationIssue(
                        severity="error",
                        category="business",
                        field=col,
                        message=f"{n_non_pos} non-positive values (must be > 0)",
                        details={"n_invalid": n_non_pos},
                    )
                )

        # 4. Aggregate consistency
        agg_rules = business_rules.get("aggregate_consistency", [])
        for rule in agg_rules:
            agg_col = rule.get("aggregate")
            components = rule.get("components", [])
            tolerance = rule.get("tolerance", 0.10)

            if agg_col not in df.columns or not pd.api.types.is_numeric_dtype(df[agg_col]):
                continue
            present_components = [
                c for c in components if c in df.columns and pd.api.types.is_numeric_dtype(df[c])
            ]
            if not present_components:
                continue

            comp_sum = df[present_components].sum(axis=1)
            diff = (df[agg_col] - comp_sum).abs()
            # Relative difference against non-zero aggregate
            denominator = df[agg_col].replace(0, pd.NA)
            rel_diff = diff / denominator
            inconsistent = int((rel_diff.dropna() > tolerance).sum())

            if inconsistent > 0:
                issues.append(
                    ValidationIssue(
                        severity="warning",
                        category="business",
                        field=agg_col,
                        message=(
                            f"{inconsistent} rows where aggregate ≠ sum(components) "
                            f"(tolerance {tolerance*100:.0f}%)"
                        ),
                        details={
                            "n_inconsistent": inconsistent,
                            "tolerance": tolerance,
                            "components": present_components,
                        },
                    )
                )

        return issues

    @staticmethod
    def _match_field_patterns(columns: Any, patterns: list[str]) -> list[str]:
        """Match column names against glob patterns."""
        matched: set[str] = set()
        for pat in patterns:
            for col in columns:
                if fnmatch.fnmatch(col, pat):
                    matched.add(col)
        return sorted(matched)
