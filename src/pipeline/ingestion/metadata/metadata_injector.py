"""Inject organisation metadata from database into DataFrame."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import pandas as pd

try:
    from src.database.connection import DatabaseConnection, get_db
    from src.database.repositories.organisation_repository import OrganisationRepository
except ImportError:
    from database.connection import DatabaseConnection, get_db
    from database.repositories.organisation_repository import OrganisationRepository

from .exceptions import MetadataInjectionError, OrganisationNotFoundError

logger = logging.getLogger(__name__)


@dataclass
class InjectedMetadata:
    """Metadata fields injected into the time-series DataFrame."""

    organisation_id: int
    vertical: str
    subvertical: str
    currency: str
    country: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Convert metadata to dictionary."""
        return {
            "organisation_id": self.organisation_id,
            "vertical": self.vertical,
            "subvertical": self.subvertical,
            "currency": self.currency,
            "country": self.country,
        }


class MetadataInjector:
    """Inject organisation metadata from SQLite database into DataFrame."""

    # Fields to inject into the DataFrame
    INJECT_FIELDS = ["organisation_id", "vertical", "subvertical", "currency"]

    def __init__(
        self,
        db: DatabaseConnection | None = None,
        organisation_repo: OrganisationRepository | None = None,
    ) -> None:
        """Initialise MetadataInjector with database connection and repository.

        Args:
            db: DatabaseConnection instance. If None, uses default connection.
            organisation_repo: Optional OrganisationRepository for mocking/testing.
        """
        self.db = db or get_db()
        self.org_repo = organisation_repo or OrganisationRepository(self.db)

    def inject(
        self,
        df: pd.DataFrame,
        organisation_id: int,
    ) -> tuple[pd.DataFrame, InjectedMetadata]:
        """Inject organisation metadata into DataFrame.

        Adds 4 columns (broadcast with the same value for all rows):
            - organisation_id
            - vertical
            - subvertical
            - currency

        If these columns already exist in df, they are overwritten with DB values
        because the database is the authoritative source of truth.

        Args:
            df: DataFrame to inject metadata into (read-only, not modified in-place).
            organisation_id: ID of the organisation in the database.

        Returns:
            Tuple of (df_with_metadata, injected_metadata).

        Raises:
            OrganisationNotFoundError: If organisation_id does not exist in DB.
            MetadataInjectionError: If query fails or required fields are missing.
        """
        logger.info("Fetching metadata for organisation %d", organisation_id)
        org = self._fetch_organisation(organisation_id)
        self._validate_metadata(org)

        metadata = InjectedMetadata(
            organisation_id=int(org["organisation_id"]),
            vertical=str(org["vertical"]),
            subvertical=str(org["subvertical"]),
            currency=str(org.get("currency", "VND")),
            country=org.get("country"),
        )

        df_out = self.inject_from_metadata(df, metadata)

        org_name = org.get("name", "Unknown")
        n_rows, _ = df_out.shape
        logger.info(
            "Injected %s / %s for org '%s' into %d rows (%d metadata columns)",
            metadata.vertical,
            metadata.subvertical,
            org_name,
            n_rows,
            len(self.INJECT_FIELDS),
        )
        return df_out, metadata

    def inject_from_metadata(
        self,
        df: pd.DataFrame,
        metadata: InjectedMetadata,
    ) -> pd.DataFrame:
        """Inject pre-fetched metadata into DataFrame without database queries.

        Types are cast to match schema.yaml:
        - organisation_id → string
        - vertical, subvertical → category
        - currency → string

        Args:
            df: Source DataFrame (not modified in-place).
            metadata: Pre-fetched InjectedMetadata object.

        Returns:
            New DataFrame with metadata columns added/overwritten and cast.
        """
        df_out = df.copy()

        values_to_inject = {
            "organisation_id": str(metadata.organisation_id),
            "vertical": metadata.vertical,
            "subvertical": metadata.subvertical,
            "currency": metadata.currency,
        }

        # 1. Overwrite existing columns
        for col, val in values_to_inject.items():
            if col in df_out.columns:
                df_out[col] = val

        # 2. Append new columns
        for col, val in values_to_inject.items():
            if col not in df_out.columns:
                df_out[col] = val

        # 3. Cast to schema types (pandas nullable types)
        if "organisation_id" in df_out.columns:
            df_out["organisation_id"] = df_out["organisation_id"].astype("string")

        for col in ["vertical", "subvertical"]:
            if col in df_out.columns:
                df_out[col] = df_out[col].astype("category")

        if "currency" in df_out.columns:
            df_out["currency"] = df_out["currency"].astype("string")

        return df_out

    
    def list_available_organisations(self) -> list[dict[str, Any]]:
        """List all active organisations in the database.

        Useful for debugging, validation, and CLI tools.

        Returns:
            List of dicts with keys: organisation_id, name, vertical, subvertical.
        """
        try:
            with self.db.cursor() as cur:
                cur.execute(
                    """
                    SELECT organisation_id, name, vertical, subvertical
                    FROM organisations
                    WHERE is_active = TRUE
                    ORDER BY organisation_id ASC
                    """
                )
                return [dict(row) for row in cur.fetchall()]
        except Exception as exc:
            logger.error("Failed to list organisations: %s", exc)
            raise MetadataInjectionError(f"Database query failed: {exc}") from exc

    def _fetch_organisation(self, organisation_id: int) -> dict[str, Any]:
        """Query organisation from DB by ID, raising OrganisationNotFoundError if not found."""
        try:
            org = self.org_repo.get_by_id(organisation_id)
        except Exception as exc:
            logger.error(
                "Error querying organisation %d: %s", organisation_id, exc
            )
            raise MetadataInjectionError(
                f"Failed to fetch organisation {organisation_id} from database: {exc}"
            ) from exc

        if not org:
            # Query all available IDs to provide informative error message
            available_ids = self._get_all_organisation_ids()
            raise OrganisationNotFoundError(organisation_id, available_ids)

        return org

    def _get_all_organisation_ids(self) -> list[int]:
        """Fetch list of all active organisation IDs ordered ascending."""
        try:
            with self.db.cursor() as cur:
                cur.execute("SELECT organisation_id FROM organisations ORDER BY organisation_id ASC")
                rows = cur.fetchall()
                return [r["organisation_id"] if isinstance(r, dict) else r[0] for r in rows]
        except Exception as exc:
            logger.warning("Could not fetch available organisation IDs: %s", exc)
            return []

    def _validate_metadata(self, org: dict[str, Any]) -> None:
        """Ensure required organisation metadata fields are non-empty."""
        required = ["organisation_id", "vertical", "subvertical", "currency"]
        missing = [f for f in required if not org.get(f)]
        if missing:
            err = (
                f"Organisation {org.get('organisation_id')} is missing required metadata "
                f"fields in database: {missing}"
            )
            logger.error(err)
            raise MetadataInjectionError(err)
