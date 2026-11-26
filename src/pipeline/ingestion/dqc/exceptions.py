"""DQC exceptions module."""

from __future__ import annotations


class DQCError(Exception):
    """Base exception for DQC errors."""


class CheckerError(DQCError):
    """Raised when a specific checker fails."""

    def __init__(self, checker_name: str, reason: str) -> None:
        self.checker_name = checker_name
        self.reason = reason
        super().__init__(f"Checker '{checker_name}' failed: {reason}")
