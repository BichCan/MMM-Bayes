"""NormalizationPipeline orchestrator for cleaning, type-casting, and missing value handling."""

from __future__ import annotations

from dataclasses import dataclass, field
import logging
from pathlib import Path
import time
from typing import Any

import pandas as pd

from ..schemas_mmm.schema_loader import SchemaLoader
from .column_rules import apply_column_rules
from .missing_handler import MissingHandler, MissingResult
from .type_caster import CastResult, TypeCaster
from .value_cleaner import ValueCleaner

logger = logging.getLogger(__name__)

DEFAULT_SCHEMA_PATH = Path(__file__).parent.parent / "schemas_mmm" / "schema.yaml"


@dataclass
class NormalizationResult:
    """Consolidated output of the normalization process.

    Attributes:
        df: Final cleaned, typed, and missing-handled DataFrame.
        cast_result: Detailed outcome of type casting step.
        missing_result: Detailed outcome of missing values handling step.
        cleaning_duration: Time in seconds spent on value cleaning.
        casting_duration: Time in seconds spent on type casting.
        missing_duration: Time in seconds spent on missing handling.
        total_duration: Total duration of normalization in seconds.
    """

    df: pd.DataFrame
    cast_result: CastResult
    missing_result: MissingResult
    cleaning_duration: float = 0.0
    casting_duration: float = 0.0
    missing_duration: float = 0.0
    total_duration: float = 0.0

    def summary(self) -> str:
        """Return a formatted, human-readable summary string."""
        lines = [
            "=" * 60,
            " MMM DATA NORMALIZATION REPORT ",
            "=" * 60,
            f"Shape after normalization: {self.df.shape[0]} rows × {self.df.shape[1]} columns",
            f"Total duration: {self.total_duration:.3f}s (Clean: {self.cleaning_duration:.3f}s, Cast: {self.casting_duration:.3f}s, Missing: {self.missing_duration:.3f}s)",
            "-" * 60,
            "COLUMN DTYPES:",
        ]
        for col, dtype in self.df.dtypes.items():
            lines.append(f"  • {col:<30} {str(dtype)}")

        lines.append("-" * 60)
        lines.append(f"TYPE CASTING (errors: {len(self.cast_result.errors)}, warnings: {len(self.cast_result.warnings)}):")
        if self.cast_result.errors:
            for err in self.cast_result.errors:
                lines.append(f"  [ERROR] {err['column']}: {err['n_failed']} failed casting to {err['target_type']}")
        else:
            lines.append("  All columns cast successfully without errors.")

        lines.append("-" * 60)
        lines.append(f"MISSING VALUE HANDLING (strategy: {self.missing_result.strategy_applied}):")
        has_missing = False
        for col, info in self.missing_result.missing_summary.items():
            if info["n_missing"] > 0:
                has_missing = True
                req_tag = " [REQUIRED]" if info.get("is_required") else ""
                lines.append(f"  • {col:<25}: {info['n_missing']} missing ({info['pct']:.1%}){req_tag}")
        if not has_missing:
            lines.append("  No missing values detected.")

        if self.missing_result.warnings:
            lines.append("-" * 60)
            lines.append("WARNINGS:")
            for warn in self.missing_result.warnings:
                lines.append(f"  ! {warn}")

        lines.append("=" * 60)
        return "\n".join(lines)


class NormalizationPipeline:
    """Orchestrates cleaning, casting, and missing value processing."""

    def __init__(
        self,
        schema_path: str | Path | None = None,
        missing_strategy: str = "report",
        boolean_as_int: bool = True,
    ) -> None:
        """Initialise NormalizationPipeline.

        Args:
            schema_path: Path to schema.yaml. Defaults to schemas_mmm/schema.yaml.
            missing_strategy: One of 'report', 'drop_rows', 'drop_columns', 'ffill', 'error'.
            boolean_as_int: If True, cast boolean columns to nullable Int64 (0/1).
        """
        self.schema_path = Path(schema_path or DEFAULT_SCHEMA_PATH)
        self.schema_loader = SchemaLoader(self.schema_path)
        self.value_cleaner = ValueCleaner()
        self.type_caster = TypeCaster(
            self.schema_loader.schema, boolean_as_int=boolean_as_int
        )
        self.missing_handler = MissingHandler(
            strategy=missing_strategy,
            required_fields=self.schema_loader.get_required_fields(),
        )

    def run(self, df: pd.DataFrame) -> NormalizationResult:
        """Run the full normalization pipeline on a DataFrame.

        Args:
            df: Mapped DataFrame with raw values.

        Returns:
            NormalizationResult containing cleaned, typed, and handled DataFrame.
        """
        t0 = time.perf_counter()

        # Step 1: Clean values
        t_clean_start = time.perf_counter()
        df_clean = self.value_cleaner.clean_dataframe(df)
        t_clean = time.perf_counter() - t_clean_start
        logger.info("[NORMALIZATION] Cleaning values... (%.3fs)", t_clean)

        # Step 2: Cast types
        t_cast_start = time.perf_counter()
        cast_result = self.type_caster.cast_dataframe(df_clean)
        t_cast = time.perf_counter() - t_cast_start
        logger.info("[NORMALIZATION] Casting types... (%.3fs)", t_cast)

        # Step 2b: drop *_clicks columns, fill spend / discount NA with 0
        cast_result.df, self.column_rules_report = apply_column_rules(cast_result.df)

        # Step 3: Handle missing
        t_missing_start = time.perf_counter()
        missing_result = self.missing_handler.handle(cast_result.df)
        t_missing = time.perf_counter() - t_missing_start
        logger.info("[NORMALIZATION] Handling missing... (%.3fs)", t_missing)

        total_time = time.perf_counter() - t0
        total_errors = len(cast_result.errors)
        total_warnings = len(cast_result.warnings) + len(missing_result.warnings)
        logger.info(
            "[NORMALIZATION] Done: %d rows, %d errors, %d warnings (%.3fs)",
            len(missing_result.df),
            total_errors,
            total_warnings,
            total_time,
        )

        return NormalizationResult(
            df=missing_result.df,
            cast_result=cast_result,
            missing_result=missing_result,
            cleaning_duration=t_clean,
            casting_duration=t_cast,
            missing_duration=t_missing,
            total_duration=total_time,
        )
