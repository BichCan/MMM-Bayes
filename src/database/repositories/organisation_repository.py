from __future__ import annotations

import logging
import re
from typing import Any

from unidecode import unidecode

from ..base_repository import BaseRepository
from .catalogue_repository import CatalogueRepository

logger = logging.getLogger(__name__)


def generate_slug(text: str) -> str:
    normalized = unidecode(text).lower()
    cleaned = re.sub(r"[^a-z0-9]+", "-", normalized).strip("-")
    return cleaned or "org"


class OrganisationRepository(BaseRepository):
    table_name = "organisations"
    primary_key = "organisation_id"

    def create(
        self,
        owner_user_id: int,
        name: str,
        vertical: str,
        subvertical: str,
        slug: str | None = None,
        description: str | None = None,
        logo_url: str | None = None,
        country: str = "VN",
        currency: str = "VND",
        size_category: str | None = None,
        **kwargs: Any,
    ) -> int:
        base_slug = slug or generate_slug(name)
        final_slug = base_slug
        counter = 1
        while self.get_by_slug(final_slug) is not None:
            final_slug = f"{base_slug}-{counter}"
            counter += 1
        catalogue = CatalogueRepository(self.db)
        vertical_id = catalogue.get_or_create_vertical(vertical, created_by=owner_user_id)
        subvertical_id = catalogue.get_or_create_subvertical(
            vertical_id, subvertical, created_by=owner_user_id
        )
        sql = """
            INSERT INTO organisations (
                owner_user_id, name, slug, description, logo_url,
                vertical, subvertical, vertical_id, subvertical_id,
                country, currency, size_category,
                is_active, created_at, updated_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, TRUE, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            RETURNING organisation_id;
        """
        org_id = self.db.execute_write(
            sql,
            (
                owner_user_id,
                name,
                final_slug,
                description,
                logo_url,
                vertical,
                subvertical,
                vertical_id,
                subvertical_id,
                country,
                currency,
                size_category,
            ),
        )
        logger.info("Created organisation '%s' (ID: %d)", name, org_id)
        return org_id

    def get_by_user(self, user_id: int) -> list[dict[str, Any]]:
        sql = "SELECT * FROM organisations WHERE owner_user_id = %s ORDER BY organisation_id ASC"
        rows = self.db.execute(sql, (user_id,))
        return self._rows_to_dicts(rows)

    def get_by_slug(self, slug: str) -> dict[str, Any] | None:
        sql = "SELECT * FROM organisations WHERE slug = %s"
        row = self.db.execute_one(sql, (slug,))
        return self._row_to_dict(row)

    def list_by_vertical(self, vertical: str) -> list[dict[str, Any]]:
        sql = "SELECT * FROM organisations WHERE vertical = %s ORDER BY name ASC"
        rows = self.db.execute(sql, (vertical,))
        return self._rows_to_dicts(rows)
