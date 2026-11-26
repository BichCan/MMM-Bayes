from __future__ import annotations

import json
import logging
from typing import Any

from psycopg2.extras import RealDictCursor

from ..base_repository import BaseRepository
from ..exceptions import NotFoundError, ValidationError

logger = logging.getLogger(__name__)

ACTIVE_STATUSES = ("running", "cancelling")
FINAL_STATUSES = ("succeeded", "failed", "cancelled")
MODEL_FINAL_STATUSES = ("ready", "not_converged", "failed", "cancelled")
_DEFAULT_MODEL_STATUS = {"succeeded": "ready", "failed": "failed", "cancelled": "cancelled"}
STALE_ERROR_MESSAGE = "Worker dừng giữa chừng (không còn heartbeat)"


class PipelineRunRepository(BaseRepository):
    table_name = "pipeline_runs"
    primary_key = "run_id"


    def enqueue(
        self,
        user_id: int,
        run_type: str,
        *,
        project_id: int | None = None,
        entity_type: str | None = None,
        entity_id: int | None = None,
        config: dict[str, Any] | None = None,
        code_version: str | None = None,
        random_seed: int | None = None,
        attempt: int = 1,
        config_hash: str | None = None,
    ) -> int:
        sql = """
            INSERT INTO pipeline_runs (
                user_id, run_type, project_id, entity_type, entity_id,
                config_json, code_version, random_seed, attempt, config_hash, status
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'queued')
            RETURNING run_id
        """
        run_id = self.db.execute_write(
            sql,
            (
                user_id,
                run_type,
                project_id,
                entity_type,
                entity_id,
                json.dumps(config) if config is not None else None,
                code_version,
                random_seed,
                attempt,
                config_hash,
            ),
        )
        logger.info("Queued %s job %d (project %s)", run_type, run_id, project_id)
        return run_id

    def request_cancel(self, run_id: int) -> str:
        sql = """
            UPDATE pipeline_runs
            SET cancel_requested = TRUE,
                status = CASE status
                    WHEN 'queued' THEN 'cancelled'
                    WHEN 'running' THEN 'cancelling'
                    ELSE status END,
                completed_at = CASE WHEN status = 'queued' THEN CURRENT_TIMESTAMP ELSE completed_at END
            WHERE run_id = %s
            RETURNING status
        """
        with self.db.transaction() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql, (run_id,))
            row = cur.fetchone()
            if row is None:
                raise NotFoundError(f"pipeline run {run_id} not found")
            if row["status"] == "cancelled":
                self._sync_model(cur, run_id, "cancelled")
            return row["status"]

    def rerun(self, run_id: int) -> int:
        old = self.get_by_id(run_id)
        if old is None:
            raise NotFoundError(f"pipeline run {run_id} not found")
        if old["status"] not in FINAL_STATUSES:
            raise ValidationError(f"pipeline run {run_id} is still {old['status']}")
        return self.enqueue(
            old["user_id"],
            old["run_type"],
            project_id=old["project_id"],
            entity_type=old["entity_type"],
            entity_id=old["entity_id"],
            config=old["config_json"],
            code_version=old["code_version"],
            random_seed=old["random_seed"],
            attempt=old["attempt"] + 1,
            config_hash=old["config_hash"],
        )


    def claim_next(self, worker_id: str, run_types: list[str] | None = None) -> dict[str, Any] | None:
        type_filter = "AND run_type = ANY(%s)" if run_types else ""
        sql = f"""
            UPDATE pipeline_runs
            SET status = 'running',
                worker_id = %s,
                started_at = CURRENT_TIMESTAMP,
                heartbeat_at = CURRENT_TIMESTAMP
            WHERE run_id = (
                SELECT run_id FROM pipeline_runs
                WHERE status = 'queued' {type_filter}
                ORDER BY queued_at, run_id
                FOR UPDATE SKIP LOCKED
                LIMIT 1
            )
            RETURNING *
        """
        params: tuple[Any, ...] = (worker_id, run_types) if run_types else (worker_id,)
        with self.db.transaction() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql, params)
            row = cur.fetchone()
            if row is not None:
                cur.execute(
                    "UPDATE models SET status = 'training', started_at = CURRENT_TIMESTAMP,"
                    " updated_at = CURRENT_TIMESTAMP WHERE run_id = %s AND status = 'pending'",
                    (row["run_id"],),
                )
        return self._row_to_dict(row)

    def heartbeat(
        self,
        run_id: int,
        worker_id: str,
        stage: str | None = None,
        progress: dict[str, Any] | None = None,
        library_versions: dict[str, str] | None = None,
    ) -> bool | None:
        sql = """
            UPDATE pipeline_runs
            SET heartbeat_at = CURRENT_TIMESTAMP,
                stage = COALESCE(%s, stage),
                progress = COALESCE(%s::jsonb, progress),
                library_versions = COALESCE(%s::jsonb, library_versions)
            WHERE run_id = %s AND worker_id = %s AND status IN ('running', 'cancelling')
            RETURNING cancel_requested
        """
        row = self.db.execute_one(
            sql,
            (
                stage,
                json.dumps(progress) if progress is not None else None,
                json.dumps(library_versions) if library_versions is not None else None,
                run_id,
                worker_id,
            ),
        )
        return None if row is None else bool(row["cancel_requested"])

    def finish(
        self,
        run_id: int,
        worker_id: str,
        status: str,
        error_message: str | None = None,
        model_status: str | None = None,
        error_detail: dict[str, Any] | None = None,
    ) -> bool:
        if status not in FINAL_STATUSES:
            raise ValidationError(f"invalid final status: {status}")
        target_model_status = model_status or _DEFAULT_MODEL_STATUS[status]
        if target_model_status not in MODEL_FINAL_STATUSES:
            raise ValidationError(f"invalid model status: {target_model_status}")

        sql = """
            UPDATE pipeline_runs
            SET status = %s,
                error_message = %s,
                error_detail = %s::jsonb,
                completed_at = CURRENT_TIMESTAMP,
                duration_seconds = EXTRACT(EPOCH FROM (CURRENT_TIMESTAMP - started_at))
            WHERE run_id = %s AND worker_id = %s AND status IN ('running', 'cancelling')
            RETURNING run_id
        """
        with self.db.transaction() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            detail = json.dumps(error_detail) if error_detail is not None else None
            cur.execute(sql, (status, error_message, detail, run_id, worker_id))
            if cur.fetchone() is None:
                logger.warning("Worker %s no longer owns run %d", worker_id, run_id)
                return False
            self._sync_model(cur, run_id, target_model_status, error_message)
        return True

    def fail_stale(self, stale_after_seconds: int) -> list[int]:
        if stale_after_seconds <= 0:
            raise ValidationError("stale_after_seconds must be positive")
        sql = """
            UPDATE pipeline_runs
            SET status = 'failed',
                error_message = %s,
                completed_at = CURRENT_TIMESTAMP
            WHERE status IN ('running', 'cancelling')
              AND COALESCE(heartbeat_at, started_at, queued_at)
                  < CURRENT_TIMESTAMP - make_interval(secs => %s)
            RETURNING run_id
        """
        with self.db.transaction() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql, (STALE_ERROR_MESSAGE, stale_after_seconds))
            run_ids = [r["run_id"] for r in cur.fetchall()]
            for run_id in run_ids:
                self._sync_model(cur, run_id, "failed", STALE_ERROR_MESSAGE)
        if run_ids:
            logger.warning("Marked stale runs as failed: %s", run_ids)
        return run_ids


    def get_by_project(self, project_id: int, limit: int = 50) -> list[dict[str, Any]]:
        sql = """
            SELECT * FROM pipeline_runs
            WHERE project_id = %s
            ORDER BY queued_at DESC, run_id DESC
            LIMIT %s
        """
        return self._rows_to_dicts(self.db.execute(sql, (project_id, limit)))

    @staticmethod
    def _sync_model(cur: RealDictCursor, run_id: int, status: str, error_message: str | None = None) -> None:
        cur.execute(
            """
            UPDATE models
            SET status = %s,
                error_message = COALESCE(%s, error_message),
                completed_at = CURRENT_TIMESTAMP,
                updated_at = CURRENT_TIMESTAMP
            WHERE run_id = %s AND status IN ('pending', 'training')
            """,
            (status, error_message, run_id),
        )
