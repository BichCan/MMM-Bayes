"""DQC Pipeline orchestrator."""

from __future__ import annotations

import logging
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from .completeness_checker import CompletenessChecker
from .consistency_checker import ConsistencyChecker
from .distribution_checker import DistributionChecker
from .dqc_types import DQCIssue, DQCReport, DQCSectionResult
from .exceptions import DQCError

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_PATH = Path(__file__).parent / "config" / "dqc_rules.yaml"


class DQCPipeline:
    """Orchestrates Data Quality Control checkers and compiles unified reports."""

    def __init__(
        self,
        config_path: str | Path | None = None,
        enable_checks: list[str] | None = None,
    ) -> None:
        """Initialise DQCPipeline.

        Args:
            config_path: Path to YAML configuration. Defaults to bundled dqc_rules.yaml.
            enable_checks: Subset of checkers to run. Defaults to
                ["completeness", "consistency", "distribution"].

        Raises:
            DQCError: If config is invalid or weights do not sum to 1.0.
        """
        self.config_path = Path(config_path) if config_path else DEFAULT_CONFIG_PATH
        self.config = self._load_config()
        self._validate_weights()

        enabled = enable_checks or ["completeness", "consistency", "distribution"]
        self.enabled_checks = enabled

        # Initialise checkers
        self.checkers: dict[str, Any] = {}
        if "completeness" in enabled:
            self.checkers["completeness"] = CompletenessChecker(
                self.config.get("completeness", {})
            )
        if "consistency" in enabled:
            self.checkers["consistency"] = ConsistencyChecker(
                self.config.get("consistency", {})
            )
        if "distribution" in enabled:
            self.checkers["distribution"] = DistributionChecker(
                self.config.get("distribution", {})
            )

    def _load_config(self) -> dict[str, Any]:
        """Load and parse YAML configuration."""
        if not self.config_path.exists():
            raise DQCError(f"DQC config file not found: {self.config_path}")
        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
                return data or {}
        except Exception as e:
            raise DQCError(f"Failed to load DQC configuration from {self.config_path}: {e}") from e

    def _validate_weights(self) -> None:
        """Ensure scoring weights sum to 1.0."""
        weights = self.config.get("scoring", {}).get("weights", {})
        if not weights:
            return
        total = sum(float(w) for w in weights.values())
        if not (0.99 <= total <= 1.01):
            raise DQCError(
                f"Scoring weights must sum to 1.0, got {total:.4f}. "
                f"Check config/dqc_rules.yaml"
            )

    def run(self, df: pd.DataFrame) -> DQCReport:
        """Run all enabled checkers on the DataFrame without mutating it.

        Args:
            df: DataFrame to inspect (read-only).

        Returns:
            DQCReport containing aggregated scores, section results, and issues.
        """
        n_rows, n_cols = df.shape
        analyzed_at = datetime.now().isoformat(timespec="seconds")

        # Handle empty DataFrame edge-case immediately
        if n_rows == 0 or n_cols == 0:
            logger.warning("DQCPipeline: received empty DataFrame (%d rows, %d cols).", n_rows, n_cols)
            empty_issue = DQCIssue(
                severity="critical",
                category="completeness",
                field=None,
                message=f"DataFrame is empty ({n_rows} rows, {n_cols} cols) — cannot perform DQC",
                recommendation="Verify data source produced valid output",
            )
            sections: dict[str, DQCSectionResult] = {}
            for name in self.checkers:
                sections[name] = DQCSectionResult(
                    category=name,
                    score=0.0,
                    issues=[empty_issue] if name == "completeness" else [],
                    metrics={},
                    duration_seconds=0.0,
                )
            return DQCReport(
                overall_score=0.0,
                sections=sections,
                n_rows=n_rows,
                n_columns=n_cols,
                analyzed_at=analyzed_at,
            )

        sections: dict[str, DQCSectionResult] = {}
        for checker_name, checker in self.checkers.items():
            start_time = time.perf_counter()
            try:
                section_res = checker.check(df)
                section_res.duration_seconds = time.perf_counter() - start_time
                sections[checker_name] = section_res
                logger.info(
                    "DQC checker '%s' completed in %.3fs (score: %.1f)",
                    checker_name,
                    section_res.duration_seconds,
                    section_res.score,
                )
            except Exception as e:
                logger.error("Checker '%s' failed: %s", checker_name, e, exc_info=True)
                sections[checker_name] = DQCSectionResult(
                    category=checker_name,
                    score=0.0,
                    issues=[
                        DQCIssue(
                            severity="critical",
                            category=checker_name,
                            field=None,
                            message=f"Checker failed unexpectedly: {e}",
                            recommendation="Check logs for stack trace or inspect input data types.",
                        )
                    ],
                    duration_seconds=time.perf_counter() - start_time,
                )

        # Calculate weighted overall score
        weights = self.config.get("scoring", {}).get("weights", {
            "completeness": 0.40,
            "consistency": 0.35,
            "distribution": 0.25,
        })

        active_weight_sum = sum(weights.get(k, 0.0) for k in sections)
        if active_weight_sum > 0:
            overall_score = sum(
                sections[k].score * weights.get(k, 0.0) for k in sections
            ) / active_weight_sum
        else:
            overall_score = 0.0

        overall_score = max(0.0, min(100.0, overall_score))

        return DQCReport(
            overall_score=round(overall_score, 1),
            sections=sections,
            n_rows=n_rows,
            n_columns=n_cols,
            analyzed_at=analyzed_at,
        )
