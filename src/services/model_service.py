from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from src.api.errors import ApiError
from src.database import DuplicateError, ModelRepository, PipelineRunRepository, ProjectStepRepository, get_db
from src.pipeline.modeling.engine import STAGES
from src.services import settings_service
from src.services.activity_service import log_activity
from src.services.model_config import get_config

RUN_TYPE = "fit"
STATUS_TO_UI = {"queued": "queued", "running": "running", "cancelling": "stopping", "cancelled": "stopped", "failed": "failed", "succeeded": "succeeded"}


def _runs() -> PipelineRunRepository:
    return PipelineRunRepository(get_db())


def _models() -> ModelRepository:
    return ModelRepository(get_db())


def get_model_config(user_id: int, project_id: int) -> dict[str, Any]:
    config = get_config(user_id, project_id)
    config.pop("spec")
    return config


def confirm_config(user_id: int, project_id: int, config_hash: str) -> dict[str, Any]:
    current = get_config(user_id, project_id)
    if config_hash != current["config_hash"]:
        raise ApiError("Cấu hình đã thay đổi sau khi bạn mở trang. Hãy tải lại để xem cấu hình mới nhất.", 409)
    get_db().execute_write(
        """
        INSERT INTO model_config_confirmations (project_id, config_hash, confirmed_by, confirmed_at)
        VALUES (%s, %s, %s, CURRENT_TIMESTAMP)
        ON CONFLICT (project_id) DO UPDATE SET config_hash = EXCLUDED.config_hash,
            confirmed_by = EXCLUDED.confirmed_by, confirmed_at = CURRENT_TIMESTAMP
        RETURNING project_id
        """,
        (project_id, config_hash, user_id),
    )
    log_activity(user_id, "decision", "model_config_confirmed", "Xác nhận cấu hình mô hình", project_id=project_id)
    return {"confirmed": True}


def _organisation_id(project_id: int) -> int:
    row = get_db().execute_one("SELECT organisation_id FROM projects WHERE project_id = %s", (project_id,))
    if row is None or row["organisation_id"] is None:
        raise ApiError("Hãy điền hồ sơ doanh nghiệp ở Bước 1 trước khi huấn luyện.", 400)
    return row["organisation_id"]


def _next_number(project_id: int) -> int:
    row = get_db().execute_one("SELECT COUNT(*) AS n FROM models WHERE project_id = %s", (project_id,))
    return int(row["n"]) + 1


def start_fit(user_id: int, project_id: int, config_hash: str) -> dict[str, Any]:
    current = get_config(user_id, project_id)
    if not current["confirmed"] or config_hash != current["config_hash"]:
        raise ApiError("Cấu hình chưa được xác nhận hoặc đã thay đổi. Hãy xác nhận cấu hình rồi bắt đầu fit.", 409)
    organisation_id = _organisation_id(project_id)
    snapshot = {**current["spec"], "thresholds": _thresholds(), "config_hash": config_hash}
    number = _next_number(project_id)
    db = get_db()
    if db.execute_one("SELECT 1 AS x FROM pipeline_runs WHERE project_id = %s AND status IN ('queued', 'running', 'cancelling')", (project_id,)):
        raise ApiError("Dự án đang có một lần fit chạy. Hãy đợi hoặc dừng lần đó trước.", 409)
    try:
        run_id = _runs().enqueue(
            user_id, RUN_TYPE, project_id=project_id, entity_type="model", config=snapshot,
            random_seed=number, config_hash=config_hash,
        )
    except DuplicateError:
        raise ApiError("Dự án đang có một lần fit chạy. Hãy đợi hoặc dừng lần đó trước.", 409) from None
    try:
        model_id = _models().create(
            user_id, organisation_id, snapshot["dataset_id"], f"Lần fit #{number}", snapshot,
            project_id=project_id, run_id=run_id, framework=None,
        )
    except Exception:
        _runs().request_cancel(run_id)
        raise
    db.execute_write("UPDATE pipeline_runs SET entity_id = %s WHERE run_id = %s RETURNING run_id", (model_id, run_id))
    ProjectStepRepository(db).set_status(project_id, "modeling", "in_progress", run_id=run_id)
    db.execute_write("UPDATE projects SET updated_at = CURRENT_TIMESTAMP WHERE project_id = %s RETURNING project_id", (project_id,))
    log_activity(user_id, "fit", "fit_started", f"Bắt đầu lần fit #{number}", project_id=project_id, result="running",
                 message="Cấu hình đã xác nhận trước khi chạy", entity_type="model", entity_id=model_id)
    return {"fit_id": model_id, "job_id": str(run_id)}


