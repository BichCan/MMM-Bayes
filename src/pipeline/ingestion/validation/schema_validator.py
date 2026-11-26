"""SchemaValidator module for validating structure, types, and schema compliance."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

import pandas as pd

from .validation_types import ValidationIssue

if TYPE_CHECKING:
    from ..schemas_mmm.schema_loader import SchemaLoader

logger = logging.getLogger(__name__)


class SchemaValidator:
    """Validates DataFrame against MMM schema definitions."""

    def __init__(self, schema_loader: SchemaLoader) -> None:
        """Initialise SchemaValidator with SchemaLoader."""
        self.schema_loader = schema_loader
        self.schema = schema_loader.schema

    def validate(self, df: pd.DataFrame, phase: str = "full") -> list[ValidationIssue]:
        """Validate schema compliance.

        Args:
            df: DataFrame to validate (read-only).
            phase: ``'partial'`` (pre-metadata injection) or ``'full'``
                (post-metadata injection). In ``'full'`` phase, fields
                marked ``required_after_metadata: true`` in schema.yaml
                are also checked for presence.

        Returns:
            List of ValidationIssue objects.
        """
        issues: list[ValidationIssue] = []
        issues.extend(self._check_required_fields(df, phase=phase))
        issues.extend(self._check_unknown_columns(df))
        issues.extend(self._check_types(df))
        return issues

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _check_required_fields(
        self,
        df: pd.DataFrame,
        phase: str = "full",
    ) -> list[ValidationIssue]:
        """Check required field presence, respecting phase.

        Args:
            df: DataFrame to check.
            phase: ``'partial'`` or ``'full'``.

        Returns:
            List of ValidationIssue objects.
        """
        issues: list[ValidationIssue] = []

        # Standard required fields (from CSV)
        required = self.schema_loader.get_required_fields()
        missing: list[str] = []
        missing_db_fields: list[str] = []

        for field_name in required:
            if field_name not in df.columns:
                field_meta = self.schema_loader.get_field(field_name) or {}
                if field_meta.get("source") == "database" and phase == "partial":
                    missing_db_fields.append(field_name)
                else:
                    missing.append(field_name)

        if missing:
            issues.append(
                ValidationIssue(
                    severity="error",
                    category="schema",
                    field=None,
                    message=f"Missing required fields: {missing}",
                    details={"missing_fields": missing, "phase": phase},
                )
            )

        if missing_db_fields:
            issues.append(
                ValidationIssue(
                    severity="info",
                    category="schema",
                    field=None,
                    message=(
                        f"Database-sourced required fields absent before metadata "
                        f"injection: {missing_db_fields}"
                    ),
                    details={"missing_db_fields": missing_db_fields, "phase": phase},
                )
            )

        # DB-sourced fields that MUST exist after metadata injection
        if phase == "full":
            required_meta = self.schema_loader.get_required_after_metadata()
            missing_meta = [f for f in required_meta if f not in df.columns]
            if missing_meta:
                issues.append(
                    ValidationIssue(
                        severity="error",
                        category="schema",
                        field=None,
                        message=(
                            f"Missing DB-sourced fields after metadata injection: "
                            f"{missing_meta}. Did metadata injection run? "
                            f"Pass organisation_id to IngestionPipeline.run()."
                        ),
                        details={
                            "missing_metadata_fields": missing_meta,
                            "phase": phase,
                        },
                    )
                )

        return issues

    def _check_unknown_columns(self, df: pd.DataFrame) -> list[ValidationIssue]:
        """Warn about columns present in the DataFrame but not in schema.

        Args:
            df: DataFrame to check.

        Returns:
            List of ValidationIssue objects.
        """
        issues: list[ValidationIssue] = []
        known_fields = set(self.schema_loader.get_all_fields())
        # Include computed derived fields as recognized schema columns
        known_fields.update(self.schema_loader.get_derived_fields().keys())
        unknown = [c for c in df.columns if c not in known_fields]
        if unknown:
            issues.append(
                ValidationIssue(
                    severity="warning",
                    category="schema",
                    field=None,
                    message=f"Unknown columns not in schema: {unknown}",
                    details={"unknown_columns": unknown},
                )
            )
        return issues

    def _check_types(self, df: pd.DataFrame) -> list[ValidationIssue]:
        """Check column dtypes against schema-declared types.

        Args:
            df: DataFrame to check.

        Returns:
            List of ValidationIssue objects.
        """
        issues: list[ValidationIssue] = []
        for col in df.columns:
            if col not in self.schema.get("fields", {}):
                continue
            field_info = self.schema["fields"][col]
            if not field_info:
                continue
            expected_type = field_info.get("type", "").lower()
            actual_dtype = str(df[col].dtype)

            if not self._dtype_matches(expected_type, df[col]):
                issues.append(
                    ValidationIssue(
                        severity="error",
                        category="schema",
                        field=col,
                        message=f"Expected type '{expected_type}', got '{actual_dtype}'",
                        details={"expected": expected_type, "actual": actual_dtype},
                    )
                )
        return issues

    def _dtype_matches(self, expected_type: str, series: pd.Series) -> bool:
        """Check if series dtype satisfies schema expected type."""
        dtype_str = str(series.dtype)

        if expected_type == "date":
            return pd.api.types.is_datetime64_any_dtype(series) or dtype_str.startswith("datetime64")

        elif expected_type in ("float", "decimal", "numeric"):
            return pd.api.types.is_float_dtype(series) or dtype_str in ("float64", "float32")

        elif expected_type in ("integer", "int"):
            return pd.api.types.is_integer_dtype(series) or dtype_str in ("Int64", "int64", "Int32", "int32")

        elif expected_type in ("boolean", "bool"):
            return (
                pd.api.types.is_bool_dtype(series)
                or dtype_str in ("boolean", "bool", "Int64", "int64")
            )

        elif expected_type == "string":
            return pd.api.types.is_string_dtype(series) or dtype_str in ("string", "object")

        elif expected_type == "category":
            return isinstance(series.dtype, pd.CategoricalDtype) or dtype_str in ("category", "object")

        return True
