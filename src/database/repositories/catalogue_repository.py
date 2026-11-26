from __future__ import annotations

import logging
from typing import Any

from ..base_repository import BaseRepository
from ..exceptions import ValidationError

logger = logging.getLogger(__name__)


def _clean(name: str) -> str:
    cleaned = " ".join((name or "").split())
    if not cleaned:
        raise ValidationError("name must not be empty")
    return cleaned


class CatalogueRepository(BaseRepository):
    table_name = "verticals"
    primary_key = "vertical_id"

    def list_verticals(self) -> list[dict[str, Any]]:
        return self._rows_to_dicts(self.db.execute("SELECT * FROM verticals ORDER BY lower(name)"))

    def list_subverticals(self, vertical_id: int) -> list[dict[str, Any]]:
        sql = "SELECT * FROM subverticals WHERE vertical_id = %s ORDER BY lower(name)"
        return self._rows_to_dicts(self.db.execute(sql, (vertical_id,)))

    def get_or_create_vertical(self, name: str, created_by: int | None = None) -> int:
        cleaned = _clean(name)
        self.db.execute_write(
            """
            INSERT INTO verticals (name, created_by) VALUES (%s, %s)
            ON CONFLICT ((lower(btrim(name)))) DO NOTHING
            RETURNING vertical_id
            """,
            (cleaned, created_by),
        )
        row = self.db.execute_one(
            "SELECT vertical_id FROM verticals WHERE lower(btrim(name)) = lower(btrim(%s))",
            (cleaned,),
        )
        return row["vertical_id"]

    def get_or_create_subvertical(
        self, vertical_id: int, name: str, created_by: int | None = None
    ) -> int:
        cleaned = _clean(name)
        self.db.execute_write(
            """
            INSERT INTO subverticals (vertical_id, name, created_by) VALUES (%s, %s, %s)
            ON CONFLICT (vertical_id, (lower(btrim(name)))) DO NOTHING
            RETURNING subvertical_id
            """,
            (vertical_id, cleaned, created_by),
        )
        row = self.db.execute_one(
            """
            SELECT subvertical_id FROM subverticals
            WHERE vertical_id = %s AND lower(btrim(name)) = lower(btrim(%s))
            """,
            (vertical_id, cleaned),
        )
        return row["subvertical_id"]
