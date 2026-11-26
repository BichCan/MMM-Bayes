from __future__ import annotations

from typing import Any

from src.database import AuditRepository, get_db
from src.services.admin.common import ENTITIES, invalid, iso, page_result, paging

DEFAULT_PAGE_SIZE = 50


def _view(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"], "at": iso(row["at"]),
        "user": {"id": row["user_id"], "email": row.get("email")} if row.get("user_id") is not None else None,
        "action": row["action"], "entity": row["entity"], "entity_id": row.get("entity_id"),
        "before": row.get("before"), "after": row.get("after"),
    }


def list_audit(entity: str | None, page: Any, page_size: Any) -> dict[str, Any]:
    p, size = paging(page, page_size, DEFAULT_PAGE_SIZE)
    if entity and entity not in ENTITIES:
        raise invalid("Loại đối tượng không hợp lệ.")
    rows, total = AuditRepository(get_db()).page(entity or None, size, (p - 1) * size)
    return page_result([_view(r) for r in rows], total, p, size)
