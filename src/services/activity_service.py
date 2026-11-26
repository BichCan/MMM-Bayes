from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

from src.database import get_db

CATEGORIES = ("data", "decision", "fit", "export")
WINDOW_DAYS = {"7": 7, "30": 30}


def log_activity(
    user_id: int,
    category: str,
    code: str,
    text: str,
    *,
    project_id: int | None = None,
    message: str | None = None,
    result: str = "saved",
    entity_type: str | None = None,
    entity_id: int | None = None,
) -> None:
    detail = {"text": text, "result": result}
    if message:
        detail["message"] = message
    get_db().execute_write(
        """
        INSERT INTO activity_log (user_id, project_id, category, action, entity_type, entity_id, detail)
        VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb)
        RETURNING activity_id
        """,
        (user_id, project_id, category, code, entity_type, entity_id, json.dumps(detail)),
    )


def list_activity(
    user_id: int,
    *,
    category: str | None = None,
    project_id: int | None = None,
    days: str | None = None,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    clauses = ["a.user_id = %s"]
    params: list[Any] = [user_id]
    if category:
        clauses.append("a.category = %s")
        params.append(category)
    if project_id is not None:
        clauses.append("a.project_id = %s")
        params.append(project_id)
    if days in WINDOW_DAYS:
        clauses.append("a.created_at >= CURRENT_TIMESTAMP - %s::interval")
        params.append(timedelta(days=WINDOW_DAYS[days]))
    sql = f"""
        SELECT a.activity_id, a.created_at, a.category, a.action, a.detail, a.project_id, p.name AS project_name
        FROM activity_log a
        LEFT JOIN projects p ON p.project_id = a.project_id
        WHERE {' AND '.join(clauses)}
        ORDER BY a.created_at DESC, a.activity_id DESC
    """
    if limit:
        sql += " LIMIT %s"
        params.append(limit)
    return [
        {
            "id": row["activity_id"],
            "at": row["created_at"].isoformat(),
            "type": row["category"],
            "action": (row["detail"] or {}).get("text") or row["action"],
            "detail": (row["detail"] or {}).get("message"),
            "project_id": row["project_id"],
            "project_name": row["project_name"],
            "result": (row["detail"] or {}).get("result", "saved"),
        }
        for row in get_db().execute(sql, params)
    ]
