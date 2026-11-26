"""ValidationPipeline module orchestrating all validators under Architecture A (check-only)."""

from __future__ import annotations

from datetime import datetime
import logging
from pathlib import Path
import time
from typing import Any

import pandas as pd
import yaml

from ..schemas_mmm.schema_loader import SchemaLoader
from .business_validator import BusinessValidator
from .integrity_validator import IntegrityValidator
from .schema_validator import SchemaValidator
from .statistical_validator import StatisticalValidator
from .validation_types import ValidationError, ValidationIssue, ValidationResult

logger = logging.getLogger(__name__)

DEFAULT_SCHEMA_PATH = Path(__file__).parent.parent / "schemas_mmm" / "schema.yaml"
DEFAULT_CONFIG_PATH = Path(__file__).parent / "config" / "validation_rules.yaml"


class ValidationPipeline:
    """Orchestrates schema, integrity, business, and statistical validation."""

    def __init__(
        self,
        schema_path: str | Path | None = None,
        config_path: str | Path | None = None,
        strict: bool = False,
    ) -> None:
        """Initialise ValidationPipeline.

        Args:
            schema_path: Path to schema.yaml (defaults to schemas_mmm/schema.yaml).
            config_path: Path to validation_rules.yaml (defaults to config/validation_rules.yaml).
            strict: If True, raise ValidationError on failure when run(strict=True).
        """
        self.schema_path = Path(schema_path or DEFAULT_SCHEMA_PATH)
        self.config_path = Path(config_path or DEFAULT_CONFIG_PATH)
        self.strict = strict

        self.schema_loader = SchemaLoader(self.schema_path)
        self.config = self._load_config(self.config_path)

        # Date validation config
        date_cfg = self.config.get("date_validation", {})

        # Sub-validators
        self.schema_validator = SchemaValidator(self.schema_loader)
        self.integrity_validator = IntegrityValidator(
            key_config=self.config.get("unique_key"),
            date_column=date_cfg.get("column", "date"),
            date_min=date_cfg.get("min_date", "2015-01-01"),
            date_max=date_cfg.get("max_date", "2030-12-31"),
            expected_interval_days=date_cfg.get("expected_interval_days", 7),
            gap_tolerance_multiplier=date_cfg.get("gap_tolerance_multiplier", 1.5),
        )
        self.business_validator = BusinessValidator(self.schema_loader, self.config)
        self.statistical_validator = StatisticalValidator(self.config)

    def run(
        self,
        df: pd.DataFrame,
        phase: str = "full",
        strict: bool | None = None,
    ) -> ValidationResult:
        """Run all validators sequentially without modifying input DataFrame.

        Args:
            df: DataFrame to validate (read-only).
            phase: 'partial' (pre-metadata injection) or 'full' (post-metadata injection).
            strict: Override pipeline strict mode setting. If True and errors exist,
                raises ValidationError.

        Returns:
            ValidationResult with aggregated errors, warnings, and informational notices.

        Raises:
            ValidationError: If strict mode is True and any error issues are found.
        """
        t0 = time.perf_counter()
        all_issues: list[ValidationIssue] = []

        # 1. SchemaValidator
        t_start = time.perf_counter()
        issues_schema = self.schema_validator.validate(df, phase=phase)
        all_issues.extend(issues_schema)
        t_schema = time.perf_counter() - t_start
        logger.info("[VALIDATION] SchemaValidator: %d issues in %.3fs", len(issues_schema), t_schema)

        # 2. IntegrityValidator
        t_start = time.perf_counter()
        issues_integrity = self.integrity_validator.validate(df, phase=phase)
        all_issues.extend(issues_integrity)
        t_integrity = time.perf_counter() - t_start
        logger.info("[VALIDATION] IntegrityValidator: %d issues in %.3fs", len(issues_integrity), t_integrity)

        # 3. BusinessValidator
        t_start = time.perf_counter()
        issues_business = self.business_validator.validate(df, phase=phase)
        all_issues.extend(issues_business)
        t_business = time.perf_counter() - t_start
        logger.info("[VALIDATION] BusinessValidator: %d issues in %.3fs", len(issues_business), t_business)

        # 4. StatisticalValidator
        t_start = time.perf_counter()
        issues_statistical = self.statistical_validator.validate(df, phase=phase)
        all_issues.extend(issues_statistical)
        t_statistical = time.perf_counter() - t_start
        logger.info("[VALIDATION] StatisticalValidator: %d issues in %.3fs", len(issues_statistical), t_statistical)

        # Partition by severity
        errors = [i for i in all_issues if i.severity == "error"]
        warnings = [i for i in all_issues if i.severity == "warning"]
        info = [i for i in all_issues if i.severity == "info"]

        # Log appropriate levels for detected issues
        for err in errors:
            logger.error("[VALIDATION] %s", err)
        for warn in warnings:
            logger.warning("[VALIDATION] %s", warn)
        for inf in info:
            logger.info("[VALIDATION] %s", inf)

        total_duration = time.perf_counter() - t0
        logger.info(
            "[VALIDATION] Total: %d issues (%d error, %d warning, %d info) in %.3fs (phase: %s)",
            len(all_issues),
            len(errors),
            len(warnings),
            len(info),
            total_duration,
            phase,
        )

        result = ValidationResult(
            passed=(len(errors) == 0),
            errors=errors,
            warnings=warnings,
            info=info,
            n_rows=len(df),
            n_columns=len(df.columns),
            validated_at=datetime.now().isoformat(),
            phase=phase,
        )

        should_raise = self.strict if strict is None else strict
        if should_raise and not result.passed:
            result.raise_if_failed()

        return result

    @staticmethod
    def _load_config(path: Path) -> dict[str, Any]:
        """Load YAML configuration file safely."""
        if not path.exists():
            raise FileNotFoundError(f"Validation config not found at: {path}")
        with open(path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
