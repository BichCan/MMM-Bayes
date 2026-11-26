"""Feature Engineering Pipeline orchestrator."""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from .date_features import DateFeatureExtractor
from .exceptions import FeatureEngineeringError
from .feature_types import FeatureEngineeringResult

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_PATH = Path(__file__).parent / "config" / "feature_rules.yaml"


class FeatureEngineeringPipeline:
    """Orchestrate deterministic feature engineering as the final ingestion step."""

    def __init__(self, config_path: str | Path | None = None) -> None:
        """Initialise FeatureEngineeringPipeline.

        Args:
            config_path: Path to YAML configuration. Defaults to bundled feature_rules.yaml.
        """
        self.config_path = Path(config_path) if config_path else DEFAULT_CONFIG_PATH
        self.config = self._load_config()
        self.extractor = DateFeatureExtractor(self.config)

    def _load_config(self) -> dict[str, Any]:
        """Load and parse YAML configuration."""
        if not self.config_path.exists():
            raise FeatureEngineeringError(f"Feature config file not found: {self.config_path}")
        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
                return data or {}
        except Exception as e:
            raise FeatureEngineeringError(
                f"Failed to load feature engineering config from {self.config_path}: {e}"
            ) from e

    def run(self, df: pd.DataFrame, reference_origins: dict[str, dict] | None = None) -> FeatureEngineeringResult:
        """Run enabled feature extractors without mutating the input DataFrame.

        Args:
            df: Cleaned input DataFrame (read-only).
            reference_origins: Time origins per series from the training set (see
                ``DateFeatureExtractor.extract``); pass them when processing validation/test data.

        Returns:
            FeatureEngineeringResult containing modified DataFrame, metadata, and timing.
        """
        start_time = time.perf_counter()

        # Handle empty DataFrame gracefully
        if df.empty:
            logger.info("FeatureEngineeringPipeline: received empty DataFrame.")
            out_df, added, skipped, warnings = self.extractor.extract(df, reference_origins)
            elapsed = time.perf_counter() - start_time
            return FeatureEngineeringResult(
                df=out_df,
                features_added=added,
                features_skipped=skipped,
                duration_seconds=elapsed,
                warnings=warnings,
                time_origins=dict(self.extractor.last_time_origins),
            )

        out_df, added, skipped, warnings = self.extractor.extract(df, reference_origins)
        elapsed = time.perf_counter() - start_time

        logger.info(
            "[FEATURE_ENGINEERING] Added %d features, skipped %d in %.3fs",
            len(added),
            len(skipped),
            elapsed,
        )

        return FeatureEngineeringResult(
            df=out_df,
            features_added=added,
            features_skipped=skipped,
            duration_seconds=elapsed,
            warnings=warnings,
            time_origins=dict(self.extractor.last_time_origins),
        )
