from __future__ import annotations

import pytest

from src.api.errors import ApiError
from src.services import quality_service as qs

FIXES = [
    {"fix_id": 1, "from_dataset_id": 10, "to_dataset_id": 11, "value": {"summary": "Điền 0"}},
    {"fix_id": 2, "from_dataset_id": 11, "to_dataset_id": 12, "value": {"summary": "Xóa 3 dòng"}},
]


@pytest.fixture
def calls(monkeypatch):
    log: dict[str, list] = {"sql": [], "step": [], "cleared": [], "activity": []}

    class Db:
        def execute_write(self, sql, params=()):
            log["sql"].append(params)

    monkeypatch.setattr(qs, "_context", lambda u, p: ({}, None))
    monkeypatch.setattr(qs, "_fixes", lambda p: [dict(f) for f in FIXES])
    monkeypatch.setattr(qs, "get_db", lambda: Db())
    monkeypatch.setattr(qs, "_set_step_dataset", lambda p, d: log["step"].append(d))
    monkeypatch.setattr(qs, "clear_revenue_decisions", lambda p: log["cleared"].append(p))
    monkeypatch.setattr(qs, "log_activity", lambda *a, **k: log["activity"].append(a[3]))
    return log


def test_undo_latest_steps_back_to_the_version_before_it(calls):
    qs.undo(7, 3, 2)
    assert calls["sql"] == [(7, 2)]
    assert calls["step"] == [11] and calls["cleared"] == [3]
    assert calls["activity"] == ["Hoàn tác: Xóa 3 dòng"]


def test_undo_of_an_older_fix_is_refused(calls):
    with pytest.raises(ApiError) as exc:
        qs.undo(7, 3, 1)
    assert exc.value.status_code == 409
    assert calls["sql"] == [] and calls["step"] == []


def test_undo_of_unknown_fix_is_not_found(calls):
    with pytest.raises(ApiError) as exc:
        qs.undo(7, 3, 99)
    assert exc.value.status_code == 404
