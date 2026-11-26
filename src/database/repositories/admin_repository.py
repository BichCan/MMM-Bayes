from __future__ import annotations

import json
from typing import Any

from ..base_repository import BaseRepository

USER_COLUMNS = """
    u.user_id AS id, u.email, u.full_name, u.role, u.is_active, u.is_verified, u.created_at, u.last_login_at,
    (SELECT COUNT(*) FROM projects p WHERE p.user_id = u.user_id) AS project_count
"""


class AdminUserRepository(BaseRepository):
    table_name = "users"
    primary_key = "user_id"

    def access(self, user_id: int) -> dict[str, Any] | None:
        return self._row_to_dict(self.db.execute_one("SELECT role, is_active FROM users WHERE user_id = %s", (user_id,)))

    def search(self, q: str | None, role: str | None, active: bool | None, limit: int, offset: int) -> tuple[list[dict[str, Any]], int]:
        where, params = ["TRUE"], []
        if q:
            where.append("(u.email ILIKE %s OR u.full_name ILIKE %s)")
            params += [f"%{q}%", f"%{q}%"]
        if role:
            where.append("u.role = %s")
            params.append(role)
        if active is not None:
            where.append("COALESCE(u.is_active, TRUE) = %s")
            params.append(active)
        clause = " AND ".join(where)
        total = self.db.execute_one(f"SELECT COUNT(*) AS n FROM users u WHERE {clause}", tuple(params))
        rows = self.db.execute(
            f"SELECT {USER_COLUMNS} FROM users u WHERE {clause} ORDER BY u.created_at DESC, u.user_id DESC LIMIT %s OFFSET %s",
            (*params, limit, offset),
        )
        return self._rows_to_dicts(rows), int(total["n"])

    def find(self, user_id: int) -> dict[str, Any] | None:
        return self._row_to_dict(self.db.execute_one(f"SELECT {USER_COLUMNS} FROM users u WHERE u.user_id = %s", (user_id,)))

    def count_admins(self) -> int:
        row = self.db.execute_one("SELECT COUNT(*) AS n FROM users WHERE role = 'admin' AND COALESCE(is_active, TRUE)")
        return int(row["n"])

    def set_access(self, user_id: int, role: str, is_active: bool) -> None:
        self.db.execute_write(
            "UPDATE users SET role = %s, is_active = %s, updated_at = CURRENT_TIMESTAMP WHERE user_id = %s",
            (role, is_active, user_id),
        )

    def set_role_by_email(self, email: str, role: str) -> int | None:
        row = self.db.execute_one("SELECT user_id FROM users WHERE email = %s", (email.strip().lower(),))
        if row is None:
            return None
        self.db.execute_write("UPDATE users SET role = %s, updated_at = CURRENT_TIMESTAMP WHERE user_id = %s", (role, row["user_id"]))
        return int(row["user_id"])


class AdminOverviewRepository(BaseRepository):
    table_name = "users"
    primary_key = "user_id"

    def counts(self) -> dict[str, int]:
        row = self.db.execute_one(
            """
            SELECT
                (SELECT COUNT(*) FROM users) AS users_total,
                (SELECT COUNT(*) FROM users WHERE role = 'admin') AS users_admins,
                (SELECT COUNT(*) FROM users WHERE NOT COALESCE(is_active, TRUE)) AS users_locked,
                (SELECT COUNT(*) FROM priors WHERE status = 'active') AS priors_active,
                (SELECT COUNT(*) FROM priors WHERE status = 'draft') AS priors_draft,
                (SELECT COUNT(*) FROM transform_functions WHERE is_enabled) AS transforms_enabled,
                (SELECT COUNT(*) FROM transform_functions) AS transforms_total,
                (SELECT COUNT(*) FROM pipeline_runs WHERE status = 'queued') AS jobs_queued,
                (SELECT COUNT(*) FROM pipeline_runs WHERE status IN ('running', 'cancelling')) AS jobs_running,
                (SELECT COUNT(*) FROM pipeline_runs WHERE status = 'failed'
                    AND COALESCE(completed_at, queued_at) >= CURRENT_TIMESTAMP - INTERVAL '24 hours') AS jobs_failed_24h
            """
        )
        return {k: int(v) for k, v in dict(row).items()}


class AuditRepository(BaseRepository):
    table_name = "admin_audit_log"
    primary_key = "audit_id"

    def add(self, user_id: int | None, action: str, entity: str, entity_id: int | None, before: Any, after: Any) -> None:
        self.db.execute_write(
            """
            INSERT INTO admin_audit_log (user_id, action, entity, entity_id, before, after)
            VALUES (%s, %s, %s, %s, %s::jsonb, %s::jsonb) RETURNING audit_id
            """,
            (user_id, action, entity, entity_id, _json(before), _json(after)),
        )

    def page(self, entity: str | None, limit: int, offset: int) -> tuple[list[dict[str, Any]], int]:
        clause, params = ("a.entity = %s", (entity,)) if entity else ("TRUE", ())
        total = self.db.execute_one(f"SELECT COUNT(*) AS n FROM admin_audit_log a WHERE {clause}", params)
        rows = self.db.execute(
            f"""
            SELECT a.audit_id AS id, a.created_at AS at, a.user_id, u.email, a.action, a.entity, a.entity_id, a.before, a.after
            FROM admin_audit_log a LEFT JOIN users u ON u.user_id = a.user_id
            WHERE {clause} ORDER BY a.created_at DESC, a.audit_id DESC LIMIT %s OFFSET %s
            """,
            (*params, limit, offset),
        )
        return self._rows_to_dicts(rows), int(total["n"])


def _json(value: Any) -> str | None:
    return None if value is None else json.dumps(value, ensure_ascii=False, default=str)
