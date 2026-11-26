from __future__ import annotations

from typing import Any

from src.database import get_db

STATUSES = ("completed", "processing", "draft", "warning", "error")


def classify_project(row: dict[str, Any]) -> str:
    if row.get("active_runs") or row.get("model_status") in {"pending", "training"}:
        return "processing"
    if row.get("error_steps") or row.get("model_status") == "failed":
        return "error"
    if row.get("stale_steps") or row.get("model_status") == "not_converged":
        return "warning"
    if row.get("model_status") == "ready":
        return "completed"
    return "draft"


def build_overview(rows: list[dict[str, Any]]) -> dict[str, Any]:
    by_status = dict.fromkeys(STATUSES, 0)
    running: dict[str, Any] | None = None
    running_fits = 0
    for row in rows:
        status = classify_project(row)
        by_status[status] += 1
        if row.get("model_status") == "training" or row.get("active_runs"):
            running_fits += 1
            if running is None:
                progress = float(row.get("progress_pct") or 0) / 100
                running = {"id": row["project_id"], "name": row["name"], "progress": min(max(progress, 0.0), 1.0)}
    return {
        "projects_total": len(rows),
        "by_status": by_status,
        "trusted_projects": by_status["completed"],
        "running_fits": running_fits,
        "running_fit_project": running,
        "needs_attention": {"data_warnings": by_status["warning"], "errors": by_status["error"]},
    }


def fetch_project_rows(user_id: int, project_id: int | None = None) -> list[dict[str, Any]]:
    extra = "AND p.project_id = %s" if project_id is not None else ""
    params: tuple[Any, ...] = (user_id,) if project_id is None else (user_id, project_id)
    rows = get_db().execute(
        f"""
        SELECT p.project_id,
               p.name,
               p.description,
               p.updated_at,
               p.organisation_id,
               p.dataset_id,
               latest.status AS model_status,
               latest.progress_pct,
               (SELECT COUNT(*) FROM pipeline_runs r
                 WHERE r.project_id = p.project_id
                   AND r.user_id = p.user_id
                   AND r.status IN ('queued', 'running', 'cancelling')) AS active_runs,
               (SELECT COUNT(*) FROM project_steps s
                 WHERE s.project_id = p.project_id AND s.status = 'error') AS error_steps,
               (SELECT COUNT(*) FROM project_steps s
                 WHERE s.project_id = p.project_id AND s.status = 'stale') AS stale_steps
        FROM projects p
        LEFT JOIN LATERAL (
            SELECT m.status, m.progress_pct
            FROM models m
            WHERE m.project_id = p.project_id AND m.user_id = p.user_id
            ORDER BY m.updated_at DESC, m.model_id DESC
            LIMIT 1
        ) latest ON TRUE
        WHERE p.user_id = %s
          AND p.archived_at IS NULL
          {extra}
        ORDER BY p.updated_at DESC NULLS LAST, p.project_id DESC
        """,
        params,
    )
    return [dict(row) for row in rows]


def get_overview(user_id: int) -> dict[str, Any]:
    return build_overview(fetch_project_rows(user_id))
