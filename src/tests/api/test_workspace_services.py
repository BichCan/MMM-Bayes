from __future__ import annotations

import pytest

from src.api.errors import ApiError
from src.services import projects_service, settings_service


@pytest.mark.parametrize(
    "steps, expected",
    [
        ({}, "upload"),
        ({"upload_mapping": "done"}, "quality"),
        ({"upload_mapping": "done", "data_quality": "in_progress"}, "quality"),
        ({"upload_mapping": "done", "data_quality": "done", "feature_engineering": "stale"}, "features"),
        ({s: "done" for _, s in projects_service.STEPS}, "optimization"),
    ],
)
def test_current_step_is_first_step_not_done(steps, expected):
    assert projects_service._current_step(steps) == expected


def test_create_project_requires_name():
    with pytest.raises(ApiError) as e:
        projects_service.create_project(1, "   ")
    assert e.value.status_code == 400


@pytest.mark.parametrize(
    "body",
    [
        {"rhat_max": 1.0, "ess_min": 400, "divergences_max": 0, "hdi_prob": 0.94},
        {"rhat_max": 1.6, "ess_min": 400, "divergences_max": 0, "hdi_prob": 0.94},
        {"rhat_max": 1.01, "ess_min": 0, "divergences_max": 0, "hdi_prob": 0.94},
        {"rhat_max": 1.01, "ess_min": 400, "divergences_max": -1, "hdi_prob": 0.94},
        {"rhat_max": 1.01, "ess_min": 400, "divergences_max": 0.5, "hdi_prob": 0.94},
        {"rhat_max": 1.01, "ess_min": 400, "divergences_max": 0, "hdi_prob": 1.0},
        {"rhat_max": "1.01", "ess_min": 400, "divergences_max": 0, "hdi_prob": 0.94},
    ],
)
def test_model_defaults_rejects_bad_values(body):
    with pytest.raises(ApiError) as e:
        settings_service.put_model_defaults(1, body)
    assert e.value.status_code == 400


@pytest.mark.parametrize("body", [{"parallel_fits": 3, "number_format": "vi"}, {"parallel_fits": 1, "number_format": "xx"}])
def test_system_rejects_bad_values(body):
    with pytest.raises(ApiError):
        settings_service.put_system(1, body)


@pytest.mark.parametrize("body", [{"full_name": " ", "email": "a@b.co"}, {"full_name": "A", "email": "not-an-email"}])
def test_account_rejects_bad_values(body):
    with pytest.raises(ApiError):
        settings_service.put_account(1, body)


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"name": "X", "industry_id": "1", "subindustry_id": "__new__", "currency": "VND"},
        {"name": "X", "industry_id": "1", "subindustry_id": "1", "currency": "VN"},
        {"name": "X", "industry_id": "__new__", "subindustry_id": "__new__", "new_subindustry_name": "Y", "currency": "VND"},
        {"name": "X", "industry_id": "__new__", "new_industry_name": "Ngành mới", "subindustry_id": "5", "currency": "VND"},
        {"name": "X", "industry_id": "__new__", "new_industry_name": "A" * 101, "subindustry_id": "__new__", "new_subindustry_name": "Y", "currency": "VND"},
    ],
)
def test_company_profile_validation(body, monkeypatch):
    monkeypatch.setattr(projects_service, "get_project", lambda *_: {"company": None})
    with pytest.raises(ApiError) as e:
        projects_service.put_company_profile(1, 1, body)
    assert e.value.status_code == 400
