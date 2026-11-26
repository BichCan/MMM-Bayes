from __future__ import annotations

import json
from typing import Any

from ..base_repository import BaseRepository

PRIOR_FIELDS = ("name", "category_id", "target", "distribution", "params", "scope", "industry", "channel", "source", "status", "description")
PRIOR_SELECT = """
    SELECT p.prior_id AS id, p.code, p.name, p.category_id, c.code AS category_code, c.name AS category_name,
           p.target, p.distribution, p.params, p.scope, p.industry, p.channel, p.source, p.status, p.description, p.meta,
           cu.email AS created_by, uu.email AS updated_by, p.created_at, p.updated_at
    FROM priors p
    JOIN prior_categories c ON c.category_id = p.category_id
    LEFT JOIN users cu ON cu.user_id = p.created_by
    LEFT JOIN users uu ON uu.user_id = p.updated_by
"""
FILTERS = {"category_id": "p.category_id = %s", "status": "p.status = %s", "source": "p.source = %s", "scope": "p.scope = %s"}


class PriorCategoryRepository(BaseRepository):
    table_name = "prior_categories"
    primary_key = "category_id"

    def list_with_counts(self) -> list[dict[str, Any]]:
        rows = self.db.execute(
            """
            SELECT c.category_id AS id, c.code, c.name, c.description,
                   (SELECT COUNT(*) FROM priors p WHERE p.category_id = c.category_id) AS prior_count
            FROM prior_categories c ORDER BY c.category_id
            """
        )
        return self._rows_to_dicts(rows)

    def find(self, category_id: int) -> dict[str, Any] | None:
        return next((c for c in self.list_with_counts() if c["id"] == category_id), None)

    def find_by_code(self, code: str) -> dict[str, Any] | None:
        return self._row_to_dict(self.db.execute_one("SELECT category_id AS id, code, name FROM prior_categories WHERE code = %s", (code,)))

    def create(self, code: str, name: str, description: str | None) -> int:
        return self.db.execute_write(
            "INSERT INTO prior_categories (code, name, description) VALUES (%s, %s, %s) RETURNING category_id",
            (code, name, description),
        )

    def update(self, category_id: int, name: str, description: str | None) -> None:
        self.db.execute_write(
            "UPDATE prior_categories SET name = %s, description = %s, updated_at = CURRENT_TIMESTAMP WHERE category_id = %s",
            (name, description, category_id),
        )


class PriorRepository(BaseRepository):
    table_name = "priors"
    primary_key = "prior_id"

    def search(self, q: str | None, filters: dict[str, Any], limit: int, offset: int) -> tuple[list[dict[str, Any]], int]:
        where, params = ["TRUE"], []
        if q:
            where.append("(p.code ILIKE %s OR p.name ILIKE %s OR p.target ILIKE %s OR p.industry ILIKE %s OR p.channel ILIKE %s)")
            params += [f"%{q}%"] * 5
        for key, value in filters.items():
            if value is not None:
                where.append(FILTERS[key])
                params.append(value)
        clause = " AND ".join(where)
        total = self.db.execute_one(f"SELECT COUNT(*) AS n FROM priors p WHERE {clause}", tuple(params))
        rows = self.db.execute(f"{PRIOR_SELECT} WHERE {clause} ORDER BY c.category_id, p.code LIMIT %s OFFSET %s", (*params, limit, offset))
        return self._rows_to_dicts(rows), int(total["n"])

    def find(self, prior_id: int) -> dict[str, Any] | None:
        return self._row_to_dict(self.db.execute_one(f"{PRIOR_SELECT} WHERE p.prior_id = %s", (prior_id,)))

    def find_many(self, prior_ids: list[int]) -> dict[int, dict[str, Any]]:
        if not prior_ids:
            return {}
        rows = self.db.execute(f"{PRIOR_SELECT} WHERE p.prior_id = ANY(%s)", (list(prior_ids),))
        return {r["id"]: dict(r) for r in rows}

    def find_by_code(self, code: str) -> dict[str, Any] | None:
        return self._row_to_dict(self.db.execute_one(f"{PRIOR_SELECT} WHERE p.code = %s", (code,)))

    def create(self, code: str, fields: dict[str, Any], user_id: int | None, meta: dict[str, Any] | None = None) -> int:
        return self.db.execute_write(
            """
            INSERT INTO priors (code, name, category_id, target, distribution, params, scope, industry, channel, source, status,
                                description, meta, created_by, updated_by)
            VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s) RETURNING prior_id
            """,
            (code, *_values(fields), json.dumps(meta or {}), user_id, user_id),
        )

    def update(self, prior_id: int, fields: dict[str, Any], user_id: int | None, meta: dict[str, Any] | None = None) -> None:
        self.db.execute_write(
            """
            UPDATE priors SET name = %s, category_id = %s, target = %s, distribution = %s, params = %s::jsonb, scope = %s,
                industry = %s, channel = %s, source = %s, status = %s, description = %s,
                meta = COALESCE(%s::jsonb, meta), updated_by = %s, updated_at = CURRENT_TIMESTAMP
            WHERE prior_id = %s
            """,
            (*_values(fields), None if meta is None else json.dumps(meta), user_id, prior_id),
        )

    def active_default_roi(self) -> dict[str, Any] | None:
        return self._row_to_dict(self.db.execute_one(
            """
            SELECT prior_id AS id, code, params, meta FROM priors
            WHERE target = 'roi' AND scope = 'global' AND status = 'active' AND distribution = 'LogNormal'
            ORDER BY (source = 'default') DESC, updated_at DESC, prior_id DESC LIMIT 1
            """
        ))

    def active_learned_roi(self) -> list[dict[str, Any]]:
        rows = self.db.execute(
            """
            SELECT prior_id AS id, code, industry, channel, params, meta FROM priors
            WHERE target = 'roi' AND scope = 'industry_channel' AND status = 'active' AND distribution = 'LogNormal'
            ORDER BY industry, channel, updated_at DESC, prior_id DESC
            """
        )
        return self._rows_to_dicts(rows)


def _values(fields: dict[str, Any]) -> tuple[Any, ...]:
    return tuple(json.dumps(fields[k]) if k == "params" else fields.get(k) for k in PRIOR_FIELDS)
