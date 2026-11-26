from __future__ import annotations

import pytest

from src.database.exceptions import DuplicateError, ValidationError
from src.database.repositories.admin_repository import AdminOverviewRepository, AdminUserRepository, AuditRepository
from src.database.repositories.prior_repository import PriorCategoryRepository, PriorRepository
from src.database.repositories.transform_repository import SamplerProfileRepository, TransformFunctionRepository
from src.pipeline.modeling import distributions, registry
from src.services import priors


def test_seed_matches_the_engine_registry_and_yaml(db):
    rows = TransformFunctionRepository(db).list_all()
    assert {(r["kind"], r["code"]) for r in rows} == {(f["kind"], f["code"]) for f in registry.listing()}
    assert {r["code"] for r in rows if r["is_default"]} == {"geometric", "hill"}
    prior_repo = PriorRepository(db)
    for r in rows:
        assert [p["name"] for p in r["params"]] == list(registry.param_names(r["kind"], r["code"]))
        for p in r["params"]:
            prior = prior_repo.find(p["prior_id"])
            assert {"distribution": prior["distribution"], "params": prior["params"]} == registry.default_priors(r["kind"], r["code"])[p["name"]]
    profiles = {p["code"]: p for p in SamplerProfileRepository(db).list_all()}
    assert profiles["standard"]["is_default"] and (profiles["standard"]["chains"], profiles["standard"]["target_accept"]) == (4, 0.99)
    assert (profiles["fast"]["chains"], profiles["fast"]["warmup"], profiles["fast"]["draws"]) == (2, 200, 200)


def test_seeded_default_roi_prior_reproduces_the_constant(db):
    row = PriorRepository(db).active_default_roi()
    seeded, constant = priors.default_prior(row["params"], row["meta"]), priors.default_prior()
    for key in ("mu", "sigma", "median", "hdi_low", "hdi_high"):
        assert seeded[key] == pytest.approx(constant[key])


def test_role_defaults_to_user_and_admin_counts(db, user_repo):
    a = user_repo.create(email="a@x.co", password="pw")
    b = user_repo.create(email="b@x.co", password="pw")
    repo = AdminUserRepository(db)
    assert repo.access(a) == {"role": "user", "is_active": True}
    assert repo.set_role_by_email("A@x.co ", "admin") == a and repo.set_role_by_email("none@x.co", "admin") is None
    repo.set_access(b, "admin", False)
    assert repo.count_admins() == 1
    rows, total = repo.search("b@", None, False, 10, 0)
    assert total == 1 and rows[0]["id"] == b and rows[0]["project_count"] == 0
    counts = AdminOverviewRepository(db).counts()
    assert counts["users_admins"] == 2 and counts["users_locked"] == 1
    with pytest.raises(ValidationError):
        db.execute_write("UPDATE users SET role = 'root' WHERE user_id = %s", (a,))


def test_audit_log_pages_newest_first_with_the_actor_email(db, user_repo):
    a = user_repo.create(email="a@x.co", password="pw")
    repo = AuditRepository(db)
    repo.add(a, "create", "prior", 1, None, {"code": "x"})
    repo.add(a, "lock", "user", 2, {"is_active": True}, {"is_active": False})
    rows, total = repo.page(None, 10, 0)
    assert total == 2 and rows[0]["action"] == "lock" and rows[0]["email"] == "a@x.co"
    assert rows[1]["after"] == {"code": "x"}
    assert repo.page("prior", 10, 0)[1] == 1


def test_prior_crud_and_category_restrict(db):
    cats, repo = PriorCategoryRepository(db), PriorRepository(db)
    category_id = cats.create("test_cat", "Test", None)
    fields = {"name": "P", "category_id": category_id, "target": "roi", "distribution": "Gamma", "params": {"alpha": 2.0, "beta": 1.0},
              "scope": "industry_channel", "industry": "Apparel", "channel": "tiktok", "source": "manual", "status": "draft", "description": None}
    prior_id = repo.create("test.prior", fields, None)
    try:
        assert repo.find(prior_id)["category_code"] == "test_cat"
        with pytest.raises(DuplicateError):
            repo.create("test.prior", fields, None)
        with pytest.raises(ValidationError):
            repo.create("test.bad_scope", {**fields, "industry": None}, None)
        with pytest.raises(ValidationError):
            cats.delete(category_id)
        repo.update(prior_id, {**fields, "status": "active", "distribution": "LogNormal", "params": {"mu": 0.1, "sigma": 0.2}}, None)
        learned = priors.learned_from_rows(repo.active_learned_roi())
        assert learned.rows[("Apparel", "tiktok")]["mu_log"] == 0.1
        distributions.validate("LogNormal", repo.find(prior_id)["params"])
    finally:
        repo.delete(prior_id)
        cats.delete(category_id)


def test_one_default_transform_per_kind(db):
    repo = TransformFunctionRepository(db)
    rows = {r["code"]: r for r in repo.list_all()}
    weibull, geometric = rows["weibull"], rows["geometric"]
    fields = lambda r, **kw: {**{k: r[k] for k in ("name", "formula", "description", "params", "is_enabled", "is_default", "sort_order")}, **kw}  # noqa: E731
    try:
        repo.update(weibull["id"], "adstock", fields(weibull, is_default=True))
        now = {r["code"]: r["is_default"] for r in repo.list_all()}
        assert now == {"geometric": False, "weibull": True, "hill": True, "logistic": False}
    finally:
        repo.update(geometric["id"], "adstock", fields(geometric, is_default=True))
    assert {r["code"] for r in repo.list_all() if r["is_default"]} == {"geometric", "hill"}


def test_one_default_sampler_profile(db):
    repo = SamplerProfileRepository(db)
    fields = {"name": "T", "chains": 1, "warmup": 50, "draws": 50, "target_accept": 0.8, "cores": "1", "compile_mode": None, "is_default": True}
    standard = repo.find_by_code("standard")
    profile_id = repo.save(None, "test_profile", fields)
    try:
        assert repo.find_default()["code"] == "test_profile"
        assert repo.find(standard["id"])["is_default"] is False
    finally:
        repo.save(standard["id"], None, {**{k: standard[k] for k in fields if k != "is_default"}, "is_default": True})
        repo.delete(profile_id)
    assert repo.find_default()["code"] == "standard"
