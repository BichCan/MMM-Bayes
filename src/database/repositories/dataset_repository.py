from __future__ import annotations

import logging
from typing import Any

from ..base_repository import BaseRepository

logger = logging.getLogger(__name__)


class DatasetRepository(BaseRepository):
    table_name = "datasets"
    primary_key = "dataset_id"

    def create(
        self,
        user_id: int,
        name: str,
        file_name: str,
        file_path: str,
        description: str | None = None,
        file_size_bytes: int | None = None,
        file_hash: str | None = None,
        file_format: str | None = "csv",
        storage_backend: str = "local",
        storage_key: str | None = None,
        **kwargs: Any,
    ) -> int:
        sql = """
            INSERT INTO datasets (
                user_id, name, description,
                file_name, file_path, file_size_bytes, file_hash, file_format,
                storage_backend, storage_key, status, created_at, updated_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'pending', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            RETURNING dataset_id;
        """
        dataset_id = self.db.execute_write(
            sql,
            (
                user_id,
                name,
                description,
                file_name,
                file_path,
                file_size_bytes,
                file_hash,
                file_format,
                storage_backend,
                storage_key,
            ),
        )
        logger.info("Created dataset '%s' (ID: %d)", name, dataset_id)
        return dataset_id

    def update_status(
        self, dataset_id: int, status: str, error_message: str | None = None
    ) -> bool:
        sql = """
            UPDATE datasets
            SET status = %s, error_message = %s, updated_at = CURRENT_TIMESTAMP
            WHERE dataset_id = %s
        """
        return self.db.execute_write(sql, (status, error_message, dataset_id)) > 0

    def update_profile(self, dataset_id: int, **profile: Any) -> bool:
        allowed_fields = {
            "n_rows",
            "n_columns",
            "date_range_start",
            "date_range_end",
            "time_granularity",
            "file_size_bytes",
            "file_format",
        }
        updates = {k: v for k, v in profile.items() if k in allowed_fields}
        if not updates:
            return False

        set_clause = ", ".join(f"{k} = %s" for k in updates.keys())
        params = list(updates.values()) + [dataset_id]
        sql = f"UPDATE datasets SET {set_clause}, updated_at = CURRENT_TIMESTAMP WHERE dataset_id = %s"
        return self.db.execute_write(sql, tuple(params)) > 0

    def get_by_user(self, user_id: int, status: str | None = None) -> list[dict[str, Any]]:
        if status:
            sql = "SELECT * FROM datasets WHERE user_id = %s AND status = %s ORDER BY dataset_id DESC"
            rows = self.db.execute(sql, (user_id, status))
        else:
            sql = "SELECT * FROM datasets WHERE user_id = %s ORDER BY dataset_id DESC"
            rows = self.db.execute(sql, (user_id,))
        return self._rows_to_dicts(rows)

    def get_by_organisation(self, organisation_id: int) -> list[dict[str, Any]]:
        sql = """
            SELECT DISTINCT d.* FROM datasets d
            JOIN projects p ON p.dataset_id = d.dataset_id
            WHERE p.organisation_id = %s
            ORDER BY d.dataset_id DESC
        """
        rows = self.db.execute(sql, (organisation_id,))
        return self._rows_to_dicts(rows)

    def get_ready_datasets(self, user_id: int) -> list[dict[str, Any]]:
        return self.get_by_user(user_id, status="ready")
