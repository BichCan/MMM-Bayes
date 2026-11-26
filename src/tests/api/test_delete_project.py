from __future__ import annotations

from contextlib import contextmanager

import pytest

from src.api.errors import database_error_response
from src.database import ConnectionLostError, DatabaseError, DuplicateError, ValidationError
from src.services import projects_service as ps
from src.services import quality_service as qs


class FakeCursor:
    def __init__(self, log: list[str]) -> None:
        self.log, self.last = log, ""

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=()):
        self.last = sql
        self.log.append(" ".join(sql.split()[:3]))

    def fetchall(self):
        if "model_artifacts" in self.last:
            return [{"path": "models/1.nc"}]
        if "data_fixes" in self.last:
            return [{"dataset_id": 49, "storage_key": "versions/49.parquet"}]
        return []


class FakeDb:
    def __init__(self) -> None:
        self.log: list[str] = []
        self.committed = False

    @contextmanager
    def transaction(self):
        class Conn:
            def cursor(_, **kw):
                return FakeCursor(self.log)

        yield Conn()
        self.committed = True
        self.log.append("COMMIT")


def test_one_transaction_with_fits_deleted_before_versions(monkeypatch):
    db = FakeDb()
    deleted: list[str] = []
    monkeypatch.setattr(ps, "get_project", lambda user_id, project_id: {"name": "P"})
    monkeypatch.setattr(ps, "get_db", lambda: db)
    monkeypatch.setattr(ps, "log_activity", lambda *a, **k: None)
    monkeypatch.setattr(qs, "delete_stored", lambda keys: deleted.extend(k for k in keys if db.committed))
    ps.delete_project(1, 22)
    writes = [s for s in db.log if not s.startswith("SELECT")]
    assert writes == ["DELETE FROM models", "UPDATE project_steps SET", "DELETE FROM datasets", "DELETE FROM projects", "COMMIT"]
    assert deleted == ["models/1.nc", "versions/49.parquet"]


def test_reset_keeps_versions_a_fit_was_trained_on():
    assert "NOT EXISTS (SELECT 1 FROM models" in qs.NOT_USED_BY_MODELS


@pytest.mark.parametrize("exc,status", [
    (ConnectionLostError("down"), 503),
    (DuplicateError("dup"), 409),
    (ValidationError("fk"), 409),
    (DatabaseError("other"), 500),
])
def test_only_a_lost_connection_is_reported_as_one(exc, status):
    message, code = database_error_response(exc)
    assert code == status
    assert ("kết nối" in message) == (status == 503)


class RenameDb:
    def __init__(self) -> None:
        self.writes: list[tuple] = []

    def execute_write(self, sql, params=()):
        self.writes.append(params)
        return 1


@pytest.fixture
def rename(monkeypatch):
    db, logs = RenameDb(), []
    monkeypatch.setattr(ps, "get_project", lambda user_id, project_id: {"name": "Cũ", "description": "Mô tả"})
    monkeypatch.setattr(ps, "get_db", lambda: db)
    monkeypatch.setattr(ps, "log_activity", lambda *a, **k: logs.append(a[3]))
    return db, logs


def test_rename_keeps_fields_left_out_and_logs_the_change(rename):
    db, logs = rename
    ps.update_project(1, 5, {"name": "  Mới  "})
    assert db.writes == [("Mới", "Mô tả", 5, 1)]
    assert logs == ["Đổi tên dự án “Cũ” thành “Mới”"]


@pytest.mark.parametrize("body", [{"name": ""}, {"name": "   "}, {"name": "x" * 256}])
def test_rename_rejects_empty_or_too_long_names(rename, body):
    from src.api.errors import ApiError

    db, _ = rename
    with pytest.raises(ApiError):
        ps.update_project(1, 5, body)
    assert db.writes == []


def test_changing_step2_data_drops_the_revenue_decisions(monkeypatch):
    sqls: list[str] = []

    class Db:
        def execute_write(self, sql, params=()):
            sqls.append((" ".join(sql.split()), params))
            return 1

    monkeypatch.setattr(qs, "get_db", lambda: Db())
    qs.clear_revenue_decisions(9)
    assert sqls == [("DELETE FROM revenue_anomalies WHERE project_id = %s", (9,))]
    for caller in (qs._record, qs.undo, qs.reset_project_quality):
        import inspect

        assert "clear_revenue_decisions(project_id)" in inspect.getsource(caller)
