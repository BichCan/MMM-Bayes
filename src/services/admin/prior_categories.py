from __future__ import annotations

from typing import Any

from src.database import DuplicateError, PriorCategoryRepository, get_db
from src.services.admin.common import audit, code, conflict, not_found, text

ENTITY = "prior_category"


def _repo() -> PriorCategoryRepository:
    return PriorCategoryRepository(get_db())


def _view(row: dict[str, Any]) -> dict[str, Any]:
    return {"id": row["id"], "code": row["code"], "name": row["name"], "description": row.get("description"),
            "prior_count": int(row.get("prior_count") or 0)}


def list_categories() -> list[dict[str, Any]]:
    return [_view(r) for r in _repo().list_with_counts()]


def _found(category_id: int) -> dict[str, Any]:
    row = _repo().find(category_id)
    if row is None:
        raise not_found("phân loại prior")
    return _view(row)


def create_category(actor_id: int, body: dict[str, Any]) -> dict[str, Any]:
    new_code = code(body, "Mã phân loại")
    name = text(body, "name", "Tên phân loại", 120)
    description = text(body, "description", "Mô tả", 2000, required=False)
    try:
        category_id = _repo().create(new_code, name, description)
    except DuplicateError:
        raise conflict(f"Mã phân loại “{new_code}” đã tồn tại.") from None
    category = _found(category_id)
    audit(actor_id, "create", ENTITY, category_id, None, category)
    return {"category": category}


def update_category(actor_id: int, category_id: int, body: dict[str, Any]) -> dict[str, Any]:
    before = _found(category_id)
    name = text(body, "name", "Tên phân loại", 120)
    description = text(body, "description", "Mô tả", 2000, required=False)
    _repo().update(category_id, name, description)
    category = _found(category_id)
    audit(actor_id, "update", ENTITY, category_id, before, category)
    return {"category": category}


def delete_category(actor_id: int, category_id: int) -> None:
    before = _found(category_id)
    if before["prior_count"]:
        raise conflict(f"Còn {before['prior_count']} prior thuộc phân loại này. Hãy chuyển chúng sang loại khác trước khi xóa.")
    _repo().delete(category_id)
    audit(actor_id, "delete", ENTITY, category_id, before, None)
