from __future__ import annotations

import re

from fastapi import APIRouter, BackgroundTasks, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from src.api.errors import require_user
from src.services import auth_service, rate_limit
from src.services import email_auth_service as svc

router = APIRouter()

EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
INVALID_RESET_LINK = "Liên kết đặt lại không hợp lệ hoặc đã hết hạn. Hãy yêu cầu liên kết mới."
INVALID_VERIFY_LINK = "Liên kết xác minh không hợp lệ hoặc đã hết hạn."
MAX_TOKEN_FIELD = 512


class PasswordResetRequest(BaseModel):
    email: str = Field(max_length=254)


class PasswordResetConfirm(BaseModel):
    token: str = Field(min_length=1, max_length=MAX_TOKEN_FIELD)
    password: str = Field(max_length=1024)


class VerifyEmailPayload(BaseModel):
    token: str = Field(min_length=1, max_length=MAX_TOKEN_FIELD)


def _error(message: str, status_code: int, wait: float | None = None) -> JSONResponse:
    headers = None if wait is None else {"Retry-After": str(rate_limit.retry_after_seconds(wait))}
    return JSONResponse({"error": message}, status_code=status_code, headers=headers)


@router.post("/api/auth/password-reset", tags=["authentication"])
async def request_password_reset(
    payload: PasswordResetRequest, request: Request, background_tasks: BackgroundTasks
) -> JSONResponse:
    email = payload.email.strip().lower()
    if not EMAIL_RE.fullmatch(email):
        return _error("Vui lòng nhập địa chỉ email hợp lệ.", 422)
    wait = rate_limit.email_limiter.take_reset_ip(rate_limit.client_ip(request))
    if wait > 0:
        return _error(rate_limit.too_many_requests_message(wait), 429, wait)
    if rate_limit.email_limiter.take_reset_email(email) <= 0:
        background_tasks.add_task(svc.send_password_reset_email, email)
    return JSONResponse({"ok": True})


@router.post("/api/auth/password-reset/confirm", tags=["authentication"])
async def confirm_password_reset(payload: PasswordResetConfirm) -> JSONResponse:
    problem = auth_service.password_problem(payload.password)
    if problem:
        return _error(problem, 422)
    try:
        svc.reset_password(payload.token, payload.password)
    except svc.InvalidTokenError:
        return _error(INVALID_RESET_LINK, 400)
    return JSONResponse({"ok": True})


@router.post("/api/auth/verify-email", tags=["authentication"])
async def verify_email(payload: VerifyEmailPayload) -> JSONResponse:
    try:
        email = svc.verify_email(payload.token)
    except svc.InvalidTokenError:
        return _error(INVALID_VERIFY_LINK, 400)
    return JSONResponse({"ok": True, "email": email})


@router.post("/api/auth/verify-email/resend", tags=["authentication"])
async def resend_verification(request: Request, background_tasks: BackgroundTasks) -> JSONResponse:
    user_id = require_user(request)
    if svc.is_verified(user_id):
        return JSONResponse({"ok": True, "alreadyVerified": True})
    wait = rate_limit.email_limiter.take_resend(user_id)
    if wait > 0:
        return _error(rate_limit.too_many_requests_message(wait), 429, wait)
    background_tasks.add_task(svc.send_verification_email, user_id)
    return JSONResponse({"ok": True})
