from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from src.api.admin.deps import require_admin
from src.services.admin import overview as svc

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/overview")
async def overview(_: int = Depends(require_admin)) -> Any:
    return svc.overview()
