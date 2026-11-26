from __future__ import annotations

from typing import Any

from src.database import get_db


def get_dashboard_overview(user_id: int) -> dict[str, Any]:
    db = get_db()

    project_counts = db.execute_one(
        """
        SELECT COUNT(*) FILTER (WHERE status = 'active') AS active_projects
        FROM projects
        WHERE user_id = %s
        """,
        (user_id,),
    ) or {}

    dataset_counts = db.execute_one(
        """
        SELECT COUNT(*) AS dataset_count,
               COALESCE(SUM(file_size_bytes), 0) AS dataset_bytes
        FROM datasets
        WHERE user_id = %s
        """,
        (user_id,),
    ) or {}

    model_counts = db.execute_one(
        """
        SELECT COUNT(*) FILTER (WHERE status = 'ready') AS completed_models,
               COUNT(*) FILTER (WHERE status = 'training') AS running_models,
               COUNT(*) FILTER (WHERE status = 'pending') AS pending_models,
               COUNT(*) FILTER (WHERE status = 'failed') AS failed_models
        FROM models
        WHERE user_id = %s
        """,
        (user_id,),
    ) or {}

    reliability = db.execute_one(
        """
        SELECT AVG(mm.metric_value) AS average_rhat
        FROM model_metrics mm
        JOIN models m ON m.model_id = mm.model_id
        WHERE m.user_id = %s
          AND m.status = 'ready'
          AND mm.fold = 0
          AND LOWER(REPLACE(mm.metric_name, '-', '_')) IN ('rhat', 'r_hat', 'r_hat_max')
        """,
        (user_id,),
    ) or {}

    spend_rows = db.execute(
        """
        SELECT COALESCE(NULLIF(o.currency, ''), '—') AS currency,
               COALESCE(SUM(roi.spend), 0) AS total_spend,
               COUNT(DISTINCT roi.channel_name) AS channel_count
        FROM models m
        JOIN model_roi roi ON roi.model_id = m.model_id
        LEFT JOIN organisations o ON o.organisation_id = m.organisation_id
        WHERE m.user_id = %s
          AND (roi.level IS NULL OR roi.level = 'global')
        GROUP BY COALESCE(NULLIF(o.currency, ''), '—')
        ORDER BY currency
        """,
        (user_id,),
    )

    recent_projects = db.execute(
        """
        SELECT p.project_id,
               p.name,
               p.status AS project_status,
               p.updated_at,
               latest.model_id,
               latest.model_name,
               latest.model_status,
               latest.model_updated_at,
               metrics.rhat,
               metrics.mape,
               channels.channel_names
        FROM projects p
        LEFT JOIN LATERAL (
            SELECT m.model_id,
                   m.name AS model_name,
                   m.status AS model_status,
                   m.updated_at AS model_updated_at
            FROM models m
            WHERE m.project_id = p.project_id
              AND m.user_id = p.user_id
            ORDER BY m.updated_at DESC, m.model_id DESC
            LIMIT 1
        ) latest ON TRUE
        LEFT JOIN LATERAL (
            SELECT MAX(mm.metric_value) FILTER (
                       WHERE LOWER(REPLACE(mm.metric_name, '-', '_')) IN ('rhat', 'r_hat', 'r_hat_max')
                   ) AS rhat,
                   MAX(mm.metric_value) FILTER (
                       WHERE LOWER(REPLACE(mm.metric_name, '-', '_')) IN ('mape', 'mean_absolute_percentage_error')
                   ) AS mape
            FROM model_metrics mm
            WHERE mm.model_id = latest.model_id
              AND mm.fold = 0
        ) metrics ON TRUE
        LEFT JOIN LATERAL (
            SELECT STRING_AGG(DISTINCT roi.channel_name, ', ' ORDER BY roi.channel_name) AS channel_names
            FROM model_roi roi
            WHERE roi.model_id = latest.model_id
              AND (roi.level IS NULL OR roi.level = 'global')
        ) channels ON TRUE
        WHERE p.user_id = %s
          AND COALESCE(p.status, 'active') <> 'archived'
        ORDER BY p.updated_at DESC NULLS LAST, p.project_id DESC
        LIMIT 10
        """,
        (user_id,),
    )

    activity = db.execute(
        """
        SELECT r.run_id,
               r.run_type,
               r.entity_type,
               r.status,
               r.error_message,
               r.started_at,
               r.completed_at,
               r.duration_seconds,
               COALESCE(p.name, m.name, d.name) AS entity_name
        FROM pipeline_runs r
        LEFT JOIN projects p
          ON LOWER(COALESCE(r.entity_type, '')) = 'project'
         AND p.project_id = r.entity_id
         AND p.user_id = r.user_id
        LEFT JOIN models m
          ON LOWER(COALESCE(r.entity_type, '')) = 'model'
         AND m.model_id = r.entity_id
         AND m.user_id = r.user_id
        LEFT JOIN datasets d
          ON LOWER(COALESCE(r.entity_type, '')) = 'dataset'
         AND d.dataset_id = r.entity_id
         AND d.user_id = r.user_id
        WHERE r.user_id = %s
        ORDER BY COALESCE(r.started_at, r.queued_at) DESC, r.run_id DESC
        LIMIT 8
        """,
        (user_id,),
    )

    return {
        "summary": {
            "activeProjects": int(project_counts.get("active_projects") or 0),
            "datasets": int(dataset_counts.get("dataset_count") or 0),
            "datasetBytes": int(dataset_counts.get("dataset_bytes") or 0),
            "completedModels": int(model_counts.get("completed_models") or 0),
            "runningModels": int(model_counts.get("running_models") or 0),
            "pendingModels": int(model_counts.get("pending_models") or 0),
            "failedModels": int(model_counts.get("failed_models") or 0),
            "averageRhat": float(reliability["average_rhat"]) if reliability.get("average_rhat") is not None else None,
            "spendByCurrency": [
                {
                    "currency": row.get("currency") or "—",
                    "totalSpend": float(row.get("total_spend") or 0),
                    "channelCount": int(row.get("channel_count") or 0),
                }
                for row in spend_rows
            ],
        },
        "recentProjects": [dict(row) for row in recent_projects],
        "activity": [dict(row) for row in activity],
    }
