from __future__ import annotations

import asyncio
import json
import os
from urllib.parse import unquote

os.environ.setdefault("SESSION_SECRET", "x" * 40)

import pytest

from src.api.errors import ApiError
from src.services import auth_service, files_service, rate_limit, settings_service
from src.services.rate_limit import LimiterSettings, LoginRateLimiter

ADMIN_ID, USER_ID = 1, 2


class FakeClient:
    host = "10.0.0.1"


class FakeRequest:
    def __init__(self, session: dict | None = None, headers: dict | None = None) -> None:
        self.session = dict(session or {})
        self.headers = headers or {}
        self.client = FakeClient()


class FakeDb:
    def __init__(self, row: dict | None = None) -> None:
        self.row = row
        self.writes: list[tuple] = []

    def execute_one(self, sql, params=None):
        return self.row

    def execute_write(self, sql, params=None):
        self.writes.append((sql, params))
        return 1


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock(monkeypatch):
    c = Clock()
    monkeypatch.setattr(rate_limit, "limiter", LoginRateLimiter(LimiterSettings(3, 5, 900), c))
    return c


@pytest.fixture
def activity(monkeypatch):
    logged: list[tuple] = []
    monkeypatch.setattr(settings_service, "log_activity", lambda *a, **k: logged.append((a, k)))
    return logged


@pytest.fixture
def roles(monkeypatch):
    from src.services.admin import users

    def check(user_id):
        if user_id != ADMIN_ID:
            raise ApiError("Bạn không có quyền quản trị.", 403)

    monkeypatch.setattr(users, "check_admin", check)
    monkeypatch.setattr(settings_service, "put_system", lambda uid, body: {"saved_by": uid})
    monkeypatch.setattr(settings_service, "put_model_defaults", lambda uid, body: {"saved_by": uid})


@pytest.mark.parametrize("handler", ["put_system", "put_model_defaults"])
def test_system_puts_are_403_for_non_admin(roles, handler):
    from src.api import settings as api

    with pytest.raises(ApiError) as e:
        asyncio.run(getattr(api, handler)(FakeRequest({"user_id": USER_ID}), {}))
    assert e.value.status_code == 403
    assert e.value.message == "Chỉ quản trị viên được đổi cài đặt hệ thống."


@pytest.mark.parametrize("handler", ["put_system", "put_model_defaults"])
def test_system_puts_pass_for_admin(roles, handler):
    from src.api import settings as api

    assert asyncio.run(getattr(api, handler)(FakeRequest({"user_id": ADMIN_ID}), {})) == {"saved_by": ADMIN_ID}


def test_system_put_without_session_is_401(roles):
    from src.api import settings as api

    with pytest.raises(ApiError) as e:
        asyncio.run(api.put_system(FakeRequest({}), {}))
    assert e.value.status_code == 401


def test_password_route_is_registered():
    from src.api.app import app

    paths = app.openapi()["paths"]
    assert "post" in paths["/api/settings/password"]
    assert "get" in paths["/api/files/{dataset_id}/download"]


@pytest.fixture
def account(monkeypatch, activity, clock):
    db = FakeDb()
    monkeypatch.setattr(settings_service, "get_db", lambda: db)
    monkeypatch.setattr(settings_service, "get_account", lambda uid: {"full_name": "A", "email": "old@b.co"})
    monkeypatch.setattr(auth_service, "check_password", lambda uid, pw: pw == "correct-password")
    return db


def test_same_email_needs_no_password(account, activity):
    settings_service.put_account(USER_ID, {"full_name": "Tên mới", "email": " OLD@b.co "})
    assert account.writes[0][1] == ("Tên mới", "old@b.co", USER_ID)
    assert activity == []


@pytest.mark.parametrize("password", [None, ""])
def test_new_email_without_password_is_400(account, password):
    with pytest.raises(ApiError) as e:
        settings_service.put_account(USER_ID, {"full_name": "A", "email": "new@b.co", "current_password": password})
    assert (e.value.status_code, e.value.message) == (400, "Nhập mật khẩu hiện tại để đổi email.")
    assert account.writes == []


