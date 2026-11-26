from __future__ import annotations

import asyncio
import json
import os
import re
from urllib.parse import unquote

os.environ.setdefault("SESSION_SECRET", "x" * 40)

import pytest
from fastapi import BackgroundTasks

from src.api.errors import ApiError
from src.database import AuthTokenRepository, connection
from src.services import email_auth_service, mailer, rate_limit
from src.services.rate_limit import EmailLimitSettings, EmailRequestLimiter, LimiterSettings, LoginRateLimiter

PASSWORD = "old-password-123"
NEW_PASSWORD = "new-password-456"


class FakeClient:
    host = "10.0.0.9"


class FakeRequest:
    def __init__(self, session: dict | None = None) -> None:
        self.session = dict(session or {})
        self.headers: dict = {}
        self.client = FakeClient()


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def call(handler, *args):
    tasks = BackgroundTasks()

    async def go():
        response = await handler(*args, tasks) if _wants_tasks(handler) else await handler(*args)
        await tasks()
        return response

    response = asyncio.run(go())
    return response.status_code, json.loads(response.body)


def _wants_tasks(handler) -> bool:
    import inspect
    return "background_tasks" in inspect.signature(handler).parameters


@pytest.fixture
def env(db, monkeypatch):
    monkeypatch.setattr(connection, "_default_db", db)
    outbox: list = []
    monkeypatch.setattr(mailer, "send", lambda mail, settings=None: outbox.append(mail) or True)
    monkeypatch.setenv("APP_BASE_URL", "https://app.example.com/")
    clock = Clock()
    monkeypatch.setattr(rate_limit, "limiter", LoginRateLimiter(LimiterSettings(3, 30, 900), clock))
    monkeypatch.setattr(rate_limit, "email_limiter", EmailRequestLimiter(EmailLimitSettings(), clock))
    return {"db": db, "outbox": outbox, "clock": clock}


def token_from(mail, path: str) -> str:
    match = re.search(rf"https://app\.example\.com{path}\?token=(\S+)", mail.text)
    assert match, mail.text
    return unquote(match.group(1))


def register(email="u@b.co", name="Người <Dùng>"):
    from src.api.app import RegisterPayload, register as handler

    request = FakeRequest()
    status, body = call(handler, RegisterPayload(email=email, fullName=name, password=PASSWORD), request)
    assert status == 201
    return body["user"], request


def user_row(db, user_id):
    return db.execute_one("SELECT email, is_verified, password_hash FROM users WHERE user_id = %s", (user_id,))


def test_new_token_invalidates_earlier_unused_and_consumes_once(env, user_repo):
    uid = user_repo.create("t@b.co", PASSWORD, "T")
    repo = AuthTokenRepository(env["db"])
    repo.create(uid, "password_reset", "a" * 64, 600)
    repo.create(uid, "verify_email", "c" * 64, 600)
    repo.create(uid, "password_reset", "b" * 64, 600)
    assert repo.get_by_hash("a" * 64)["used_at"] is not None
    assert repo.get_by_hash("c" * 64)["used_at"] is None
    assert repo.consume("b" * 64, "verify_email") is None
    assert repo.consume("b" * 64, "password_reset") == {"user_id": uid, "email": "t@b.co"}
    assert repo.consume("b" * 64, "password_reset") is None


def test_expired_token_and_inactive_user_are_rejected(env, user_repo):
    uid = user_repo.create("t@b.co", PASSWORD, "T")
    repo = AuthTokenRepository(env["db"])
    repo.create(uid, "verify_email", "d" * 64, 600)
    env["db"].execute_write("UPDATE auth_tokens SET expires_at = CURRENT_TIMESTAMP - interval '1 second'")
    assert repo.consume("d" * 64, "verify_email") is None
    repo.create(uid, "verify_email", "e" * 64, 600)
    user_repo.deactivate(uid)
    assert repo.consume("e" * 64, "verify_email") is None
    with pytest.raises(ValueError):
        repo.create(uid, "magic", "f" * 64, 600)


def test_only_the_hash_is_stored(env, user_repo):
    uid = user_repo.create("t@b.co", PASSWORD, "T")
    token = email_auth_service.issue_token(uid, "verify_email", 600)
    (row,) = env["db"].execute("SELECT token_hash FROM auth_tokens")
    assert row["token_hash"] == email_auth_service.hash_token(token) != token
    assert len(row["token_hash"]) == 64


def test_register_returns_unverified_user_and_queues_verification(env):
    user, _ = register()
    assert user["isVerified"] is False
    (mail,) = env["outbox"]
    assert mail.to == "u@b.co" and "&lt;Dùng&gt;" in mail.html
    assert token_from(mail, "/verify-email")


def test_verify_email_marks_verified_once(env):
    from src.api.account_email import VerifyEmailPayload, verify_email
    from src.api.app import current_user

    user, request = register()
    token = token_from(env["outbox"][0], "/verify-email")
    assert call(verify_email, VerifyEmailPayload(token=token)) == (200, {"ok": True, "email": "u@b.co"})
    assert call(current_user, request)[1]["user"]["isVerified"] is True
    status, body = call(verify_email, VerifyEmailPayload(token=token))
    assert (status, body) == (400, {"error": "Liên kết xác minh không hợp lệ hoặc đã hết hạn."})
    assert call(verify_email, VerifyEmailPayload(token="nonsense"))[0] == 400


