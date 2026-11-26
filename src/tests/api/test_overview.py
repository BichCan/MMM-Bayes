from __future__ import annotations

import os

os.environ.setdefault("SESSION_SECRET", "x" * 40)

import pytest

from src.database import DatabaseError
from src.services.overview_service import build_overview, classify_project


def row(**kw):
    return {"project_id": 1, "name": "P", "model_status": None, "progress_pct": 0,
            "active_runs": 0, "error_steps": 0, "stale_steps": 0, **kw}


@pytest.mark.parametrize(
    "kw, expected",
    [
        ({}, "draft"),
        ({"model_status": "ready"}, "completed"),
        ({"model_status": "training"}, "processing"),
        ({"active_runs": 1, "model_status": "ready"}, "processing"),
        ({"error_steps": 1, "model_status": "ready"}, "error"),
        ({"model_status": "failed"}, "error"),
        ({"stale_steps": 2, "model_status": "ready"}, "warning"),
        ({"model_status": "not_converged"}, "warning"),
        ({"model_status": "cancelled"}, "draft"),
    ],
)
def test_classify_project(kw, expected):
    assert classify_project(row(**kw)) == expected


def test_build_overview_empty_is_all_zero():
    out = build_overview([])
    assert out["projects_total"] == 0
    assert set(out["by_status"].values()) == {0}
    assert out["running_fit_project"] is None
    assert out["needs_attention"] == {"data_warnings": 0, "errors": 0}


def test_build_overview_counts_and_running_project():
    out = build_overview([
        row(project_id=1, name="A", model_status="ready"),
        row(project_id=2, name="B", model_status="training", progress_pct=62),
        row(project_id=3, name="C", model_status="failed"),
        row(project_id=4, name="D", stale_steps=1),
        row(project_id=5, name="E"),
    ])
    assert out["projects_total"] == 5
    assert out["by_status"] == {"completed": 1, "processing": 1, "draft": 1, "warning": 1, "error": 1}
    assert out["trusted_projects"] == 1
    assert out["running_fits"] == 1
    assert out["running_fit_project"] == {"id": 2, "name": "B", "progress": 0.62}
    assert out["needs_attention"] == {"data_warnings": 1, "errors": 1}


@pytest.fixture
def client():
    pytest.importorskip("httpx2")
    from fastapi.testclient import TestClient

    from src.api.app import app

    return TestClient(app)


def test_overview_requires_login(client):
    assert client.get("/api/overview").status_code == 401


def test_overview_returns_service_data_for_session_user(client, monkeypatch):
    seen = {}

    def fake(user_id):
        seen["user_id"] = user_id
        return build_overview([])

    monkeypatch.setattr("src.api.overview.get_overview", fake)
    monkeypatch.setattr("src.api.app.authenticate_user", lambda e, p: {"id": 7, "email": e, "fullName": "T"})
    assert client.post("/api/auth/login", json={"email": "a@b.co", "password": "pw"}).status_code == 200
    res = client.get("/api/overview")
    assert res.status_code == 200
    assert seen["user_id"] == 7
    assert res.json()["projects_total"] == 0


def test_overview_database_error_is_503(client, monkeypatch):
    def boom(_):
        raise DatabaseError("down")

    monkeypatch.setattr("src.api.overview.get_overview", boom)
    monkeypatch.setattr("src.api.app.authenticate_user", lambda e, p: {"id": 7, "email": e, "fullName": "T"})
    client.post("/api/auth/login", json={"email": "a@b.co", "password": "pw"})
    assert client.get("/api/overview").status_code == 503
