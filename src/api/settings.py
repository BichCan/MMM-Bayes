from __future__ import annotations

from typing import Any

from fastapi import APIRouter, BackgroundTasks, Request

from src.api.errors import ApiError, require_user
from src.services import email_auth_service
from src.services import settings_service as svc
from src.services.admin import users

router = APIRouter()

SYSTEM_ADMIN_ONLY = "Chỉ quản trị viên được đổi cài đặt hệ thống."


def require_system_admin(request: Request) -> int:
    user_id = require_user(request)
    try:
        users.check_admin(user_id)
    except ApiError as exc:
        if exc.status_code == 403:
            raise ApiError(SYSTEM_ADMIN_ONLY, 403) from None
        raise
    return user_id


@router.get("/api/settings/account", tags=["settings"])
async def get_account(request: Request) -> Any:
    return svc.get_account(require_user(request))


@router.put("/api/settings/account", tags=["settings"])
async def put_account(request: Request, body: dict[str, Any], background_tasks: BackgroundTasks) -> Any:
    def queue_verification(user_id: int) -> None:
        background_tasks.add_task(email_auth_service.send_verification_email, user_id)

    return svc.put_account(require_user(request), body, on_email_changed=queue_verification)


@router.post("/api/settings/password", tags=["settings"])
async def change_password(request: Request, body: dict[str, Any]) -> Any:
    return svc.change_password(require_user(request), body)


@router.get("/api/settings/system", tags=["settings"])
async def get_system(request: Request) -> Any:
    require_user(request)
    return svc.get_system()


@router.put("/api/settings/system", tags=["settings"])
async def put_system(request: Request, body: dict[str, Any]) -> Any:
    return svc.put_system(require_system_admin(request), body)


@router.get("/api/settings/model-defaults", tags=["settings"])
async def get_model_defaults(request: Request) -> Any:
    require_user(request)
    return svc.get_model_defaults()


@router.put("/api/settings/model-defaults", tags=["settings"])
async def put_model_defaults(request: Request, body: dict[str, Any]) -> Any:
    return svc.put_model_defaults(require_system_admin(request), body)


@router.delete("/api/data", tags=["settings"])
async def delete_all_data(request: Request) -> Any:
    svc.delete_all_data(require_user(request))
    return {}
