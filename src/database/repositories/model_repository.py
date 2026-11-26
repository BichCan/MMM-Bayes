from __future__ import annotations

import json
import logging
from typing import Any

from ..base_repository import BaseRepository
from ..exceptions import ValidationError

logger = logging.getLogger(__name__)

MODEL_STATUSES = ("pending", "training", "ready", "not_converged", "cancelled", "failed")


class ModelRepository(BaseRepository):
    table_name = "models"
    primary_key = "model_id"

    def create(
        self,
        user_id: int,
        organisation_id: int,
        dataset_id: int,
        name: str,
        config_json: str | dict[str, Any],
        project_id: int | None = None,
        description: str | None = None,
        model_type: str = "hierarchical_bayesian",
        framework: str = "meridian",
        hierarchy_structure: str | None = None,
        run_id: int | None = None,
        **kwargs: Any,
    ) -> int:
        cfg_str = config_json if isinstance(config_json, str) else json.dumps(config_json)
        sql = """
            INSERT INTO models (
                user_id, organisation_id, project_id, dataset_id,
                name, description, model_type, framework,
                config_json, hierarchy_structure, run_id, status, progress_pct,
                created_at, updated_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'pending', 0.0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            RETURNING model_id;
        """
        model_id = self.db.execute_write(
            sql,
            (
                user_id,
                organisation_id,
                project_id,
                dataset_id,
                name,
                description,
                model_type,
                framework,
                cfg_str,
                hierarchy_structure,
                run_id,
            ),
        )
        logger.info("Created model entry '%s' (ID: %d)", name, model_id)
        return model_id

    def update_status(
        self, model_id: int, status: str, error_message: str | None = None
    ) -> bool:
        if status not in MODEL_STATUSES:
            raise ValidationError(f"invalid model status: {status}")
        sql = """
            UPDATE models
            SET status = %s, error_message = %s, updated_at = CURRENT_TIMESTAMP
            WHERE model_id = %s
        """
        return self.db.execute_write(sql, (status, error_message, model_id)) > 0

    def update_progress(self, model_id: int, progress_pct: float) -> bool:
        sql = """
            UPDATE models
            SET progress_pct = %s, updated_at = CURRENT_TIMESTAMP
            WHERE model_id = %s
        """
        return self.db.execute_write(sql, (progress_pct, model_id)) > 0

    def mark_completed(
        self,
        model_id: int,
        duration_seconds: float,
        artifact_path: str | None = None,
        trace_path: str | None = None,
        n_observations: int | None = None,
        n_parameters: int | None = None,
        convergence_ok: bool | None = None,
    ) -> bool:
        status = "not_converged" if convergence_ok is False else "ready"
        sql = """
            UPDATE models
            SET status = %s,
                convergence_ok = %s,
                progress_pct = 100.0,
                completed_at = CURRENT_TIMESTAMP,
                training_duration_seconds = %s,
                artifact_path = %s,
                trace_path = %s,
                n_observations = %s,
                n_parameters = %s,
                updated_at = CURRENT_TIMESTAMP
            WHERE model_id = %s
        """
        return (
            self.db.execute_write(
                sql,
                (
                    status,
                    convergence_ok,
                    duration_seconds,
                    artifact_path,
                    trace_path,
                    n_observations,
                    n_parameters,
                    model_id,
                ),
            )
            > 0
        )

    def get_by_user(
        self, user_id: int, status: str | None = None
    ) -> list[dict[str, Any]]:
        if status:
            sql = "SELECT * FROM models WHERE user_id = %s AND status = %s ORDER BY model_id DESC"
            rows = self.db.execute(sql, (user_id, status))
        else:
            sql = "SELECT * FROM models WHERE user_id = %s ORDER BY model_id DESC"
            rows = self.db.execute(sql, (user_id,))
        return self._rows_to_dicts(rows)

    def get_by_project(self, project_id: int) -> list[dict[str, Any]]:
        sql = "SELECT * FROM models WHERE project_id = %s ORDER BY model_id DESC"
        rows = self.db.execute(sql, (project_id,))
        return self._rows_to_dicts(rows)


    def save_metrics(self, model_id: int, metrics: dict[str, Any], fold: int = 0) -> bool:
        with self.db.transaction():
            for name, val in metrics.items():
                if isinstance(val, dict):
                    m_val = val.get("value")
                    m_std = val.get("std")
                    ci_l = val.get("ci_lower")
                    ci_u = val.get("ci_upper")
                else:
                    m_val = float(val) if val is not None else None
                    m_std = None
                    ci_l = None
                    ci_u = None

                sql = """
                    INSERT INTO model_metrics (
                        model_id, metric_name, fold, metric_value, metric_std,
                        ci_lower, ci_upper, computed_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, CURRENT_TIMESTAMP)
                    ON CONFLICT(model_id, metric_name, fold) DO UPDATE SET
                        metric_value = EXCLUDED.metric_value,
                        metric_std = EXCLUDED.metric_std,
                        ci_lower = EXCLUDED.ci_lower,
                        ci_upper = EXCLUDED.ci_upper,
                        computed_at = EXCLUDED.computed_at
                """
                self.db.execute_write(sql, (model_id, name, fold, m_val, m_std, ci_l, ci_u))
        return True

    def get_metrics(self, model_id: int, fold: int = 0) -> dict[str, float | None]:
        sql = "SELECT metric_name, metric_value FROM model_metrics WHERE model_id = %s AND fold = %s"
        rows = self.db.execute(sql, (model_id, fold))
        return {r["metric_name"]: r["metric_value"] for r in rows}


    def save_coefficients(
        self, model_id: int, coefs: list[dict[str, Any]]
    ) -> bool:
        sql = """
            INSERT INTO model_coefficients (
                model_id, channel_name, parameter_name, level, level_value,
                mean, std, median, ci_lower, ci_upper, computed_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, CURRENT_TIMESTAMP)
        """
        with self.db.transaction():
            for c in coefs:
                self.db.execute_write(
                    sql,
                    (
                        model_id,
                        c.get("channel_name") or c.get("channel"),
                        c.get("parameter_name") or "roi",
                        c.get("level", "global"),
                        c.get("level_value"),
                        c.get("mean"),
                        c.get("std"),
                        c.get("median"),
                        c.get("ci_lower"),
                        c.get("ci_upper"),
                    ),
                )
        return True

    def get_coefficients(
        self, model_id: int, channel: str | None = None
    ) -> list[dict[str, Any]]:
        if channel:
            sql = "SELECT * FROM model_coefficients WHERE model_id = %s AND channel_name = %s"
            rows = self.db.execute(sql, (model_id, channel))
        else:
            sql = "SELECT * FROM model_coefficients WHERE model_id = %s"
            rows = self.db.execute(sql, (model_id,))
        return self._rows_to_dicts(rows)


    def save_roi(self, model_id: int, roi_data: list[dict[str, Any]]) -> bool:
        sql = """
            INSERT INTO model_roi (
                model_id, channel_name, level, level_value,
                roi_mean, roi_std, roi_ci_lower, roi_ci_upper,
                incremental_revenue, spend, period_start, period_end,
                hdi_prob, mroi_mean, mroi_ci_lower, mroi_ci_upper,
                prob_roi_gt_1, evidence_status, contribution_pct_mean,
                contribution_pct_ci_lower, contribution_pct_ci_upper, computed_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                      %s, %s, %s, %s, %s, %s, %s, %s, %s, CURRENT_TIMESTAMP)
        """
        with self.db.transaction():
            for r in roi_data:
                self.db.execute_write(
                    sql,
                    (
                        model_id,
                        r.get("channel_name") or r.get("channel"),
                        r.get("level", "global"),
                        r.get("level_value"),
                        r.get("roi_mean"),
                        r.get("roi_std"),
                        r.get("roi_ci_lower"),
                        r.get("roi_ci_upper"),
                        r.get("incremental_revenue"),
                        r.get("spend"),
                        r.get("period_start"),
                        r.get("period_end"),
                        r.get("hdi_prob"),
                        r.get("mroi_mean"),
                        r.get("mroi_ci_lower"),
                        r.get("mroi_ci_upper"),
                        r.get("prob_roi_gt_1"),
                        r.get("evidence_status"),
                        r.get("contribution_pct_mean"),
                        r.get("contribution_pct_ci_lower"),
                        r.get("contribution_pct_ci_upper"),
                    ),
                )
        return True

    def get_roi(
        self, model_id: int, level: str | None = None
    ) -> list[dict[str, Any]]:
        if level:
            sql = "SELECT * FROM model_roi WHERE model_id = %s AND level = %s ORDER BY roi_mean DESC"
            rows = self.db.execute(sql, (model_id, level))
        else:
            sql = "SELECT * FROM model_roi WHERE model_id = %s ORDER BY roi_mean DESC"
            rows = self.db.execute(sql, (model_id,))
        return self._rows_to_dicts(rows)
