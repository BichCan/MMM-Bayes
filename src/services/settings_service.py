from __future__ import annotations

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from src.api.errors import ApiError
from src.database import AuthTokenRepository, DuplicateError, get_db
from src.services import auth_service, rate_limit
from src.services.activity_service import log_activity
from src.services.file_storage import get_storage

EMAIL_RE = re.compile(r"^\S+@\S+\.\S+$")
DATA_DIR = Path(__file__).resolve().parents[2] / "data"
NUMBER_FORMATS = {"vi": "vi-VN", "en": "en-US"}
WRONG_PASSWORD = "Mật khẩu hiện tại không đúng."
DEFAULT_MODEL_DEFAULTS = {"rhat_max": 1.01, "ess_min": 400, "divergences_max": 0, "hdi_prob": 0.94}


def _get_setting(key: str, default: Any) -> Any:
    row = get_db().execute_one("SELECT value FROM app_settings WHERE key = %s", (key,))
    return default if row is None else row["value"]


def _put_setting(key: str, value: Any, user_id: int) -> None:
    get_db().execute_write(
        """
        INSERT INTO app_settings (key, value, updated_by, updated_at)
        VALUES (%s, %s::jsonb, %s, CURRENT_TIMESTAMP)
        ON CONFLICT (key) DO UPDATE
        SET value = EXCLUDED.value, updated_by = EXCLUDED.updated_by, updated_at = CURRENT_TIMESTAMP
        RETURNING key
        """,
        (key, json.dumps(value), user_id),
    )


def get_account(user_id: int) -> dict[str, Any]:
    row = get_db().execute_one("SELECT full_name, email FROM users WHERE user_id = %s", (user_id,))
    if row is None:
        raise ApiError("Phiên đăng nhập không còn hợp lệ.", 401)
    return {"full_name": row["full_name"] or "", "email": row["email"]}


UPDATE_NAME_SQL = "UPDATE users SET full_name = %s, email = %s, updated_at = CURRENT_TIMESTAMP WHERE user_id = %s"
UPDATE_EMAIL_SQL = (
    "UPDATE users SET full_name = %s, email = %s, is_verified = FALSE, updated_at = CURRENT_TIMESTAMP"
    " WHERE user_id = %s"
)


def put_account(
    user_id: int, body: dict[str, Any], on_email_changed: Callable[[int], None] | None = None
) -> dict[str, Any]:
    name = (body.get("full_name") or "").strip()
    email = (body.get("email") or "").strip().lower()
    if not name:
        raise ApiError("Tên hiển thị không được để trống.", 400)
    if not EMAIL_RE.match(email):
        raise ApiError("Email không hợp lệ.", 400)
    current_email = get_account(user_id)["email"].strip().lower()
    email_changed = email != current_email
    if email_changed:
        password = body.get("current_password")
        if not isinstance(password, str) or not password:
            raise ApiError("Nhập mật khẩu hiện tại để đổi email.", 400)
        _raise_if_blocked(user_id)
        _verify_current_password(user_id, password)
    try:
        get_db().execute_write(UPDATE_EMAIL_SQL if email_changed else UPDATE_NAME_SQL, (name, email, user_id))
    except DuplicateError:
        raise ApiError("Email này đã có tài khoản.", 409) from None
    if email_changed:
        AuthTokenRepository(get_db()).invalidate(user_id, "verify_email")
        log_activity(user_id, "decision", "email_changed", "Đổi email đăng nhập", message=f"{current_email} → {email}")
        if on_email_changed is not None:
            on_email_changed(user_id)
    return get_account(user_id)


def _raise_if_blocked(user_id: int) -> None:
    wait = rate_limit.limiter.password_retry_after(user_id)
    if wait > 0:
        raise ApiError(rate_limit.blocked_message(wait), 429,
                       headers={"Retry-After": str(rate_limit.retry_after_seconds(wait))})


def _verify_current_password(user_id: int, password: Any) -> None:
    if not auth_service.check_password(user_id, password):
        rate_limit.limiter.record_password_failure(user_id)
        raise ApiError(WRONG_PASSWORD, 403)
    rate_limit.limiter.record_password_success(user_id)


