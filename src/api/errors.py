from __future__ import annotations

from fastapi import Request
from fastapi.responses import JSONResponse

import logging

from src.database import ConnectionLostError, DatabaseError, DuplicateError, ValidationError

logger = logging.getLogger(__name__)


class ApiError(Exception):
    def __init__(self, message: str, status_code: int = 400, headers: dict[str, str] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.headers = headers


def require_user(request: Request) -> int:
    user_id = request.session.get("user_id")
    if not isinstance(user_id, int):
        raise ApiError("Chưa đăng nhập.", 401)
    return user_id


async def api_error_handler(_: Request, exc: ApiError) -> JSONResponse:
    return JSONResponse({"error": exc.message}, status_code=exc.status_code, headers=exc.headers)


CONNECTION_MESSAGE = "Không thể kết nối cơ sở dữ liệu. Vui lòng thử lại sau."


def database_error_response(exc: DatabaseError) -> tuple[str, int]:
    if isinstance(exc, ConnectionLostError):
        return CONNECTION_MESSAGE, 503
    if isinstance(exc, DuplicateError):
        return "Dữ liệu này đã có, không lưu trùng được.", 409
    if isinstance(exc, ValidationError):
        return "Không lưu được: dữ liệu đang được dùng ở nơi khác hoặc không hợp lệ.", 409
    return "Có lỗi khi đọc hoặc lưu dữ liệu. Chi tiết đã được ghi vào nhật ký máy chủ.", 500


async def database_error_handler(request: Request, exc: DatabaseError) -> JSONResponse:
    message, status = database_error_response(exc)
    if status != 503:
        logger.error("Database error on %s %s: %s", request.method, request.url.path, exc, exc_info=exc)
    return JSONResponse({"error": message}, status_code=status)
