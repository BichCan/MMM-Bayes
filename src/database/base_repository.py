from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from .connection import DatabaseConnection, get_db


class BaseRepository(ABC):
    def __init__(self, db: DatabaseConnection | None = None) -> None:
        self.db = db or get_db()

    @property
    @abstractmethod
    def table_name(self) -> str:
        ...

    @property
    @abstractmethod
    def primary_key(self) -> str:
        ...

    def get_by_id(self, id: int) -> dict[str, Any] | None:
        sql = f"SELECT * FROM {self.table_name} WHERE {self.primary_key} = %s"
        row = self.db.execute_one(sql, (id,))
        return self._row_to_dict(row)

    def delete(self, id: int) -> bool:
        sql = f"DELETE FROM {self.table_name} WHERE {self.primary_key} = %s"
        rows_affected = self.db.execute_write(sql, (id,))
        return rows_affected > 0

    def count(self) -> int:
        sql = f"SELECT COUNT(*) AS cnt FROM {self.table_name}"
        row = self.db.execute_one(sql)
        return int(row["cnt"]) if row else 0

    def exists(self, id: int) -> bool:
        sql = f"SELECT 1 FROM {self.table_name} WHERE {self.primary_key} = %s LIMIT 1"
        return self.db.execute_one(sql, (id,)) is not None

    @staticmethod
    def _row_to_dict(row: dict[str, Any] | None) -> dict[str, Any] | None:
        if row is None:
            return None
        return dict(row)

    @classmethod
    def _rows_to_dicts(cls, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [dict(r) for r in rows if r is not None]
