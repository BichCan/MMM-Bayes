from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import Response

from src.api.errors import require_user
from src.services import quality_service as svc

router = APIRouter()
P = "/api/projects/{project_id}"


@router.post(f"{P}/quality/run", tags=["quality"])
async def run(project_id: int, request: Request) -> Any:
    return svc.run(require_user(request), project_id)


@router.post(f"{P}/quality/complete", tags=["quality"])
async def complete(project_id: int, request: Request) -> Any:
    return svc.complete(require_user(request), project_id)


@router.get(f"{P}/quality/structural", tags=["quality"])
async def structural(project_id: int, request: Request) -> Any:
    return svc.structural(require_user(request), project_id)


@router.get(f"{P}/quality/reliability", tags=["quality"])
async def reliability(project_id: int, request: Request) -> Any:
    return svc.reliability(require_user(request), project_id)


@router.get(f"{P}/quality/missing", tags=["quality"])
async def missing(project_id: int, request: Request) -> Any:
    return svc.missing(require_user(request), project_id)


@router.get(f"{P}/quality/outliers", tags=["quality"])
async def outliers(project_id: int, request: Request, method: str = "iqr", k: float | None = None) -> Any:
    return svc.outliers(require_user(request), project_id, method, k)


@router.get(f"{P}/quality/actions", tags=["quality"])
async def list_actions(project_id: int, request: Request) -> Any:
    return svc.list_actions(require_user(request), project_id)


@router.post(f"{P}/quality/actions", tags=["quality"])
async def act(project_id: int, request: Request, body: dict[str, Any]) -> Any:
    return svc.act(require_user(request), project_id, body)


@router.post(f"{P}/quality/actions/{{action_id}}/undo", tags=["quality"])
async def undo(project_id: int, action_id: int, request: Request) -> Any:
    svc.undo(require_user(request), project_id, action_id)
    return {}


@router.get(f"{P}/data", tags=["quality"])
async def data_table(project_id: int, request: Request, filter: str = "all", q: str = "", page: int = 1, focus: int | None = None) -> Any:
    return svc.data_table(require_user(request), project_id, filter, q, page, focus)


@router.get(f"{P}/data/export", tags=["quality"])
async def export_data(project_id: int, request: Request, format: str = "csv") -> Response:
    data, name, media_type = svc.export_data(require_user(request), project_id, format)
    return Response(data, media_type=media_type, headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.patch(f"{P}/data/cells", tags=["quality"])
async def patch_cells(project_id: int, request: Request, body: dict[str, Any]) -> Any:
    return svc.patch_cells(require_user(request), project_id, body)
