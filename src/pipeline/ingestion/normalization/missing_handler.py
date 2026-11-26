"""MissingHandler module for summarizing missing values."""

from __future__ import annotations

from dataclasses import dataclass, field
import logging
from typing import Any

import pandas as pd

from .exceptions import NormalizationError

logger = logging.getLogger(__name__)

SUPPORTED_STRATEGIES = {"report", "drop_rows", "drop_columns", "error"}


@dataclass
class MissingResult:
    """Result of missing values handling.

    Attributes:
        df: DataFrame after strategy application.
        missing_summary: Dict {column: {"n_missing": int, "pct": float}}.
        strategy_applied: Name of strategy applied.
        warnings: List of warning messages.
    """

    df: pd.DataFrame
    missing_summary: dict[str, dict[str, Any]] = field(default_factory=dict)
    strategy_applied: str = "report"
    warnings: list[str] = field(default_factory=list)


class MissingHandler:
    """Analyzes and reports missing values according to defined strategies.
    
    Imputation logic (such as ffill, bfill, or fill) has been removed.
    MissingHandler only calculates and reports statistics, or drops rows/columns/errors.
    """

    def __init__(
        self,
        strategy: str = "report",
        required_fields: list[str] | None = None,
        drop_col_threshold: float = 0.50,
    ) -> None:
        """Initialise MissingHandler.

        Args:
            strategy: One of 'report', 'drop_rows', 'drop_columns', 'error'.
            required_fields: List of column names that are required by schema.
            drop_col_threshold: Proportion of missing values to trigger column drop (default 0.50).
        """
        strategy = strategy.lower()
        if strategy not in SUPPORTED_STRATEGIES:
            raise ValueError(
                f"Unknown strategy '{strategy}'. Supported: {sorted(SUPPORTED_STRATEGIES)}"
            )
        self.strategy = strategy
        self.required_fields = set(required_fields or [])
        self.drop_col_threshold = drop_col_threshold

    def handle(self, df: pd.DataFrame) -> MissingResult:
        """Analyze missing values, log warnings according to rules, and apply strategy.

        Args:
            df: Input DataFrame.

        Returns:
            MissingResult containing the handled DataFrame and summary.

        Raises:
            NormalizationError: If strategy is 'error' and any required field has missing values.
        """
        df_out = df.copy()
        n_rows = len(df_out)
        missing_summary: dict[str, dict[str, Any]] = {}
        warnings: list[str] = []

        # 1. Compute missing summary and check required fields
        for col in df_out.columns:
            n_missing = int(df_out[col].isna().sum())
            pct_missing = (n_missing / n_rows) if n_rows > 0 else 0.0
            missing_summary[col] = {
                "n_missing": n_missing,
                "pct": pct_missing,
                "is_required": col in self.required_fields,
            }

            if col in self.required_fields and n_missing > 0:
                if pct_missing > 0.05:
                    msg = (
                        f"Required field '{col}' has HIGH missing rate: "
                        f"{n_missing}/{n_rows} rows missing ({pct_missing:.1%})!"
                    )
                    logger.error(msg)
                    warnings.append(msg)
                else:
                    msg = (
                        f"Required field '{col}' has {n_missing}/{n_rows} missing values "
                        f"({pct_missing:.1%})."
                    )
                    logger.warning(msg)
                    warnings.append(msg)

        # 2. Apply strategy
        if self.strategy == "report":
            logger.info("MissingHandler: strategy 'report' applied. No modifications made.")

        elif self.strategy == "error":
            for col in df_out.columns:
                if col in self.required_fields and missing_summary[col]["n_missing"] > 0:
                    n_miss = missing_summary[col]["n_missing"]
                    pct_miss = missing_summary[col]["pct"]
                    raise NormalizationError(
                        f"Required field '{col}' has {n_miss} missing values ({pct_miss:.1%}). "
                        f"Failing under strategy='error'."
                    )

        elif self.strategy == "drop_rows":
            req_cols_present = [c for c in self.required_fields if c in df_out.columns]
            if req_cols_present:
                initial_count = len(df_out)
                df_out = df_out.dropna(subset=req_cols_present).copy()
                dropped_count = initial_count - len(df_out)
                logger.info(
                    "MissingHandler: dropped %d rows with missing required fields %s.",
                    dropped_count,
                    req_cols_present,
                )

        elif self.strategy == "drop_columns":
            cols_to_drop = [
                col
                for col, info in missing_summary.items()
                if info["pct"] > self.drop_col_threshold
            ]
            if cols_to_drop:
                df_out = df_out.drop(columns=cols_to_drop)
                logger.info(
                    "MissingHandler: dropped columns %s exceeding %.0f%% missing threshold.",
                    cols_to_drop,
                    self.drop_col_threshold * 100,
                )

        return MissingResult(
            df=df_out,
            missing_summary=missing_summary,
            strategy_applied=self.strategy,
            warnings=warnings,
        )
