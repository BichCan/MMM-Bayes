"""VIFAnalyzer — data quality validation via VIF and correlation.

Migrated from ``src/pipeline/ingestion/aggregation_decision.py`` and
refactored to:

* Reflect its true purpose: **data quality check**, not a merge decision.
* Answer the question: "Is the aggregate column consistent with the sum of
  its components?"
* Be used **after** the structural aggregation step as an optional
  validation pass.

Typical usage::

    analyzer = VIFAnalyzer()
    report = analyzer.validate_aggregate_sum(
        df=df_clean,
        aggregate_col="meta_spend",
        component_cols=["meta_facebook_spend", "meta_instagram_spend"],
    )
    if not report.is_consistent:
        logger.warning("meta_spend ≠ sum(components): %s", report.discrepancy_pct)
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Public data classes
# ---------------------------------------------------------------------------


@dataclass
class AggregateConsistencyReport:
    """Result of a single aggregate-vs-component consistency check.

    Attributes:
        aggregate_col: Name of the aggregate column.
        component_cols: Names of the component columns that were summed.
        is_consistent: Whether ``aggregate ≈ sum(components)`` within
            ``tolerance``.
        discrepancy_pct: Mean absolute percentage error between the aggregate
            and the component sum. ``None`` if the check could not be run
            (e.g., all-NaN columns).
        max_vif: Maximum Variance Inflation Factor across component columns.
            ``None`` if fewer than 2 components or computation failed.
        max_correlation: Maximum pairwise Pearson correlation between
            component columns. ``None`` if fewer than 2 components.
        notes: List of human-readable notes produced during analysis.
    """

    aggregate_col: str
    component_cols: list[str]
    is_consistent: bool
    discrepancy_pct: float | None = None
    max_vif: float | None = None
    max_correlation: float | None = None
    notes: list[str] = field(default_factory=list)


@dataclass
class VIFResult:
    """Result of a standalone VIF computation.

    Attributes:
        vif_per_column: Dict mapping column name to its VIF value.
        max_vif: Maximum VIF value.
        max_vif_column: Column with the highest VIF.
        notes: Informational messages produced during computation.
    """

    vif_per_column: dict[str, float]
    max_vif: float
    max_vif_column: str
    notes: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Analyzer
# ---------------------------------------------------------------------------


class VIFAnalyzer:
    """Validate data quality via VIF and aggregate-vs-component consistency.

    This is a **pure analysis tool** — it never modifies DataFrames. Use it
    after the structural aggregation step to confirm that retained aggregate
    columns are arithmetically consistent with their components (when
    components are available for cross-checking).

    Args:
        tolerance: Maximum mean absolute percentage error (MAPE) below which
            ``aggregate ≈ sum(components)`` is considered consistent.
            Default: 0.01 (1%).
        vif_threshold: VIF value above which a column is flagged as
            highly collinear. Default: 10.0 (standard econometrics threshold).
        correlation_threshold: Pearson r above which a component pair is
            flagged as highly correlated. Default: 0.90.
    """

    def __init__(
        self,
        tolerance: float = 0.01,
        vif_threshold: float = 10.0,
        correlation_threshold: float = 0.90,
    ) -> None:
        self.tolerance = tolerance
        self.vif_threshold = vif_threshold
        self.correlation_threshold = correlation_threshold

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def validate_aggregate_sum(
        self,
        df: pd.DataFrame,
        aggregate_col: str,
        component_cols: list[str],
    ) -> AggregateConsistencyReport:
        """Check whether ``aggregate_col ≈ sum(component_cols)``.

        This is useful when the raw CSV contains both the aggregate and its
        components — even if they were later removed, you may want to verify
        that the aggregate is reliable.

        Args:
            df: DataFrame containing the columns to validate.
            aggregate_col: Name of the aggregate column.
            component_cols: Names of the component columns.

        Returns:
            :class:`AggregateConsistencyReport`.
        """
        notes: list[str] = []
        missing = [c for c in [aggregate_col] + component_cols if c not in df.columns]
        if missing:
            notes.append(f"Columns not in DataFrame: {missing}")
            logger.warning("VIFAnalyzer: cannot validate — missing columns: %s", missing)
            return AggregateConsistencyReport(
                aggregate_col=aggregate_col,
                component_cols=component_cols,
                is_consistent=False,
                notes=notes,
            )

        all_cols = [aggregate_col] + component_cols
        sub = df[all_cols].dropna()

        if len(sub) < 2:
            notes.append("Fewer than 2 non-NaN rows — cannot validate.")
            return AggregateConsistencyReport(
                aggregate_col=aggregate_col,
                component_cols=component_cols,
                is_consistent=False,
                notes=notes,
            )

        agg_series = sub[aggregate_col]
        component_sum = sub[component_cols].sum(axis=1)

        # Compute MAPE safely
        denom = agg_series.abs().replace(0, np.nan)
        mape = ((agg_series - component_sum).abs() / denom).mean()

        is_consistent = mape <= self.tolerance
        notes.append(
            f"Mean absolute % error (MAPE): {mape:.2%}  "
            f"[threshold={self.tolerance:.2%}]"
        )
        if is_consistent:
            notes.append(
                f"✓ '{aggregate_col}' ≈ sum({component_cols}) — aggregate is consistent."
            )
        else:
            notes.append(
                f"✗ '{aggregate_col}' ≠ sum({component_cols}) — discrepancy detected. "
                "Investigate data source."
            )

        # Component-level VIF and correlation
        max_vif: float | None = None
        max_corr: float | None = None

        if len(component_cols) >= 2:
            comp_df = sub[component_cols]
            vif_result = self.compute_vif(comp_df)
            max_vif = vif_result.max_vif
            notes.append(
                f"Component max VIF: {max_vif:.2f}  "
                f"(flagged if > {self.vif_threshold})"
            )
            if max_vif > self.vif_threshold:
                notes.append(
                    f"⚠ High VIF on '{vif_result.max_vif_column}' ({max_vif:.1f}). "
                    "Components are collinear — consider using aggregate only."
                )

            max_corr = self._max_pairwise_correlation(comp_df)
            if max_corr is not None:
                notes.append(
                    f"Component max pairwise correlation: {max_corr:.4f}  "
                    f"(flagged if > {self.correlation_threshold})"
                )
                if max_corr > self.correlation_threshold:
                    notes.append(
                        f"⚠ High correlation among components ({max_corr:.4f}). "
                        "MMM may struggle to attribute spend correctly."
                    )

        logger.info(
            "VIFAnalyzer: '%s' consistency = %s (MAPE=%.4f)",
            aggregate_col,
            is_consistent,
            mape,
        )
        return AggregateConsistencyReport(
            aggregate_col=aggregate_col,
            component_cols=component_cols,
            is_consistent=is_consistent,
            discrepancy_pct=float(mape),
            max_vif=max_vif,
            max_correlation=max_corr,
            notes=notes,
        )

    def compute_vif(self, df: pd.DataFrame) -> VIFResult:
        """Compute VIF for all numeric columns in ``df``.

        VIF_j = 1 / (1 - R²_j), where R²_j is the R-squared from regressing
        column j on all other columns. Computed with numpy to avoid
        requiring ``statsmodels``.

        Args:
            df: DataFrame of numeric columns. Non-numeric columns are ignored.

        Returns:
            :class:`VIFResult`.
        """
        numeric_df = df.select_dtypes(include="number").dropna()
        notes: list[str] = []

        if numeric_df.shape[1] < 2:
            notes.append("Fewer than 2 numeric columns — VIF not applicable.")
            col = numeric_df.columns[0] if not numeric_df.empty else "_none_"
            return VIFResult(
                vif_per_column={col: 1.0},
                max_vif=1.0,
                max_vif_column=col,
                notes=notes,
            )

        X = numeric_df.values.astype(float)
        cols = list(numeric_df.columns)
        vif_map: dict[str, float] = {}

        for j, col_name in enumerate(cols):
            vif_val = self._compute_vif_single(X, j)
            vif_map[col_name] = vif_val

        max_col = max(vif_map, key=lambda k: vif_map[k])
        return VIFResult(
            vif_per_column=vif_map,
            max_vif=vif_map[max_col],
            max_vif_column=max_col,
            notes=notes,
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _compute_vif_single(X: np.ndarray, j: int) -> float:
        """Compute VIF for column j via OLS regression.

        Args:
            X: 2-D numeric array.
            j: Column index to compute VIF for.

        Returns:
            VIF value. Returns ``inf`` for perfect multicollinearity,
            ``1.0`` for constant columns.
        """
        y = X[:, j]
        X_others = np.delete(X, j, axis=1)
        X_const = np.column_stack([np.ones(X_others.shape[0]), X_others])

        try:
            coef, _, _, _ = np.linalg.lstsq(X_const, y, rcond=None)
            y_pred = X_const @ coef
            ss_res = np.sum((y - y_pred) ** 2)
            ss_tot = np.sum((y - y.mean()) ** 2)

            if ss_tot == 0:
                return 1.0

            r_squared = 1.0 - ss_res / ss_tot

            if r_squared >= 1.0:
                return float("inf")
            return 1.0 / (1.0 - r_squared)

        except np.linalg.LinAlgError:
            return float("inf")

    @staticmethod
    def _max_pairwise_correlation(df: pd.DataFrame) -> float | None:
        """Compute the maximum pairwise Pearson correlation in a DataFrame.

        Args:
            df: Numeric DataFrame.

        Returns:
            Maximum correlation value, or ``None`` if computation fails.
        """
        try:
            if df.shape[1] < 2:
                return None
            corr_matrix = df.corr().abs()
            mask = np.triu(np.ones(corr_matrix.shape, dtype=bool), k=1)
            upper = corr_matrix.where(mask)
            max_val = upper.max().max()
            return float(max_val) if not np.isnan(max_val) else None
        except Exception as exc:  # noqa: BLE001
            logger.debug("Max correlation computation failed: %s", exc)
            return None
