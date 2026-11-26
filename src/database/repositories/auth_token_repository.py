from __future__ import annotations

from typing import Any

from ..base_repository import BaseRepository

PURPOSES = ("verify_email", "password_reset")


def _check_purpose(purpose: str) -> None:
    if purpose not in PURPOSES:
        raise ValueError(f"Unknown token purpose: {purpose}")


class AuthTokenRepository(BaseRepository):
    table_name = "auth_tokens"
    primary_key = "token_id"

    def create(self, user_id: int, purpose: str, token_hash: str, ttl_seconds: int) -> int:
        _check_purpose(purpose)
        with self.db.transaction() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE auth_tokens SET used_at = CURRENT_TIMESTAMP"
                    " WHERE user_id = %s AND purpose = %s AND used_at IS NULL",
                    (user_id, purpose),
                )
                cur.execute(
                    "INSERT INTO auth_tokens (user_id, purpose, token_hash, expires_at)"
                    " VALUES (%s, %s, %s, CURRENT_TIMESTAMP + make_interval(secs => %s))"
                    " RETURNING token_id",
                    (user_id, purpose, token_hash, ttl_seconds),
                )
                return cur.fetchone()[0]

    def consume(self, token_hash: str, purpose: str) -> dict[str, Any] | None:
        _check_purpose(purpose)
        row = self.db.execute_one(
            """
            UPDATE auth_tokens t SET used_at = CURRENT_TIMESTAMP
            FROM users u
            WHERE t.token_hash = %s AND t.purpose = %s AND t.used_at IS NULL
              AND t.expires_at > CURRENT_TIMESTAMP
              AND u.user_id = t.user_id AND u.is_active IS TRUE
            RETURNING t.user_id, u.email
            """,
            (token_hash, purpose),
        )
        return self._row_to_dict(row)

    def invalidate(self, user_id: int, purpose: str) -> int:
        _check_purpose(purpose)
        return self.db.execute_write(
            "UPDATE auth_tokens SET used_at = CURRENT_TIMESTAMP"
            " WHERE user_id = %s AND purpose = %s AND used_at IS NULL",
            (user_id, purpose),
        )

    def get_by_hash(self, token_hash: str) -> dict[str, Any] | None:
        row = self.db.execute_one("SELECT * FROM auth_tokens WHERE token_hash = %s", (token_hash,))
        return self._row_to_dict(row)