def _thresholds() -> dict[str, Any]:
    d = settings_service.get_model_defaults()
    return {"rhat_max": d["rhat_max"], "ess_min": d["ess_min"], "divergences_max": d["divergences_max"]}


_JOB_SQL = """
    SELECT r.run_id, r.status, r.stage, r.progress, r.started_at, r.queued_at, r.completed_at, r.duration_seconds,
           r.error_message, r.error_detail, r.project_id, m.model_id, m.status AS model_status,
           (SELECT COUNT(*) FROM models x WHERE x.project_id = m.project_id AND x.model_id <= m.model_id) AS number
    FROM pipeline_runs r
    JOIN models m ON m.run_id = r.run_id
    WHERE r.user_id = %s AND r.run_type = 'fit'
"""


def _elapsed(row: dict[str, Any]) -> int:
    if row["duration_seconds"] is not None:
        return int(row["duration_seconds"])
    start = row["started_at"] or row["queued_at"]
    return max(0, int((datetime.now(timezone.utc) - start).total_seconds())) if row["status"] in ("running", "cancelling") and row["started_at"] else 0


def _stage_states(pct: float, stage_name: str | None, failed: bool) -> list[dict[str, Any]]:
    out, acc = [], 0
    for name, share in STAGES:
        start, end = acc, acc + share
        acc = end
        if pct >= end:
            status = "done"
        elif pct > start or (failed and name == stage_name):
            status = "failed" if failed else "running"
        else:
            status = "pending"
        out.append({"name": name, "status": status, "pct": max(0, min(100, round((pct - start) / (end - start) * 100))), "seconds": share})
    return out


def _job_view(row: dict[str, Any]) -> dict[str, Any]:
    status = STATUS_TO_UI[row["status"]]
    progress = row["progress"] or {}
    pct = 100.0 if status == "succeeded" else float(progress.get("pct", 0))
    elapsed = _elapsed(row)
    eta = int(elapsed * (100 - pct) / pct) if status == "running" and pct >= 5 else None
    detail = row["error_detail"] or {}
    return {
        "job_id": str(row["run_id"]), "fit_id": row["model_id"], "number": int(row["number"]), "status": status,
        "progress": int(pct), "started_at": (row["started_at"] or row["queued_at"]).isoformat(), "elapsed_s": elapsed, "eta_s": eta,
        "divergences_so_far": int(progress.get("divergences", 0)),
        "stages": _stage_states(pct, row["stage"], status == "failed"),
        "error": {"category": detail.get("category", "model"), "message": detail.get("title") or row["error_message"]} if status == "failed" else None,
    }


def _job_row(user_id: int, job_id: str) -> dict[str, Any]:
    if not str(job_id).isdigit():
        raise ApiError("Không tìm thấy job.", 404)
    row = get_db().execute_one(_JOB_SQL + " AND r.run_id = %s", (user_id, int(job_id)))
    if row is None:
        raise ApiError("Không tìm thấy job.", 404)
    return dict(row)


def get_job(user_id: int, job_id: str) -> dict[str, Any]:
    return _job_view(_job_row(user_id, job_id))


def running_job(user_id: int, project_id: int) -> dict[str, Any] | None:
    get_config_owner(user_id, project_id)
    row = get_db().execute_one(
        _JOB_SQL + " AND r.project_id = %s AND r.status IN ('queued', 'running', 'cancelling') ORDER BY r.run_id DESC LIMIT 1", (user_id, project_id)
    )
    return _job_view(dict(row)) if row else None


def get_config_owner(user_id: int, project_id: int) -> None:
    from src.services.projects_service import get_project

    get_project(user_id, project_id)


