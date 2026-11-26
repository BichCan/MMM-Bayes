from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from src.database import DatabaseError
from src.services.overview_service import get_overview

router = APIRouter()


@router.get("/api/overview", tags=["overview"])
async def overview(request: Request) -> Any:
    user_id = request.session.get("user_id")
    if not isinstance(user_id, int):
        return JSONResponse({"error": "Chưa đăng nhập."}, status_code=401)
    try:
        return get_overview(user_id)
    except DatabaseError:
        return JSONResponse(
            {"error": "Không thể tải dữ liệu tổng quan từ cơ sở dữ liệu."},
            status_code=503,
        )
