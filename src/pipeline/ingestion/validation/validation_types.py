"""Core types and dataclasses for the MMM validation module."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal, Optional

Severity = Literal["error", "warning", "info"]
Category = Literal["schema", "integrity", "business", "statistical"]


class ValidationError(Exception):
    """Raised when validation fails with errors."""
    pass


@dataclass
class ValidationIssue:
    """A single validation issue."""

    severity: Severity
    category: Category
    field: Optional[str]
    message: str
    details: dict[str, Any] = field(default_factory=dict)

    def __str__(self) -> str:
        """Format for display: [SEVERITY] [category] field: message."""
        field_str = f"'{self.field}'" if self.field else "DataFrame"
        return f"[{self.severity.upper()}] [{self.category}] {field_str}: {self.message}"


@dataclass
class ValidationResult:
    """Complete validation result containing all detected issues."""

    passed: bool
    errors: list[ValidationIssue] = field(default_factory=list)
    warnings: list[ValidationIssue] = field(default_factory=list)
    info: list[ValidationIssue] = field(default_factory=list)

    n_rows: int = 0
    n_columns: int = 0
    validated_at: Optional[str] = None
    phase: Optional[str] = None

    @property
    def total_issues(self) -> int:
        """Total count of all errors, warnings, and informational notices."""
        return len(self.errors) + len(self.warnings) + len(self.info)

    def raise_if_failed(self, message: Optional[str] = None) -> None:
        """Raise ValidationError if the result did not pass."""
        if not self.passed or self.errors:
            err_details = "\n".join(f"  • {e}" for e in self.errors)
            default_msg = (
                f"Validation failed with {len(self.errors)} error(s)"
                + (f" in phase '{self.phase}'" if self.phase else "")
                + f":\n{err_details}"
            )
            raise ValidationError(message or default_msg)

    def summary(self) -> str:
        """Return a formatted report string summarizing validation results."""
        lines = [
            "=" * 60,
            " MMM DATA VALIDATION REPORT ",
            "=" * 60,
            f"Status       : {'PASSED [OK]' if self.passed else 'FAILED [ERRORS DETECTED]'}",
            f"Phase        : {self.phase or 'unspecified'}",
            f"Validated At : {self.validated_at or datetime.now().isoformat()}",
            f"Dimensions   : {self.n_rows} rows × {self.n_columns} columns",
            f"Issues Total : {self.total_issues} (Errors: {len(self.errors)}, Warnings: {len(self.warnings)}, Info: {len(self.info)})",
            "-" * 60,
        ]

        if self.errors:
            lines.append("ERRORS:")
            for err in self.errors:
                lines.append(f"  [x] {err}")
            lines.append("-" * 60)

        if self.warnings:
            lines.append("WARNINGS:")
            for warn in self.warnings:
                lines.append(f"  [!] {warn}")
            lines.append("-" * 60)

        if self.info:
            lines.append("INFORMATIONAL:")
            for inf in self.info:
                lines.append(f"  [i] {inf}")
            lines.append("-" * 60)

        if not self.total_issues:
            lines.append("No issues found! All checks passed successfully.")
            lines.append("-" * 60)

        lines.append("=" * 60)
        return "\n".join(lines)
