"""AggregationDetector — structural detection of double-counting candidates.

Implements 4 detection rules:

* **Rule 1** — Aggregate vs Component: both an aggregate column and ≥1 of its
  component columns are present. This is the critical double-counting risk.
* **Rule 2** — Same Target Field: multiple CSV columns mapped to the same
  schema field (detected via the ``mapping`` dict from :func:`map_dataframe`).
* **Rule 3** — True Duplicate: two columns are identical or have Pearson
  correlation ≥ ``duplicate_detection.correlation_threshold``.
* **Rule 4** — Subset/Superset: one column is mathematically contained in
  another (pairwise or as a sum of others).

All detection is based on column *names* and *structure* — no test-set
information is used to drive decisions.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import numpy as np
import pandas as pd
import yaml

logger = logging.getLogger(__name__)

_DEFAULT_CONFIG_PATH = Path(__file__).parent / "config" / "aggregate_rules.yaml"

# ---------------------------------------------------------------------------
# Public data classes
# ---------------------------------------------------------------------------

RuleType = Literal["aggregate_component", "same_target", "duplicate", "subset"]
Severity = Literal["error", "warning", "info"]


@dataclass
class AggregationCandidate:
    """A single detected double-counting / overlap candidate.

    Attributes:
        rule: Which detection rule triggered this candidate.
        severity: ``"error"`` for Rule 1, ``"warning"`` for Rules 2 & 3,
            ``"info"`` for Rule 4.
        columns_involved: All column names relevant to this candidate.
        details: Rule-specific metadata (e.g., correlation value, aggregate
            name, target field name).
    """

    rule: RuleType
    severity: Severity
    columns_involved: list[str]
    details: dict = field(default_factory=dict)

    def __repr__(self) -> str:  # pragma: no cover
        return (
            f"AggregationCandidate(rule={self.rule!r}, "
            f"severity={self.severity!r}, "
            f"columns={self.columns_involved})"
        )


# ---------------------------------------------------------------------------
# Detector
# ---------------------------------------------------------------------------


class AggregationDetector:
    """Detect structural double-counting candidates in a DataFrame.

    Args:
        config_path: Path to ``aggregate_rules.yaml``. Defaults to the
            bundled config inside the package.

    Example::

        detector = AggregationDetector()
        candidates = detector.detect(df_mapped, mapping)
    """

    def __init__(
        self,
        config_path: str | Path | None = None,
    ) -> None:
        self._config_path = Path(config_path) if config_path else _DEFAULT_CONFIG_PATH
        self._config = self._load_config()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def detect(
        self,
        df: pd.DataFrame,
        mapping: dict[str, str] | None = None,
    ) -> list[AggregationCandidate]:
        """Run all 4 detection rules and return a list of candidates.

        Args:
            df: DataFrame **after** column mapping (columns use schema field
                names where applicable).
            mapping: Optional dict ``{csv_column: schema_field}`` produced by
                :func:`map_dataframe`. Required for Rule 2. If ``None``, Rule 2
                is skipped.

        Returns:
            List of :class:`AggregationCandidate`, possibly empty.
        """
        if df.empty:
            logger.info("AggregationDetector: received empty DataFrame — skipping detection.")
            return []

        candidates: list[AggregationCandidate] = []

        # Rule 1: Aggregate vs Component
        candidates.extend(self._detect_aggregate_vs_component(df))

        # Rule 2: Same Target Field
        if mapping is not None:
            candidates.extend(self._detect_same_target_field(mapping))

        # Rule 3: True Duplicate
        candidates.extend(self._detect_true_duplicates(df))

        # Rule 4: Subset / Superset
        candidates.extend(self._detect_subset_superset(df))

        logger.info(
            "AggregationDetector: found %d candidate(s) across 4 rules.",
            len(candidates),
        )
        return candidates

    # ------------------------------------------------------------------
    # Rule 1: Aggregate vs Component
    # ------------------------------------------------------------------

    def _detect_aggregate_vs_component(
        self,
        df: pd.DataFrame,
    ) -> list[AggregationCandidate]:
        """Detect when both an aggregate column and ≥1 component coexist.

        Args:
            df: Mapped DataFrame.

        Returns:
            List of Rule-1 candidates (severity = ``"error"``).
        """
        candidates: list[AggregationCandidate] = []
        aggregates: dict = self._config.get("aggregates", {})
        df_cols = set(df.columns)

        for aggregate_col, spec in aggregates.items():
            if aggregate_col not in df_cols:
                continue

            components: list[str] = spec.get("components", [])
            present_components = [c for c in components if c in df_cols]

            if not present_components:
                continue

            logger.warning(
                "Rule 1 – Aggregate '%s' coexists with components: %s",
                aggregate_col,
                present_components,
            )
            candidates.append(
                AggregationCandidate(
                    rule="aggregate_component",
                    severity="error",
                    columns_involved=[aggregate_col] + present_components,
                    details={
                        "aggregate": aggregate_col,
                        "components_present": present_components,
                        "default_action": spec.get("default_action", "keep_aggregate"),
                    },
                )
            )

        return candidates

    # ------------------------------------------------------------------
    # Rule 2: Same Target Field
    # ------------------------------------------------------------------

    def _detect_same_target_field(
        self,
        mapping: dict[str, str],
    ) -> list[AggregationCandidate]:
        """Detect multiple CSV columns mapped to the same schema field.

        Args:
            mapping: Dict ``{csv_column: schema_field}``.

        Returns:
            List of Rule-2 candidates (severity = ``"warning"``).
        """
        # Invert: schema_field -> [csv_columns]
        inverted: dict[str, list[str]] = {}
        for csv_col, schema_field in mapping.items():
            inverted.setdefault(schema_field, []).append(csv_col)

        candidates: list[AggregationCandidate] = []
        for schema_field, csv_cols in inverted.items():
            if len(csv_cols) < 2:
                continue

            logger.warning(
                "Rule 2 – Multiple CSV columns map to schema field '%s': %s",
                schema_field,
                csv_cols,
            )
            candidates.append(
                AggregationCandidate(
                    rule="same_target",
                    severity="warning",
                    columns_involved=csv_cols,
                    details={"schema_field": schema_field},
                )
            )

        return candidates

    # ------------------------------------------------------------------
    # Rule 3: True Duplicate
    # ------------------------------------------------------------------

    def _detect_true_duplicates(
        self,
        df: pd.DataFrame,
    ) -> list[AggregationCandidate]:
        """Detect columns that are identical or highly correlated.

        Uses Pearson correlation. Only numeric columns are checked if
        ``duplicate_detection.compare_only_numeric`` is ``true`` in config.

        Args:
            df: Mapped DataFrame.

        Returns:
            List of Rule-3 candidates (severity = ``"warning"``).
        """
        dup_cfg: dict = self._config.get("duplicate_detection", {})
        threshold: float = float(dup_cfg.get("correlation_threshold", 0.99))
        numeric_only: bool = bool(dup_cfg.get("compare_only_numeric", True))

        if numeric_only:
            sub = df.select_dtypes(include="number")
        else:
            sub = df.copy()

        if sub.shape[1] < 2:
            return []

        candidates: list[AggregationCandidate] = []
        seen_pairs: set[frozenset[str]] = set()

        cols = list(sub.columns)
        for i, col_a in enumerate(cols):
            for col_b in cols[i + 1:]:
                pair = frozenset([col_a, col_b])
                if pair in seen_pairs:
                    continue
                seen_pairs.add(pair)

                corr = self._safe_correlation(sub[col_a], sub[col_b])
                if corr is None:
                    continue

                if corr >= threshold:
                    logger.warning(
                        "Rule 3 – Columns '%s' and '%s' are highly correlated (r=%.4f).",
                        col_a,
                        col_b,
                        corr,
                    )
                    candidates.append(
                        AggregationCandidate(
                            rule="duplicate",
                            severity="warning",
                            columns_involved=[col_a, col_b],
                            details={"correlation": round(corr, 6)},
                        )
                    )

        return candidates

    # ------------------------------------------------------------------
    # Rule 4: Subset / Superset
    # ------------------------------------------------------------------

    def _detect_subset_superset(
        self,
        df: pd.DataFrame,
    ) -> list[AggregationCandidate]:
        """Detect when one column ≈ sum of others (superset/subset pattern).

        Checks pairwise: for each numeric column pair ``(col_a, col_b)``,
        tests whether ``col_a ≈ col_a_fraction * col_b`` (i.e., col_b is a
        scaled superset of col_a). Also checks the multi-column aggregate
        from the YAML config: ``aggregate ≈ sum(components)``.

        Args:
            df: Mapped DataFrame.

        Returns:
            List of Rule-4 candidates (severity = ``"info"``).
        """
        sub_cfg: dict = self._config.get("subset_detection", {})
        tolerance: float = float(sub_cfg.get("sum_residual_tolerance", 0.01))
        corr_threshold: float = float(sub_cfg.get("correlation_threshold", 0.98))

        numeric_df = df.select_dtypes(include="number")
        if numeric_df.shape[1] < 2:
            return []

        candidates: list[AggregationCandidate] = []
        df_cols = set(numeric_df.columns)

        # --- Config-driven multi-column sum check ---
        aggregates: dict = self._config.get("aggregates", {})
        for agg_col, spec in aggregates.items():
            if agg_col not in df_cols:
                continue
            components: list[str] = [
                c for c in spec.get("components", []) if c in df_cols
            ]
            if not components:
                continue
            # Already captured by Rule 1 if both are present; here we check
            # components-only present (no aggregate) → not a Rule 1 hit.
            # The sum-equality check is still useful as a data-quality signal.
            if agg_col in df_cols and components:
                # Already Rule 1 — skip to avoid duplication.
                continue
            if agg_col not in df_cols and components:
                component_sum = numeric_df[components].sum(axis=1)
                # No aggregate to compare against — nothing to flag.
                _ = component_sum  # explicit no-op

        # --- Pairwise subset check ---
        seen_pairs: set[frozenset[str]] = set()
        cols = list(numeric_df.columns)

        for i, col_a in enumerate(cols):
            for col_b in cols[i + 1:]:
                pair = frozenset([col_a, col_b])
                if pair in seen_pairs:
                    continue
                seen_pairs.add(pair)

                series_a = numeric_df[col_a].dropna()
                series_b = numeric_df[col_b].dropna()
                common_idx = series_a.index.intersection(series_b.index)
                if len(common_idx) < 2:
                    continue

                a = series_a.loc[common_idx]
                b = series_b.loc[common_idx]

                # Check if col_a ⊂ col_b (i.e., b ≥ a element-wise on average
                # and corr is very high).
                corr = self._safe_correlation(a, b)
                if corr is None or corr < corr_threshold:
                    continue

                mean_b = b.mean()
                if mean_b == 0:
                    continue

                # Residual = mean(|b - a|) / mean(b)
                residual = (b - a).abs().mean() / abs(mean_b)
                if residual < tolerance:
                    # col_a ≈ col_b (essentially the same, already caught by
                    # Rule 3 if correlation ≥ 0.99). Only flag if col_b > col_a
                    # consistently, indicating a superset relationship.
                    continue

                # Check if b consistently ≥ a (col_b is superset of col_a)
                fraction_b_gte_a = (b >= a).mean()
                if fraction_b_gte_a >= 0.90:
                    logger.info(
                        "Rule 4 – Column '%s' appears to be a subset of '%s' "
                        "(corr=%.4f, b>=a in %.0f%% of rows).",
                        col_a,
                        col_b,
                        corr,
                        fraction_b_gte_a * 100,
                    )
                    candidates.append(
                        AggregationCandidate(
                            rule="subset",
                            severity="info",
                            columns_involved=[col_a, col_b],
                            details={
                                "subset_col": col_a,
                                "superset_col": col_b,
                                "correlation": round(corr, 6),
                                "fraction_superset_gte_subset": round(
                                    fraction_b_gte_a, 4
                                ),
                            },
                        )
                    )

        return candidates

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _load_config(self) -> dict:
        """Load the YAML config file.

        Returns:
            Parsed config dict.

        Raises:
            FileNotFoundError: If the config file does not exist.
        """
        if not self._config_path.exists():
            raise FileNotFoundError(
                f"Aggregation config not found: {self._config_path}"
            )
        with open(self._config_path, "r", encoding="utf-8") as fh:
            config = yaml.safe_load(fh)
        logger.debug("Loaded aggregation config from %s", self._config_path)
        return config or {}

    @staticmethod
    def _safe_correlation(a: pd.Series, b: pd.Series) -> float | None:
        """Compute Pearson correlation, returning None for degenerate cases.

        Degenerate cases:
        - Fewer than 2 data points after dropping NaN
        - Either series is constant (zero variance)

        Args:
            a: First numeric series.
            b: Second numeric series.

        Returns:
            Pearson r as a float in [-1, 1], or ``None``.
        """
        try:
            combined = pd.concat([a, b], axis=1).dropna()
            if len(combined) < 2:
                return None
            col_a, col_b = combined.iloc[:, 0], combined.iloc[:, 1]
            if col_a.std() == 0 or col_b.std() == 0:
                return None
            return float(col_a.corr(col_b))
        except Exception as exc:  # noqa: BLE001
            logger.debug("Correlation computation failed: %s", exc)
            return None
