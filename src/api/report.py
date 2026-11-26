from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query, Request, Response

from src.api.errors import require_user
from src.services import report_service as svc
from src.services.files_service import content_disposition

router = APIRouter()
F = "/api/fits/{fit_id}"


@router.get(F, tags=["report"])
async def meta(fit_id: int, request: Request) -> Any:
    return svc.get_meta(require_user(request), fit_id)


@router.get(f"{F}/summary", tags=["report"])
async def summary(fit_id: int, request: Request, start: str | None = Query(None, alias="from"), end: str | None = Query(None, alias="to")) -> Any:
    return svc.get_summary(require_user(request), fit_id, start, end)


@router.get(f"{F}/fit-vs-actual", tags=["report"])
async def fit_vs_actual(fit_id: int, request: Request, start: str | None = Query(None, alias="from"), end: str | None = Query(None, alias="to")) -> Any:
    return svc.get_fit_vs_actual(require_user(request), fit_id, start, end)


@router.get(f"{F}/decomposition", tags=["report"])
async def decomposition(fit_id: int, request: Request, start: str | None = Query(None, alias="from"), end: str | None = Query(None, alias="to")) -> Any:
    return svc.get_decomposition(require_user(request), fit_id, start, end)


@router.get(f"{F}/roi", tags=["report"])
async def roi(fit_id: int, request: Request, start: str | None = Query(None, alias="from"), end: str | None = Query(None, alias="to")) -> Any:
    return svc.get_roi(require_user(request), fit_id, start, end)


@router.get(f"{F}/response-curves", tags=["report"])
async def response_curves(fit_id: int, request: Request) -> Any:
    return svc.get_response_curves(require_user(request), fit_id)


@router.post("/api/projects/{project_id}/report/complete", tags=["report"])
async def complete(project_id: int, request: Request) -> Any:
    return svc.complete(require_user(request), project_id)


@router.get(f"{F}/report", tags=["report"])
def export(fit_id: int, request: Request, start: str | None = Query(None, alias="from"), end: str | None = Query(None, alias="to")) -> Response:
    data, name = svc.build_report_pdf(require_user(request), fit_id, start, end)
    return Response(content=data, media_type="application/pdf",
                    headers={"Content-Disposition": content_disposition(name), "Cache-Control": "no-store"})
