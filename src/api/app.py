from __future__ import annotations

import os
import re

from fastapi import BackgroundTasks, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware import Middleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.sessions import SessionMiddleware

from src.api.errors import ApiError, api_error_handler, database_error_handler, database_error_response
from src.database import DatabaseError, DuplicateError
from src.services import email_auth_service, mailer, rate_limit
from src.services.auth_service import PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH, authenticate_user, get_user, register_user

EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


class RegisterPayload(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    email: str = Field(max_length=254)
    full_name: str = Field(alias="fullName", min_length=1, max_length=120)
    password: str = Field(min_length=PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH)


class LoginPayload(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(min_length=1, max_length=1024)


def error_response(message: str, status_code: int) -> JSONResponse:
    return JSONResponse({"error": message}, status_code=status_code)


session_secret = os.getenv("SESSION_SECRET", "")
if len(session_secret) < 32:
    raise RuntimeError("Set SESSION_SECRET to a random value of at least 32 characters before starting the API.")

https_only = os.getenv("COOKIE_SECURE", "false").strip().lower() in {"1", "true", "yes"}
app = FastAPI(
    title="BayesMix Authentication API",
    description="Email/password registration and session authentication for BayesMix.",
    version="1.0.0",
    middleware=[
        Middleware(
            SessionMiddleware,
            secret_key=session_secret,
            session_cookie="mmm_session",
            max_age=60 * 60 * 8,
            same_site="lax",
            https_only=https_only,
        )
    ],
)


mailer.log_config_problems()

app.add_exception_handler(ApiError, api_error_handler)
app.add_exception_handler(DatabaseError, database_error_handler)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_: Request, __: RequestValidationError) -> JSONResponse:
    return error_response("Dữ liệu gửi lên không hợp lệ. Vui lòng kiểm tra lại.", 422)


@app.get("/api/health", tags=["health"])
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/auth/register", status_code=201, tags=["authentication"])
async def register(payload: RegisterPayload, request: Request, background_tasks: BackgroundTasks) -> JSONResponse:
    email = payload.email.strip().lower()
    full_name = payload.full_name.strip()
    if not EMAIL_RE.fullmatch(email):
        return error_response("Vui lòng nhập địa chỉ email hợp lệ.", 422)
    if not full_name:
        return error_response("Họ và tên không được để trống.", 422)

    try:
        user = register_user(email, payload.password, full_name)
    except DuplicateError:
        return error_response("Email này đã có tài khoản.", 409)
    except DatabaseError as exc:
        return error_response(*database_error_response(exc))

    request.session.clear()
    request.session["user_id"] = user["id"]
    background_tasks.add_task(email_auth_service.send_verification_email, user["id"])
    return JSONResponse({"user": user}, status_code=201)


@app.post("/api/auth/login", tags=["authentication"])
async def login(payload: LoginPayload, request: Request) -> JSONResponse:
    email = payload.email.strip().lower()
    ip = rate_limit.client_ip(request)
    wait = rate_limit.limiter.login_retry_after(email, ip)
    if wait > 0:
        return JSONResponse(
            {"error": rate_limit.blocked_message(wait)}, status_code=429,
            headers={"Retry-After": str(rate_limit.retry_after_seconds(wait))},
        )
    if not EMAIL_RE.fullmatch(email):
        rate_limit.limiter.record_login_failure(email, ip)
        return error_response("Email hoặc mật khẩu không chính xác.", 401)
    try:
        user = authenticate_user(email, payload.password)
    except DatabaseError as exc:
        return error_response(*database_error_response(exc))
    if user is None:
        rate_limit.limiter.record_login_failure(email, ip)
        return error_response("Email hoặc mật khẩu không chính xác.", 401)

    rate_limit.limiter.record_login_success(email)
    request.session.clear()
    request.session["user_id"] = user["id"]
    return JSONResponse({"user": user})


@app.get("/api/auth/me", tags=["authentication"])
async def current_user(request: Request) -> JSONResponse:
    user_id = request.session.get("user_id")
    if not isinstance(user_id, int):
        return error_response("Chưa đăng nhập.", 401)
    try:
        user = get_user(user_id)
    except DatabaseError as exc:
        return error_response(*database_error_response(exc))
    if user is None:
        request.session.clear()
        return error_response("Phiên đăng nhập không còn hợp lệ.", 401)
    return JSONResponse({"user": user})


@app.post("/api/auth/logout", tags=["authentication"])
async def logout(request: Request) -> dict[str, bool]:
    request.session.clear()
    return {"ok": True}


from src.api.dashboard import router as dashboard_router
app.include_router(dashboard_router)

from src.api.overview import router as overview_router
app.include_router(overview_router)

from src.api.account_email import router as account_email_router
from src.api.activity import router as activity_router
from src.api.datasets import router as datasets_router
from src.api.features import router as features_router
from src.api.files import router as files_router
from src.api.model import router as model_router
from src.api.report import router as report_router
from src.api.optimize import router as optimize_router
from src.api.projects import router as projects_router
from src.api.quality import router as quality_router
from src.api.settings import router as settings_router
for _router in (account_email_router, projects_router, datasets_router, quality_router, features_router, model_router, report_router, optimize_router, files_router, activity_router, settings_router):
    app.include_router(_router)

from src.api.admin import register as register_admin
register_admin(app)
