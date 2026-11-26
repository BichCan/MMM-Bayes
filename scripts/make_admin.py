"""Grant the admin role to an account that has already registered.

Usage (from the repository root):  uv run python scripts/make_admin.py --email <email>
Uses the database configured for the app (DB_* variables, as ``get_db()`` does). The change is written to the
admin audit log with no acting user (it was made from the command line).
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.database import AuditRepository, DatabaseError, get_db  # noqa: E402
from src.services.admin.users import make_admin  # noqa: E402

logger = logging.getLogger("make_admin")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cấp quyền admin cho một tài khoản đã đăng ký.")
    parser.add_argument("--email", required=True, help="Email của tài khoản")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    email = args.email.strip().lower()
    try:
        user_id = make_admin(email)
        if user_id is None:
            logger.error("Không có tài khoản nào với email %s. Hãy đăng ký trước.", email)
            return 1
        AuditRepository(get_db()).add(None, "grant_admin", "user", user_id, None, {"role": "admin", "via": "scripts/make_admin.py"})
    except DatabaseError as exc:
        logger.error("Không cập nhật được cơ sở dữ liệu: %s", exc)
        return 2
    logger.info("Đã cấp quyền admin cho %s (id %d).", email, user_id)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
