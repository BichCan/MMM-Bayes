from __future__ import annotations

import hashlib
import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from src.api.errors import ApiError
from src.database import get_db
from src.pipeline.modeling import registry
from src.services import catalogue
from src.services import features_service as fs
from src.services import priors
from src.services import quality_frame as qf
from src.services.projects_service import PRIOR_MODEL_VERSION, get_project
from src.services.quality_service import _State

CONFIG_PATH = Path(__file__).resolve().parents[2] / "configs" / "model_config.yaml"


@lru_cache(maxsize=1)
def _defaults() -> dict[str, Any]:
    with CONFIG_PATH.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def sampler_settings() -> dict[str, Any]:
    key = "fast_sampler" if os.getenv("MMM_SAMPLER", "").lower() == "fast" else "sampler"
    return dict(_defaults()[key])


def config_hash(spec: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(spec, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()


def _check_enabled(channel: dict[str, Any], t: dict[str, Any], enabled: dict[str, set[str]]) -> None:
    for kind, label in (("adstock", "adstock"), ("saturation", "bão hòa")):
        if t[kind] not in enabled[kind]:
            raise ApiError(f"Hàm {label} “{t[kind]}” của kênh {channel['name']} đã bị tắt. Hãy chọn hàm khác ở bước 3.", 409)


def _channel_specs(project_id: int, df: Any, industry: str | None, table: priors.LearnedPriors | None) -> list[dict[str, Any]]:
    saved = {r["channel_name"]: r for r in get_db().execute("SELECT * FROM channel_transforms WHERE project_id = %s", (project_id,))}
    channels = fs.effective_channels(project_id)
    shares, default = fs.spend_shares(df, channels), priors.current_default()
    rows = catalogue.transform_rows()
    defaults, enabled, assigned = catalogue.default_codes(rows), catalogue.enabled_codes(rows), catalogue.assigned_priors(rows)
    out = []
    for c in channels:
        t = fs.saved_transform(saved.get(c["name"]), c, defaults)
        _check_enabled(c, t, enabled)
        resolved = priors.resolve_roi_prior(c, industry, t["roi_prior"], shares.get(c["id"]), table, default=default)
        out.append({"id": c["id"], "name": c["name"], "group": c["group"], "columns": c["columns"], **t, "roi_prior_resolved": resolved,
                    "param_priors": catalogue.param_priors(rows, t["adstock"], t["saturation"], assigned)})
    return out


def _decisions(project_id: int) -> dict[str, Any] | None:
    rows = get_db().execute("SELECT * FROM revenue_anomalies WHERE project_id = %s ORDER BY day", (project_id,))
    regime = next(
        ({"start_date": r["start_date"].isoformat(), "reason": r["reason"]} for r in rows if r["kind"] == "regime" and r["decision"] == "regime_shift"),
        None,
    )
    return regime


def _calendar(project_id: int) -> list[dict[str, Any]]:
    fs._ensure_defaults(project_id)
    rows = get_db().execute("SELECT name, rule FROM calendar_events WHERE project_id = %s AND enabled ORDER BY calendar_event_id", (project_id,))
    return [{"name": r["name"], "rule": r["rule"]} for r in rows]


def build_spec(user_id: int, project_id: int) -> dict[str, Any]:
    state = _State(user_id, project_id)
    regime = _decisions(project_id)
    roles = state.roles
    industry = (get_project(user_id, project_id).get("company") or {}).get("industry") or None
    table = priors.current_learned()
    return {
        "dataset_id": state.working_id,
        "roles": {"date": roles.date, "revenue": roles.revenue, "discount": roles.discount},
        "step_days": qf.infer_step(state.df, roles),
        "channels": _channel_specs(project_id, state.df, industry, table),
        "prior_file_sha256": table.sha256 if table else None,
        "events": [],
        "calendar": _calendar(project_id),
        "regime": regime,
        "sampler": catalogue.sampler_profile() or sampler_settings(),
    }


def _dmy(iso: str) -> str:
    return f"{iso[8:10]}/{iso[5:7]}/{iso[0:4]}"


def _prior_source(project: dict[str, Any], spec: dict[str, Any]) -> dict[str, Any]:
    company = project.get("company") or {}
    settings = priors.settings()
    available = spec.get("prior_file_sha256") is not None
    sources = [c["roi_prior_resolved"]["source"] for c in spec["channels"]]
    return {
        "industry": company.get("industry") or None,
        "subindustry": company.get("subindustry") or None,
        "company": company.get("name") or None,
        "model_version": settings.get("model_version") if available else PRIOR_MODEL_VERSION,
        "n_companies": settings.get("n_companies") if available else None,
        "sha256": spec.get("prior_file_sha256"),
        "channels_by_source": {s: sources.count(s) for s in ("learned", "default", "manual")},
    }


def _prior_note(spec: dict[str, Any], company: dict[str, Any]) -> str:
    sources = [c["roi_prior_resolved"]["source"] for c in spec["channels"]]
    counts = ", ".join(f"{label}: {sources.count(s)} kênh" for s, label in (("learned", "học được"), ("default", "mặc định"), ("manual", "tự nhập")) if sources.count(s))
    where = f"{company.get('industry', '')} › {company.get('subindustry', '')}, " if company else "Chưa có hồ sơ doanh nghiệp, "
    return where + (counts or "chưa có kênh nào")


def _components(spec: dict[str, Any], project: dict[str, Any]) -> list[dict[str, Any]]:
    regime, calendar = spec["regime"], spec["calendar"]
    company = project.get("company") or {}
    fix_features = lambda label: {"step": "features", "label": label}  # noqa: E731
    return [
        {"id": "trend", "label": "Trend linh hoạt", "enabled": True, "note": "Hấp thụ thay đổi mức doanh thu dài hạn, cố định theo thiết kế mô hình",
         "help": "Xu hướng dài hạn được phép đổi độ dốc theo thời gian, hấp thụ thay đổi kinh doanh như đổi chế độ."},
        {"id": "seasonality", "label": "Mùa vụ năm và mùa vụ tuần", "enabled": True, "note": "Chu kỳ lặp lại theo năm và theo ngày trong tuần"},
        {"id": "calendar", "label": "Sự kiện lịch", "enabled": bool(calendar),
         "note": ", ".join(e["name"] for e in calendar) if calendar else "Không có (chưa bật sự kiện nào)",
         "reason": None, "fix": fix_features("Sửa ở bước 3: Sự kiện lịch")},
        {"id": "channels", "label": f"Adstock và bão hòa cho {len(spec['channels'])} kênh", "enabled": True, "note": "Theo cấu hình ở bước 3",
         "fix": fix_features("Sửa ở bước 3: Adstock & bão hòa"),
         "channels": [
             {"id": c["id"], "name": c["name"], "group": c["group"], "adstock": registry.get("adstock", c["adstock"]).label, "max_lag": c["max_lag"],
              "saturation": registry.get("saturation", c["saturation"]).label,
              "prior": priors.describe(c["roi_prior_resolved"]), "prior_source": c["roi_prior_resolved"]["source"]}
             for c in spec["channels"]
         ]},
        {"id": "noise", "label": "Nhiễu Student-t", "enabled": True, "note": "Sai số đuôi dày, giảm ảnh hưởng của ngày bất thường còn sót"},
        {"id": "regime", "label": "Đổi chế độ doanh thu", "enabled": regime is not None,
         "note": (f"Bậc thay đổi mức nền từ {_dmy(regime['start_date'])}" + (f", {regime['reason']}" if regime["reason"] else "")) if regime else "Không thêm bậc đổi chế độ",
         "reason": None if regime else "Không phát hiện hoặc chưa quyết định.", "fix": fix_features("Sửa ở bước 3: Biến động doanh thu")},
        {"id": "prior", "label": "Prior ROI theo ngành và kênh", "enabled": bool(company),
         "note": _prior_note(spec, company),
         "reason": None if company else "Dự án chưa có hồ sơ doanh nghiệp.", "fix": {"step": "upload", "label": "Sửa hồ sơ doanh nghiệp ở bước 1"}},
    ]


def estimate_minutes(n_channels: int) -> int:
    e = _defaults()["estimate"]
    return max(e["min_minutes"], round(e["base_minutes"] + e["per_channel_minutes"] * n_channels))


def get_config(user_id: int, project_id: int) -> dict[str, Any]:
    project = get_project(user_id, project_id)
    try:
        spec = build_spec(user_id, project_id)
    except ApiError as exc:
        if exc.status_code == 400:
            raise ApiError("Dự án chưa có ánh xạ cột. Hãy hoàn tất Bước 1–3 trước khi huấn luyện.", 404) from None
        raise
    digest = config_hash(spec)
    row = get_db().execute_one("SELECT config_hash FROM model_config_confirmations WHERE project_id = %s", (project_id,))
    return {
        "config_hash": digest,
        "confirmed": row is not None and row["config_hash"] == digest,
        "components": _components(spec, project),
        "prior_source": _prior_source(project, spec),
        "estimate_minutes": estimate_minutes(len(spec["channels"])),
        "sampler": spec["sampler"],
        "spec": spec,
    }
