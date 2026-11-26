from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request, Response

from src.api.errors import require_user
from src.services import files_service as svc

router = APIRouter()


@router.get("/api/files", tags=["files"])
async def list_files(request: Request, q: str = "", project: int | None = None) -> Any:
    return svc.list_files(require_user(request), q, project)


@router.get("/api/files/{dataset_id}/download", tags=["files"])
async def download_file(dataset_id: int, request: Request) -> Response:
    data, name, media_type = svc.download_file(require_user(request), dataset_id)
    return Response(
        content=data, media_type=media_type,
        headers={"Content-Disposition": svc.content_disposition(name), "Cache-Control": "no-store"},
    )


@router.delete("/api/files/{dataset_id}", tags=["files"])
async def delete_file(dataset_id: int, request: Request) -> Any:
    svc.delete_file(require_user(request), dataset_id)
    return {}
