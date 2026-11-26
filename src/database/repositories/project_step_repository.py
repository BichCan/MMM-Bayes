from __future__ import annotations

import logging
from typing import Any

from psycopg2.extras import RealDictCursor

from ..base_repository import BaseRepository
from ..exceptions import NotFoundError, ValidationError

logger = logging.getLogger(__name__)

STEP_ORDER = (
    "upload_mapping",
    "data_quality",
    "feature_engineering",
    "modeling",
    "reporting",
    "optimization",
)
STEP_STATUSES = ("not_started", "in_progress", "done", "stale", "error")


class ProjectStepRepository(BaseRepository):
    table_name = "project_steps"
    primary_key = "project_id"

    def get_steps(self, project_id: int) -> list[dict[str, Any]]:
        sql = """
            SELECT * FROM project_steps
            WHERE project_id = %s
            ORDER BY array_position(%s::text[], step::text)
        """
        return self._rows_to_dicts(self.db.execute(sql, (project_id, list(STEP_ORDER))))

    def set_status(
        self,
        project_id: int,
        step: str,
        status: str,
        *,
        dataset_id: int | None = None,
        run_id: int | None = None,
        message: str | None = None,
    ) -> list[str]:
        if step not in STEP_ORDER:
            raise ValidationError(f"unknown step: {step}")
        if status not in STEP_STATUSES:
            raise ValidationError(f"unknown step status: {status}")

        later_steps = list(STEP_ORDER[STEP_ORDER.index(step) + 1:])
        stale_message = f"Bước {step} đã thay đổi kết quả"
        with self.db.transaction() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                UPDATE project_steps
                SET status = %s,
                    dataset_id = COALESCE(%s, dataset_id),
                    run_id = COALESCE(%s, run_id),
                    message = %s,
                    updated_at = CURRENT_TIMESTAMP
                WHERE project_id = %s AND step = %s
                RETURNING step
                """,
                (status, dataset_id, run_id, message, project_id, step),
            )
            if cur.fetchone() is None:
                raise NotFoundError(f"project {project_id} has no step {step}")
            if status != "done" or not later_steps:
                return []
            cur.execute(
                """
                UPDATE project_steps
                SET status = 'stale', message = %s, updated_at = CURRENT_TIMESTAMP
                WHERE project_id = %s AND step = ANY(%s) AND status = 'done'
                RETURNING step
                """,
                (stale_message, project_id, later_steps),
            )
            stale = [r["step"] for r in cur.fetchall()]
        if stale:
            logger.info("Project %d: steps marked stale after %s: %s", project_id, step, stale)
        return stale
