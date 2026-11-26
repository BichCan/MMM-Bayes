from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
import time
import traceback
from collections.abc import Callable
from importlib import metadata
from typing import Any

import pandas as pd

from src.pipeline.modeling.engine import FitCancelled, FitData, FitError, FitResult, ModelEngine, overall_percent, STAGES
from src.services import quality_frame as qf

logger = logging.getLogger(__name__)

PROGRESS_INTERVAL_SECONDS = 1.0
MODEL_LOOKUP_ATTEMPTS = 20
MODEL_LOOKUP_WAIT_SECONDS = 0.25
TRACEBACK_TAIL_LINES = 12
TRACKED_LIBRARIES = ("numpy", "pandas", "scipy", "pymc", "pytensor", "arviz")


def library_versions() -> dict[str, str]:
    out = {}
    for name in TRACKED_LIBRARIES:
        try:
            out[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            continue
    return out


def build_fit_data(df: pd.DataFrame, spec: dict[str, Any]) -> FitData:
    roles = qf.Roles(
        date=spec["roles"]["date"], revenue=spec["roles"]["revenue"], discount=spec["roles"]["discount"],
        channels=[(col, col) for c in spec["channels"] for col in c["columns"]],
    )
    frame = pd.DataFrame({"date": df[roles.date].astype(str).str[:10], "revenue": qf.net_revenue(df, roles)})
    for c in spec["channels"]:
        frame[c["id"]] = df[c["columns"]].fillna(0).clip(lower=0).sum(axis=1)
    frame = frame.dropna(subset=["date"]).groupby("date", as_index=False).sum(numeric_only=True, min_count=1).sort_values("date")
    return FitData(
        dates=frame["date"].tolist(),
        revenue=frame["revenue"].to_numpy(dtype=float),
        spend={c["id"]: frame[c["id"]].to_numpy(dtype=float) for c in spec["channels"]},
        step_days=int(spec["step_days"]),
    )


def load_job_data(job: dict[str, Any]) -> FitData:
    from src.services.quality_service import _load

    spec = job["config_json"]
    roles = qf.Roles(
        date=spec["roles"]["date"], revenue=spec["roles"]["revenue"], discount=spec["roles"]["discount"],
        channels=[(col, col) for c in spec["channels"] for col in c["columns"]],
    )
    return build_fit_data(_load(spec["dataset_id"], roles), spec)


class Reporter:
    def __init__(self, runs: Any, run_id: int, worker_id: str, heartbeat_seconds: float) -> None:
        self._runs, self._run_id, self._worker_id = runs, run_id, worker_id
        self._heartbeat_seconds = heartbeat_seconds
        self._cancel = threading.Event()
        self._stop = threading.Event()
        self._last = 0.0
        self._last_stage = -1
        self.stage_name: str | None = STAGES[0][0]
        self._thread = threading.Thread(target=self._beat, daemon=True)

    def __enter__(self) -> Reporter:
        self._thread.start()
        return self

    def __exit__(self, *_: object) -> None:
        self._stop.set()
        self._thread.join(timeout=5)

    def _beat(self) -> None:
        while not self._stop.wait(self._heartbeat_seconds):
            self._send(None, None)

    def _send(self, stage: str | None, progress: dict[str, Any] | None) -> None:
        try:
            cancel = self._runs.heartbeat(self._run_id, self._worker_id, stage=stage, progress=progress)
        except Exception:
            logger.exception("Heartbeat failed for run %s", self._run_id)
            return
        if cancel is None or cancel:
            self._cancel.set()

    def __call__(self, stage: int, fraction: float, extra: dict[str, Any]) -> None:
        if self._cancel.is_set():
            raise FitCancelled()
        now = time.monotonic()
        if stage == self._last_stage and now - self._last < PROGRESS_INTERVAL_SECONDS:
            return
        self._last, self._last_stage = now, stage
        self.stage_name = STAGES[stage][0]
        self._send(STAGES[stage][0], {"pct": round(overall_percent(stage, fraction), 1), **extra})
        if self._cancel.is_set():
            raise FitCancelled()


def _store_result(job: dict[str, Any], result: FitResult, models: Any, db: Any, storage: Any) -> None:
    model_id = job["entity_id"]
    payload = json.dumps(result.diagnostics, ensure_ascii=False).encode("utf-8")
    key = storage.save(job["user_id"], f"diagnostics_model{model_id}.json", payload)
    db.execute_write(
        """
        INSERT INTO model_artifacts (model_id, kind, path, sha256) VALUES (%s, 'diagnostics', %s, %s)
        ON CONFLICT (model_id, kind) DO UPDATE SET path = EXCLUDED.path, sha256 = EXCLUDED.sha256, created_at = CURRENT_TIMESTAMP
        RETURNING artifact_id
        """,
        (model_id, key, hashlib.sha256(payload).hexdigest()),
    )
    extra = {**result.artifacts, **({"trace": result.trace} if result.trace is not None else {})}
    for kind, blob in extra.items():
        extra_key = storage.save(job["user_id"], f"{kind}_model{model_id}.{'nc' if kind == 'trace' else 'json'}", blob)
        db.execute_write(
            """
            INSERT INTO model_artifacts (model_id, kind, path, sha256) VALUES (%s, %s, %s, %s)
            ON CONFLICT (model_id, kind) DO UPDATE SET path = EXCLUDED.path, sha256 = EXCLUDED.sha256, created_at = CURRENT_TIMESTAMP
            RETURNING artifact_id
            """,
            (model_id, kind, extra_key, hashlib.sha256(blob).hexdigest()),
        )
    s = result.diagnostics["summary"]
    models.save_metrics(model_id, {"rhat_max": s["rhat"]["value"], "ess_min": s["ess"]["value"], "divergences": s["divergences"]["value"]})
    if result.coefficients:
        models.save_coefficients(model_id, result.coefficients)
    if result.roi:
        models.save_roi(model_id, result.roi)


_ABSOLUTE_PATH = re.compile(r'File "[^"]*[\\/]([^"\\/]+)"')


def _error_detail(exc: BaseException, stage: str | None) -> dict[str, Any]:
    tail = "".join(traceback.format_exception(exc)).strip().splitlines()[-TRACEBACK_TAIL_LINES:]
    raw = _ABSOLUTE_PATH.sub(r'File "\1"', "\n".join(tail))
    return {"category": "model", "step": None, "target": None, "title": "Mô hình gặp lỗi khi huấn luyện",
            "message": f"Lỗi nội bộ khi huấn luyện ({type(exc).__name__}). Đây không phải lỗi do dữ liệu hay cấu hình của bạn; "
                       "hãy thử fit lại, nếu vẫn lỗi thì gửi phần nguyên văn bên dưới cho người quản trị.",
            "raw": raw, "failed_stage": stage}


def _fit_error_detail(exc: FitError, stage: str | None) -> dict[str, Any]:
    return {"category": exc.category, "step": exc.step, "target": exc.target, "title": exc.title,
            "message": exc.message, "raw": "", "failed_stage": stage}


def _with_model_id(job: dict[str, Any], db: Any) -> dict[str, Any]:
    if job.get("entity_id") is not None:
        return job
    for attempt in range(MODEL_LOOKUP_ATTEMPTS):
        row = db.execute_one("SELECT model_id FROM models WHERE run_id = %s", (job["run_id"],))
        if row is not None:
            return {**job, "entity_id": row["model_id"]}
        if attempt < MODEL_LOOKUP_ATTEMPTS - 1:
            time.sleep(MODEL_LOOKUP_WAIT_SECONDS)
    raise RuntimeError(f"Job {job['run_id']} chưa được gắn với lần fit nào.")


_END_TEXT = {"succeeded": ("Hoàn tất lần fit #{n}", "saved"), "failed": ("Lần fit #{n} bị lỗi", "error"), "cancelled": ("Đã dừng lần fit #{n}", "saved")}


def _log_end(db: Any, job: dict[str, Any], status: str, message: str | None) -> None:
    text, result = _END_TEXT[status]
    detail = {"text": text.format(n=job.get("random_seed") or "?"), "result": result, **({"message": message} if message else {})}
    try:
        db.execute_write(
            "UPDATE activity_log SET detail = jsonb_set(detail, '{result}', '\"saved\"') "
            "WHERE action = 'fit_started' AND entity_type = 'model' AND entity_id = %s",
            (job.get("entity_id"),),
        )
        db.execute_write(
            """
            INSERT INTO activity_log (user_id, project_id, category, action, entity_type, entity_id, detail)
            VALUES (%s, %s, 'fit', %s, 'model', %s, %s::jsonb)
            RETURNING activity_id
            """,
            (job["user_id"], job["project_id"], f"fit_{status}", job.get("entity_id"), json.dumps(detail, ensure_ascii=False)),
        )
    except Exception:
        logger.exception("Could not log the end of run %s", job["run_id"])


def run_job(
    job: dict[str, Any],
    *,
    runs: Any,
    models: Any,
    db: Any,
    storage: Any,
    engine_factory: Callable[[], ModelEngine],
    worker_id: str,
    heartbeat_seconds: float,
    loader: Callable[[dict[str, Any]], FitData] = load_job_data,
) -> str:
    run_id, started = job["run_id"], time.monotonic()
    project_id = job["project_id"]
    runs.heartbeat(run_id, worker_id, stage=STAGES[0][0], progress={"pct": 0}, library_versions=library_versions())
    with Reporter(runs, run_id, worker_id, heartbeat_seconds) as report:
        try:
            job = _with_model_id(job, db)
            engine = engine_factory()
            data = loader(job)
            result = engine.fit(job["config_json"], data, report, job.get("random_seed"))
            _store_result(job, result, models, db, storage)
        except FitCancelled:
            runs.finish(run_id, worker_id, "cancelled")
            settle_project_step(db, project_id, "cancelled", None)
            _log_end(db, job, "cancelled", None)
            return "cancelled"
        except FitError as exc:
            runs.finish(run_id, worker_id, "failed", exc.message, error_detail=_fit_error_detail(exc, report.stage_name))
            settle_project_step(db, project_id, "failed", exc.title)
            _log_end(db, job, "failed", exc.title)
            return "failed"
        except Exception as exc:
            logger.exception("Fit job %s failed", run_id)
            runs.finish(run_id, worker_id, "failed", f"{type(exc).__name__}: {exc}", error_detail=_error_detail(exc, report.stage_name))
            settle_project_step(db, project_id, "failed", "Mô hình gặp lỗi khi huấn luyện")
            _log_end(db, job, "failed", "Mô hình gặp lỗi khi huấn luyện")
            return "failed"
    converged = result.diagnostics["summary"]["passed"]
    if runs.finish(run_id, worker_id, "succeeded", model_status="ready" if converged else "not_converged"):
        models.mark_completed(
            job["entity_id"], time.monotonic() - started, n_observations=result.n_observations,
            n_parameters=result.n_parameters, convergence_ok=converged,
        )
        settle_project_step(db, project_id, "succeeded", None if converged else "Chẩn đoán chưa đạt ngưỡng")
        _log_end(db, job, "succeeded", None if converged else "Chẩn đoán chưa đạt ngưỡng")
    return "succeeded"


def settle_project_step(db: Any, project_id: int, status: str, message: str | None) -> None:
    from src.database import ProjectStepRepository

    has_result = db.execute_one("SELECT 1 AS x FROM models WHERE project_id = %s AND status IN ('ready', 'not_converged') LIMIT 1", (project_id,))
    repo = ProjectStepRepository(db)
    if status == "succeeded":
        repo.set_status(project_id, "modeling", "done", message=message)
    elif status == "failed":
        repo.set_status(project_id, "modeling", "error", message=message)
    else:
        repo.set_status(project_id, "modeling", "done" if has_result else "not_started")


__all__ = ["Reporter", "build_fit_data", "library_versions", "load_job_data", "run_job", "settle_project_step"]
