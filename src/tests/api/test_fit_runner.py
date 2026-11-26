from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.pipeline.modeling import EngineUnavailable, diagnostics, get_engine
from src.pipeline.modeling.engine import STAGES, FitCancelled, FitData, overall_percent
from src.pipeline.modeling.fake_engine import FakeEngine
from src.services import fit_runner

THRESHOLDS = {"rhat_max": 1.01, "ess_min": 400, "divergences_max": 0}


def _spec(**fake) -> dict:
    return {
        "dataset_id": 1,
        "roles": {"date": "date", "revenue": "revenue", "discount": "discount"},
        "step_days": 7,
        "channels": [
            {"id": "ch1", "name": "Meta", "group": False, "columns": ["meta"]},
            {"id": "g1", "name": "Search", "group": True, "columns": ["g_brand", "g_generic"]},
        ],
        "thresholds": THRESHOLDS,
        "fake": fake,
    }


def _data() -> FitData:
    return FitData(dates=["2025-01-06", "2025-01-13"], revenue=np.array([10.0, 12.0]), spend={"ch1": np.array([1.0, 2.0])}, step_days=7)


class FakeRuns:
    def __init__(self, cancel_after: int | None = None) -> None:
        self.heartbeats: list[dict] = []
        self.finished: dict | None = None
        self.cancel_after = cancel_after

    def heartbeat(self, run_id, worker_id, stage=None, progress=None, library_versions=None):
        self.heartbeats.append({"stage": stage, "progress": progress})
        return self.cancel_after is not None and len(self.heartbeats) > self.cancel_after

    def finish(self, run_id, worker_id, status, error_message=None, model_status=None, error_detail=None):
        self.finished = {"status": status, "error_message": error_message, "model_status": model_status, "error_detail": error_detail}
        return True


class FakeModels:
    def __init__(self) -> None:
        self.metrics = None
        self.completed = None

    def save_metrics(self, model_id, metrics, fold=0):
        self.metrics = metrics

    def mark_completed(self, model_id, duration, **kwargs):
        self.completed = kwargs


class FakeDb:
    def __init__(self) -> None:
        self.writes: list[tuple] = []

    def execute_write(self, sql, params=()):
        self.writes.append((sql, params))
        return 1

    def execute_one(self, sql, params=()):
        return None


class FakeStorage:
    def __init__(self) -> None:
        self.saved: dict[str, bytes] = {}

    def save(self, user_id, filename, data):
        self.saved[filename] = data
        return f"user_{user_id}/{filename}"


@pytest.fixture(autouse=True)
def _no_project_step(monkeypatch):
    calls = []
    monkeypatch.setattr(fit_runner, "settle_project_step", lambda db, pid, status, msg: calls.append((status, msg)))
    return calls


def _run(spec: dict, runs: FakeRuns | None = None, engine=FakeEngine, loader=lambda job: _data()):
    runs, models, db, storage = runs or FakeRuns(), FakeModels(), FakeDb(), FakeStorage()
    job = {"run_id": 5, "entity_id": 9, "user_id": 2, "project_id": 3, "config_json": spec, "random_seed": 1}
    status = fit_runner.run_job(job, runs=runs, models=models, db=db, storage=storage, engine_factory=engine, worker_id="w", heartbeat_seconds=60, loader=loader)
    return status, runs, models, db, storage


def test_overall_percent_covers_zero_to_hundred():
    assert overall_percent(0, 0) == 0
    assert overall_percent(len(STAGES) - 1, 1) == 100
    assert overall_percent(2, 0.5) == pytest.approx(10 + 15 + 55 / 2)


def test_diagnostics_pass_and_fail():
    ok = [{"name": "a", "rhat": 1.002, "ess_bulk": 900, "ess_tail": 800}]
    assert diagnostics.evaluate(ok, 0, THRESHOLDS)["summary"]["passed"] is True
    bad = diagnostics.evaluate(ok + [{"name": "b", "rhat": 1.03, "ess_bulk": 200, "ess_tail": 250}], 0, THRESHOLDS)
    assert bad["summary"]["passed"] is False
    assert bad["parameters"][0]["name"] == "b"
    assert diagnostics.evaluate(ok, 2, THRESHOLDS)["summary"]["divergences"]["passed"] is False


def test_get_engine_unknown_is_unavailable(monkeypatch):
    monkeypatch.delenv("MMM_ENGINE", raising=False)
    with pytest.raises(EngineUnavailable):
        get_engine("nope")


