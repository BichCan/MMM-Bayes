"""AggregationExecutor — apply AggregationDecisions to a DataFrame.

This module is the execution layer. It:

1. Raises :exc:`AggregationError` for any decision with outcome ``"error"``
   (unless ``dry_run=True``).
2. Drops columns flagged for removal (outcome ``"drop"``).
3. Logs every action with a reason.
4. Returns a copy of the DataFrame — the source is **never** modified in-place.
5. Produces an :class:`ExecutionResult` report for downstream use.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import pandas as pd

from .decision_engine import AggregationDecision
from .exceptions import AggregationError

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Public data class
# ---------------------------------------------------------------------------


@dataclass
class ExecutionResult:
    """Summary of what the executor did (or would do in dry-run mode).

    Attributes:
        df_clean: The cleaned DataFrame (copy of original with columns
            dropped). Equals the original in ``dry_run=True`` mode.
        columns_dropped: Columns that were (or would be) removed.
        columns_reviewed: Columns flagged for manual review (not dropped).
        actions_log: Ordered list of action dicts — one per decision applied.
        errors_raised: List of :exc:`AggregationError` objects that were
            collected in ``dry_run=True`` mode (instead of being raised).
        dry_run: Whether execution was in dry-run mode.
    """

    df_clean: pd.DataFrame
    columns_dropped: list[str] = field(default_factory=list)
    columns_reviewed: list[str] = field(default_factory=list)
    actions_log: list[dict] = field(default_factory=list)
    errors_raised: list[AggregationError] = field(default_factory=list)
    dry_run: bool = False

    def __repr__(self) -> str:  # pragma: no cover
        return (
            f"ExecutionResult(dropped={self.columns_dropped}, "
            f"reviewed={self.columns_reviewed}, "
            f"errors={len(self.errors_raised)}, "
            f"dry_run={self.dry_run})"
        )


# ---------------------------------------------------------------------------
# Executor
# ---------------------------------------------------------------------------


class AggregationExecutor:
    """Apply a list of :class:`AggregationDecision` to a DataFrame.

    Example::

        executor = AggregationExecutor()
        result = executor.execute(df, decisions, dry_run=False)
        df_clean = result.df_clean
    """

    def execute(
        self,
        df: pd.DataFrame,
        decisions: list[AggregationDecision],
        dry_run: bool = False,
    ) -> ExecutionResult:
        """Execute all decisions and return a cleaned DataFrame.

        Args:
            df: The mapped DataFrame. **Never modified in-place.**
            decisions: Output of :meth:`DecisionEngine.decide`.
            dry_run: If ``True``, collect errors and log drops without
                actually modifying the DataFrame or raising exceptions.

        Returns:
            :class:`ExecutionResult` with the cleaned DataFrame and full log.

        Raises:
            AggregationError: For any decision with ``outcome="error"``
                when ``dry_run=False``.
        """
        if df.empty:
            logger.info("AggregationExecutor: received empty DataFrame — no-op.")
            return ExecutionResult(
                df_clean=df.copy(),
                dry_run=dry_run,
            )

        df_work = df.copy()
        all_drops: list[str] = []
        all_reviews: list[str] = []
        actions_log: list[dict] = []
        errors_collected: list[AggregationError] = []

        for decision in decisions:
            action_record = self._apply_decision(
                df_work=df_work,
                decision=decision,
                dry_run=dry_run,
                errors_collected=errors_collected,
            )
            actions_log.append(action_record)

            if decision.outcome == "drop" and not dry_run:
                # Update df_work in place within this method
                cols_to_drop = [
                    c for c in decision.columns_to_drop if c in df_work.columns
                ]
                df_work = df_work.drop(columns=cols_to_drop)
                all_drops.extend(cols_to_drop)

            elif decision.outcome == "drop" and dry_run:
                all_drops.extend(
                    c for c in decision.columns_to_drop if c in df_work.columns
                )

            elif decision.outcome == "review":
                all_reviews.extend(decision.columns_to_keep)

        return ExecutionResult(
            df_clean=df_work,
            columns_dropped=sorted(set(all_drops)),
            columns_reviewed=sorted(set(all_reviews)),
            actions_log=actions_log,
            errors_raised=errors_collected,
            dry_run=dry_run,
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _apply_decision(
        self,
        df_work: pd.DataFrame,
        decision: AggregationDecision,
        dry_run: bool,
        errors_collected: list[AggregationError],
    ) -> dict:
        """Apply one decision and return its action record.

        Args:
            df_work: Current working DataFrame (modified externally by
                :meth:`execute` after this call returns).
            decision: The decision to apply.
            dry_run: Whether to suppress side-effects.
            errors_collected: List to append collected errors to (dry-run).

        Returns:
            Action record dict for the log.

        Raises:
            AggregationError: If outcome is ``"error"`` and not dry-run.
        """
        candidate = decision.candidate

        # ── Error outcome ────────────────────────────────────────────────
        if decision.outcome == "error":
            agg_col = candidate.details.get("aggregate", "unknown")
            comp_cols = candidate.details.get("components_present", [])
            err = AggregationError(
                aggregate_col=agg_col,
                component_cols=comp_cols,
            )
            if dry_run:
                logger.warning(
                    "AggregationExecutor [DRY-RUN]: would raise AggregationError — %s",
                    err.message,
                )
                errors_collected.append(err)
                return self._build_log(
                    decision=decision,
                    applied=False,
                    dry_run=True,
                    note=f"[DRY-RUN] Error collected: {err.message}",
                )
            else:
                logger.error(
                    "AggregationExecutor: raising AggregationError — %s",
                    err.message,
                )
                raise err

        # ── Drop outcome ─────────────────────────────────────────────────
        if decision.outcome == "drop":
            cols_in_df = [c for c in decision.columns_to_drop if c in df_work.columns]
            cols_missing = [
                c for c in decision.columns_to_drop if c not in df_work.columns
            ]

            if dry_run:
                logger.info(
                    "AggregationExecutor [DRY-RUN]: would drop %s | reason: %s",
                    cols_in_df,
                    decision.reason,
                )
                return self._build_log(
                    decision=decision,
                    applied=False,
                    dry_run=True,
                    note=f"[DRY-RUN] Would drop: {cols_in_df}",
                )
            else:
                logger.info(
                    "AggregationExecutor: dropping %s | reason: %s",
                    cols_in_df,
                    decision.reason,
                )
                note = ""
                if cols_missing:
                    note = f"Columns not in DataFrame (already removed?): {cols_missing}"
                    logger.debug("AggregationExecutor: %s", note)
                return self._build_log(
                    decision=decision,
                    applied=bool(cols_in_df),
                    dry_run=False,
                    note=note,
                )

        # ── Review outcome ───────────────────────────────────────────────
        logger.info(
            "AggregationExecutor: flagging %s for review | reason: %s",
            decision.columns_to_keep,
            decision.reason,
        )
        return self._build_log(
            decision=decision,
            applied=False,
            dry_run=dry_run,
            note="Flagged for manual review — no columns removed.",
        )

    @staticmethod
    def _build_log(
        decision: AggregationDecision,
        applied: bool,
        dry_run: bool,
        note: str = "",
    ) -> dict:
        """Build a structured action log entry.

        Args:
            decision: The decision being logged.
            applied: Whether the action was actually applied.
            dry_run: Dry-run flag.
            note: Optional additional context.

        Returns:
            Dict suitable for :attr:`ExecutionResult.actions_log`.
        """
        return {
            "rule": decision.candidate.rule,
            "severity": decision.candidate.severity,
            "outcome": decision.outcome,
            "columns_involved": decision.candidate.columns_involved,
            "columns_dropped": decision.columns_to_drop,
            "columns_kept": decision.columns_to_keep,
            "reason": decision.reason,
            "applied": applied,
            "dry_run": dry_run,
            "note": note,
        }
