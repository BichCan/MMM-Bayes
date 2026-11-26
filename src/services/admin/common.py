from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from src.api.errors import ApiError
from src.database import AuditRepository, get_db

MAX_PAGE_SIZE = 200
CODE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]{0,149}$")
ENTITIES = ("user", "prior", "prior_category", "transform", "sampler_profile")


def invalid(message: str) -> ApiError:
    return ApiError(message, 422)


def not_found(what: str) -> ApiError:
    return ApiError(f"Không tìm thấy {what}.", 404)


def conflict(message: str) -> ApiError:
    return ApiError(message, 409)


def paging(page: Any, page_size: Any, default_size: int) -> tuple[int, int]:
    try:
        p = int(page) if page not in (None, "") else 1
        size = int(page_size) if page_size not in (None, "") else default_size
    except (TypeError, ValueError):
        raise invalid("page và page_size phải là số nguyên.") from None
    if p < 1 or not 1 <= size <= MAX_PAGE_SIZE:
        raise invalid(f"page phải ≥ 1 và page_size từ 1 đến {MAX_PAGE_SIZE}.")
    return p, size


def page_result(items: list[Any], total: int, page: int, page_size: int) -> dict[str, Any]:
    return {"items": items, "total": total, "page": page, "page_size": page_size}


def text(body: dict[str, Any], key: str, label: str, max_length: int, required: bool = True) -> str | None:
    value = body.get(key)
    if value is None or (isinstance(value, str) and not value.strip()):
        if required:
            raise invalid(f"{label} không được để trống.")
        return None
    if not isinstance(value, str):
        raise invalid(f"{label} phải là chuỗi.")
    value = value.strip()
    if len(value) > max_length:
        raise invalid(f"{label} dài tối đa {max_length} ký tự.")
    return value


def code(body: dict[str, Any], label: str = "Mã") -> str:
    value = text(body, "code", label, 150)
    if not CODE_RE.fullmatch(value or ""):
        raise invalid(f"{label} chỉ gồm chữ không dấu, số, dấu chấm, gạch dưới hoặc gạch ngang.")
    return value


def iso(value: Any) -> str | None:
    return value.isoformat() if isinstance(value, datetime) else value


def audit(user_id: int, action: str, entity: str, entity_id: int | None, before: Any = None, after: Any = None) -> None:
    AuditRepository(get_db()).add(user_id, action, entity, entity_id, before, after)
