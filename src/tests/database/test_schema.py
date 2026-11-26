from __future__ import annotations

from pathlib import Path

import pytest

from src.database.exceptions import DuplicateError, ValidationError
from src.database.migrations import SCHEMA_VERSION, discover_migrations, get_current_version
from src.database.repositories.catalogue_repository import CatalogueRepository
from src.database.repositories.pipeline_run_repository import (
    STALE_ERROR_MESSAGE,
    PipelineRunRepository,
)
from src.database.repositories.project_step_repository import STEP_ORDER, ProjectStepRepository


@pytest.fixture
def run_repo(db):
    return PipelineRunRepository(db)


@pytest.fixture
def step_repo(db):
    return ProjectStepRepository(db)


@pytest.fixture
def catalogue_repo(db):
    return CatalogueRepository(db)


@pytest.fixture
def setup_ids(user_repo, org_repo, project_repo, dataset_repo):
    user_id = user_repo.create(email="schema@test.com", password="pw")
    org_id = org_repo.create(owner_user_id=user_id, name="Org", vertical="Thời trang", subvertical="Áo")
    dataset_id = dataset_repo.create(
        user_id=user_id, name="D", file_name="d.csv", file_path="data/raw/d.csv", file_hash="hash-1",
    )
    project_id = project_repo.create(user_id=user_id, organisation_id=org_id, name="P")
    project_repo.set_dataset(project_id, dataset_id)
    return {"user": user_id, "org": org_id, "project": project_id, "dataset": dataset_id}


def _create_model(model_repo, ids, run_id):
    return model_repo.create(
        user_id=ids["user"], organisation_id=ids["org"], project_id=ids["project"],
        dataset_id=ids["dataset"], name="m", config_json={}, run_id=run_id,
    )


def test_migration_files_are_consecutive():
    versions = [m.version for m in discover_migrations()]
    assert versions == list(range(2, SCHEMA_VERSION + 1))


def test_test_database_is_at_latest_version(db):
    assert get_current_version(db) == SCHEMA_VERSION


def test_claim_takes_oldest_job_once(run_repo, setup_ids):
    first = run_repo.enqueue(setup_ids["user"], "fit", project_id=setup_ids["project"])
    second = run_repo.enqueue(setup_ids["user"], "report", project_id=setup_ids["project"])

    job_a = run_repo.claim_next("worker-a")
    job_b = run_repo.claim_next("worker-b")

    assert job_a["run_id"] == first and job_a["status"] == "running"
    assert job_b["run_id"] == second
    assert run_repo.claim_next("worker-c") is None


def test_claim_filters_by_run_type(run_repo, setup_ids):
    run_repo.enqueue(setup_ids["user"], "report")
    assert run_repo.claim_next("w", run_types=["fit"]) is None
    assert run_repo.claim_next("w", run_types=["report"]) is not None


def test_finish_moves_model_to_final_status(run_repo, model_repo, setup_ids):
    run_id = run_repo.enqueue(setup_ids["user"], "fit", project_id=setup_ids["project"])
    model_id = _create_model(model_repo, setup_ids, run_id)

    run_repo.claim_next("w")
    assert model_repo.get_by_id(model_id)["status"] == "training"

    assert run_repo.finish(run_id, "w", "succeeded", model_status="not_converged")
    assert run_repo.get_by_id(run_id)["status"] == "succeeded"
    assert model_repo.get_by_id(model_id)["status"] == "not_converged"


def test_finish_by_other_worker_is_refused(run_repo, setup_ids):
    run_id = run_repo.enqueue(setup_ids["user"], "fit")
    run_repo.claim_next("w")
    assert run_repo.finish(run_id, "intruder", "failed") is False
    assert run_repo.get_by_id(run_id)["status"] == "running"


def test_heartbeat_reports_cancel_request(run_repo, setup_ids):
    run_id = run_repo.enqueue(setup_ids["user"], "fit")
    run_repo.claim_next("w")

    assert run_repo.heartbeat(run_id, "w", stage="sampling", progress={"pct": 10}) is False
    assert run_repo.request_cancel(run_id) == "cancelling"
    assert run_repo.heartbeat(run_id, "w") is True
    assert run_repo.get_by_id(run_id)["progress"] == {"pct": 10}


def test_cancel_queued_job_is_immediate(run_repo, model_repo, setup_ids):
    run_id = run_repo.enqueue(setup_ids["user"], "fit")
    model_id = _create_model(model_repo, setup_ids, run_id)

    assert run_repo.request_cancel(run_id) == "cancelled"
    assert model_repo.get_by_id(model_id)["status"] == "cancelled"
    assert run_repo.claim_next("w") is None


