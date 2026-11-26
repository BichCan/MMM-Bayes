from __future__ import annotations

from typing import Any

from src.database import AdminOverviewRepository, get_db


def overview() -> dict[str, Any]:
    c = AdminOverviewRepository(get_db()).counts()
    return {
        "users": {"total": c["users_total"], "admins": c["users_admins"], "locked": c["users_locked"]},
        "priors": {"active": c["priors_active"], "draft": c["priors_draft"]},
        "transforms": {"enabled": c["transforms_enabled"], "total": c["transforms_total"]},
        "jobs": {"queued": c["jobs_queued"], "running": c["jobs_running"], "failed_24h": c["jobs_failed_24h"]},
    }