def test_resend_needs_login_and_is_rate_limited(env):
    from src.api.account_email import resend_verification, verify_email, VerifyEmailPayload

    with pytest.raises(ApiError) as e:
        call(resend_verification, FakeRequest())
    assert e.value.status_code == 401

    user, request = register()
    first = token_from(env["outbox"][0], "/verify-email")
    assert call(resend_verification, request) == (200, {"ok": True})
    assert len(env["outbox"]) == 2
    status, body = call(resend_verification, request)
    assert status == 429 and body["error"].endswith("1 phút.")
    env["clock"].now += 30
    assert call(resend_verification, request)[1]["error"].endswith("30 giây.")
    assert call(verify_email, VerifyEmailPayload(token=first))[0] == 400

    for _ in range(4):
        env["clock"].now += 61
        call(resend_verification, request)
    env["clock"].now += 61
    status, body = call(resend_verification, request)
    assert status == 429 and "phút" in body["error"]

    second = token_from(env["outbox"][-1], "/verify-email")
    assert call(verify_email, VerifyEmailPayload(token=second))[0] == 200
    assert call(resend_verification, request) == (200, {"ok": True, "alreadyVerified": True})


def test_email_change_unverifies_and_sends_to_new_address(env):
    from src.api.account_email import VerifyEmailPayload, verify_email
    from src.api.settings import put_account

    user, request = register()
    old_token = token_from(env["outbox"][0], "/verify-email")
    body = {"full_name": "U", "email": "new@b.co", "current_password": PASSWORD}
    status, account = call(put_account_handler(put_account), request, body)
    assert status == 200 and account["email"] == "new@b.co"
    assert user_row(env["db"], user["id"])["is_verified"] is False
    assert call(verify_email, VerifyEmailPayload(token=old_token))[0] == 400
    mail = env["outbox"][-1]
    assert mail.to == "new@b.co"
    assert call(verify_email, VerifyEmailPayload(token=token_from(mail, "/verify-email"))) == (
        200, {"ok": True, "email": "new@b.co"})


def put_account_handler(handler):
    from fastapi.responses import JSONResponse

    async def wrapped(request, body, background_tasks):
        return JSONResponse(await handler(request, body, background_tasks))

    return wrapped


def request_reset(email):
    from src.api.account_email import PasswordResetRequest, request_password_reset

    return call(request_password_reset, PasswordResetRequest(email=email), FakeRequest())


def confirm(token, password=NEW_PASSWORD):
    from src.api.account_email import PasswordResetConfirm, confirm_password_reset

    return call(confirm_password_reset, PasswordResetConfirm(token=token, password=password))


def test_reset_request_is_200_for_unknown_email_and_sends_nothing(env):
    assert request_reset("nobody@b.co") == (200, {"ok": True})
    assert env["outbox"] == []
    assert request_reset("not-an-email")[0] == 422


def test_full_password_reset_flow(env):
    from src.api.app import LoginPayload, login

    user, _ = register()
    env["outbox"].clear()
    for _ in range(3):
        call(login, LoginPayload(email="u@b.co", password="wrong-password"), FakeRequest())
    assert call(login, LoginPayload(email="u@b.co", password=PASSWORD), FakeRequest())[0] == 429

    assert request_reset(" U@B.co ") == (200, {"ok": True})
    (mail,) = env["outbox"]
    assert mail.to == "u@b.co" and "30 phút" in mail.text
    token = token_from(mail, "/reset-password")

    status, body = confirm(token, "short")
    assert status == 422 and "12" in body["error"]
    assert confirm(token) == (200, {"ok": True})
    assert confirm(token) == (400, {"error": "Liên kết đặt lại không hợp lệ hoặc đã hết hạn. Hãy yêu cầu liên kết mới."})

    row = user_row(env["db"], user["id"])
    assert row["is_verified"] is True
    request = FakeRequest()
    status, body = call(login, LoginPayload(email="u@b.co", password=NEW_PASSWORD), request)
    assert status == 200 and body["user"]["isVerified"] is True
    actions = [r["action"] for r in env["db"].execute("SELECT action FROM activity_log WHERE user_id = %s", (user["id"],))]
    assert "password_reset" in actions


def test_new_reset_link_invalidates_the_previous_one(env):
    register()
    env["outbox"].clear()
    request_reset("u@b.co")
    request_reset("u@b.co")
    first, second = (token_from(m, "/reset-password") for m in env["outbox"])
    assert confirm(first)[0] == 400
    assert confirm(second)[0] == 200


def test_expired_reset_link_is_rejected(env):
    register()
    env["outbox"].clear()
    request_reset("u@b.co")
    env["db"].execute_write("UPDATE auth_tokens SET expires_at = CURRENT_TIMESTAMP - interval '1 second'")
    assert confirm(token_from(env["outbox"][0], "/reset-password"))[0] == 400


def test_reset_limits_per_email_silent_and_per_ip_429(env):
    register()
    env["outbox"].clear()
    for _ in range(5):
        assert request_reset("u@b.co") == (200, {"ok": True})
    assert len(env["outbox"]) == 3
    for i in range(15):
        assert request_reset(f"x{i}@b.co")[0] == 200
    status, body = request_reset("u@b.co")
    assert status == 429 and "yêu cầu" in body["error"]


def test_auth_token_indexes_exist(db):
    defs = {r["indexname"]: r["indexdef"] for r in db.execute(
        "SELECT indexname, indexdef FROM pg_indexes WHERE tablename = 'auth_tokens'")}
    assert "UNIQUE" in defs["auth_tokens_token_hash_key"] and "(token_hash)" in defs["auth_tokens_token_hash_key"]
    assert "(user_id, purpose" in defs["idx_auth_tokens_user"]