def test_fail_stale_marks_failed_without_rerun(db, run_repo, model_repo, setup_ids):
    run_id = run_repo.enqueue(setup_ids["user"], "fit")
    model_id = _create_model(model_repo, setup_ids, run_id)
    run_repo.claim_next("w")
    db.execute_write(
        "UPDATE pipeline_runs SET heartbeat_at = now() - interval '10 minutes' WHERE run_id = %s",
        (run_id,),
    )

    assert run_repo.fail_stale(300) == [run_id]
    run = run_repo.get_by_id(run_id)
    assert run["status"] == "failed" and run["error_message"] == STALE_ERROR_MESSAGE
    assert model_repo.get_by_id(model_id)["status"] == "failed"
    assert run_repo.claim_next("w") is None
    assert run_repo.heartbeat(run_id, "w") is None


def test_rerun_creates_next_attempt(run_repo, setup_ids):
    run_id = run_repo.enqueue(setup_ids["user"], "fit", config={"chains": 4}, random_seed=7)
    run_repo.claim_next("w")
    with pytest.raises(ValidationError):
        run_repo.rerun(run_id)
    run_repo.finish(run_id, "w", "failed", error_message="boom")

    new_id = run_repo.rerun(run_id)
    new = run_repo.get_by_id(new_id)
    assert new["attempt"] == 2 and new["status"] == "queued"
    assert new["config_json"] == {"chains": 4} and new["random_seed"] == 7


def test_model_status_check_rejects_unknown(db, model_repo, setup_ids):
    model_id = _create_model(model_repo, setup_ids, None)
    with pytest.raises(ValidationError):
        model_repo.update_status(model_id, "queued")
    with pytest.raises(ValidationError):
        db.execute_write("UPDATE models SET status = 'running' WHERE model_id = %s", (model_id,))


def test_mark_completed_records_convergence(model_repo, setup_ids):
    model_id = _create_model(model_repo, setup_ids, None)
    model_repo.mark_completed(model_id, duration_seconds=1.0, convergence_ok=False)
    model = model_repo.get_by_id(model_id)
    assert model["status"] == "not_converged" and model["convergence_ok"] is False


def test_project_gets_six_steps(step_repo, setup_ids):
    steps = step_repo.get_steps(setup_ids["project"])
    assert [s["step"] for s in steps] == list(STEP_ORDER)
    assert {s["status"] for s in steps} == {"not_started"}


def test_new_result_marks_later_done_steps_stale(step_repo, setup_ids):
    project = setup_ids["project"]
    for step in ("upload_mapping", "data_quality", "feature_engineering", "modeling"):
        step_repo.set_status(project, step, "done")

    stale = step_repo.set_status(project, "data_quality", "done", dataset_id=setup_ids["dataset"])

    assert stale == ["feature_engineering", "modeling"]
    status = {s["step"]: s["status"] for s in step_repo.get_steps(project)}
    assert status["upload_mapping"] == "done"
    assert status["reporting"] == "not_started"


def test_unknown_step_rejected(step_repo, setup_ids):
    with pytest.raises(ValidationError):
        step_repo.set_status(setup_ids["project"], "training", "done")


def test_catalogue_matches_names_ignoring_case_and_spaces(catalogue_repo, org_repo, setup_ids):
    vertical_id = catalogue_repo.get_or_create_vertical("  thời TRANG ")
    org = org_repo.get_by_id(setup_ids["org"])
    assert org["vertical_id"] == vertical_id
    assert catalogue_repo.get_or_create_subvertical(vertical_id, "áo") == org["subvertical_id"]
    assert len(catalogue_repo.list_verticals()) == 1


def test_same_subvertical_name_allowed_in_two_verticals(catalogue_repo):
    a = catalogue_repo.get_or_create_vertical("A")
    b = catalogue_repo.get_or_create_vertical("B")
    assert catalogue_repo.get_or_create_subvertical(a, "Khác") != catalogue_repo.get_or_create_subvertical(b, "Khác")


def test_organisation_subvertical_must_belong_to_vertical(db, catalogue_repo, setup_ids):
    other = catalogue_repo.get_or_create_vertical("Khác")
    with pytest.raises(ValidationError):
        db.execute_write(
            "UPDATE organisations SET vertical_id = %s WHERE organisation_id = %s",
            (other, setup_ids["org"]),
        )


def _insert_dataset(db, ids, file_hash, parent=None, version=1):
    return db.execute_write(
        """
        INSERT INTO datasets (user_id, name, file_name, file_path,
                              file_hash, parent_dataset_id, version)
        VALUES (%s, 'v', 'v.csv', 'data/v.csv', %s, %s, %s)
        RETURNING dataset_id
        """,
        (ids["user"], file_hash, parent, version),
    )


