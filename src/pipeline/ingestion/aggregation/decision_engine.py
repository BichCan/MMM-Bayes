"""DecisionEngine — convert AggregationCandidates into AggregationDecisions.

Each candidate is evaluated against its rule type and the YAML configuration
to produce a concrete outcome:

* ``"drop"``   — one or more columns should be removed.
* ``"review"`` — flag for manual review, do not auto-drop.
* ``"error"``  — raise :exc:`AggregationError` (strict mode only).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import yaml

from .aggregation_detector import AggregationCandidate
from .exceptions import AggregationError

logger = logging.getLogger(__name__)

_DEFAULT_CONFIG_PATH = Path(__file__).parent / "config" / "aggregate_rules.yaml"

Outcome = Literal["drop", "review", "error"]


# ---------------------------------------------------------------------------
# Public data class
# ---------------------------------------------------------------------------


@dataclass
class AggregationDecision:
    """A decision produced by :class:`DecisionEngine` for one candidate.

    Attributes:
        candidate: The originating :class:`AggregationCandidate`.
        outcome: What should happen — ``"drop"``, ``"review"``, or
            ``"error"``.
        columns_to_drop: Columns that will be removed from the DataFrame.
        columns_to_keep: Columns that will be retained.
        reason: Human-readable explanation of the decision.
    """

    candidate: AggregationCandidate
    outcome: Outcome
    columns_to_drop: list[str] = field(default_factory=list)
    columns_to_keep: list[str] = field(default_factory=list)
    reason: str = ""

    def __repr__(self) -> str:  # pragma: no cover
        return (
            f"AggregationDecision(outcome={self.outcome!r}, "
            f"drop={self.columns_to_drop}, keep={self.columns_to_keep})"
        )


# ---------------------------------------------------------------------------
# Decision Engine
# ---------------------------------------------------------------------------


class DecisionEngine:
    """Convert a list of candidates into actionable decisions.

    Args:
        config_path: Path to ``aggregate_rules.yaml``. Defaults to the
            bundled config.

    Example::

        engine = DecisionEngine()
        decisions = engine.decide(candidates, strict_mode=True)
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

    def decide(
        self,
        candidates: list[AggregationCandidate],
        strict_mode: bool | None = None,
    ) -> list[AggregationDecision]:
        """Produce one :class:`AggregationDecision` per candidate.

        Args:
            candidates: Output of :meth:`AggregationDetector.detect`.
            strict_mode: If ``True``, Rule-1 candidates produce outcome
                ``"error"``. Overrides the YAML ``strict_mode`` setting.
                If ``None``, the YAML value is used.

        Returns:
            List of :class:`AggregationDecision` objects, one per candidate.
        """
        if strict_mode is None:
            strict_mode = bool(self._config.get("strict_mode", True))

        decisions: list[AggregationDecision] = []

        for candidate in candidates:
            decision = self._decide_one(candidate, strict_mode=strict_mode)
            decisions.append(decision)
            logger.info(
                "DecisionEngine: [%s] %s → outcome=%s | drop=%s | keep=%s",
                candidate.rule,
                candidate.columns_involved,
                decision.outcome,
                decision.columns_to_drop,
                decision.columns_to_keep,
            )

        return decisions

    # ------------------------------------------------------------------
    # Per-rule decision logic
    # ------------------------------------------------------------------

    def _decide_one(
        self,
        candidate: AggregationCandidate,
        strict_mode: bool,
    ) -> AggregationDecision:
        """Route to the appropriate rule handler.

        Args:
            candidate: The candidate to decide on.
            strict_mode: Whether strict mode is active.

        Returns:
            :class:`AggregationDecision`.
        """
        dispatch = {
            "aggregate_component": self._decide_aggregate_component,
            "same_target": self._decide_same_target,
            "duplicate": self._decide_duplicate,
            "subset": self._decide_subset,
        }
        handler = dispatch.get(candidate.rule)
        if handler is None:
            # Unknown rule — safe fallback: review
            return AggregationDecision(
                candidate=candidate,
                outcome="review",
                columns_to_drop=[],
                columns_to_keep=candidate.columns_involved,
                reason=f"Unknown rule '{candidate.rule}' — flagged for review.",
            )
        return handler(candidate, strict_mode)

    def _decide_aggregate_component(
        self,
        candidate: AggregationCandidate,
        strict_mode: bool,
    ) -> AggregationDecision:
        """Rule 1 — Aggregate vs Component.

        Outcome:
        * ``"error"`` in strict mode (raises at execution time).
        * ``"drop"`` in non-strict mode, following ``default_action``.

        The ``default_action`` comes from the YAML config:
        * ``"keep_aggregate"`` → drop components, keep aggregate.
        * ``"keep_components"`` → drop aggregate, keep components.
        """
        details = candidate.details
        aggregate_col: str = details["aggregate"]
        components: list[str] = details["components_present"]
        default_action: str = details.get("default_action", "keep_aggregate")

        if strict_mode:
            return AggregationDecision(
                candidate=candidate,
                outcome="error",
                columns_to_drop=[],
                columns_to_keep=candidate.columns_involved,
                reason=(
                    f"[STRICT] Aggregate '{aggregate_col}' coexists with "
                    f"components {components}. "
                    "Will raise AggregationError on execution."
                ),
            )

        # Non-strict: auto-resolve via default_action
        if default_action == "keep_components":
            drop = [aggregate_col]
            keep = components
            reason = (
                f"Rule 1 (non-strict): keeping components {keep}; "
                f"dropping aggregate '{aggregate_col}' "
                f"(default_action=keep_components)."
            )
        else:  # keep_aggregate (default)
            drop = components
            keep = [aggregate_col]
            reason = (
                f"Rule 1 (non-strict): keeping aggregate '{aggregate_col}'; "
                f"dropping components {drop} "
                f"(default_action=keep_aggregate)."
            )

        return AggregationDecision(
            candidate=candidate,
            outcome="drop",
            columns_to_drop=drop,
            columns_to_keep=keep,
            reason=reason,
        )

    @staticmethod
    def _decide_same_target(
        candidate: AggregationCandidate,
        strict_mode: bool,  # noqa: ARG004
    ) -> AggregationDecision:
        """Rule 2 — Same Target Field.

        Always produces ``"review"`` — cannot auto-resolve without domain
        knowledge about which CSV column is the authoritative source.
        """
        schema_field = candidate.details.get("schema_field", "unknown")
        cols = candidate.columns_involved
        return AggregationDecision(
            candidate=candidate,
            outcome="review",
            columns_to_drop=[],
            columns_to_keep=cols,
            reason=(
                f"Rule 2: columns {cols} all map to schema field "
                f"'{schema_field}'. Manual review required to select the "
                "authoritative source."
            ),
        )

    @staticmethod
    def _decide_duplicate(
        candidate: AggregationCandidate,
        strict_mode: bool,  # noqa: ARG004
    ) -> AggregationDecision:
        """Rule 3 — True Duplicate.

        Drops the second column (by list order), keeps the first.
        Correlation value is recorded in the reason.
        """
        col_a, col_b = candidate.columns_involved[0], candidate.columns_involved[1]
        corr = candidate.details.get("correlation", "N/A")
        return AggregationDecision(
            candidate=candidate,
            outcome="drop",
            columns_to_drop=[col_b],
            columns_to_keep=[col_a],
            reason=(
                f"Rule 3: '{col_b}' is a true duplicate of '{col_a}' "
                f"(correlation={corr}). Dropping '{col_b}', keeping '{col_a}'."
            ),
        )

    @staticmethod
    def _decide_subset(
        candidate: AggregationCandidate,
        strict_mode: bool,  # noqa: ARG004
    ) -> AggregationDecision:
        """Rule 4 — Subset/Superset.

        Recommends keeping the superset and flagging the subset, but does NOT
        auto-drop (outcome = ``"review"``). MMM practitioners may legitimately
        need both.
        """
        subset_col = candidate.details.get("subset_col", candidate.columns_involved[0])
        superset_col = candidate.details.get("superset_col", candidate.columns_involved[1])
        corr = candidate.details.get("correlation", "N/A")
        return AggregationDecision(
            candidate=candidate,
            outcome="review",
            columns_to_drop=[],
            columns_to_keep=[subset_col, superset_col],
            reason=(
                f"Rule 4: '{subset_col}' appears to be a subset of "
                f"'{superset_col}' (correlation={corr}). "
                "Consider keeping only the superset to avoid partial overlap. "
                "Flagged for review."
            ),
        )

    # ------------------------------------------------------------------
    # Config loader
    # ------------------------------------------------------------------

    def _load_config(self) -> dict:
        """Load the YAML config.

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
        return config or {}