def test_new_email_with_wrong_password_is_403(account):
    with pytest.raises(ApiError) as e:
        settings_service.put_account(USER_ID, {"full_name": "A", "email": "new@b.co", "current_password": "nope"})
    assert (e.value.status_code, e.value.message) == (403, "Mật khẩu hiện tại không đúng.")
    assert account.writes == []


def test_new_email_with_right_password_saves_and_logs(account, activity):
    body = {"full_name": "A", "email": "New@b.co", "current_password": "correct-password"}
    settings_service.put_account(USER_ID, body)
    assert account.writes[0][1] == ("A", "new@b.co", USER_ID)
    (args, kwargs), = activity
    assert args[2] == "email_changed"
    assert "correct-password" not in json.dumps([args, kwargs], ensure_ascii=False)


def test_wrong_passwords_on_email_change_are_rate_limited(account):
    bad = {"full_name": "A", "email": "new@b.co", "current_password": "nope"}
    for _ in range(3):
        with pytest.raises(ApiError):
            settings_service.put_account(USER_ID, bad)
    with pytest.raises(ApiError) as e:
        settings_service.put_account(USER_ID, dict(bad, current_password="correct-password"))
    assert e.value.status_code == 429
    assert account.writes == []


def test_email_change_and_password_change_share_one_limit(account, monkeypatch):
    for _ in range(2):
        with pytest.raises(ApiError):
            settings_service.put_account(USER_ID, {"full_name": "A", "email": "new@b.co", "current_password": "nope"})
    with pytest.raises(ApiError):
        settings_service.change_password(USER_ID, {"current_password": "nope", "new_password": "new-password-456"})
    with pytest.raises(ApiError) as e:
        settings_service.change_password(USER_ID, {"current_password": "correct-password", "new_password": "new-password-456"})
    assert e.value.status_code == 429


def test_duplicate_email_keeps_409(account, monkeypatch):
    from src.database import DuplicateError

    def dup(*_):
        raise DuplicateError("dup")

    monkeypatch.setattr(account, "execute_write", dup)
    with pytest.raises(ApiError) as e:
        settings_service.put_account(USER_ID, {"full_name": "A", "email": "new@b.co", "current_password": "correct-password"})
    assert (e.value.status_code, e.value.message) == (409, "Email này đã có tài khoản.")


@pytest.fixture
def passwords(monkeypatch, clock, activity):
    saved: dict = {}
    monkeypatch.setattr(auth_service, "check_password", lambda uid, pw: pw == "old-password-123")
    monkeypatch.setattr(auth_service, "set_password", lambda uid, pw: saved.update({uid: pw}) or True)
    return saved


def test_change_password_happy_path(passwords, activity):
    from src.api import settings as api

    body = {"current_password": "old-password-123", "new_password": "new-password-456"}
    assert asyncio.run(api.change_password(FakeRequest({"user_id": USER_ID}), body)) == {"ok": True}
    assert passwords == {USER_ID: "new-password-456"}
    (args, kwargs), = activity
    assert args[2] == "password_changed"
    assert "password-" not in json.dumps([args, kwargs])


def test_change_password_wrong_current_is_403(passwords):
    with pytest.raises(ApiError) as e:
        settings_service.change_password(USER_ID, {"current_password": "bad", "new_password": "new-password-456"})
    assert (e.value.status_code, e.value.message) == (403, "Mật khẩu hiện tại không đúng.")
    assert passwords == {}


@pytest.mark.parametrize("new", ["short", "x" * 129, None])
def test_change_password_length_is_400(passwords, new):
    with pytest.raises(ApiError) as e:
        settings_service.change_password(USER_ID, {"current_password": "old-password-123", "new_password": new})
    assert (e.value.status_code, e.value.message) == (400, "Mật khẩu mới phải dài từ 12 đến 128 ký tự.")


def test_change_password_same_as_current_is_400(passwords):
    with pytest.raises(ApiError) as e:
        settings_service.change_password(USER_ID, {"current_password": "old-password-123", "new_password": "old-password-123"})
    assert (e.value.status_code, e.value.message) == (400, "Mật khẩu mới phải khác mật khẩu hiện tại.")


