from __future__ import annotations

import json
from typing import Any

from ..base_repository import BaseRepository

TRANSFORM_SELECT = """
    SELECT transform_id AS id, kind, code, name, formula, description, params, is_enabled, is_default, sort_order
    FROM transform_functions
"""
SAMPLER_SELECT = """
    SELECT sampler_profile_id AS id, code, name, chains, warmup, draws, target_accept, cores, compile_mode, is_default
    FROM sampler_profiles
"""
SAMPLER_FIELDS = ("name", "chains", "warmup", "draws", "target_accept", "cores", "compile_mode", "is_default")


class TransformFunctionRepository(BaseRepository):
    table_name = "transform_functions"
    primary_key = "transform_id"

    def list_all(self) -> list[dict[str, Any]]:
        return self._rows_to_dicts(self.db.execute(f"{TRANSFORM_SELECT} ORDER BY kind, sort_order, transform_id"))

    def find(self, transform_id: int) -> dict[str, Any] | None:
        return self._row_to_dict(self.db.execute_one(f"{TRANSFORM_SELECT} WHERE transform_id = %s", (transform_id,)))

    def usage_counts(self) -> dict[tuple[str, str], int]:
        rows = self.db.execute(
            """
            SELECT 'adstock' AS kind, adstock AS code, COUNT(DISTINCT project_id) AS n FROM channel_transforms GROUP BY adstock
            UNION ALL
            SELECT 'saturation', saturation, COUNT(DISTINCT project_id) FROM channel_transforms GROUP BY saturation
            """
        )
        return {(r["kind"], r["code"]): int(r["n"]) for r in rows}

    def prior_users(self) -> dict[int, list[dict[str, str]]]:
        rows = self.db.execute(
            """
            SELECT (p->>'prior_id')::int AS prior_id, t.kind, t.code
            FROM transform_functions t, jsonb_array_elements(t.params) p
            WHERE p->>'prior_id' IS NOT NULL ORDER BY t.kind, t.sort_order
            """
        )
        out: dict[int, list[dict[str, str]]] = {}
        for r in rows:
            out.setdefault(r["prior_id"], []).append({"kind": r["kind"], "code": r["code"]})
        return out

    def create(self, kind: str, code: str, name: str, formula: str | None, description: str | None,
               params: list[dict[str, Any]], sort_order: int) -> int:
        return self.db.execute_write(
            """
            INSERT INTO transform_functions (kind, code, name, formula, description, params, is_enabled, is_default, sort_order)
            VALUES (%s, %s, %s, %s, %s, %s::jsonb, FALSE, FALSE, %s) RETURNING transform_id
            """,
            (kind, code, name, formula, description, json.dumps(params), sort_order),
        )

    def update(self, transform_id: int, kind: str, fields: dict[str, Any]) -> None:
        with self.db.transaction() as conn, conn.cursor() as cur:
            if fields["is_default"]:
                cur.execute("UPDATE transform_functions SET is_default = FALSE WHERE kind = %s AND transform_id <> %s", (kind, transform_id))
            cur.execute(
                """
                UPDATE transform_functions SET name = %s, formula = %s, description = %s, params = %s::jsonb, is_enabled = %s,
                    is_default = %s, sort_order = %s, updated_at = CURRENT_TIMESTAMP WHERE transform_id = %s
                """,
                (fields["name"], fields["formula"], fields["description"], json.dumps(fields["params"]), fields["is_enabled"],
                 fields["is_default"], fields["sort_order"], transform_id),
            )


class SamplerProfileRepository(BaseRepository):
    table_name = "sampler_profiles"
    primary_key = "sampler_profile_id"

    def list_all(self) -> list[dict[str, Any]]:
        return self._rows_to_dicts(self.db.execute(f"{SAMPLER_SELECT} ORDER BY sampler_profile_id"))

    def find(self, profile_id: int) -> dict[str, Any] | None:
        return self._row_to_dict(self.db.execute_one(f"{SAMPLER_SELECT} WHERE sampler_profile_id = %s", (profile_id,)))

    def find_by_code(self, code: str) -> dict[str, Any] | None:
        return self._row_to_dict(self.db.execute_one(f"{SAMPLER_SELECT} WHERE code = %s", (code,)))

    def find_default(self) -> dict[str, Any] | None:
        return self._row_to_dict(self.db.execute_one(f"{SAMPLER_SELECT} WHERE is_default LIMIT 1"))

    def save(self, profile_id: int | None, code: str | None, fields: dict[str, Any]) -> int:
        values = tuple(fields[k] for k in SAMPLER_FIELDS)
        with self.db.transaction() as conn, conn.cursor() as cur:
            if fields["is_default"]:
                cur.execute("UPDATE sampler_profiles SET is_default = FALSE WHERE sampler_profile_id IS DISTINCT FROM %s", (profile_id,))
            if profile_id is None:
                cur.execute(
                    """
                    INSERT INTO sampler_profiles (code, name, chains, warmup, draws, target_accept, cores, compile_mode, is_default)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING sampler_profile_id
                    """,
                    (code, *values),
                )
                return int(cur.fetchone()[0])
            cur.execute(
                """
                UPDATE sampler_profiles SET name = %s, chains = %s, warmup = %s, draws = %s, target_accept = %s, cores = %s,
                    compile_mode = %s, is_default = %s, updated_at = CURRENT_TIMESTAMP WHERE sampler_profile_id = %s
                """,
                (*values, profile_id),
            )
            return profile_id
