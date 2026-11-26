from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

from src.api.errors import require_user
from src.services import features_service as svc

router = APIRouter()
P = "/api/projects/{project_id}"


@router.get(f"{P}/revenue-anomalies", tags=["features"])
async def anomalies(project_id: int, request: Request) -> Any:
    return svc.anomalies(require_user(request), project_id)


@router.put(f"{P}/revenue-anomalies/{{anomaly_id}}", tags=["features"])
async def decide(project_id: int, anomaly_id: str, request: Request, body: dict[str, Any]) -> Any:
    return svc.decide(require_user(request), project_id, anomaly_id, body)


@router.get(f"{P}/calendar-events", tags=["features"])
async def list_events(project_id: int, request: Request) -> Any:
    return svc.list_events(require_user(request), project_id)


@router.post(f"{P}/calendar-events", status_code=201, tags=["features"])
async def create_event(project_id: int, request: Request, body: dict[str, Any]) -> Any:
    return svc.create_event(require_user(request), project_id, body)


@router.post(f"{P}/calendar-events/preview", tags=["features"])
async def preview_event(project_id: int, request: Request, body: dict[str, Any]) -> Any:
    return svc.preview_event(require_user(request), project_id, body)


@router.put(f"{P}/calendar-events/{{event_id}}", tags=["features"])
async def update_event(project_id: int, event_id: int, request: Request, body: dict[str, Any]) -> Any:
    return svc.update_event(require_user(request), project_id, event_id, body)


@router.delete(f"{P}/calendar-events/{{event_id}}", tags=["features"])
async def delete_event(project_id: int, event_id: int, request: Request) -> Any:
    svc.delete_event(require_user(request), project_id, event_id)
    return {}


@router.get(f"{P}/channel-transforms", tags=["features"])
async def get_transforms(project_id: int, request: Request) -> Any:
    return svc.get_transforms(require_user(request), project_id)


@router.put(f"{P}/channel-transforms", tags=["features"])
async def put_transforms(project_id: int, request: Request, body: dict[str, Any]) -> Any:
    return svc.put_transforms(require_user(request), project_id, body)


@router.post(f"{P}/channel-transforms/reset", tags=["features"])
async def reset_transforms(project_id: int, request: Request) -> Any:
    return svc.reset_transforms(require_user(request), project_id)


@router.post(f"{P}/channel-transforms/prior-preview", tags=["features"])
async def prior_preview(project_id: int, request: Request, body: dict[str, Any]) -> Any:
    return svc.prior_preview(require_user(request), project_id, body)


@router.post(f"{P}/features/complete", tags=["features"])
async def complete(project_id: int, request: Request) -> Any:
    return svc.complete(require_user(request), project_id)
