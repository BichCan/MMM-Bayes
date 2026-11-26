"""DQC types and dataclasses."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal, Optional

DQCSeverity = Literal["critical", "warning", "info"]


@dataclass
class DQCIssue:
    """Represents a single data quality issue discovered during checks."""

    severity: DQCSeverity
    category: str  # "completeness" | "consistency" | "distribution"
    field: Optional[str]
    message: str
    details: dict[str, Any] = field(default_factory=dict)
    recommendation: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        """Convert issue to JSON-serializable dictionary."""
        return {
            "severity": self.severity,
            "category": self.category,
            "field": self.field,
            "message": self.message,
            "details": self.details,
            "recommendation": self.recommendation,
        }


@dataclass
class DQCSectionResult:
    """Result of an individual DQC checker section."""

    category: str  # "completeness" | "consistency" | "distribution"
    score: float  # 0.0 to 100.0
    issues: list[DQCIssue] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)
    duration_seconds: float = 0.0

    @property
    def critical_issues(self) -> list[DQCIssue]:
        """Filter critical issues."""
        return [i for i in self.issues if i.severity == "critical"]

    @property
    def warnings(self) -> list[DQCIssue]:
        """Filter warning issues."""
        return [i for i in self.issues if i.severity == "warning"]

    @property
    def info(self) -> list[DQCIssue]:
        """Filter info issues."""
        return [i for i in self.issues if i.severity == "info"]

    def to_dict(self) -> dict[str, Any]:
        """Convert section result to JSON-serializable dictionary."""
        return {
            "category": self.category,
            "score": round(self.score, 2),
            "issues": [i.to_dict() for i in self.issues],
            "metrics": self.metrics,
            "duration_seconds": round(self.duration_seconds, 4),
        }


@dataclass
class DQCReport:
    """Aggregated Data Quality Control report."""

    overall_score: float  # 0.0 to 100.0
    sections: dict[str, DQCSectionResult]
    n_rows: int = 0
    n_columns: int = 0
    analyzed_at: Optional[str] = None

    @property
    def critical_issues(self) -> list[DQCIssue]:
        """All critical issues aggregated across sections."""
        issues: list[DQCIssue] = []
        for sec in self.sections.values():
            issues.extend(sec.critical_issues)
        return issues

    @property
    def warnings(self) -> list[DQCIssue]:
        """All warning issues aggregated across sections."""
        issues: list[DQCIssue] = []
        for sec in self.sections.values():
            issues.extend(sec.warnings)
        return issues

    @property
    def info(self) -> list[DQCIssue]:
        """All info issues aggregated across sections."""
        issues: list[DQCIssue] = []
        for sec in self.sections.values():
            issues.extend(sec.info)
        return issues

    def passed(self, min_score: float = 70.0) -> bool:
        """Evaluate if the report satisfies quality thresholds.

        Requires overall_score >= min_score AND zero critical issues.
        """
        return self.overall_score >= min_score and len(self.critical_issues) == 0

    @staticmethod
    def _render_score_bar(score: float, width: int = 10) -> str:
        """Render a Unicode progress bar for a 0-100 score."""
        clamped = max(0.0, min(100.0, score))
        filled_slots = int(round((clamped / 100.0) * width))
        return "█" * filled_slots + "░" * (width - filled_slots)

    @staticmethod
    def _score_rating(score: float) -> str:
        """Map score to human-readable tier rating."""
        if score >= 90.0:
            return "Excellent"
        elif score >= 70.0:
            return "Good"
        elif score >= 50.0:
            return "Fair"
        return "Poor"

    def summary(self) -> str:
        """Generate human-readable text report with score bars and recommendations."""
        lines: list[str] = [
            "=" * 70,
            "DATA QUALITY REPORT",
            "=" * 70,
            f"Analyzed : {self.analyzed_at or datetime.now().isoformat()}",
            f"Rows     : {self.n_rows}",
            f"Columns  : {self.n_columns}",
            "",
            f"OVERALL SCORE: {self.overall_score:.1f} / 100 ({self._score_rating(self.overall_score)})",
            "",
            "Section Scores:",
        ]

        for name, sec in self.sections.items():
            category_title = name.capitalize()
            bar = self._render_score_bar(sec.score)
            lines.append(f"  {category_title:<14} [{bar}] {sec.score:.1f}")

        lines.append("=" * 70)

        # Critical issues
        crits = self.critical_issues
        lines.append(f"CRITICAL ({len(crits)}):")
        if crits:
            for issue in crits:
                field_str = f"{issue.field}: " if issue.field else ""
                lines.append(f"  [{issue.category.capitalize()}] {field_str}{issue.message}")
        else:
            lines.append("  None")
        lines.append("")

        # Warnings
        warns = self.warnings
        lines.append(f"WARNINGS ({len(warns)}):")
        if warns:
            for issue in warns:
                field_str = f"{issue.field}: " if issue.field else ""
                lines.append(f"  [{issue.category.capitalize()}] {field_str}{issue.message}")
        else:
            lines.append("  None")
        lines.append("")

        # Info
        infos = self.info
        lines.append(f"INFO ({len(infos)}):")
        if infos:
            for issue in infos:
                field_str = f"{issue.field}: " if issue.field else ""
                lines.append(f"  [{issue.category.capitalize()}] {field_str}{issue.message}")
        else:
            lines.append("  None")
        lines.append("")

        # Recommendations collected across issues
        recs: list[str] = []
        for issue in self.critical_issues + self.warnings:
            if issue.recommendation and issue.recommendation not in recs:
                recs.append(issue.recommendation)

        lines.append("RECOMMENDATIONS:")
        if recs:
            for idx, rec in enumerate(recs, start=1):
                lines.append(f"  {idx}. {rec}")
        else:
            lines.append("  None — data quality satisfies all target thresholds.")

        lines.append("=" * 70)
        return "\n".join(lines)

    def to_dict(self) -> dict[str, Any]:
        """Convert report to JSON-serializable dictionary."""
        return {
            "overall_score": round(self.overall_score, 2),
            "passed": self.passed(),
            "n_rows": self.n_rows,
            "n_columns": self.n_columns,
            "analyzed_at": self.analyzed_at,
            "sections": {name: sec.to_dict() for name, sec in self.sections.items()},
            "critical_count": len(self.critical_issues),
            "warning_count": len(self.warnings),
            "info_count": len(self.info),
        }