def change_password(user_id: int, body: dict[str, Any]) -> dict[str, bool]:
    current, new = body.get("current_password"), body.get("new_password")
    _raise_if_blocked(user_id)
    if not isinstance(new, str) or not (
        auth_service.PASSWORD_MIN_LENGTH <= len(new) <= auth_service.PASSWORD_MAX_LENGTH
    ):
        raise ApiError(
            f"Mật khẩu mới phải dài từ {auth_service.PASSWORD_MIN_LENGTH} đến {auth_service.PASSWORD_MAX_LENGTH} ký tự.", 400
        )
    _verify_current_password(user_id, current)
    if new == current:
        raise ApiError("Mật khẩu mới phải khác mật khẩu hiện tại.", 400)
    auth_service.set_password(user_id, new)
    log_activity(user_id, "decision", "password_changed", "Đổi mật khẩu")
    return {"ok": True}


def get_system() -> dict[str, Any]:
    fmt = _get_setting("number_format", "vi-VN")
    return {
        "data_dir": str(DATA_DIR),
        "parallel_fits": int(_get_setting("max_parallel_fits", 1)),
        "browser_notifications": bool(_get_setting("browser_notifications", False)),
        "number_format": next((k for k, v in NUMBER_FORMATS.items() if v == fmt), "vi"),
    }


def put_system(user_id: int, body: dict[str, Any]) -> dict[str, Any]:
    parallel = body.get("parallel_fits")
    try:
        parallel = int(parallel)
    except (TypeError, ValueError):
        raise ApiError("Số lần fit song song phải là 1 hoặc 2.", 400) from None
    if parallel not in (1, 2):
        raise ApiError("Số lần fit song song phải là 1 hoặc 2.", 400)
    if body.get("number_format") not in NUMBER_FORMATS:
        raise ApiError("Định dạng số không hợp lệ.", 400)
    _put_setting("max_parallel_fits", parallel, user_id)
    _put_setting("browser_notifications", bool(body.get("browser_notifications")), user_id)
    _put_setting("number_format", NUMBER_FORMATS[body["number_format"]], user_id)
    return get_system()


def get_model_defaults() -> dict[str, Any]:
    return {**DEFAULT_MODEL_DEFAULTS, **_get_setting("model_defaults", {})}


def put_model_defaults(user_id: int, body: dict[str, Any]) -> dict[str, Any]:
    rhat_max, ess_min = body.get("rhat_max"), body.get("ess_min")
    divergences_max, hdi_prob = body.get("divergences_max"), body.get("hdi_prob")
    num = (int, float)
    if not (isinstance(rhat_max, num) and 1 < rhat_max <= 1.5):
        raise ApiError("R-hat tối đa phải lớn hơn 1 và không quá 1,5.", 400)
    if not (isinstance(ess_min, num) and ess_min >= 1):
        raise ApiError("ESS tối thiểu phải từ 1 trở lên.", 400)
    if not (isinstance(divergences_max, int) and not isinstance(divergences_max, bool) and divergences_max >= 0):
        raise ApiError("Số divergence tối đa phải là số nguyên không âm.", 400)
    if not (isinstance(hdi_prob, num) and 0.5 < hdi_prob < 1):
        raise ApiError("Mức HDI phải nằm giữa 50% và 100%.", 400)
    values = {"rhat_max": rhat_max, "ess_min": ess_min, "divergences_max": divergences_max, "hdi_prob": hdi_prob}
    _put_setting("model_defaults", values, user_id)
    log_activity(
        user_id, "decision", "model_defaults_changed", "Đổi ngưỡng chẩn đoán và báo cáo",
        message=f"R-hat < {rhat_max}, ESS ≥ {ess_min}, divergence ≤ {divergences_max}, HDI {round(hdi_prob * 100)}%",
    )
    return get_model_defaults()


def delete_all_data(user_id: int) -> None:
    steps = (
        "DELETE FROM models WHERE user_id = %s",
        "DELETE FROM pipeline_runs WHERE user_id = %s",
        "DELETE FROM projects WHERE user_id = %s",
        "DELETE FROM datasets WHERE user_id = %s",
        "DELETE FROM organisations WHERE owner_user_id = %s",
        "DELETE FROM activity_log WHERE user_id = %s",
    )
    keys = [r["storage_key"] for r in get_db().execute(
        "SELECT storage_key FROM datasets WHERE user_id = %s AND storage_key IS NOT NULL", (user_id,))]
    keys += [r["path"] for r in get_db().execute(
        "SELECT a.path FROM model_artifacts a JOIN models m ON m.model_id = a.model_id WHERE m.user_id = %s", (user_id,))]
    with get_db().transaction() as conn:
        with conn.cursor() as cur:
            for sql in steps:
                cur.execute(sql, (user_id,))
    storage = get_storage()
    for key in keys:
        storage.delete(key)
