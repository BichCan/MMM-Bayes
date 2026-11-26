from __future__ import annotations

import re
from typing import Any

from unidecode import unidecode

from src.database import PriorCategoryRepository, PriorRepository, get_db
from src.pipeline.modeling import distributions
from src.services import priors as roi_priors
from src.services.admin.common import audit, conflict, invalid

ROI_CATEGORY = "roi"
MAX_BYTES = 5 * 1024 * 1024
FIRST_DATA_LINE = 2


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", unidecode(text).lower()).strip("_") or "x"


def learned_code(industry: str, channel: str) -> str:
    return f"learned.roi.{slug(industry)}.{slug(channel)}"


def _fields(row: dict[str, Any], category_id: int, params: dict[str, float]) -> dict[str, Any]:
    return {
        "name": f"ROI {row['channel']}, {row['industry']}", "category_id": category_id, "target": "roi",
        "distribution": "LogNormal", "params": params, "scope": "industry_channel", "industry": row["industry"],
        "channel": row["channel"], "source": "learned", "status": "active",
        "description": f"Học được từ {row['n_companies']} công ty ({row['n_companies_channel']} có kênh này).",
    }


def _meta(row: dict[str, Any], sha256: str) -> dict[str, Any]:
    keys = ("median", "hdi_low", "hdi_high", "mu_log", "sd_log", "n_companies", "n_companies_channel")
    return {**{k: row[k] for k in keys}, "file_sha256": sha256}


def _save(repo: PriorRepository, row: dict[str, Any], fields: dict[str, Any], meta: dict[str, Any], actor_id: int) -> bool:
    prior_code = learned_code(row["industry"], row["channel"])
    existing = repo.find_by_code(prior_code)
    if existing is None:
        repo.create(prior_code, fields, actor_id, meta)
        return True
    kept = {k: existing[k] for k in ("name", "status", "description")}
    repo.update(existing["id"], {**fields, **kept}, actor_id, meta)
    return False


def import_csv(actor_id: int, content: bytes) -> dict[str, Any]:
    if not content:
        raise invalid("Hãy chọn tệp CSV.")
    if len(content) > MAX_BYTES:
        raise invalid("Tệp quá lớn (tối đa 5 MB).")
    try:
        table = roi_priors.parse_learned(content)
    except (roi_priors.PriorFileError, UnicodeDecodeError) as exc:
        raise invalid(str(exc) if isinstance(exc, roi_priors.PriorFileError) else "Tệp không phải văn bản UTF-8.") from None
    category = PriorCategoryRepository(get_db()).find_by_code(ROI_CATEGORY)
    if category is None:
        raise conflict(f"Chưa có phân loại prior “{ROI_CATEGORY}”. Hãy tạo phân loại này trước khi nhập.")
    repo, result = PriorRepository(get_db()), {"created": 0, "updated": 0, "errors": []}
    for line, row in enumerate(table.rows.values(), start=FIRST_DATA_LINE):
        try:
            params = distributions.validate("LogNormal", {"mu": row["mu_log"], "sigma": row["sd_log"]})
        except distributions.DistributionError as exc:
            result["errors"].append({"line": line, "message": f"{row['industry']} × {row['channel']}: {exc}"})
            continue
        created = _save(repo, row, _fields(row, category["id"], params), _meta(row, table.sha256), actor_id)
        result["created" if created else "updated"] += 1
    audit(actor_id, "import", "prior", None, None,
          {"created": result["created"], "updated": result["updated"], "errors": len(result["errors"]), "file_sha256": table.sha256})
    return result
