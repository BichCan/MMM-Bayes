"""Consistency checker for DQC module."""

from __future__ import annotations

import fnmatch
import logging
from typing import Any

import pandas as pd

from .dqc_types import DQCIssue, DQCSectionResult

logger = logging.getLogger(__name__)


class ConsistencyChecker:
    """Check internal consistency including date continuity, range bounds, and cross-column constraints."""

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        """Initialise ConsistencyChecker.

        Args:
            config: Consistency configuration dictionary.
        """
        self.config = config or {}
        self.date_col = self.config.get("date_column", "date")
        self.expected_interval_days = float(self.config.get("expected_interval_days", 7))
        self.gap_tolerance_multiplier = float(self.config.get("gap_tolerance_multiplier", 1.5))
        self.date_range = self.config.get("date_range", {"min": "2015-01-01", "max": "2030-12-31"})
        self.cross_rules = self.config.get("cross_column_rules", [])

    def check(self, df: pd.DataFrame) -> DQCSectionResult:
        """Execute consistency checks on DataFrame without modifying it.

        Args:
            df: Input DataFrame (read-only).

        Returns:
            DQCSectionResult containing consistency score, issues, and metrics.
        """
        n_rows, n_cols = df.shape
        if n_rows == 0 or n_cols == 0:
            return DQCSectionResult(
                category="consistency",
                score=0.0,
                issues=[
                    DQCIssue(
                        severity="critical",
                        category="consistency",
                        field=None,
                        message="DataFrame is empty (0 rows) — cannot perform consistency checks.",
                        recommendation="Verify data source produced valid non-empty output.",
                    )
                ],
                metrics={"n_gaps": 0, "violations": {}},
            )

        issues: list[DQCIssue] = []
        metrics: dict[str, Any] = {
            "expected_interval_days": self.expected_interval_days,
            "violations": {},
        }

        # 1. Date Continuity & Range Checks
        if self.date_col in df.columns:
            date_series = pd.to_datetime(df[self.date_col], errors="coerce").dropna()
            if not date_series.empty:
                unique_dates = date_series.drop_duplicates().sort_values()
                date_min = unique_dates.min().strftime("%Y-%m-%d")
                date_max = unique_dates.max().strftime("%Y-%m-%d")
                metrics["date_min"] = date_min
                metrics["date_max"] = date_max

                # Date range validation
                min_bound = self.date_range.get("min")
                max_bound = self.date_range.get("max")
                if min_bound and date_min < min_bound:
                    issues.append(
                        DQCIssue(
                            severity="critical",
                            category="consistency",
                            field=self.date_col,
                            message=f"Date minimum {date_min} precedes configured bound {min_bound}",
                            details={"min_date": date_min, "configured_min": min_bound},
                            recommendation="Check if historical or invalid timestamps were ingested.",
                        )
                    )
                if max_bound and date_max > max_bound:
                    issues.append(
                        DQCIssue(
                            severity="critical",
                            category="consistency",
                            field=self.date_col,
                            message=f"Date maximum {date_max} exceeds configured bound {max_bound}",
                            details={"max_date": date_max, "configured_max": max_bound},
                            recommendation="Check if future or placeholder timestamps were ingested.",
                        )
                    )

                # Date continuity gaps
                if len(unique_dates) > 1:
                    diffs = unique_dates.diff().iloc[1:]
                    gap_threshold_days = self.expected_interval_days * self.gap_tolerance_multiplier
                    large_gaps = diffs[diffs.dt.days > gap_threshold_days]

                    n_gaps = len(large_gaps)
                    max_gap_days = int(diffs.dt.days.max()) if not diffs.empty else 0
                    metrics["n_gaps"] = n_gaps
                    metrics["max_gap_days"] = max_gap_days

                    if n_gaps > 0:
                        for idx, gap_delta in large_gaps.items():
                            gap_days = int(gap_delta.days)
                            prev_date = unique_dates.loc[idx - 1] if (idx - 1) in unique_dates.index else unique_dates.shift(1).loc[idx]
                            curr_date = unique_dates.loc[idx]
                            issues.append(
                                DQCIssue(
                                    severity="critical" if gap_days >= self.expected_interval_days * 3 else "warning",
                                    category="consistency",
                                    field=self.date_col,
                                    message=f"Date gap: {prev_date.strftime('%Y-%m-%d')} → {curr_date.strftime('%Y-%m-%d')} ({gap_days} days)",
                                    details={"from": prev_date.strftime("%Y-%m-%d"), "to": curr_date.strftime("%Y-%m-%d"), "gap_days": gap_days},
                                    recommendation=f"Investigate date continuity gap around {prev_date.strftime('%Y-%m')}.",
                                )
                            )
                    else:
                        issues.append(
                            DQCIssue(
                                severity="info",
                                category="consistency",
                                field=self.date_col,
                                message=f"Date continuity confirmed ({date_min} → {date_max}) ✓",
                                details={"date_min": date_min, "date_max": date_max},
                            )
                        )
                else:
                    metrics["n_gaps"] = 0
                    metrics["max_gap_days"] = 0
            else:
                issues.append(
                    DQCIssue(
                        severity="warning",
                        category="consistency",
                        field=self.date_col,
                        message=f"Date column '{self.date_col}' contains no valid parseable dates.",
                    )
                )
        else:
            logger.info("ConsistencyChecker: date column '%s' not present in DataFrame.", self.date_col)
            metrics["n_gaps"] = 0
            metrics["max_gap_days"] = 0

        # 2. Cross-Column Rules
        for rule in self.cross_rules:
            rule_name = rule.get("name", "unnamed_rule")
            field_name = rule.get("field")
            field_pattern = rule.get("field_pattern")
            condition = rule.get("condition", ">= 0")
            severity = rule.get("severity", "critical")

            matched_cols: list[str] = []
            if field_name and field_name in df.columns:
                matched_cols = [field_name]
            elif field_pattern:
                matched_cols = [c for c in df.columns if fnmatch.fnmatch(c, field_pattern)]

            if not matched_cols:
                logger.debug("Rule '%s' matched 0 columns; skipping.", rule_name)
                metrics["violations"][rule_name] = 0
                continue

            rule_violations = 0
            for col in matched_cols:
                series = df[col].dropna()
                if not pd.api.types.is_numeric_dtype(series):
                    continue

                if condition == ">= 0":
                    invalid_mask = series < 0
                elif condition == "> 0":
                    invalid_mask = series <= 0
                elif condition == "<= 0":
                    invalid_mask = series > 0
                elif condition == "< 0":
                    invalid_mask = series >= 0
                else:
                    invalid_mask = pd.Series(False, index=series.index)

                n_invalid = int(invalid_mask.sum())
                if n_invalid > 0:
                    rule_violations += n_invalid
                    issues.append(
                        DQCIssue(
                            severity=severity,
                            category="consistency",
                            field=col,
                            message=f"{n_invalid} rows violate constraint '{condition}'",
                            details={"rule": rule_name, "condition": condition, "n_violations": n_invalid},
                            recommendation=f"Review data integrity for '{col}' to ensure values satisfy '{condition}'.",
                        )
                    )

            metrics["violations"][rule_name] = rule_violations

        # 3. Score Calculation
        score = 100.0
        crit_count = sum(1 for i in issues if i.severity == "critical")
        warn_count = sum(1 for i in issues if i.severity == "warning")
        score = max(0.0, score - (crit_count * 15.0) - (warn_count * 5.0))

        return DQCSectionResult(
            category="consistency",
            score=round(score, 2),
            issues=issues,
            metrics=metrics,
        )
