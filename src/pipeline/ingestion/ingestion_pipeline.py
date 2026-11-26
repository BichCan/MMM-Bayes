"""MMM Ingestion Pipeline.

Orchestrates the full ingestion flow in two phases:

**Phase 1 — Draft** (:meth:`IngestionPipeline.generate_mapping_draft`):
    Reads the CSV and runs auto-mapping (fuzzy + rules). Returns a lightweight
    ``MappingDraft`` object that the Web UI can display for user confirmation.
    No heavy transformations or file writes occur in this phase.

**Phase 2 — Execute** (:meth:`IngestionPipeline.execute_pipeline`):
    Accepts the raw DataFrame and the user-confirmed mapping dict.  Applies the
    mapping, then runs Normalization → Validation → DQC → Feature Engineering.
    Returns a full :class:`PipelineResult`.

Legacy usage (single-shot)::

    pipeline = IngestionPipeline(enable_feature_engineering=True)
    draft = pipeline.generate_mapping_draft("data/company_spend.csv")
    result = pipeline.execute_pipeline(draft.df_raw, draft.suggested_mapping)
    df_clean = result.df_clean
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import pandas as pd

from .mapping.simple_mapper import map_dataframe_detailed
from .aggregation import (
    AggregationDetector,
    AggregationExecutor,
    AggregationReport,
    DecisionEngine,
    ExecutionResult,
    VIFAnalyzer,
)
from .aggregation.exceptions import AggregationError
from .normalization import NormalizationPipeline, NormalizationResult
from .validation import ValidationPipeline, ValidationResult, ValidationError

from .readers import get_reader
from .metadata import InjectedMetadata, MetadataInjector
from .schemas_mmm.schema_loader import SchemaLoader
from .validation.validation_pipeline import DEFAULT_SCHEMA_PATH as _DEFAULT_SCHEMA_PATH
from .dqc import DQCPipeline, DQCReport
from .feature_engineering import FeatureEngineeringPipeline, FeatureEngineeringResult

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data objects
# ---------------------------------------------------------------------------


@dataclass
class MappingDraft:
    """Lightweight output of Phase 1 (generate_mapping_draft).

    Attributes:
        df_raw: Raw DataFrame loaded from CSV (unmodified).
        raw_columns: Original column names in the CSV.
        suggested_mapping: Auto-suggested ``{csv_col: schema_field}`` mapping.
        unmapped: CSV columns that could not be matched to any schema field.
        aggregation_conflicts: Detected aggregate/component conflicts
            (detect-only; no columns are dropped).
        warnings: Human-readable warning messages produced during mapping.
        mapping_review: ``{csv_col: [(field, score), ...]}`` candidates for columns
            the mapper was not sure about; the user must confirm them.
        mapping_excluded: CSV columns the schema marks as excluded (dropped).
    """

    df_raw: pd.DataFrame
    raw_columns: list[str]
    suggested_mapping: dict[str, str]
    unmapped: list[str]
    aggregation_conflicts: list[dict]
    warnings: list[str] = field(default_factory=list)
    mapping_review: dict[str, list[tuple[str, float]]] = field(default_factory=dict)
    mapping_excluded: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        """Serialise to a JSON-compatible dict (excludes the raw DataFrame)."""
        return {
            "raw_columns": self.raw_columns,
            "suggested_mapping": self.suggested_mapping,
            "unmapped": self.unmapped,
            "aggregation_conflicts": self.aggregation_conflicts,
            "warnings": self.warnings,
            "mapping_review": {c: [[f, s] for f, s in cand] for c, cand in self.mapping_review.items()},
            "mapping_excluded": self.mapping_excluded,
        }


@dataclass
class PipelineResult:
    """Full output of Phase 2 (execute_pipeline).

    Attributes:
        df_raw: DataFrame loaded directly from CSV (unmodified).
        df_mapped: DataFrame after column mapping applied.
        df_clean: Final DataFrame after all transformations.
        mapping: ``{csv_column: schema_field}`` mapping that was applied.
        unmapped_columns: CSV columns not matched to any schema field.
        execution_result: Aggregation executor summary (auto-exec disabled).
        report_text: Human-readable aggregation report.
        error: Any :exc:`AggregationError` (only set in dry-run mode).
        normalization_result: Output of the normalization step.
        validation_pre_metadata: Validation result before metadata injection.
        injected_metadata: Metadata injected from the database (if any).
        validation_post_metadata: Validation result after metadata injection.
        dqc_report: Data-quality check report.
        feature_engineering_result: Feature engineering output.
        metadata: Arbitrary extra metadata dict.
        aggregation_conflicts: Detected aggregate/component conflicts.
    """

    df_raw: pd.DataFrame
    df_mapped: pd.DataFrame
    df_clean: pd.DataFrame
    mapping: dict[str, str]
    unmapped_columns: list[str]
    execution_result: ExecutionResult
    report_text: str
    df: Optional[pd.DataFrame] = None          # kept for backward-compat
    error: AggregationError | None = None
    normalization_result: NormalizationResult | None = None
    validation_pre_metadata: ValidationResult | None = None
    injected_metadata: InjectedMetadata | None = None
    validation_post_metadata: ValidationResult | None = None
    dqc_report: Optional[DQCReport] = None
    feature_engineering_result: Optional[FeatureEngineeringResult] = None
    metadata: dict = field(default_factory=dict)
    aggregation_conflicts: list[dict] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.df is None:
            self.df = self.df_clean


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------


class IngestionPipeline:
    """Two-phase MMM ingestion pipeline.

    Phase 1 — :meth:`generate_mapping_draft`:
        Fast read + auto-map. Returns a :class:`MappingDraft` for UI review.

    Phase 2 — :meth:`execute_pipeline`:
        Accepts raw DataFrame + confirmed mapping, applies full transformation
        chain, and returns a :class:`PipelineResult`.
    """

    def __init__(
        self,
        schema_path: str | Path | None = None,
        aggregation_config_path: str | Path | None = None,
        fuzzy_threshold: float = 0.95,
        review_threshold: float = 0.80,
        strict_mode: bool | None = None,
        dry_run: bool = False,
        normalize: bool = True,
        missing_strategy: str = "report",
        boolean_as_int: bool = False,
        validate_data: bool = True,
        validation_config_path: str | None = None,
        db=None,
        enable_dqc: bool = True,
        dqc_config_path: str | None = None,
        enable_feature_engineering: bool = True,
        feature_config_path: str | None = None,
    ) -> None:
        """Initialise pipeline components."""
        self.schema_path = schema_path
        self.aggregation_config_path = aggregation_config_path
        self.fuzzy_threshold = fuzzy_threshold
        self.review_threshold = review_threshold
        self.strict_mode = strict_mode
        self.dry_run = dry_run
        self.normalize = normalize
        self.missing_strategy = missing_strategy
        self.boolean_as_int = boolean_as_int
        self.validate_data = validate_data
        self.validation_config_path = validation_config_path
        self.db = db
        self.enable_dqc = enable_dqc
        self.dqc_config_path = dqc_config_path
        self.enable_feature_engineering = enable_feature_engineering
        self.feature_config_path = feature_config_path

        # Aggregation components
        self._detector = AggregationDetector(config_path=aggregation_config_path)
        self._engine = DecisionEngine(config_path=aggregation_config_path)
        self._executor = AggregationExecutor()

        # Normalization
        self._normalizer = (
            NormalizationPipeline(
                schema_path=schema_path,
                missing_strategy=missing_strategy,
                boolean_as_int=boolean_as_int,
            )
            if normalize
            else None
        )

        # Validation
        self._validator = (
            ValidationPipeline(
                schema_path=schema_path,
                config_path=validation_config_path,
                strict=False,
            )
            if validate_data
            else None
        )

        # Schema loader
        self._schema_loader = SchemaLoader(schema_path or _DEFAULT_SCHEMA_PATH)

        # DQC
        self.dqc_pipeline = (
            DQCPipeline(config_path=dqc_config_path) if enable_dqc else None
        )

        # Feature engineering
        self.feature_pipeline = (
            FeatureEngineeringPipeline(config_path=feature_config_path)
            if enable_feature_engineering
            else None
        )

    # ------------------------------------------------------------------
    # Phase 1: Draft
    # ------------------------------------------------------------------

    def generate_mapping_draft(self, csv_path: str | Path) -> MappingDraft:
        """Phase 1 — Read CSV and run auto-mapping without transforming data.

        Parameters
        ----------
        csv_path:
            Path to the raw input CSV file.

        Returns
        -------
        MappingDraft
            Lightweight object containing the raw DataFrame, auto-suggested
            mapping, unmapped columns, and any detected aggregation conflicts.
            Ready to be presented to the user for confirmation.
        """
        csv_path = Path(csv_path)
        logger.info("[Phase 1] Loading CSV: %s", csv_path)

        # 1. Load
        df_raw = self._load_csv(csv_path)
        raw_columns = list(df_raw.columns)
        print(f"DEBUG SHAPE - After Load: {df_raw.shape}")

        # 2. Auto-map (two tiers: auto-assign, review, no match)
        mapping_result = map_dataframe_detailed(
            df_raw,
            auto_threshold=self.fuzzy_threshold,
            review_threshold=self.review_threshold,
            schema_path=self.schema_path,
        )
        df_mapped = mapping_result.df_mapped
        suggested_mapping = mapping_result.mapping
        unmapped = mapping_result.unmapped
        print(f"DEBUG SHAPE - After Map: {df_mapped.shape}")

        # 3. Detect aggregation conflicts (detect-only, no execution)
        detector_result = self._detector.detect(df_mapped)
        decision_result = self._engine.decide(detector_result)
        aggregation_conflicts = getattr(decision_result, "conflicts", [])

        # 4. Collect mapping warnings
        warnings: list[str] = []
        if unmapped:
            warnings.append(
                f"{len(unmapped)} column(s) could not be mapped to any schema field: "
                + ", ".join(unmapped)
            )
        if mapping_result.review:
            warnings.append(
                f"{len(mapping_result.review)} column(s) need your confirmation before they are mapped: "
                + ", ".join(mapping_result.review)
            )
        if aggregation_conflicts:
            warnings.append(
                f"{len(aggregation_conflicts)} aggregation conflict(s) detected. "
                "User must resolve before execution."
            )

        logger.info(
            "[Phase 1] Draft complete. Mapped=%d, Unmapped=%d, Conflicts=%d",
            len(suggested_mapping),
            len(unmapped),
            len(aggregation_conflicts),
        )

        return MappingDraft(
            df_raw=df_raw,
            raw_columns=raw_columns,
            suggested_mapping=suggested_mapping,
            unmapped=unmapped,
            aggregation_conflicts=aggregation_conflicts,
            warnings=warnings,
            mapping_review=mapping_result.review,
            mapping_excluded=mapping_result.excluded,
        )

    # ------------------------------------------------------------------
    # Phase 2: Execute
    # ------------------------------------------------------------------

    def execute_pipeline(
        self,
        df_raw: pd.DataFrame,
        user_mapping: dict[str, str],
        organisation_id: int | None = None,
        time_origins: dict[str, dict] | None = None,
    ) -> PipelineResult:
        """Phase 2 — Apply confirmed mapping and run the full transformation chain.

        Parameters
        ----------
        df_raw:
            The original raw DataFrame (as returned by :meth:`generate_mapping_draft`).
        user_mapping:
            User-confirmed ``{csv_col: schema_field}`` mapping dict.  Columns
            not present in this dict are kept with their original names
            (treated as unmapped).
        organisation_id:
            Optional organisation ID for metadata injection via the database.
        time_origins:
            Per-series time origins from the training run
            (``result.feature_engineering_result.time_origins``). Pass them when running
            validation or test data so ``trend`` and ``days_since_start`` share the training axis.

        Returns
        -------
        PipelineResult
            Full pipeline output including the cleaned DataFrame, validation
            results, DQC report, and feature engineering result.
        """
        logger.info("[Phase 2] Executing pipeline. Columns in raw: %d", len(df_raw.columns))

        # 1. Apply user-confirmed mapping
        df_mapped = df_raw.rename(columns=user_mapping)
        unmapped = [c for c in df_raw.columns if c not in user_mapping]
        print(f"DEBUG SHAPE - After Map (user-confirmed): {df_mapped.shape}")

        # 2. Detect aggregation conflicts (detect-only, no execution)
        detector_result = self._detector.detect(df_mapped)
        decision_result = self._engine.decide(detector_result)
        aggregation_conflicts = getattr(decision_result, "conflicts", [])
        df_clean = df_mapped.copy()

        # 3. Normalize
        normalization_result = None
        if self._normalizer:
            normalization_result = self._normalizer.run(df_clean)
            df_clean = normalization_result.df
            print(f"DEBUG SHAPE - After Normalization: {df_clean.shape}")

        # 4. Validate (partial — before metadata injection)
        validation_pre = None
        if self.validate_data and self._validator is not None and not df_clean.empty:
            logger.info("IngestionPipeline: validating data (pre-metadata partial phase)...")
            validation_pre = self._validator.run(df_clean, phase="partial")

        # 5. Inject metadata (database lookup, optional)
        injected_metadata = None
        if organisation_id is not None:
            injector = MetadataInjector(self.db)
            df_clean, injected_metadata = injector.inject(df_clean, organisation_id)
            print(f"DEBUG SHAPE - After Metadata Injection: {df_clean.shape}")
        else:
            logger.warning("organisation_id not provided; skipping metadata injection.")

        # 6. Validate (full — after metadata injection)
        validation_post = None
        if self._validator:
            validation_post = self._validator.run(df_clean, phase="full")

        # 7. DQC
        dqc_report = None
        if self.dqc_pipeline:
            dqc_report = self.dqc_pipeline.run(df_clean)

        # 8. Feature Engineering
        fe_result = None
        if self.feature_pipeline:
            fe_result = self.feature_pipeline.run(df_clean, time_origins)
            df_clean = fe_result.df
            print(f"DEBUG SHAPE - After Feature Engineering: {df_clean.shape}")

        return PipelineResult(
            df_raw=df_raw,
            df_mapped=df_mapped,
            df_clean=df_clean,
            df=df_clean,
            mapping=user_mapping,
            unmapped_columns=unmapped,
            execution_result=ExecutionResult(
                df_clean=df_clean,
                columns_dropped=[],
                actions_log=[{
                    "action": "skipped",
                    "reason": "Aggregation auto-execution disabled – no columns dropped.",
                }],
            ),
            report_text="Aggregation conflicts detected (no auto-resolution).",
            aggregation_conflicts=aggregation_conflicts,
            error=None,
            normalization_result=normalization_result,
            validation_pre_metadata=validation_pre,
            injected_metadata=injected_metadata,
            validation_post_metadata=validation_post,
            dqc_report=dqc_report,
            feature_engineering_result=fe_result,
            metadata={},
        )

    # ------------------------------------------------------------------
    # Legacy convenience method (kept for backward-compat)
    # ------------------------------------------------------------------

    def run(self, csv_path: str | Path, organisation_id: int | None = None) -> PipelineResult:
        """Single-shot convenience wrapper: Phase 1 + Phase 2 in one call.

        Equivalent to::

            draft = pipeline.generate_mapping_draft(csv_path)
            return pipeline.execute_pipeline(
                draft.df_raw, draft.suggested_mapping, organisation_id
            )
        """
        draft = self.generate_mapping_draft(csv_path)
        return self.execute_pipeline(draft.df_raw, draft.suggested_mapping, organisation_id)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _load_csv(csv_path: Path) -> pd.DataFrame:
        """Load a CSV or supported file into a DataFrame via the reader registry."""
        reader = get_reader(csv_path)
        df = reader.read()
        logger.debug("Loaded columns: %s", list(df.columns))
        return df

    def _run_vif_validation(
        self,
        df_clean: pd.DataFrame,
        df_original: pd.DataFrame,
    ) -> None:
        """Validate aggregate columns against their components (non-blocking).

        Warnings are logged; no exceptions are raised.
        """
        analyzer = VIFAnalyzer()
        config_agg: dict = self._detector._config.get("aggregates", {})

        for agg_col, spec in config_agg.items():
            components: list[str] = spec.get("components", [])
            if agg_col not in df_clean.columns:
                continue
            components_in_orig = [c for c in components if c in df_original.columns]
            if not components_in_orig:
                continue
            if len(components_in_orig) < len(components):
                logger.info(
                    "Skipping VIF check for '%s': only %d/%d components present.",
                    agg_col,
                    len(components_in_orig),
                    len(components),
                )
                continue

            report = analyzer.validate_aggregate_sum(
                df=df_original,
                aggregate_col=agg_col,
                component_cols=components_in_orig,
            )
            if not report.is_consistent:
                logger.warning(
                    "VIF: '%s' NOT consistent with components %s (MAPE=%.2f%%).",
                    agg_col,
                    components_in_orig,
                    (report.discrepancy_pct or 0) * 100,
                )
            else:
                logger.info(
                    "VIF: '%s' consistent with components (MAPE=%.2f%%).",
                    agg_col,
                    (report.discrepancy_pct or 0) * 100,
                )
            for note in report.notes:
                logger.debug("VIFAnalyzer note: %s", note)
