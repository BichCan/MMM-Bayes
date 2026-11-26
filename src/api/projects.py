from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

from src.api.errors import require_user
from src.database import get_db
from src.services import projects_service as svc

router = APIRouter()


@router.get("/api/projects", tags=["projects"])
async def list_projects(request: Request, q: str = "", status: str = "", step: str = "", limit: int | None = None) -> Any:
    return svc.list_projects(require_user(request), q, status, step, limit)


@router.post("/api/projects", status_code=201, tags=["projects"])
async def create_project(request: Request, body: dict[str, Any]) -> Any:
    return svc.create_project(require_user(request), body.get("name") or "", body.get("description") or "")


@router.get("/api/projects/{project_id}", tags=["projects"])
async def get_project(project_id: int, request: Request) -> Any:
    return svc.get_project(require_user(request), project_id)


@router.put("/api/projects/{project_id}", tags=["projects"])
async def update_project(project_id: int, request: Request, body: dict[str, Any]) -> Any:
    return svc.update_project(require_user(request), project_id, body)


@router.delete("/api/projects/{project_id}", tags=["projects"])
async def delete_project(project_id: int, request: Request) -> Any:
    svc.delete_project(require_user(request), project_id)
    return {}


@router.get("/api/projects/{project_id}/company-profile", tags=["projects"])
async def get_company_profile(project_id: int, request: Request) -> Any:
    return svc.get_company_profile(require_user(request), project_id)


@router.put("/api/projects/{project_id}/company-profile", tags=["projects"])
async def put_company_profile(project_id: int, request: Request, body: dict[str, Any]) -> Any:
    return svc.put_company_profile(require_user(request), project_id, body)


@router.get("/api/hierarchy/catalog", tags=["projects"])
async def hierarchy_catalog(request: Request) -> Any:
    require_user(request)
    return svc.hierarchy_catalog()


@router.get("/api/workers/status", tags=["projects"])
async def workers_status(request: Request) -> Any:
    require_user(request)
    db = get_db()
    counts = db.execute_one(
        """
        SELECT COUNT(*) FILTER (WHERE status IN ('running', 'cancelling')) AS running,
               COUNT(*) FILTER (WHERE status = 'queued') AS queued
        FROM pipeline_runs
        """
    ) or {}
    limit = db.execute_one("SELECT value FROM app_settings WHERE key = 'max_parallel_fits'")
    return {
        "backend": "online",
        "running_jobs": int(counts.get("running") or 0),
        "queued_jobs": int(counts.get("queued") or 0),
        "max_parallel_jobs": int(limit["value"]) if limit else 1,
    }
