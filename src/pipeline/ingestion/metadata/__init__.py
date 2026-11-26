"""Metadata injection module for ingestion pipeline."""

from __future__ import annotations

from .exceptions import (
    MetadataError,
    MetadataInjectionError,
    OrganisationNotFoundError,
)
from .metadata_injector import InjectedMetadata, MetadataInjector

__all__ = [
    "MetadataInjector",
    "InjectedMetadata",
    "MetadataError",
    "OrganisationNotFoundError",
    "MetadataInjectionError",
]
