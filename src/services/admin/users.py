from __future__ import annotations

from typing import Any

from src.api.errors import ApiError
from src.database import AdminUserRepository, get_db
from src.services.admin.common import audit, conflict, invalid, iso, not_found, page_result, paging

ROLES = ("user", "admin")
STATUSES = {"active": True, "locked": False}
DEFAULT_PAGE_SIZE = 20


def _repo() -> AdminUserRepository:
    return AdminUserRepository(get_db())


def check_admin(user_id: int) -> None:
    row = _repo().access(user_id)
    if row is None or row.get("is_active") is False:
        raise ApiError("Phiên đăng nhập không còn hợp lệ.", 401)
    if row.get("role") != "admin":
        raise ApiError("Bạn không có quyền quản trị.", 403)


def user_view(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"], "email": row["email"], "full_name": row.get("full_name"), "role": row.get("role") or "user",
        "is_active": row.get("is_active") is not False, "is_verified": bool(row.get("is_verified")),
        "created_at": iso(row.get("created_at")), "last_login_at": iso(row.get("last_login_at")),
        "project_count": int(row.get("project_count") or 0),
    }


def list_users(q: str | None, role: str | None, status: str | None, page: Any, page_size: Any) -> dict[str, Any]:
    p, size = paging(page, page_size, DEFAULT_PAGE_SIZE)
    if role and role not in ROLES:
        raise invalid("Vai trò không hợp lệ.")
    if status and status not in STATUSES:
        raise invalid("Trạng thái không hợp lệ.")
    rows, total = _repo().search((q or "").strip() or None, role or None, STATUSES.get(status) if status else None, size, (p - 1) * size)
    return page_result([user_view(r) for r in rows], total, p, size)


def _target_access(body: dict[str, Any], current: dict[str, Any]) -> tuple[str, bool]:
    role, active = current["role"], current["is_active"]
    if body.get("role") is not None:
        if body["role"] not in ROLES:
            raise invalid("Vai trò không hợp lệ.")
        role = body["role"]
    if body.get("is_active") is not None:
        if not isinstance(body["is_active"], bool):
            raise invalid("is_active phải là true hoặc false.")
        active = body["is_active"]
    return role, active


def check_change(actor_id: int, target: dict[str, Any], role: str, active: bool, active_admins: int) -> None:
    is_self = target["id"] == actor_id
    if is_self and role != "admin":
        raise conflict("Không thể tự rút quyền admin của chính mình.")
    if is_self and not active:
        raise conflict("Không thể tự khóa tài khoản của chính mình.")
    was_active_admin = target["role"] == "admin" and target["is_active"]
    if was_active_admin and not (role == "admin" and active) and active_admins <= 1:
        raise conflict("Không thể rút quyền hoặc khóa admin cuối cùng.")


def _audit_changes(actor_id: int, target: dict[str, Any], role: str, active: bool) -> None:
    if role != target["role"]:
        audit(actor_id, "grant_admin" if role == "admin" else "revoke_admin", "user", target["id"], {"role": target["role"]}, {"role": role})
    if active != target["is_active"]:
        audit(actor_id, "unlock" if active else "lock", "user", target["id"], {"is_active": target["is_active"]}, {"is_active": active})


def update_user(actor_id: int, user_id: int, body: dict[str, Any]) -> dict[str, Any]:
    repo = _repo()
    row = repo.find(user_id)
    if row is None:
        raise not_found("người dùng")
    target = user_view(row)
    role, active = _target_access(body, target)
    if (role, active) == (target["role"], target["is_active"]):
        return {"user": target}
    check_change(actor_id, target, role, active, repo.count_admins())
    repo.set_access(user_id, role, active)
    _audit_changes(actor_id, target, role, active)
    return {"user": user_view(repo.find(user_id))}


def make_admin(email: str) -> int | None:
    return _repo().set_role_by_email(email, "admin")
