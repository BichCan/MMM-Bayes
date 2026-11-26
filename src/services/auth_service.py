from __future__ import annotations

from typing import Any

from src.database import DuplicateError, UserRepository, get_db, verify_password

PASSWORD_MIN_LENGTH = 12
PASSWORD_MAX_LENGTH = 128


def password_problem(password: object) -> str | None:
    if not isinstance(password, str) or not PASSWORD_MIN_LENGTH <= len(password) <= PASSWORD_MAX_LENGTH:
        return f"Mật khẩu phải dài từ {PASSWORD_MIN_LENGTH} đến {PASSWORD_MAX_LENGTH} ký tự."
    return None


def _user_repository() -> UserRepository:
    return UserRepository(get_db())


def public_user(user: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": user.get("user_id"),
        "email": user.get("email"),
        "fullName": user.get("full_name"),
        "role": user.get("role") or "user",
        "isVerified": bool(user.get("is_verified")),
    }


def register_user(email: str, password: str, full_name: str) -> dict[str, Any]:
    repository = _user_repository()
    normalized_email = email.strip().lower()
    if repository.get_by_email(normalized_email, include_password=False):
        raise DuplicateError("An account already exists for this email.")
    user_id = repository.create(email=normalized_email, password=password, full_name=full_name.strip())
    user = repository.get_by_id(user_id)
    if user is None:
        raise RuntimeError("The new user could not be loaded after creation.")
    return public_user(user)


def authenticate_user(email: str, password: str) -> dict[str, Any] | None:
    repository = _user_repository()
    if not repository.verify_password(email, password):
        return None
    user = repository.get_by_email(email, include_password=False)
    if user is None:
        return None
    repository.update_last_login(user["user_id"])
    return public_user(user)


def get_user(user_id: int) -> dict[str, Any] | None:
    user = _user_repository().get_by_id(user_id)
    if user is None or not user.get("is_active", True):
        return None
    return public_user(user)


def check_password(user_id: int, password: Any) -> bool:
    if not isinstance(password, str) or not password:
        return False
    user = _user_repository().get_by_id(user_id, include_password=True)
    if user is None or not user.get("is_active", True):
        return False
    return verify_password(password, user.get("password_hash") or "")


def set_password(user_id: int, new_password: str) -> bool:
    return _user_repository().update_password(user_id, new_password)
