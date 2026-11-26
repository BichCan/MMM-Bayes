from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Response

from src.api.admin.deps import require_admin
from src.services.admin import transforms as svc

router = APIRouter(prefix="/api/admin/transforms", tags=["admin"])


@router.get("")
async def list_transforms(_: int = Depends(require_admin)) -> Any:
    return svc.list_transforms()


@router.post("", status_code=201)
async def create_transform(body: dict[str, Any], admin_id: int = Depends(require_admin)) -> Any:
    return svc.create_transform(admin_id, body)


@router.put("/{transform_id}")
async def update_transform(transform_id: int, body: dict[str, Any], admin_id: int = Depends(require_admin)) -> Any:
    return svc.update_transform(admin_id, transform_id, body)


@router.delete("/{transform_id}", status_code=204)
async def delete_transform(transform_id: int, admin_id: int = Depends(require_admin)) -> Response:
    svc.delete_transform(admin_id, transform_id)
    return Response(status_code=204)