def test_wrong_current_passwords_are_rate_limited(passwords, clock):
    bad = {"current_password": "bad", "new_password": "new-password-456"}
    for _ in range(3):
        with pytest.raises(ApiError):
            settings_service.change_password(USER_ID, bad)
    with pytest.raises(ApiError) as e:
        settings_service.change_password(USER_ID, {"current_password": "old-password-123", "new_password": "new-password-456"})
    assert e.value.status_code == 429
    assert e.value.headers == {"Retry-After": "900"}
    assert e.value.message == "Bạn đã nhập sai quá nhiều lần. Hãy thử lại sau 15 phút."
    assert passwords == {}


def _login(email: str, password: str, headers: dict | None = None):
    from src.api.app import LoginPayload, login

    request = FakeRequest(headers=headers)
    return asyncio.run(login(LoginPayload(email=email, password=password), request)), request


@pytest.fixture
def accounts(monkeypatch, clock):
    from src.api import app as app_module

    def authenticate(email, password):
        return {"id": 5, "email": email} if password == "right" else None

    monkeypatch.setattr(app_module, "authenticate_user", authenticate)
    return clock


def test_login_blocks_after_max_failures_before_checking_password(accounts, monkeypatch):
    for _ in range(3):
        resp, _ = _login("a@b.co", "wrong")
        assert resp.status_code == 401
    accounts.now = 125
    from src.api import app as app_module

    monkeypatch.setattr(app_module, "authenticate_user", lambda *_: pytest.fail("password checked while blocked"))
    resp, _ = _login("A@b.co", "right")
    assert resp.status_code == 429
    assert resp.headers["retry-after"] == "775"
    assert json.loads(resp.body) == {"error": "Bạn đã nhập sai quá nhiều lần. Hãy thử lại sau 13 phút."}


def test_login_unblocks_after_window(accounts):
    for _ in range(3):
        _login("a@b.co", "wrong")
    accounts.now = 900
    resp, request = _login("a@b.co", "right")
    assert resp.status_code == 200
    assert request.session["user_id"] == 5


def test_successful_login_clears_email_failures(accounts):
    for _ in range(2):
        _login("a@b.co", "wrong")
    assert _login("a@b.co", "right")[0].status_code == 200
    for _ in range(2):
        assert _login("a@b.co", "wrong")[0].status_code == 401
    assert _login("a@b.co", "right")[0].status_code == 200


def test_login_per_ip_limit(accounts):
    for i in range(5):
        _login(f"u{i}@b.co", "wrong")
    assert _login("fresh@b.co", "right")[0].status_code == 429


def test_login_ip_from_forwarded_for_only_with_trust_proxy(accounts, monkeypatch):
    for i in range(5):
        _login(f"u{i}@b.co", "wrong", {"x-forwarded-for": "203.0.113.5"})
    monkeypatch.setenv("TRUST_PROXY", "true")
    assert _login("fresh@b.co", "right", {"x-forwarded-for": "203.0.113.5"})[0].status_code == 200
    for i in range(5):
        _login(f"v{i}@b.co", "wrong", {"x-forwarded-for": "198.51.100.7"})
    assert _login("fresh2@b.co", "right", {"x-forwarded-for": "198.51.100.7"})[0].status_code == 429
    assert _login("fresh2@b.co", "right", {"x-forwarded-for": "192.0.2.1"})[0].status_code == 200


def test_wrong_login_keeps_generic_401(accounts):
    resp, _ = _login("a@b.co", "wrong")
    assert json.loads(resp.body) == {"error": "Email hoặc mật khẩu không chính xác."}


class FakeStorage:
    def __init__(self, files: dict[str, bytes], missing: Exception | None = None) -> None:
        self.files = files
        self.missing = missing

    def read_bytes(self, key: str) -> bytes:
        if key not in self.files:
            raise self.missing or FileNotFoundError(key)
        return self.files[key]