def test_original_file_hash_unique(db, setup_ids):
    with pytest.raises(DuplicateError):
        _insert_dataset(db, setup_ids, "hash-1")


def test_edited_version_may_repeat_original_hash(db, setup_ids):
    version_2 = _insert_dataset(db, setup_ids, "hash-1", parent=setup_ids["dataset"], version=2)
    assert version_2 > setup_ids["dataset"]


def test_version_lineage_enforced(db, setup_ids):
    with pytest.raises(ValidationError):
        _insert_dataset(db, setup_ids, "hash-2", parent=None, version=2)
    with pytest.raises(ValidationError):
        _insert_dataset(db, setup_ids, "hash-3", parent=setup_ids["dataset"], version=1)


def test_one_file_shared_by_two_companies(org_repo, project_repo, setup_ids):
    other_org = org_repo.create(owner_user_id=setup_ids["user"], name="Org 2", vertical="Thời trang", subvertical="Áo")
    other = project_repo.create(user_id=setup_ids["user"], organisation_id=other_org, name="P2")
    project_repo.set_dataset(other, setup_ids["dataset"])
    assert project_repo.get_dataset(other)["dataset_id"] == setup_ids["dataset"]


def test_same_company_and_file_only_once(project_repo, setup_ids):
    again = project_repo.create(user_id=setup_ids["user"], organisation_id=setup_ids["org"], name="P2")
    with pytest.raises(DuplicateError):
        project_repo.set_dataset(again, setup_ids["dataset"])


def test_file_in_use_cannot_be_deleted(dataset_repo, setup_ids):
    with pytest.raises(ValidationError):
        dataset_repo.delete(setup_ids["dataset"])


def test_project_created_before_profile(project_repo, setup_ids):
    project_id = project_repo.create(user_id=setup_ids["user"], name="Chưa có hồ sơ")
    project = project_repo.get_by_id(project_id)
    assert project["organisation_id"] is None and project["status"] == "draft"


def test_project_status_values(db, setup_ids):
    with pytest.raises(ValidationError):
        db.execute_write("UPDATE projects SET status = 'active' WHERE project_id = %s", (setup_ids["project"],))


def _insert_anomaly(db, ids, kind, decision, **fields):
    columns = ["project_id", "dataset_id", "kind", "day", "decision", "decided_at", *fields]
    decided_at = None if decision == "pending" else "2024-12-01"
    values = [ids["project"], ids["dataset"], kind, "2024-11-11", decision, decided_at, *fields.values()]
    placeholders = ", ".join(["%s"] * len(values))
    return db.execute_write(
        f"INSERT INTO revenue_anomalies ({', '.join(columns)}) VALUES ({placeholders}) RETURNING anomaly_id",
        values,
    )


def test_spike_event_needs_type_and_name(db, setup_ids):
    with pytest.raises(ValidationError):
        _insert_anomaly(db, setup_ids, "spike", "event", event_type="Khuyến mãi")
    assert _insert_anomaly(db, setup_ids, "spike", "event", event_type="Livestream", event_name="Sale 11/11") > 0


def test_decision_must_match_kind(db, setup_ids):
    with pytest.raises(ValidationError):
        _insert_anomaly(db, setup_ids, "spike", "regime_shift", start_date="2024-11-11")


def test_regime_shift_needs_start_date(db, setup_ids):
    with pytest.raises(ValidationError):
        _insert_anomaly(db, setup_ids, "regime", "regime_shift")
    assert _insert_anomaly(db, setup_ids, "regime", "regime_shift", start_date="2024-11-01", reason="Đổi giá") > 0


def test_metrics_stored_per_fold(model_repo, setup_ids):
    model_id = _create_model(model_repo, setup_ids, None)
    model_repo.save_metrics(model_id, {"r_hat_max": 1.004})
    model_repo.save_metrics(model_id, {"crps": 0.31}, fold=1)
    model_repo.save_metrics(model_id, {"crps": 0.27}, fold=2)

    assert model_repo.get_metrics(model_id) == {"r_hat_max": 1.004}
    assert model_repo.get_metrics(model_id, fold=2) == {"crps": 0.27}


def _add_column(db, dataset_id, name):
    return db.execute_write(
        "INSERT INTO dataset_columns (dataset_id, original_name) VALUES (%s, %s) RETURNING column_id",
        (dataset_id, name),
    )


def _map(db, project_id, column_id, role, channel_name=None):
    return db.execute_write(
        "INSERT INTO column_mappings (project_id, column_id, role, channel_name)"
        " VALUES (%s, %s, %s, %s) RETURNING mapping_id",
        (project_id, column_id, role, channel_name),
    )


