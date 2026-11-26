from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from src.database import DatabaseError
from src.services.dashboard_service import get_dashboard_overview

router = APIRouter()


@router.get("/api/dashboard/overview", tags=["dashboard"])
async def dashboard_overview(request: Request) -> Any:
    user_id = request.session.get("user_id")
    if not isinstance(user_id, int):
        return JSONResponse({"error": "Chưa đăng nhập."}, status_code=401)
    try:
        return get_dashboard_overview(user_id)
    except DatabaseError:
        return JSONResponse(
            {"error": "Không thể tải dữ liệu tổng quan từ cơ sở dữ liệu."},
            status_code=503,
        )
