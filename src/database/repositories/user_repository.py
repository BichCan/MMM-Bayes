from __future__ import annotations

import logging
from typing import Any

from ..base_repository import BaseRepository
from ..security import hash_password, verify_password

logger = logging.getLogger(__name__)


class UserRepository(BaseRepository):
    table_name = "users"
    primary_key = "user_id"

    def create(
        self,
        email: str,
        password: str,
        full_name: str | None = None,
        avatar_url: str | None = None,
        preferred_language: str = "vi",
        timezone: str = "Asia/Ho_Chi_Minh",
        **kwargs: Any,
    ) -> int:
        pwd_hash = hash_password(password)
        sql = """
            INSERT INTO users (
                email, password_hash, full_name, avatar_url,
                preferred_language, timezone, is_active, is_verified,
                created_at, updated_at
            ) VALUES (%s, %s, %s, %s, %s, %s, TRUE, FALSE, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            RETURNING user_id;
        """
        user_id = self.db.execute_write(
            sql,
            (email.strip().lower(), pwd_hash, full_name, avatar_url, preferred_language, timezone),
        )
        logger.info("Created user '%s' (ID: %d)", email, user_id)
        return user_id

    def get_by_id(self, item_id: int, include_password: bool = False) -> dict[str, Any] | None:
        user = super().get_by_id(item_id)
        if user and not include_password:
            user.pop("password_hash", None)
        return user

    def get_by_email(self, email: str, include_password: bool = True) -> dict[str, Any] | None:
        sql = "SELECT * FROM users WHERE email = %s"
        row = self.db.execute_one(sql, (email.strip().lower(),))
        user = self._row_to_dict(row)
        if user and not include_password:
            user.pop("password_hash", None)
        return user

    def verify_password(self, email: str, password: str) -> bool:
        user = self.get_by_email(email)
        if not user or not user.get("is_active"):
            return False
        return verify_password(password, user.get("password_hash", ""))

    def update_password(self, user_id: int, new_password: str) -> bool:
        pwd_hash = hash_password(new_password)
        sql = "UPDATE users SET password_hash = %s, updated_at = CURRENT_TIMESTAMP WHERE user_id = %s"
        return self.db.execute_write(sql, (pwd_hash, user_id)) > 0

    def reset_password(self, user_id: int, new_password: str) -> bool:
        pwd_hash = hash_password(new_password)
        sql = (
            "UPDATE users SET password_hash = %s, is_verified = TRUE, updated_at = CURRENT_TIMESTAMP"
            " WHERE user_id = %s AND is_active IS TRUE"
        )
        return self.db.execute_write(sql, (pwd_hash, user_id)) > 0

    def set_verified(self, user_id: int, verified: bool = True) -> bool:
        sql = "UPDATE users SET is_verified = %s, updated_at = CURRENT_TIMESTAMP WHERE user_id = %s"
        return self.db.execute_write(sql, (verified, user_id)) > 0

    def update_last_login(self, user_id: int) -> bool:
        sql = "UPDATE users SET last_login_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP WHERE user_id = %s"
        return self.db.execute_write(sql, (user_id,)) > 0

    def deactivate(self, user_id: int) -> bool:
        sql = "UPDATE users SET is_active = FALSE, updated_at = CURRENT_TIMESTAMP WHERE user_id = %s"
        return self.db.execute_write(sql, (user_id,)) > 0
