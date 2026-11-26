from __future__ import annotations

import hashlib
import logging
import os
import secrets
from urllib.parse import quote

from src.database import AuthTokenRepository, UserRepository, get_db
from src.services import account_emails, mailer, rate_limit
from src.services.activity_service import log_activity

logger = logging.getLogger(__name__)

VERIFY_EMAIL = "verify_email"
PASSWORD_RESET = "password_reset"
DEFAULT_RESET_TTL_SECONDS = 30 * 60
DEFAULT_VERIFY_TTL_SECONDS = 24 * 60 * 60
TOKEN_BYTES = 32
MAX_TOKEN_LENGTH = 128


class InvalidTokenError(Exception):
    pass


def _ttl(name: str, default: int) -> int:
    try:
        value = int(os.getenv(name, "").strip())
    except ValueError:
        return default
    return value if value > 0 else default


def reset_ttl_seconds() -> int:
    return _ttl("PASSWORD_RESET_TTL_SECONDS", DEFAULT_RESET_TTL_SECONDS)


def verify_ttl_seconds() -> int:
    return _ttl("VERIFY_EMAIL_TTL_SECONDS", DEFAULT_VERIFY_TTL_SECONDS)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _tokens() -> AuthTokenRepository:
    return AuthTokenRepository(get_db())


def _users() -> UserRepository:
    return UserRepository(get_db())


def issue_token(user_id: int, purpose: str, ttl_seconds: int) -> str:
    token = secrets.token_urlsafe(TOKEN_BYTES)
    _tokens().create(user_id, purpose, hash_token(token), ttl_seconds)
    return token


def _consume(token: str, purpose: str) -> dict:
    if not isinstance(token, str) or not token or len(token) > MAX_TOKEN_LENGTH:
        raise InvalidTokenError
    row = _tokens().consume(hash_token(token), purpose)
    if row is None:
        raise InvalidTokenError
    return row


def send_verification_email(user_id: int) -> None:
    try:
        user = _users().get_by_id(user_id)
        if user is None or not user.get("is_active", True) or user.get("is_verified"):
            return
        ttl = verify_ttl_seconds()
        token = issue_token(user_id, VERIFY_EMAIL, ttl)
        link = mailer.app_link(f"/verify-email?token={quote(token)}")
        mail = account_emails.verification_email(user["email"], user.get("full_name"), link, max(1, ttl // 3600))
        mailer.send(mail)
    except Exception:
        logger.exception("Could not send the verification email for user %s", user_id)


def send_password_reset_email(email: str) -> None:
    try:
        user = _users().get_by_email(email, include_password=False)
        if user is None or not user.get("is_active", True):
            logger.info("Password reset requested for an email without an active account")
            return
        ttl = reset_ttl_seconds()
        token = issue_token(user["user_id"], PASSWORD_RESET, ttl)
        link = mailer.app_link(f"/reset-password?token={quote(token)}")
        mail = account_emails.password_reset_email(user["email"], user.get("full_name"), link, max(1, ttl // 60))
        mailer.send(mail)
    except Exception:
        logger.exception("Could not send the password reset email")


def reset_password(token: str, new_password: str) -> str:
    row = _consume(token, PASSWORD_RESET)
    user_id, email = row["user_id"], row["email"]
    if not _users().reset_password(user_id, new_password):
        raise InvalidTokenError
    _tokens().invalidate(user_id, PASSWORD_RESET)
    rate_limit.limiter.record_login_success(email)
    rate_limit.limiter.record_password_success(user_id)
    log_activity(user_id, "decision", "password_reset", "Đặt lại mật khẩu qua email")
    return email


def verify_email(token: str) -> str:
    row = _consume(token, VERIFY_EMAIL)
    _users().set_verified(row["user_id"], True)
    log_activity(row["user_id"], "decision", "email_verified", "Xác minh email", message=row["email"])
    return row["email"]


def is_verified(user_id: int) -> bool:
    user = _users().get_by_id(user_id)
    return bool(user and user.get("is_verified"))

