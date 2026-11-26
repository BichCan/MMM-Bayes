"""Exceptions for the normalization module."""

from __future__ import annotations


class NormalizationError(Exception):
    """Base exception for all normalization errors."""
    pass


class TypeCastError(NormalizationError):
    """Raised when type casting fails for more than the allowed failure threshold."""

    def __init__(
        self,
        column: str,
        target_type: str,
        n_failed: int,
        total_rows: int,
        pct_failed: float,
        message: str | None = None,
    ) -> None:
        self.column = column
        self.target_type = target_type
        self.n_failed = n_failed
        self.total_rows = total_rows
        self.pct_failed = pct_failed

        if message is None:
            message = (
                f"Column '{column}' failed casting to '{target_type}': "
                f"{n_failed}/{total_rows} values failed ({pct_failed:.1%}), "
                f"exceeding the 20% tolerance threshold."
            )
        super().__init__(message)
