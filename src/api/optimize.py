from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

from src.api.errors import require_user
from src.services import optimize_service as svc

router = APIRouter()
F = "/api/fits/{fit_id}"
P = "/api/projects/{project_id}"


@router.get(f"{F}/optimize/defaults", tags=["optimize"])
async def defaults(fit_id: int, request: Request) -> Any:
    return svc.get_defaults(require_user(request), fit_id)


@router.post(f"{F}/optimize", tags=["optimize"])
async def optimize(fit_id: int, request: Request, body: dict[str, Any]) -> Any:
    return svc.run_optimize(require_user(request), fit_id, body)


@router.post(f"{F}/simulate", tags=["optimize"])
async def simulate(fit_id: int, request: Request, body: dict[str, Any]) -> Any:
    return svc.run_simulate(require_user(request), fit_id, body)


@router.get(f"{P}/scenarios", tags=["optimize"])
async def list_scenarios(project_id: int, request: Request) -> Any:
    return svc.list_scenarios(require_user(request), project_id)


@router.post(f"{P}/scenarios", status_code=201, tags=["optimize"])
async def create_scenario(project_id: int, request: Request, body: dict[str, Any]) -> Any:
    return svc.create_scenario(require_user(request), project_id, body)


@router.delete(f"{P}/scenarios/{{scenario_id}}", tags=["optimize"])
async def delete_scenario(project_id: int, scenario_id: int, request: Request) -> Any:
    svc.delete_scenario(require_user(request), project_id, scenario_id)
    return {}