def test_mapping_is_per_project(db, org_repo, project_repo, setup_ids):
    col = _add_column(db, setup_ids["dataset"], "ngay")
    other_org = org_repo.create(owner_user_id=setup_ids["user"], name="Org 2", vertical="A", subvertical="B")
    other = project_repo.create(user_id=setup_ids["user"], organisation_id=other_org, name="P2")
    project_repo.set_dataset(other, setup_ids["dataset"])

    _map(db, setup_ids["project"], col, "date")
    assert _map(db, other, col, "date") > 0


def test_mapping_roles(db, setup_ids):
    project = setup_ids["project"]
    c1, c2, c3 = (_add_column(db, setup_ids["dataset"], n) for n in ("a", "b", "c"))
    _map(db, project, c1, "date")
    with pytest.raises(DuplicateError):
        _map(db, project, c2, "date")
    with pytest.raises(ValidationError):
        _map(db, project, c2, "channel")
    _map(db, project, c2, "channel", "Facebook")
    with pytest.raises(DuplicateError):
        _map(db, project, c3, "channel", " facebook ")


def test_channel_in_one_group_only(db, setup_ids):
    project = setup_ids["project"]
    fb = _map(db, project, _add_column(db, setup_ids["dataset"], "fb"), "channel", "Facebook")
    g1 = db.execute_write(
        "INSERT INTO channel_groups (project_id, name, column_name) VALUES (%s, 'Social', 'social') RETURNING group_id",
        (project,),
    )
    g2 = db.execute_write(
        "INSERT INTO channel_groups (project_id, name, column_name) VALUES (%s, 'Paid', 'paid') RETURNING group_id",
        (project,),
    )
    db.execute_write(
        "INSERT INTO channel_group_members (group_id, project_id, mapping_id) VALUES (%s, %s, %s)",
        (g1, project, fb),
    )
    with pytest.raises(DuplicateError):
        db.execute_write(
            "INSERT INTO channel_group_members (group_id, project_id, mapping_id) VALUES (%s, %s, %s)",
            (g2, project, fb),
        )


def test_data_fix_actions_match_ui(db, setup_ids):
    version_2 = _insert_dataset(db, setup_ids, "hash-9", parent=setup_ids["dataset"], version=2)
    fix_id = db.execute_write(
        "INSERT INTO data_fixes (project_id, from_dataset_id, to_dataset_id, action, columns, n_rows)"
        " VALUES (%s, %s, %s, 'interpolate', %s, 3) RETURNING fix_id",
        (setup_ids["project"], setup_ids["dataset"], version_2, ["facebook_spend"]),
    )
    db.execute_write("UPDATE data_fixes SET undone_at = now() WHERE fix_id = %s", (fix_id,))
    with pytest.raises(ValidationError):
        db.execute_write(
            "INSERT INTO data_fixes (project_id, from_dataset_id, to_dataset_id, action)"
            " VALUES (%s, %s, %s, 'map_column')",
            (setup_ids["project"], setup_ids["dataset"], version_2),
        )


def test_default_calendar_event_keeps_original_rule(db, setup_ids):
    with pytest.raises(ValidationError):
        db.execute_write(
            "INSERT INTO calendar_events (project_id, name, rule, is_default)"
            " VALUES (%s, 'Black Friday', '{\"type\": \"nth_weekday\"}', TRUE)",
            (setup_ids["project"],),
        )


def test_one_active_fit_per_project(run_repo, setup_ids):
    run_repo.enqueue(setup_ids["user"], "fit", project_id=setup_ids["project"], config_hash="abc")
    with pytest.raises(DuplicateError):
        run_repo.enqueue(setup_ids["user"], "fit", project_id=setup_ids["project"])
    assert run_repo.enqueue(setup_ids["user"], "report", project_id=setup_ids["project"]) > 0


def test_finish_stores_structured_error(run_repo, setup_ids):
    run_id = run_repo.enqueue(setup_ids["user"], "fit", project_id=setup_ids["project"])
    run_repo.claim_next("w")
    detail = {"category": "sampler", "step": 4, "target": None, "message": "divergences", "raw": "..."}
    run_repo.finish(run_id, "w", "failed", error_message="divergences", error_detail=detail)
    assert run_repo.get_by_id(run_id)["error_detail"] == detail


def test_default_settings_seeded_by_schema_and_migration():
    database_dir = Path(__file__).resolve().parents[2] / "database"
    sources = [
        (database_dir / "schema_postgres.sql").read_text(encoding="utf-8"),
        (database_dir / "sql" / "007_ui_alignment.sql").read_text(encoding="utf-8"),
    ]
    for sql in sources:
        seed = sql[sql.index("INSERT INTO public.app_settings"):]
        for key in ("max_parallel_fits", "browser_notifications", "number_format"):
            assert f"'{key}'" in seed
