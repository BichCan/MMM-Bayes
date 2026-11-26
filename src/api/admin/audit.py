from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from src.api.admin.deps import require_admin
from src.services.admin import audit_log as svc

router = APIRouter(prefix="/api/admin/audit", tags=["admin"])


@router.get("")
async def list_audit(entity: str | None = None, page: str | None = None, page_size: str | None = None,
                     _: int = Depends(require_admin)) -> Any:
    return svc.list_audit(entity, page, page_size)
