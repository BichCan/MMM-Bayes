from __future__ import annotations

import json
import re
from datetime import date
from typing import Any

import pandas as pd

from src.api.errors import ApiError
from src.database import ProjectStepRepository, get_db
from src.services import catalogue
from src.services import features_frame as ff
from src.services import priors
from src.services import quality_frame as qf
from src.services.activity_service import log_activity
from src.services.datasets_service import _groups, _saved_mapping
from src.services.projects_service import get_project
from src.services.quality_service import _State

PREVIEW_YEARS = (2024, 2025, 2026)
FEATURE_STEP = "feature_engineering"
ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")
dmy = qf.dmy


def _event_row(r: dict[str, Any]) -> dict[str, Any]:
    return {"id": r["calendar_event_id"], "name": r["name"], "builtin": r["is_default"], "enabled": r["enabled"],
            "rule": r["rule"], "description": ff.describe_rule(r["rule"])}


def _ensure_defaults(project_id: int) -> None:
    db = get_db()
    if db.execute_one("SELECT 1 AS x FROM calendar_events WHERE project_id = %s LIMIT 1", (project_id,)):
        return
    step = db.execute_one("SELECT status FROM project_steps WHERE project_id = %s AND step = %s", (project_id, FEATURE_STEP))
    if step is not None and step["status"] != "not_started":
        return
    for name, rule in ff.RESEARCH_EVENTS + ff.EXAMPLE_EVENTS:
        enabled = False
        db.execute_write(
            """
            INSERT INTO calendar_events (project_id, name, rule, enabled, is_default, default_rule)
            VALUES (%s, %s, %s::jsonb, %s, TRUE, %s::jsonb) ON CONFLICT (project_id, name) DO NOTHING RETURNING calendar_event_id
            """,
            (project_id, name, json.dumps(rule), enabled, json.dumps(rule)),
        )


def _owned(user_id: int, project_id: int) -> None:
    get_project(user_id, project_id)


def list_events(user_id: int, project_id: int) -> list[dict[str, Any]]:
    _owned(user_id, project_id)
    _ensure_defaults(project_id)
    rows = get_db().execute("SELECT * FROM calendar_events WHERE project_id = %s ORDER BY calendar_event_id", (project_id,))
    return [_event_row(dict(r)) for r in rows]


def _rule(body: dict[str, Any]) -> dict[str, Any]:
    try:
        return ff.validate_rule(body.get("rule"))
    except ff.RuleError as exc:
        raise ApiError(str(exc), 400) from None


def _event(project_id: int, event_id: int) -> dict[str, Any]:
    row = get_db().execute_one("SELECT * FROM calendar_events WHERE calendar_event_id = %s AND project_id = %s", (event_id, project_id))
    if row is None:
        raise ApiError("Không tìm thấy sự kiện.", 404)
    return dict(row)


def create_event(user_id: int, project_id: int, body: dict[str, Any]) -> dict[str, Any]:
    _owned(user_id, project_id)
    _ensure_defaults(project_id)
    name = (body.get("name") or "").strip()
    if not name:
        raise ApiError("Hãy đặt tên sự kiện.", 400)
    rule = _rule(body)
    db = get_db()
    if db.execute_one("SELECT 1 AS x FROM calendar_events WHERE project_id = %s AND lower(name) = lower(%s)", (project_id, name)):
        raise ApiError(f"Đã có sự kiện tên “{name}”.", 409)
    eid = db.execute_write(
        "INSERT INTO calendar_events (project_id, name, rule) VALUES (%s, %s, %s::jsonb) RETURNING calendar_event_id",
        (project_id, name, json.dumps(rule)),
    )
    log_activity(user_id, "decision", "calendar_event_added", f"Thêm sự kiện lịch “{name}”", project_id=project_id, entity_type="calendar_event", entity_id=eid)
    return _event_row(_event(project_id, eid))


