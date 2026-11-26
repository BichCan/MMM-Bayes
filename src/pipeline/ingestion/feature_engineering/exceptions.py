"""Exceptions for feature engineering module."""

from __future__ import annotations


class FeatureEngineeringError(Exception):
    """Base exception for feature engineering errors."""


class MissingDateColumnError(FeatureEngineeringError):
    """Raised when 'date' column is absent and features require it."""
