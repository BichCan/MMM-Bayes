"""AggregationReport — render a human-readable report of the aggregation pass.

The report is structured into three severity sections:

* **ERROR** — double-counting risk (Rule 1), requires immediate resolution.
* **WARNING** — potential issues (Rules 2 & 3), should be reviewed.
* **INFO** — informational signals (Rule 4), no immediate action needed.

Each section lists the candidate, the decision taken, columns dropped/kept,
and the reason.
"""

from __future__ import annotations

import textwrap
from dataclasses import dataclass

from .aggregation_detector import AggregationCandidate
from .aggregation_executor import ExecutionResult
from .decision_engine import AggregationDecision


# ---------------------------------------------------------------------------
# Report class
# ---------------------------------------------------------------------------


@dataclass
class AggregationReport:
    """Build and hold a human-readable aggregation report.

    Args:
        candidates: List of :class:`AggregationCandidate` from the detector.
        decisions: List of :class:`AggregationDecision` from the engine
            (must align 1-to-1 with ``candidates``).
        result: :class:`ExecutionResult` from the executor.

    Example::

        report = AggregationReport(candidates, decisions, result)
        print(report.build())
        report.save("aggregation_report.txt")
    """

    candidates: list[AggregationCandidate]
    decisions: list[AggregationDecision]
    result: ExecutionResult

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def build(self) -> str:
        """Render the full report as a formatted string.

        Returns:
            Multi-line string suitable for printing or writing to a file.
        """
        lines: list[str] = []

        lines.append("=" * 70)
        lines.append("  MMM AGGREGATION PIPELINE — REPORT")
        lines.append("=" * 70)
        lines.append("")

        # ── Summary ──────────────────────────────────────────────────────
        n_error = sum(1 for c in self.candidates if c.severity == "error")
        n_warning = sum(1 for c in self.candidates if c.severity == "warning")
        n_info = sum(1 for c in self.candidates if c.severity == "info")

        lines.append("SUMMARY")
        lines.append("-" * 40)
        lines.append(f"  Candidates detected : {len(self.candidates)}")
        lines.append(f"  ├─ ERROR   (Rule 1) : {n_error}")
        lines.append(f"  ├─ WARNING (Rules 2,3): {n_warning}")
        lines.append(f"  └─ INFO    (Rule 4) : {n_info}")
        lines.append("")
        lines.append(f"  Columns dropped     : {self.result.columns_dropped or 'none'}")
        lines.append(f"  Columns reviewed    : {self.result.columns_reviewed or 'none'}")
        lines.append(f"  Errors collected    : {len(self.result.errors_raised)}")
        lines.append(f"  Dry-run mode        : {self.result.dry_run}")
        lines.append("")

        # ── Per-severity sections ─────────────────────────────────────────
        for severity, label, rule_label in [
            ("error",   "ERROR   — Double-Counting Risk (Rule 1)",    "aggregate_component"),
            ("warning", "WARNING — Potential Issues (Rules 2 & 3)",   None),
            ("info",    "INFO    — Informational Signals (Rule 4)",    "subset"),
        ]:
            section_items = [
                (c, d)
                for c, d in zip(self.candidates, self.decisions)
                if c.severity == severity
            ]
            if not section_items:
                continue

            lines.append(f"{'─' * 70}")
            lines.append(f"  {label}")
            lines.append(f"{'─' * 70}")
            lines.append("")

            for idx, (candidate, decision) in enumerate(section_items, 1):
                lines.append(f"  [{idx}] Rule: {candidate.rule.upper()}")
                lines.append(f"      Columns involved : {candidate.columns_involved}")
                lines.append(f"      Outcome          : {decision.outcome.upper()}")
                if decision.columns_to_drop:
                    lines.append(f"      Columns to DROP  : {decision.columns_to_drop}")
                if decision.columns_to_keep:
                    lines.append(f"      Columns to KEEP  : {decision.columns_to_keep}")
                reason_wrapped = textwrap.fill(
                    decision.reason, width=60, initial_indent="      Reason           : ",
                    subsequent_indent=" " * 25,
                )
                lines.append(reason_wrapped)

                # Extra details for specific rules
                if candidate.rule == "aggregate_component":
                    lines.append(
                        f"      Aggregate col    : {candidate.details.get('aggregate')}"
                    )
                    lines.append(
                        f"      Components found : {candidate.details.get('components_present')}"
                    )
                    lines.append(
                        f"      Default action   : {candidate.details.get('default_action')}"
                    )
                elif candidate.rule == "duplicate":
                    lines.append(
                        f"      Correlation      : {candidate.details.get('correlation')}"
                    )
                elif candidate.rule == "subset":
                    lines.append(
                        f"      Subset col       : {candidate.details.get('subset_col')}"
                    )
                    lines.append(
                        f"      Superset col     : {candidate.details.get('superset_col')}"
                    )
                    lines.append(
                        f"      Correlation      : {candidate.details.get('correlation')}"
                    )

                lines.append("")

        # ── Dry-run errors ────────────────────────────────────────────────
        if self.result.errors_raised:
            lines.append(f"{'─' * 70}")
            lines.append("  ERRORS COLLECTED (dry-run — NOT raised)")
            lines.append(f"{'─' * 70}")
            lines.append("")
            for err in self.result.errors_raised:
                lines.append(f"  AggregationError: {err.message}")
            lines.append("")

        # ── Actions log ───────────────────────────────────────────────────
        lines.append(f"{'─' * 70}")
        lines.append("  ACTIONS LOG")
        lines.append(f"{'─' * 70}")
        lines.append("")
        if not self.result.actions_log:
            lines.append("  (no actions logged)")
        else:
            for i, action in enumerate(self.result.actions_log, 1):
                applied_str = "APPLIED" if action["applied"] else (
                    "DRY-RUN" if action["dry_run"] else "SKIPPED"
                )
                lines.append(
                    f"  {i:02d}. [{action['severity'].upper():7s}] "
                    f"[{applied_str:7s}] "
                    f"{action['rule'].upper()} → {action['outcome'].upper()}"
                )
                lines.append(f"       dropped={action['columns_dropped']}  "
                             f"kept={action['columns_kept']}")
                if action.get("note"):
                    lines.append(f"       note: {action['note']}")
        lines.append("")
        lines.append("=" * 70)
        lines.append("  END OF REPORT")
        lines.append("=" * 70)

        return "\n".join(lines)

    def save(self, path: str) -> None:
        """Write the report to a text file.

        Args:
            path: File path to write to. Created/overwritten if it exists.
        """
        content = self.build()
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
