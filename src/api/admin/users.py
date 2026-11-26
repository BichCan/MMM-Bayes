from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from src.api.admin.deps import require_admin
from src.services.admin import users as svc

router = APIRouter(prefix="/api/admin/users", tags=["admin"])


@router.get("")
async def list_users(q: str | None = None, role: str | None = None, status: str | None = None, page: str | None = None,
                     page_size: str | None = None, _: int = Depends(require_admin)) -> Any:
    return svc.list_users(q, role, status, page, page_size)


@router.patch("/{user_id}")
async def update_user(user_id: int, body: dict[str, Any], admin_id: int = Depends(require_admin)) -> Any:
    return svc.update_user(admin_id, user_id, body)
