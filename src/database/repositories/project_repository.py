from __future__ import annotations

import json
import logging
from typing import Any

from ..base_repository import BaseRepository

logger = logging.getLogger(__name__)


class ProjectRepository(BaseRepository):
    table_name = "projects"
    primary_key = "project_id"

    def create(
        self,
        user_id: int,
        name: str,
        organisation_id: int | None = None,
        description: str | None = None,
        tags: list[str] | None = None,
        color: str | None = None,
        is_quick_analysis: bool = False,
        **kwargs: Any,
    ) -> int:
        tags_json = json.dumps(tags or [])
        sql = """
            INSERT INTO projects (
                user_id, organisation_id, name, description, tags, color,
                status, is_quick_analysis, created_at, updated_at
            ) VALUES (%s, %s, %s, %s, %s, %s, 'draft', %s, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            RETURNING project_id;
        """
        project_id = self.db.execute_write(
            sql,
            (user_id, organisation_id, name, description, tags_json, color, is_quick_analysis),
        )
        logger.info("Created project '%s' (ID: %d)", name, project_id)
        return project_id

    def get_by_user(
        self, user_id: int, status: str | None = None
    ) -> list[dict[str, Any]]:
        if status:
            sql = "SELECT * FROM projects WHERE user_id = %s AND status = %s ORDER BY project_id DESC"
            rows = self.db.execute(sql, (user_id, status))
        else:
            sql = "SELECT * FROM projects WHERE user_id = %s ORDER BY project_id DESC"
            rows = self.db.execute(sql, (user_id,))
        return self._rows_to_dicts(rows)

    def archive(self, project_id: int) -> bool:
        sql = """
            UPDATE projects
            SET archived_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP
            WHERE project_id = %s
        """
        return self.db.execute_write(sql, (project_id,)) > 0

    def set_dataset(self, project_id: int, dataset_id: int | None) -> bool:
        sql = """
            UPDATE projects SET dataset_id = %s, updated_at = CURRENT_TIMESTAMP
            WHERE project_id = %s
        """
        return self.db.execute_write(sql, (dataset_id, project_id)) > 0

    def set_organisation(self, project_id: int, organisation_id: int) -> bool:
        sql = """
            UPDATE projects SET organisation_id = %s, updated_at = CURRENT_TIMESTAMP
            WHERE project_id = %s
        """
        return self.db.execute_write(sql, (organisation_id, project_id)) > 0

    def get_dataset(self, project_id: int) -> dict[str, Any] | None:
        sql = """
            SELECT d.* FROM datasets d
            JOIN projects p ON p.dataset_id = d.dataset_id
            WHERE p.project_id = %s
        """
        return self._row_to_dict(self.db.execute_one(sql, (project_id,)))
