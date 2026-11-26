from __future__ import annotations

from fastapi import Request

from src.api.errors import require_user
from src.services.admin import users


def require_admin(request: Request) -> int:
    user_id = require_user(request)
    users.check_admin(user_id)
    return user_id