def update_event(user_id: int, project_id: int, event_id: int, body: dict[str, Any]) -> dict[str, Any]:
    _owned(user_id, project_id)
    ev = _event(project_id, event_id)
    name, rule, enabled = ev["name"], ev["rule"], ev["enabled"]
    if body.get("name") is not None:
        name = body["name"].strip()
        if not name:
            raise ApiError("Hãy đặt tên sự kiện.", 400)
    if body.get("rule"):
        rule = _rule(body)
    if body.get("enabled") is not None:
        enabled = bool(body["enabled"])
    db = get_db()
    if name.lower() != ev["name"].lower() and db.execute_one(
        "SELECT 1 AS x FROM calendar_events WHERE project_id = %s AND lower(name) = lower(%s)", (project_id, name)
    ):
        raise ApiError(f"Đã có sự kiện tên “{name}”.", 409)
    db.execute_write(
        "UPDATE calendar_events SET name = %s, rule = %s::jsonb, enabled = %s, updated_at = CURRENT_TIMESTAMP WHERE calendar_event_id = %s",
        (name, json.dumps(rule), enabled, event_id),
    )
    toggled = body.get("enabled") is not None and not body.get("rule")
    text = f"{'Bật' if enabled else 'Tắt'} sự kiện lịch “{name}”" if toggled else f"Sửa sự kiện lịch “{name}”"
    log_activity(user_id, "decision", "calendar_event_updated", text, project_id=project_id, entity_type="calendar_event", entity_id=event_id)
    return _event_row(_event(project_id, event_id))


def delete_event(user_id: int, project_id: int, event_id: int) -> None:
    _owned(user_id, project_id)
    ev = _event(project_id, event_id)
    db = get_db()
    db.execute_write(
        "UPDATE project_steps SET status = 'in_progress', updated_at = CURRENT_TIMESTAMP WHERE project_id = %s AND step = %s AND status = 'not_started'",
        (project_id, FEATURE_STEP),
    )
    db.execute_write("DELETE FROM calendar_events WHERE calendar_event_id = %s", (event_id,))
    log_activity(user_id, "decision", "calendar_event_deleted", f"Xóa sự kiện lịch “{ev['name']}”", project_id=project_id, entity_type="calendar_event", entity_id=event_id)


def _preview_years(rule: dict[str, Any]) -> tuple[int, ...]:
    if rule["type"] != "once":
        return PREVIEW_YEARS
    first = int(rule["start_date"][:4])
    return tuple(range(first, first + 2))


def preview_event(user_id: int, project_id: int, body: dict[str, Any]) -> dict[str, Any]:
    _owned(user_id, project_id)
    rule = _rule(body)
    years = []
    for y in _preview_years(rule):
        dates = ff.rule_dates(rule, y)
        if dates:
            years.append({"year": y, "dates": dates})
    return {"years": years, "note": None if years else "Không tính được ngày cho quy tắc này."}


def _calendar_map(project_id: int, first_year: int, last_year: int) -> dict[str, str]:
    out: dict[str, str] = {}
    for ev in get_db().execute("SELECT name, rule FROM calendar_events WHERE project_id = %s AND enabled", (project_id,)):
        for y in range(first_year, last_year + 1):
            for d in ff.rule_dates(ev["rule"], y) or []:
                out.setdefault(d, ev["name"])
    return out


def _detect(s: _State) -> tuple[pd.DataFrame, int]:
    r = s.roles
    spend = s.df[r.spend_cols].fillna(0).clip(lower=0).sum(axis=1)
    series = ff.period_series(s.df[r.date], qf.net_revenue(s.df, r), spend)
    return series, qf.infer_step(s.df, r)