def list_fits(user_id: int, project_id: int) -> list[dict[str, Any]]:
    get_config_owner(user_id, project_id)
    rows = get_db().execute(_JOB_SQL + " AND r.project_id = %s ORDER BY r.run_id DESC", (user_id, project_id))
    out = []
    for r in rows:
        view = _job_view(dict(r))
        passed = None
        if r["status"] == "succeeded":
            passed = r["model_status"] == "ready"
        out.append({"fit_id": view["fit_id"], "job_id": view["job_id"], "number": view["number"], "started_at": view["started_at"],
                    "elapsed_s": view["elapsed_s"], "status": view["status"], "progress": view["progress"],
                    "has_error": view["status"] == "failed", "passed": passed})
    return out


def cancel_job(user_id: int, job_id: str) -> dict[str, Any]:
    row = _job_row(user_id, job_id)
    if row["status"] not in ("queued", "running"):
        raise ApiError("Job không còn chạy.", 409)
    _runs().request_cancel(row["run_id"])
    log_activity(user_id, "fit", "fit_stop_requested", f"Yêu cầu dừng lần fit #{row['number']}", project_id=row["project_id"], entity_type="model", entity_id=row["model_id"])
    return get_job(user_id, job_id)


def job_error(user_id: int, job_id: str) -> dict[str, Any]:
    row = _job_row(user_id, job_id)
    detail = row["error_detail"]
    if row["status"] != "failed" or not detail:
        raise ApiError("Job này không có lỗi.", 404)
    return detail


def _model_row(user_id: int, fit_id: int) -> dict[str, Any]:
    row = get_db().execute_one("SELECT * FROM models WHERE model_id = %s AND user_id = %s", (fit_id, user_id))
    if row is None:
        raise ApiError("Không tìm thấy lần fit.", 404)
    return dict(row)


def _load_diagnostics(model_id: int) -> dict[str, Any] | None:
    art = get_db().execute_one("SELECT path FROM model_artifacts WHERE model_id = %s AND kind = 'diagnostics'", (model_id,))
    if art is None:
        return None
    from src.services.file_storage import get_storage

    return json.loads(get_storage().read_bytes(art["path"]).decode("utf-8"))


def get_diagnostics(user_id: int, fit_id: int) -> dict[str, Any]:
    model = _model_row(user_id, fit_id)
    data = _load_diagnostics(fit_id)
    if data is None:
        raise ApiError("Lần fit này chưa có kết quả chẩn đoán.", 404)
    number = get_db().execute_one("SELECT COUNT(*) AS n FROM models WHERE project_id = %s AND model_id <= %s", (model["project_id"], fit_id))["n"]
    return {"fit_id": fit_id, "number": int(number), **data, "acknowledged_unreliable": model["unreliable_acknowledged_at"] is not None}


def latest_result(user_id: int, project_id: int) -> dict[str, Any] | None:
    get_config_owner(user_id, project_id)
    row = get_db().execute_one(
        "SELECT model_id, status, unreliable_acknowledged_at FROM models WHERE project_id = %s AND user_id = %s AND status IN ('ready', 'not_converged')"
        " ORDER BY model_id DESC LIMIT 1",
        (project_id, user_id),
    )
    if row is None:
        return None
    number = get_db().execute_one("SELECT COUNT(*) AS n FROM models WHERE project_id = %s AND model_id <= %s", (project_id, row["model_id"]))["n"]
    return {"fit_id": row["model_id"], "number": int(number), "passed": row["status"] == "ready",
            "acknowledged_unreliable": row["unreliable_acknowledged_at"] is not None}


def acknowledge_unreliable(user_id: int, fit_id: int) -> dict[str, Any]:
    model = _model_row(user_id, fit_id)
    if model["status"] != "not_converged":
        raise ApiError("Lần fit này chưa có kết quả chẩn đoán.", 404)
    get_db().execute_write(
        "UPDATE models SET unreliable_acknowledged_at = CURRENT_TIMESTAMP, unreliable_acknowledged_by = %s WHERE model_id = %s RETURNING model_id",
        (user_id, fit_id),
    )
    log_activity(user_id, "decision", "fit_unreliable_acknowledged", "Chọn vẫn xem kết quả dù chẩn đoán chưa đạt (gắn nhãn chưa đáng tin)",
                 project_id=model["project_id"], entity_type="model", entity_id=fit_id)
    return {}
