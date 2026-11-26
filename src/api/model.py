from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from src.api.errors import require_user
from src.services import model_service as svc

router = APIRouter()
P = "/api/projects/{project_id}"
TERMINAL = {"succeeded", "failed", "stopped"}
STREAM_INTERVAL_SECONDS = 1.0


@router.get(f"{P}/model-config", tags=["model"])
async def get_config(project_id: int, request: Request) -> Any:
    return svc.get_model_config(require_user(request), project_id)


@router.post(f"{P}/model-config/confirm", tags=["model"])
async def confirm(project_id: int, request: Request, body: dict[str, Any]) -> Any:
    return svc.confirm_config(require_user(request), project_id, str(body.get("config_hash") or ""))


@router.post(f"{P}/fits", status_code=202, tags=["model"])
async def start_fit(project_id: int, request: Request, body: dict[str, Any]) -> Any:
    return svc.start_fit(require_user(request), project_id, str(body.get("config_hash") or ""))


@router.get(f"{P}/fits", tags=["model"])
async def list_fits(project_id: int, request: Request) -> Any:
    return svc.list_fits(require_user(request), project_id)


@router.get(f"{P}/fits/latest-result", tags=["model"])
async def latest_result(project_id: int, request: Request) -> Any:
    return svc.latest_result(require_user(request), project_id)


@router.get(f"{P}/jobs", tags=["model"])
async def running_job(project_id: int, request: Request) -> Any:
    return svc.running_job(require_user(request), project_id)


@router.get("/api/jobs/{job_id}", tags=["model"])
async def get_job(job_id: str, request: Request) -> Any:
    return svc.get_job(require_user(request), job_id)


@router.post("/api/jobs/{job_id}/cancel", tags=["model"])
async def cancel_job(job_id: str, request: Request) -> Any:
    return svc.cancel_job(require_user(request), job_id)


@router.get("/api/jobs/{job_id}/error", tags=["model"])
async def job_error(job_id: str, request: Request) -> Any:
    return svc.job_error(require_user(request), job_id)


@router.get("/api/jobs/{job_id}/events", tags=["model"])
async def job_events(job_id: str, request: Request) -> StreamingResponse:
    user_id = require_user(request)
    svc.get_job(user_id, job_id)

    async def stream() -> AsyncIterator[str]:
        last = None
        while not await request.is_disconnected():
            job = await asyncio.to_thread(svc.get_job, user_id, job_id)
            payload = json.dumps(job, ensure_ascii=False)
            if payload != last:
                yield f"data: {payload}\n\n"
                last = payload
            if job["status"] in TERMINAL:
                return
            await asyncio.sleep(STREAM_INTERVAL_SECONDS)

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/api/fits/{fit_id}/diagnostics", tags=["model"])
async def diagnostics(fit_id: int, request: Request) -> Any:
    return svc.get_diagnostics(require_user(request), fit_id)


@router.post("/api/fits/{fit_id}/acknowledge-unreliable", tags=["model"])
async def acknowledge(fit_id: int, request: Request) -> Any:
    return svc.acknowledge_unreliable(require_user(request), fit_id)