def test_successful_fit_is_stored_and_marked_ready():
    status, runs, models, db, storage = _run(_spec())
    assert status == "succeeded"
    assert runs.finished["model_status"] == "ready"
    assert "diagnostics_model9.json" in storage.saved
    assert models.metrics["divergences"] == 0
    assert models.completed["convergence_ok"] is True
    assert runs.heartbeats[-1]["progress"]["pct"] >= 90


def test_unreliable_fit_is_marked_not_converged():
    status, runs, models, *_ = _run(_spec(unreliable=True))
    assert status == "succeeded"
    assert runs.finished["model_status"] == "not_converged"
    assert models.completed["convergence_ok"] is False


def test_data_error_is_reported_with_step_and_target():
    status, runs, *_ = _run(_spec(fail=True))
    assert status == "failed"
    detail = runs.finished["error_detail"]
    assert detail["category"] == "data" and detail["step"] == "data_quality" and detail["target"] == "Meta"


def test_unexpected_exception_becomes_model_error():
    class Broken:
        name = "broken"

        def fit(self, *a, **k):
            raise RuntimeError("sampler blew up")

    status, runs, *_ = _run(_spec(), engine=Broken)
    assert status == "failed"
    assert runs.finished["error_detail"]["category"] == "model"
    assert "sampler blew up" in runs.finished["error_detail"]["raw"]


def test_cancel_requested_stops_the_fit():
    status, runs, models, *_ = _run(_spec(), runs=FakeRuns(cancel_after=2))
    assert status == "cancelled"
    assert runs.finished["status"] == "cancelled"
    assert models.completed is None


def test_unavailable_engine_fails_the_job_with_a_clear_message(monkeypatch):
    monkeypatch.delenv("MMM_ENGINE", raising=False)
    status, runs, *_ = _run(_spec(), engine=lambda: get_engine("nope"))
    assert status == "failed"
    assert "MMM_ENGINE=fake" in runs.finished["error_message"]


def test_build_fit_data_sums_groups_and_net_revenue():
    df = pd.DataFrame({
        "date": ["2025-01-13", "2025-01-06", "2025-01-06"],
        "revenue": [20.0, 10.0, 5.0], "discount": [2.0, 1.0, 0.0],
        "meta": [3.0, None, 1.0], "g_brand": [1.0, 2.0, 0.0], "g_generic": [1.0, 1.0, -4.0],
    })
    data = fit_runner.build_fit_data(df, _spec())
    assert data.dates == ["2025-01-06", "2025-01-13"]
    assert data.revenue.tolist() == [14.0, 18.0]
    assert data.spend["ch1"].tolist() == [1.0, 3.0]
    assert data.spend["g1"].tolist() == [3.0, 2.0]


def test_fit_cancelled_is_an_exception_type():
    assert issubclass(FitCancelled, Exception)


def test_job_claimed_before_the_model_link_reads_the_model_id_again(monkeypatch):
    class LinkedDb(FakeDb):
        def execute_one(self, sql, params=()):
            return {"model_id": 9} if "FROM models WHERE run_id" in sql else None

    runs, models, db, storage = FakeRuns(), FakeModels(), LinkedDb(), FakeStorage()
    job = {"run_id": 5, "entity_id": None, "user_id": 2, "project_id": 3, "config_json": _spec(), "random_seed": 1}
    status = fit_runner.run_job(job, runs=runs, models=models, db=db, storage=storage, engine_factory=FakeEngine, worker_id="w", heartbeat_seconds=60, loader=lambda j: _data())
    assert status == "succeeded"
    assert "diagnostics_model9.json" in storage.saved
    artifact_writes = [p for sql, p in db.writes if "model_artifacts" in sql]
    assert artifact_writes and all(p[0] == 9 for p in artifact_writes)


def test_end_of_fit_is_logged_and_error_hides_server_paths():
    class Broken:
        name = "broken"

        def fit(self, *a, **k):
            raise RuntimeError("sampler blew up")

    status, runs, _, db, _ = _run(_spec(), engine=Broken)
    assert status == "failed"
    logged = [p for sql, p in db.writes if "INSERT INTO activity_log" in sql]
    assert logged and logged[0][2] == "fit_failed"
    detail = runs.finished["error_detail"]
    assert "sampler blew up" not in detail["message"]
    assert ":\\" not in detail["raw"] and 'File "/' not in detail["raw"]

    _, _, _, ok_db, _ = _run(_spec())
    assert [p[2] for sql, p in ok_db.writes if "INSERT INTO activity_log" in sql] == ["fit_succeeded"]
