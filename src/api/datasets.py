from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

from src.api.errors import ApiError, require_user
from src.services import csv_inspect
from src.services import datasets_service as svc

router = APIRouter()


@router.post("/api/files", status_code=201, tags=["files"])
async def upload_file(request: Request, name: str = "") -> Any:
    user_id = require_user(request)
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > csv_inspect.MAX_BYTES:
        raise ApiError(f"Tệp quá lớn (tối đa {csv_inspect.MAX_BYTES // 1024 // 1024} MB).", 413)
    return svc.upload_file(user_id, name, await request.body())


@router.get("/api/projects/{project_id}/dataset", tags=["datasets"])
async def get_dataset(project_id: int, request: Request) -> Any:
    return svc.get_dataset_view(require_user(request), project_id)


@router.post("/api/projects/{project_id}/datasets", tags=["datasets"])
async def attach_file(project_id: int, request: Request, body: dict[str, Any]) -> Any:
    return svc.attach_file(require_user(request), project_id, body.get("file_id"))


@router.get("/api/projects/{project_id}/columns", tags=["datasets"])
async def list_columns(project_id: int, request: Request, unmapped: bool = False) -> Any:
    return svc.list_columns(require_user(request), project_id, unmapped)


@router.put("/api/projects/{project_id}/mapping", tags=["datasets"])
async def put_mapping(project_id: int, request: Request, body: dict[str, Any]) -> Any:
    return svc.put_mapping(require_user(request), project_id, body)


@router.get("/api/projects/{project_id}/components", tags=["datasets"])
async def components(project_id: int, request: Request) -> Any:
    return svc.components(require_user(request), project_id)


@router.post("/api/projects/{project_id}/channel-groups", status_code=201, tags=["datasets"])
async def create_group(project_id: int, request: Request, body: dict[str, Any]) -> Any:
    return svc.create_group(require_user(request), project_id, body)


@router.put("/api/projects/{project_id}/channel-groups/{group_id}", tags=["datasets"])
async def update_group(project_id: int, group_id: int, request: Request, body: dict[str, Any]) -> Any:
    return svc.update_group(require_user(request), project_id, group_id, body)


@router.delete("/api/projects/{project_id}/channel-groups/{group_id}", tags=["datasets"])
async def delete_group(project_id: int, group_id: int, request: Request) -> Any:
    svc.delete_group(require_user(request), project_id, group_id)
    return {}
