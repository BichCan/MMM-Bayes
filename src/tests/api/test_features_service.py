from __future__ import annotations

import pytest

from src.services import features_frame as ff
from src.services import features_service as fs


class FakeDb:
    def __init__(self, events: int, step_status: str) -> None:
        self.events, self.step_status = events, step_status
        self.inserted: list[tuple] = []

    def execute_one(self, sql, params=()):
        if "FROM calendar_events" in sql:
            return {"x": 1, "calendar_event_id": 5, "name": "Black Friday"} if self.events else None
        if "FROM project_steps" in sql:
            return {"status": self.step_status}
        return None

    def execute_write(self, sql, params=()):
        if sql.lstrip().startswith("INSERT INTO calendar_events"):
            self.inserted.append(params)
            self.events += 1
        elif "UPDATE project_steps" in sql and self.step_status == "not_started":
            self.step_status = "in_progress"
        elif sql.startswith("DELETE FROM calendar_events"):
            self.events -= 1
        return 1


@pytest.fixture
def patch(monkeypatch):
    def use(db: FakeDb) -> FakeDb:
        monkeypatch.setattr(fs, "get_db", lambda: db)
        monkeypatch.setattr(fs, "get_project", lambda user_id, project_id: {})
        monkeypatch.setattr(fs, "log_activity", lambda *a, **k: None)
        return db
    return use


def test_starting_events_are_seeded_for_an_untouched_project(patch):
    db = patch(FakeDb(events=0, step_status="not_started"))
    fs._ensure_defaults(1)
    assert len(db.inserted) == len(ff.RESEARCH_EVENTS) + len(ff.EXAMPLE_EVENTS)
    assert [p[3] for p in db.inserted] == [False] * 6


@pytest.mark.parametrize("status", ["in_progress", "done", "stale"])
def test_events_are_not_recreated_once_the_user_has_worked_on_the_step(patch, status):
    db = patch(FakeDb(events=0, step_status=status))
    fs._ensure_defaults(1)
    assert db.inserted == []


def test_deleting_the_last_event_is_allowed_and_keeps_the_list_empty(patch):
    db = patch(FakeDb(events=1, step_status="not_started"))
    fs.delete_event(1, 1, 5)
    assert db.events == 0 and db.step_status == "in_progress"
    fs._ensure_defaults(1)
    assert db.inserted == []


def test_a_new_project_sends_no_calendar_event_to_the_model(monkeypatch, patch):
    from src.services import model_config

    db = patch(FakeDb(events=0, step_status="not_started"))
    fs._ensure_defaults(1)
    stored = [{"name": p[1], "rule": p[2], "enabled": p[3]} for p in db.inserted]

    def execute(sql, params=()):
        assert "AND enabled" in sql
        return [r for r in stored if r["enabled"]]

    db.execute = execute
    monkeypatch.setattr(model_config, "get_db", lambda: db)
    assert model_config._calendar(1) == []
    stored[0]["enabled"] = True
    assert [e["name"] for e in model_config._calendar(1)] == ["Black Friday"]


@pytest.mark.parametrize("industry,source", [("Apparel", "learned"), ("Electronics", "default")])
def test_prior_preview_returns_both_axes_and_names_the_reference(monkeypatch, patch, industry, source):
    patch(FakeDb(events=0, step_status="in_progress"))
    channel = {"id": "ch1", "name": "TikTok", "column": "tiktok_spend", "columns": ["tiktok_spend"], "group": False}
    monkeypatch.setattr(fs, "_owned", lambda user_id, project_id: None)
    monkeypatch.setattr(fs, "effective_channels", lambda project_id: [channel])
    monkeypatch.setattr(fs, "_industry", lambda project: industry)
    monkeypatch.setattr(fs.priors, "current_default", lambda: fs.priors.default_prior())
    monkeypatch.setattr(fs.priors, "current_learned", lambda: fs.priors.load_learned())
    out = fs.prior_preview(1, 1, {"median": 2, "hdi_low": 1, "hdi_high": 4, "channel_id": "ch1"})
    assert out["reference_source"] == source
    assert out["reference_label"].startswith("Học được từ ngành Apparel" if source == "learned" else "Mặc định")
    assert set(out["view"]) == {"linear", "log", "summary"}
    assert out["manual"] == out["view"]["linear"]["curves"]["manual"]
    assert out["view"]["summary"]["manual"] == {"median": 2.0, "hdi_low": 1.0, "hdi_high": 4.0}
