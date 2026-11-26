"""Feature engineering types and dataclasses."""

from __future__ import annotations

from dataclasses import dataclass, field
import pandas as pd


@dataclass
class FeatureEngineeringResult:
    """Result of feature engineering pipeline."""

    df: pd.DataFrame
    features_added: list[str] = field(default_factory=list)
    features_skipped: list[str] = field(default_factory=list)
    duration_seconds: float = 0.0
    warnings: list[str] = field(default_factory=list)
    time_origins: dict[str, dict] = field(default_factory=dict)  # per series: start date and step used

    def summary(self) -> str:
        """Human-readable summary of feature engineering results."""
        lines: list[str] = [
            "=" * 70,
            "FEATURE ENGINEERING SUMMARY",
            "=" * 70,
            f"Duration: {self.duration_seconds:.3f}s",
            "",
            f"Features Added ({len(self.features_added)}):",
        ]
        if self.features_added:
            for feat in self.features_added:
                lines.append(f"  • {feat}")
        else:
            lines.append("  (none)")

        lines.append("")
        lines.append(f"Features Skipped ({len(self.features_skipped)}):")
        if self.features_skipped:
            for feat in self.features_skipped:
                lines.append(f"  • {feat}")
        else:
            lines.append("  (none)")

        lines.append("")
        lines.append(f"Warnings ({len(self.warnings)}):")
        if self.warnings:
            for warn in self.warnings:
                lines.append(f"  • {warn}")
        else:
            lines.append("  (none)")

        lines.append("=" * 70)
        return "\n".join(lines)
