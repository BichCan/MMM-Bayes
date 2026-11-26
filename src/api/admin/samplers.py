from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Response

from src.api.admin.deps import require_admin
from src.services.admin import samplers as svc

router = APIRouter(prefix="/api/admin/sampler-profiles", tags=["admin"])


@router.get("")
async def list_profiles(_: int = Depends(require_admin)) -> Any:
    return svc.list_profiles()


@router.post("", status_code=201)
async def create_profile(body: dict[str, Any], admin_id: int = Depends(require_admin)) -> Any:
    return svc.create_profile(admin_id, body)


@router.put("/{profile_id}")
async def update_profile(profile_id: int, body: dict[str, Any], admin_id: int = Depends(require_admin)) -> Any:
    return svc.update_profile(admin_id, profile_id, body)


@router.delete("/{profile_id}", status_code=204)
async def delete_profile(profile_id: int, admin_id: int = Depends(require_admin)) -> Response:
    svc.delete_profile(admin_id, profile_id)
    return Response(status_code=204)
