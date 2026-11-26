from __future__ import annotations

import asyncio
import os

os.environ.setdefault("SESSION_SECRET", "x" * 40)

import pytest

from src.api.errors import ApiError

CONTRACT = {
    ("get", "/api/admin/overview"), ("get", "/api/admin/users"), ("patch", "/api/admin/users/{user_id}"),
    ("get", "/api/admin/distributions"),
    ("get", "/api/admin/prior-categories"), ("post", "/api/admin/prior-categories"),
    ("put", "/api/admin/prior-categories/{category_id}"), ("delete", "/api/admin/prior-categories/{category_id}"),
    ("get", "/api/admin/priors"), ("post", "/api/admin/priors"), ("get", "/api/admin/priors/{prior_id}"),
    ("put", "/api/admin/priors/{prior_id}"), ("delete", "/api/admin/priors/{prior_id}"),
    ("post", "/api/admin/priors/preview"), ("post", "/api/admin/priors/import"),
    ("get", "/api/admin/transforms"), ("post", "/api/admin/transforms"),
    ("put", "/api/admin/transforms/{transform_id}"), ("delete", "/api/admin/transforms/{transform_id}"),
    ("get", "/api/admin/sampler-profiles"), ("post", "/api/admin/sampler-profiles"),
    ("put", "/api/admin/sampler-profiles/{profile_id}"), ("delete", "/api/admin/sampler-profiles/{profile_id}"),
    ("get", "/api/admin/audit"),
}


class FakeRequest:
    def __init__(self, session: dict) -> None:
        self.session = session


def test_every_contract_route_is_registered():
    from src.api.app import app

    paths = app.openapi()["paths"]
    found = {(m, p) for p, ops in paths.items() for m in ops if p.startswith("/api/admin")}
    assert found == CONTRACT


def test_admin_modules_are_one_list():
    from src.api.admin import MODULES

    assert [m.code for m in MODULES] == ["overview", "users", "priors", "transforms", "sampler", "audit"]


def test_require_admin_is_401_without_session_and_403_for_users(monkeypatch):
    from src.api.admin.deps import require_admin
    from src.services.admin import users

    with pytest.raises(ApiError) as e:
        require_admin(FakeRequest({}))
    assert e.value.status_code == 401

    def check(user_id):
        if user_id != 7:
            raise ApiError("Bạn không có quyền quản trị.", 403)

    monkeypatch.setattr(users, "check_admin", check)
    assert require_admin(FakeRequest({"user_id": 7})) == 7
    with pytest.raises(ApiError) as e:
        require_admin(FakeRequest({"user_id": 8}))
    assert e.value.status_code == 403


def test_handlers_pass_the_admin_id_to_services(monkeypatch):
    from src.api.admin import samplers as api
    from src.services.admin import samplers as svc

    seen = {}
    monkeypatch.setattr(svc, "update_profile", lambda actor, pid, body: seen.update(actor=actor, pid=pid, body=body) or {"profile": {}})
    monkeypatch.setattr(svc, "delete_profile", lambda actor, pid: seen.update(deleted=(actor, pid)))
    assert asyncio.run(api.update_profile(3, {"name": "x"}, admin_id=7)) == {"profile": {}}
    assert seen["actor"] == 7 and seen["pid"] == 3
    assert asyncio.run(api.delete_profile(4, admin_id=7)).status_code == 204
    assert seen["deleted"] == (7, 4)


def test_public_user_carries_role():
    from src.services.auth_service import public_user

    assert public_user({"user_id": 1, "email": "a@b.co", "full_name": "A", "role": "admin"})["role"] == "admin"
    assert public_user({"user_id": 1, "email": "a@b.co", "full_name": "A"}) == {"id": 1, "email": "a@b.co", "fullName": "A", "role": "user", "isVerified": False}
