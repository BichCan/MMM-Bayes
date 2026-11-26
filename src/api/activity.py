from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

from src.api.errors import ApiError, require_user
from src.services import activity_service as svc

router = APIRouter()


@router.get("/api/activity", tags=["activity"])
async def list_activity(
    request: Request, type: str = "", project: int | None = None, days: str = "", limit: int | None = None
) -> Any:
    if days and days not in svc.WINDOW_DAYS:
        raise ApiError("Khoảng thời gian chỉ nhận 7 hoặc 30 (ngày).", 422)
    return svc.list_activity(
        require_user(request), category=type or None, project_id=project, days=days or None, limit=limit
    )