def _decision_view(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row is None or row["decision"] == "pending":
        return None
    out: dict[str, Any] = {"decision": row["decision"]}
    for key, col in (("event_type", "event_type"), ("name", "event_name"), ("reason", "reason"), ("note", "note")):
        if row[col]:
            out[key] = row[col]
    if row["start_date"]:
        out["start_date"] = row["start_date"].isoformat()
    return out


def _saved_decisions(project_id: int) -> dict[tuple[str, str], dict[str, Any]]:
    rows = get_db().execute("SELECT * FROM revenue_anomalies WHERE project_id = %s", (project_id,))
    return {(r["kind"], r["day"].isoformat()): dict(r) for r in rows}


def anomalies(user_id: int, project_id: int) -> dict[str, Any]:
    s = _State(user_id, project_id)
    _ensure_defaults(project_id)
    series, step = _detect(s)
    saved = _saved_decisions(project_id)
    spikes = ff.detect_spikes(series)
    regimes = ff.detect_regimes(series, step)
    years = pd.to_datetime(series["date"]).dt.year if len(series) else pd.Series([date.today().year])
    calendar = _calendar_map(project_id, int(years.min()) - 1, int(years.max()) + 1)
    covers = lambda d: next((calendar[x] for x in (str((pd.Timestamp(d) + pd.Timedelta(days=i)).date()) for i in range(step)) if x in calendar), None)  # noqa: E731
    return {
        "series": [{"date": d, "revenue": qf.clean(v)} for d, v in zip(series["date"], series["revenue"]) if v == v],
        "regimes": [
            {"id": f"regime-{g['start_date']}", "letter": g["letter"], "start_date": g["start_date"], "yoy_pct": g["yoy_pct"],
             "spend_pct": g["spend_pct"], "decision": _decision_view(saved.get(("regime", g["start_date"])))}
            for g in regimes
        ],
        "spikes": [
            {"id": f"spike-{p['date']}", "date": p["date"], "uplift_pct": p["uplift_pct"], "spend_ratio": p["spend_ratio"],
             "spend_high": p["spend_high"], "calendar_event": covers(p["date"])}
            for p in spikes
        ],
    }


def decide(user_id: int, project_id: int, aid: str, body: dict[str, Any]) -> dict[str, Any] | None:
    if re.fullmatch(r"spike-\d{4}-\d{2}-\d{2}", aid or ""):
        raise ApiError("Ngày gai không còn cần quyết định; hãy thêm sự kiện lịch (kiểu một lần) nếu đó là sự kiện.", 400)
    m = re.fullmatch(r"regime-(\d{4}-\d{2}-\d{2})", aid or "")
    if not m:
        raise ApiError("Không tìm thấy mục cần quyết định.", 404)
    kind, day = "regime", m.group(1)
    s = _State(user_id, project_id)
    series, step = _detect(s)
    found = next((x for x in ff.detect_regimes(series, step) if x["start_date"] == day), None)
    if found is None:
        raise ApiError("Không tìm thấy mục cần quyết định; dữ liệu có thể đã thay đổi.", 404)
    db, dataset_id = get_db(), s.original["dataset_id"]
    decision = body.get("decision")
    if decision is None:
        db.execute_write("DELETE FROM revenue_anomalies WHERE project_id = %s AND kind = %s AND day = %s", (project_id, kind, day))
        return None
    if decision not in ("keep", "regime_shift"):
        raise ApiError("Quyết định không hợp lệ cho mục này.", 400)
    start = body.get("start_date")
    if decision == "regime_shift":
        try:
            date.fromisoformat(start or "")
        except ValueError:
            raise ApiError("Ngày bắt đầu chế độ mới không hợp lệ.", 400) from None
    else:
        start = None
    db.execute_write(
        """
        INSERT INTO revenue_anomalies (project_id, dataset_id, kind, day, ratio, robust_z, spend_ratio, yoy_pct, decision, event_type, event_name,
                                       start_date, reason, note, decided_by, decided_at)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, CURRENT_TIMESTAMP)
        ON CONFLICT (project_id, kind, day) DO UPDATE SET decision = EXCLUDED.decision, event_type = EXCLUDED.event_type,
            event_name = EXCLUDED.event_name, start_date = EXCLUDED.start_date, reason = EXCLUDED.reason, note = EXCLUDED.note,
            decided_by = EXCLUDED.decided_by, decided_at = CURRENT_TIMESTAMP
        RETURNING anomaly_id
        """,
        (project_id, dataset_id, kind, day, found.get("ratio"), found.get("robust_z"), found.get("spend_ratio"), found.get("yoy_pct"), decision,
         None, None, start, body.get("reason") or None, body.get("note") or None, user_id),
    )
    label = {
        "keep": "Giữ nguyên biến động doanh thu",
        "regime_shift": f"Đánh dấu đổi chế độ từ {dmy(start) if start else ''}" + (f" ({body['reason']})" if body.get("reason") else ""),
    }[decision]
    log_activity(user_id, "decision", f"anomaly_{decision}", label, project_id=project_id, entity_type="revenue_anomaly")
    get_db().execute_write("UPDATE projects SET updated_at = CURRENT_TIMESTAMP WHERE project_id = %s", (project_id,))
    row = db.execute_one("SELECT * FROM revenue_anomalies WHERE project_id = %s AND kind = %s AND day = %s", (project_id, kind, day))
    return _decision_view(dict(row))


def effective_channels(project_id: int) -> list[dict[str, Any]]:
    m = _saved_mapping(project_id)
    if m is None:
        raise ApiError("Hãy lưu ánh xạ cột ở Bước 1 trước.", 400)
    applied = [g for g in _groups(project_id) if g["status"] == "applied"]
    grouped = {i for g in applied for i in g["channel_ids"]}
    by_id = {c["id"]: c for c in m["channels"]}
    out = [{"id": f"ch{c['id']}", "name": c["name"], "column": c["column"], "columns": [c["column"]], "group": False} for c in m["channels"] if c["id"] not in grouped]
    out += [
        {"id": f"g{g['id']}", "name": g["name"], "column": g["column_name"], "columns": [by_id[i]["column"] for i in g["channel_ids"] if i in by_id],
         "group": True, "members": [by_id[i]["name"] for i in g["channel_ids"] if i in by_id]}
        for g in applied
    ]
    return out


def spend_shares(df: pd.DataFrame, channels: list[dict[str, Any]]) -> dict[str, float]:
    totals = {
        c["id"]: float(sum(pd.to_numeric(df[col], errors="coerce").clip(lower=0).sum() for col in c["columns"] if col in df.columns))
        for c in channels
    }
    return priors.spend_shares(totals)


def _industry(project: dict[str, Any]) -> str | None:
    return (project.get("company") or {}).get("industry") or None


def _prior_view(resolved: dict[str, Any]) -> dict[str, Any]:
    return {**resolved, "label": priors.describe(resolved)}


def saved_transform(row: dict[str, Any] | None, channel: dict[str, Any], defaults: dict[str, str]) -> dict[str, Any]:
    if row is None:
        return ff.default_transform(channel["column"], channel["group"], defaults)
    return {"adstock": row["adstock"], "max_lag": row["max_lag"], "saturation": row["saturation"], "roi_prior": row["roi_prior"]}


def get_transforms(user_id: int, project_id: int) -> list[dict[str, Any]]:
    project = get_project(user_id, project_id)
    channels = effective_channels(project_id)
    industry, table, default = _industry(project), priors.current_learned(), priors.current_default()
    rows = catalogue.transform_rows()
    options, defaults = catalogue.transform_options(rows), catalogue.default_codes(rows)
    try:
        shares = spend_shares(_State(user_id, project_id).df, channels)
    except ApiError:
        shares = {}
    saved = {r["channel_name"]: r for r in get_db().execute("SELECT * FROM channel_transforms WHERE project_id = %s", (project_id,))}
    out = []
    for c in channels:
        t = saved_transform(saved.get(c["name"]), c, defaults)
        prior_options = priors.prior_options(c, industry, shares.get(c["id"]), table, default=default)
        out.append({
            "channel": c, **t, "roi_prior": ff.stored_prior(t["roi_prior"]),
            "prior_options": {
                "learned": _prior_view(prior_options["learned"]) if prior_options["learned"] else None,
                "learned_unavailable_reason": prior_options["learned_unavailable_reason"],
                "default": _prior_view(prior_options["default"]),
            },
            "resolved_prior": _prior_view(priors.resolve_roi_prior(c, industry, t["roi_prior"], shares.get(c["id"]), table, default=default)),
            "transform_options": options,
        })
    return out


def put_transforms(user_id: int, project_id: int, body: dict[str, Any]) -> dict[str, Any]:
    _owned(user_id, project_id)
    by_id = {c["id"]: c for c in effective_channels(project_id)}
    items = body.get("channels") or []
    allowed = catalogue.enabled_codes(catalogue.transform_rows())
    parsed = []
    for t in items:
        channel = by_id.get(t.get("channel_id"))
        if channel is None:
            raise ApiError("Có kênh không còn trong ánh xạ. Hãy tải lại trang.", 400)
        try:
            parsed.append((channel["name"], ff.validate_transform(t, allowed)))
        except ff.TransformError as exc:
            raise ApiError(str(exc), 400) from None
    db = get_db()
    for name, t in parsed:
        db.execute_write(
            """
            INSERT INTO channel_transforms (project_id, channel_name, adstock, max_lag, saturation, roi_prior)
            VALUES (%s, %s, %s, %s, %s, %s::jsonb)
            ON CONFLICT (project_id, channel_name) DO UPDATE SET adstock = EXCLUDED.adstock, max_lag = EXCLUDED.max_lag,
                saturation = EXCLUDED.saturation, roi_prior = EXCLUDED.roi_prior, updated_at = CURRENT_TIMESTAMP
            RETURNING channel_name
            """,
            (project_id, name, t["adstock"], t["max_lag"], t["saturation"], json.dumps(t["roi_prior"])),
        )
    log_activity(user_id, "decision", "transforms_saved", f"Lưu cấu hình adstock, bão hòa và prior cho {len(parsed)} kênh", project_id=project_id)
    return {}


def reset_transforms(user_id: int, project_id: int) -> dict[str, Any]:
    _owned(user_id, project_id)
    get_db().execute_write("DELETE FROM channel_transforms WHERE project_id = %s", (project_id,))
    log_activity(user_id, "decision", "transforms_reset", "Khôi phục mặc định adstock, bão hòa và prior", project_id=project_id)
    return {}


def prior_preview(user_id: int, project_id: int, body: dict[str, Any]) -> dict[str, Any]:
    _owned(user_id, project_id)
    try:
        manual = ff.validate_prior({"source": "manual", **{k: body.get(k) for k in ("median", "hdi_low", "hdi_high")}})
    except ff.TransformError:
        raise ApiError("Cần cận dưới < trung vị < cận trên (đều dương).", 400) from None
    mu, sigma = ff.lognormal_from(manual["median"], manual["hdi_low"], manual["hdi_high"])
    reference = priors.current_default()
    channel = next((c for c in effective_channels(project_id) if c["id"] == body.get("channel_id")), None)
    if channel is not None:
        reference = priors.resolve_roi_prior(channel, _industry(get_project(user_id, project_id)), {"source": "learned"}, None,
                                             priors.current_learned(), default=reference)
    view = ff.prior_view({"manual": {**manual, "mu": mu, "sigma": sigma}, "reference": reference})
    return {
        "manual": view["linear"]["curves"]["manual"], "reference": view["linear"]["curves"]["reference"],
        "reference_source": reference["source"], "reference_label": priors.describe(reference), "view": view,
    }


def complete(user_id: int, project_id: int) -> dict[str, Any]:
    s = _State(user_id, project_id)
    ProjectStepRepository(get_db()).set_status(project_id, "feature_engineering", "done", dataset_id=s.working_id)
    log_activity(user_id, "decision", "features_done", "Hoàn tất bước tạo đặc trưng", project_id=project_id)
    return {"ok": True}
