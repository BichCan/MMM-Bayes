"""Exceptions for organisation metadata injection."""

from __future__ import annotations


class MetadataError(Exception):
    """Base exception for metadata injection errors."""

    pass


class OrganisationNotFoundError(MetadataError):
    """Raised when organisation_id does not exist in the database."""

    def __init__(self, organisation_id: int, available_ids: list[int] | None = None):
        self.organisation_id = organisation_id
        self.available_ids = sorted(available_ids) if available_ids else []

        if not self.available_ids:
            msg = (
                f"Organisation {organisation_id} not found in database. "
                "Database has no organisations yet. "
                "Run 'python -m src.database.setup_database --seed' to create demo data."
            )
        else:
            first_10 = self.available_ids[:10]
            msg = (
                f"Organisation {organisation_id} not found in database. "
                f"Available IDs (first 10): {first_10}"
            )

        super().__init__(msg)


class MetadataInjectionError(MetadataError):
    """Raised when metadata injection fails for an unexpected reason."""

    pass
