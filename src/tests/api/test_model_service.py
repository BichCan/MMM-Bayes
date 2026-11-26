from __future__ import annotations

import pytest

from src.api.errors import ApiError
from src.services import model_service

CURRENT_HASH = "hash-now"


class FakeDb:
    def __init__(self, active_fit: bool = False) -> None:
        self.active_fit = active_fit
        self.writes: list[tuple] = []

    def execute_one(self, sql, params=()):
        if "FROM pipeline_runs" in sql:
            return {"x": 1} if self.active_fit else None
        if "organisation_id" in sql:
            return {"organisation_id": 7}
        if "COUNT(*)" in sql:
            return {"n": 0}
        return None

    def execute_write(self, sql, params=()):
        self.writes.append((sql, params))
        return 1


def _patch(monkeypatch, db: FakeDb, confirmed: bool = True) -> None:
    config = {"config_hash": CURRENT_HASH, "confirmed": confirmed, "spec": {"dataset_id": 1}}
    monkeypatch.setattr(model_service, "get_config", lambda user_id, project_id: dict(config))
    monkeypatch.setattr(model_service, "get_db", lambda: db)
    monkeypatch.setattr(model_service, "_thresholds", lambda: {})
    monkeypatch.setattr(model_service, "log_activity", lambda *a, **k: None)


def _status(error: pytest.ExceptionInfo) -> int:
    return error.value.status_code


def test_confirm_with_a_stale_hash_is_409_and_stores_nothing(monkeypatch):
    db = FakeDb()
    _patch(monkeypatch, db)
    with pytest.raises(ApiError) as error:
        model_service.confirm_config(1, 2, "hash-old")
    assert _status(error) == 409 and db.writes == []


def test_confirm_with_the_current_hash_is_stored(monkeypatch):
    db = FakeDb()
    _patch(monkeypatch, db)
    assert model_service.confirm_config(1, 2, CURRENT_HASH) == {"confirmed": True}
    assert len(db.writes) == 1 and db.writes[0][1] == (2, CURRENT_HASH, 1)


@pytest.mark.parametrize("confirmed, sent", [(True, "hash-old"), (False, CURRENT_HASH)])
def test_start_with_a_stale_or_unconfirmed_config_is_409(monkeypatch, confirmed, sent):
    db = FakeDb()
    _patch(monkeypatch, db, confirmed=confirmed)
    with pytest.raises(ApiError) as error:
        model_service.start_fit(1, 2, sent)
    assert _status(error) == 409 and db.writes == []


def test_start_while_a_fit_is_active_is_409(monkeypatch):
    db = FakeDb(active_fit=True)
    _patch(monkeypatch, db)
    monkeypatch.setattr(model_service, "_runs", lambda: pytest.fail("không được xếp hàng lần fit thứ hai"))
    with pytest.raises(ApiError) as error:
        model_service.start_fit(1, 2, CURRENT_HASH)
    assert _status(error) == 409 and db.writes == []