def _download(monkeypatch, row, storage):
    from src.api import files as api

    monkeypatch.setattr(files_service, "get_db", lambda: FakeDb(row))
    monkeypatch.setattr(files_service, "get_storage", lambda: storage)
    return asyncio.run(api.download_file(10, FakeRequest({"user_id": USER_ID})))


def test_download_owner_gets_bytes_and_headers(monkeypatch):
    row = {"file_name": "Dữ liệu quý 1.csv", "file_format": "csv", "storage_key": "user_2/abc_data.csv"}
    resp = _download(monkeypatch, row, FakeStorage({"user_2/abc_data.csv": b"a,b\n1,2\n"}))
    assert resp.status_code == 200
    assert resp.body == b"a,b\n1,2\n"
    assert resp.headers["content-type"] == "text/csv; charset=utf-8"
    assert resp.headers["cache-control"] == "no-store"
    disposition = resp.headers["content-disposition"]
    assert disposition.startswith('attachment; filename="Du lieu quy 1.csv"; filename*=UTF-8\'\'')
    assert unquote(disposition.split("UTF-8''", 1)[1]) == "Dữ liệu quý 1.csv"


def test_download_other_users_file_is_404(monkeypatch):
    with pytest.raises(ApiError) as e:
        _download(monkeypatch, None, FakeStorage({}))
    assert (e.value.status_code, e.value.message) == (404, "Không tìm thấy tệp.")


def test_download_missing_local_bytes_is_404(monkeypatch):
    row = {"file_name": "a.xlsx", "file_format": "xlsx", "storage_key": "user_2/gone.xlsx"}
    with pytest.raises(ApiError) as e:
        _download(monkeypatch, row, FakeStorage({}))
    assert (e.value.status_code, e.value.message) == (404, "Tệp gốc không còn trên kho lưu trữ.")


def test_download_missing_r2_object_is_404(monkeypatch):
    from botocore.exceptions import ClientError

    missing = ClientError({"Error": {"Code": "NoSuchKey", "Message": "gone"}}, "GetObject")
    row = {"file_name": "a.csv", "file_format": "csv", "storage_key": "user_2/gone.csv"}
    with pytest.raises(ApiError) as e:
        _download(monkeypatch, row, FakeStorage({}, missing))
    assert e.value.status_code == 404


def test_download_other_storage_errors_propagate(monkeypatch):
    row = {"file_name": "a.csv", "file_format": "csv", "storage_key": "user_2/a.csv"}
    with pytest.raises(PermissionError):
        _download(monkeypatch, row, FakeStorage({}, PermissionError("denied")))


@pytest.mark.parametrize(
    "fmt, name, expected",
    [
        ("xlsx", "a.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
        ("xls", "a.xls", "application/vnd.ms-excel"),
        ("parquet", "a.parquet", "application/vnd.apache.parquet"),
        (None, "a.CSV", "text/csv; charset=utf-8"),
        ("json", "a.json", "application/octet-stream"),
    ],
)
def test_media_type(fmt, name, expected):
    assert files_service.media_type(fmt, name) == expected


def test_content_disposition_strips_quotes_and_newlines():
    header = files_service.content_disposition('bad"name\r\nX-Evil: 1.csv')
    assert "\r" not in header and "\n" not in header
    assert header.startswith('attachment; filename="badnameX-Evil: 1.csv"')


def test_download_reads_through_local_file_storage(monkeypatch, tmp_path):
    from src.services.file_storage import LocalFileStorage

    storage = LocalFileStorage(tmp_path)
    key = storage.save(USER_ID, "bảng chi tiêu.xlsx", b"PK\x03\x04data")
    row = {"file_name": "bảng chi tiêu.xlsx", "file_format": None, "storage_key": key}
    resp = _download(monkeypatch, row, storage)
    assert resp.body == b"PK\x03\x04data"
    assert resp.headers["content-type"] == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    storage.delete(key)
    with pytest.raises(ApiError) as e:
        _download(monkeypatch, row, storage)
    assert e.value.message == "Tệp gốc không còn trên kho lưu trữ."
