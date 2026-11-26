from __future__ import annotations

import json
from collections import defaultdict
from datetime import date, timedelta
from typing import Any

from src.api.errors import ApiError
from src.database import ProjectStepRepository, get_db
from src.services.activity_service import log_activity
from src.services import features_service as fs
from src.services.file_storage import get_storage
from src.services.projects_service import get_company_profile, get_project
from src.services.report_pdf import render_report_pdf

PROB_SUFFICIENT = (0.1, 0.9)
FIT_STATUSES = ("ready", "not_converged")


def _fit(user_id: int, fit_id: int) -> dict[str, Any]:
    row = get_db().execute_one("SELECT * FROM models WHERE model_id = %s AND user_id = %s", (fit_id, user_id))
    if row is None:
        raise ApiError("Không tìm thấy lần fit.", 404)
    if row["status"] not in FIT_STATUSES:
        raise ApiError(f"Lần fit {fit_id} chưa có kết quả để báo cáo.", 404)
    return dict(row)


def _artifact(model_id: int, kind: str) -> dict[str, Any]:
    art = get_db().execute_one("SELECT path FROM model_artifacts WHERE model_id = %s AND kind = %s", (model_id, kind))
    if art is None:
        raise ApiError("Lần fit này chưa có kết quả để báo cáo.", 404)
    return json.loads(get_storage().read_bytes(art["path"]).decode("utf-8"))


def _number(model_id: int, project_id: int) -> int:
    return int(get_db().execute_one("SELECT COUNT(*) AS n FROM models WHERE project_id = %s AND model_id <= %s", (project_id, model_id))["n"])


def _f(v: Any) -> float | None:
    return None if v is None else float(v)


def _band(mean: float | None, low: float | None, high: float | None) -> dict[str, float | None]:
    return {"mean": mean, "hdi_low": low, "hdi_high": high}


def _channels(fit: dict[str, Any]) -> list[dict[str, Any]]:
    return [{"id": c["id"], "name": c["name"], "group": c["group"]} for c in fs.effective_channels(fit["project_id"])]


def _roi_rows(model_id: int) -> dict[str, dict[str, Any]]:
    rows = get_db().execute("SELECT * FROM model_roi WHERE model_id = %s AND level = 'global'", (model_id,))
    return {r["channel_name"]: dict(r) for r in rows}


def _total_row(model_id: int) -> dict[str, Any] | None:
    row = get_db().execute_one("SELECT * FROM model_roi WHERE model_id = %s AND level = 'total'", (model_id,))
    return dict(row) if row else None


def _evidence(roi_low: float, roi_high: float, p: float | None) -> str:
    if p is not None and roi_low < 1 < roi_high and PROB_SUFFICIENT[0] < p < PROB_SUFFICIENT[1]:
        return "insufficient"
    return "sufficient"


def _in_period(day: str, start: str | None, end: str | None) -> bool:
    return (not start or day >= start) and (not end or day <= end)


def _decomp_window(data: dict[str, Any], start: str | None, end: str | None) -> list[int]:
    return [i for i, d in enumerate(data["dates"]) if _in_period(d, start, end)]


def get_meta(user_id: int, fit_id: int) -> dict[str, Any]:
    fit = _fit(user_id, fit_id)
    project = get_project(user_id, fit["project_id"])
    profile = get_company_profile(user_id, fit["project_id"])
    company = project.get("company") or {}
    roi = get_db().execute_one("SELECT hdi_prob FROM model_roi WHERE model_id = %s LIMIT 1", (fit_id,))
    return {
        **_training_window(fit_id),
        "fit_id": fit_id,
        "number": _number(fit_id, fit["project_id"]),
        "project_name": project.get("name"),
        "company": company.get("name"),
        "industry": company.get("industry"),
        "subindustry": company.get("subindustry"),
        "is_new_subindustry": False,
        "n_companies": None,
        "currency": profile.get("currency") or None,
        "hdi_prob": _f(roi["hdi_prob"]) if roi and roi["hdi_prob"] is not None else 0.94,
        "reliable": fit["status"] == "ready",
        "acknowledged_unreliable": fit["unreliable_acknowledged_at"] is not None,
        "channels": _channels(fit),
    }


def _training_window(fit_id: int) -> dict[str, Any]:
    try:
        decomp = _artifact(fit_id, "decomposition")
        dates, step = decomp["dates"], int(decomp["step_days"])
        last = date.fromisoformat(dates[-1]) + timedelta(days=step - 1)
        return {"date_from": dates[0], "date_to": last.isoformat(), "step_days": step}
    except (ApiError, KeyError, IndexError, ValueError, OSError):
        return {"date_from": None, "date_to": None, "step_days": None}


def _contribution(row: dict[str, Any], scale: float) -> dict[str, float | None]:
    return _band(*(_f(row[k]) * scale for k in ("contribution_pct_mean", "contribution_pct_ci_lower", "contribution_pct_ci_upper")))


def _period_share(data: dict[str, Any], idx: list[int]) -> dict[str, float]:
    actual = sum(data["actual"][i] for i in idx)
    if actual <= 0:
        return {}
    return {name: 100 * sum(v[i] for i in idx) / actual for name, v in data["channels"].items()}


def get_roi(user_id: int, fit_id: int, start: str | None = None, end: str | None = None) -> list[dict[str, Any]]:
    fit = _fit(user_id, fit_id)
    rows = _roi_rows(fit_id)
    if not rows:
        raise ApiError("Lần fit này chưa có kết quả để báo cáo.", 404)
    share: dict[str, float] = {}
    if start or end:
        data = _artifact(fit_id, "decomposition")
        share = _period_share(data, _decomp_window(data, start, end))
    out = []
    for index, ch in enumerate(_channels(fit)):
        r = rows.get(ch["name"])
        if r is None:
            continue
        roi = _band(_f(r["roi_mean"]), _f(r["roi_ci_lower"]), _f(r["roi_ci_upper"]))
        full = _f(r["contribution_pct_mean"]) or 0.0
        scale = share[ch["name"]] / full if ch["name"] in share and full else 1.0
        p = _f(r["prob_roi_gt_1"])
        out.append({
            **ch, "index": index, "roi": roi, "p_gt_1": p,
            "contribution_pct": _contribution(r, scale),
            "mroi": _band(_f(r["mroi_mean"]), _f(r["mroi_ci_lower"]), _f(r["mroi_ci_upper"])),
            "evidence": _evidence(roi["hdi_low"], roi["hdi_high"], p),
        })
    return out


def _summary_from_channels(table: list[dict[str, Any]], rows: dict[str, dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]]:
    spend = {t["id"]: _f(rows[t["name"]]["spend"]) or 0.0 for t in table}
    total_spend = sum(spend.values()) or 1.0

    def weighted(key: str) -> float:
        return sum(t["roi"][key] * spend[t["id"]] for t in table) / total_spend

    def share(key: str) -> float:
        return sum(t["contribution_pct"][key] for t in table)

    return (_band(share("mean"), share("hdi_low"), share("hdi_high")), _band(weighted("mean"), weighted("hdi_low"), weighted("hdi_high")))


def get_summary(user_id: int, fit_id: int, start: str | None = None, end: str | None = None) -> dict[str, Any]:
    table = get_roi(user_id, fit_id, start, end)
    total = _total_row(fit_id)
    if total is None:
        ads, roi = _summary_from_channels(table, _roi_rows(fit_id))
        method = "sum_of_bounds"
    else:
        full = _f(total["contribution_pct_mean"]) or 0.0
        scale, method = 1.0, "per_draw"
        if start or end:
            data = _artifact(fit_id, "decomposition")
            period = _period_share(data, _decomp_window(data, start, end))
            scale, method = (sum(period.values()) / full if period and full else 1.0), "per_draw_scaled"
        ads = _contribution(total, scale)
        roi = _band(_f(total["roi_mean"]), _f(total["roi_ci_lower"]), _f(total["roi_ci_upper"]))
    return {
        "revenue_from_ads_pct": ads,
        "roi_total": roi,
        "hdi_method": method,
        "insufficient_channels": [t["name"] for t in table if t["evidence"] == "insufficient"],
        "total_channels": len(table),
    }


def get_fit_vs_actual(user_id: int, fit_id: int, start: str | None = None, end: str | None = None) -> dict[str, Any]:
    _fit(user_id, fit_id)
    data = _artifact(fit_id, "decomposition")
    low, high = data.get("pred_low"), data.get("pred_high")
    idx = _decomp_window(data, start, end)
    points = [
        {"date": data["dates"][i], "actual": data["actual"][i], "pred_mean": data["fitted"][i],
         "pred_low": low[i] if low else None, "pred_high": high[i] if high else None}
        for i in idx
    ]
    inside = [low[i] <= data["actual"][i] <= high[i] for i in idx] if low else []
    return {"points": points, "coverage": sum(inside) / len(inside) if inside else None}


def _legacy_channel_total(roi_row: dict[str, Any] | None, mean: float) -> dict[str, float] | None:
    full = _f(roi_row["contribution_pct_mean"]) if roi_row else None
    if not full:
        return None
    return {"mean": mean, "ci_lower": mean * _f(roi_row["contribution_pct_ci_lower"]) / full, "ci_upper": mean * _f(roi_row["contribution_pct_ci_upper"]) / full}


def _scaled_band(mean: float, whole: dict[str, float] | None, whole_mean: float) -> dict[str, float | None]:
    if not whole or not whole_mean:
        return _band(mean, None, None)
    share = mean / whole_mean
    return _band(mean, whole["ci_lower"] * share, whole["ci_upper"] * share)


def _week_start(day: str) -> str:
    d = date.fromisoformat(day)
    return (d - timedelta(days=d.weekday())).isoformat()


def get_decomposition(user_id: int, fit_id: int, start: str | None = None, end: str | None = None) -> dict[str, Any]:
    fit = _fit(user_id, fit_id)
    data = _artifact(fit_id, "decomposition")
    idx = _decomp_window(data, start, end)
    channels = _channels(fit)
    weeks: dict[str, dict[str, Any]] = defaultdict(lambda: {"base": 0.0, "seasonality": 0.0, "events": 0.0, "channels": defaultdict(float)})
    for i in idx:
        w = weeks[_week_start(data["dates"][i])]
        w["base"] += data["baseline"][i]
        w["seasonality"] += data["seasonality"][i] if "seasonality" in data else data["controls"][i]
        w["events"] += data["events"][i] if "events" in data else 0.0
        for ch in channels:
            w["channels"][ch["id"]] += data["channels"].get(ch["name"], [0.0] * len(data["dates"]))[i]
    ordered = [{"week": k, "base": v["base"], "seasonality": v["seasonality"], "events": v["events"], "channels": {c["id"]: v["channels"][c["id"]] for c in channels}}
               for k, v in sorted(weeks.items())]
    stored = data.get("totals") or {}
    window = {"base": ("baseline", sum(data["baseline"])), "seasonality": ("seasonality", sum(data.get("seasonality", []))),
              "events": ("events", sum(data.get("events", [])))}
    totals: dict[str, Any] = {}
    for key, name in (("base", "base"), ("seasonality", "seasonality"), ("events", "events")):
        mean = sum(w[name] for w in ordered)
        totals[key] = _scaled_band(mean, stored.get(window[key][0]), window[key][1])
    window_channels = stored.get("channels") or {}
    rows = _roi_rows(fit_id)
    for ch in channels:
        mean = sum(w["channels"][ch["id"]] for w in ordered)
        whole = window_channels.get(ch["name"]) or _legacy_channel_total(rows.get(ch["name"]), sum(data["channels"].get(ch["name"], [])))
        totals[ch["id"]] = _scaled_band(mean, whole, sum(data["channels"].get(ch["name"], [])))
    return {"weeks": ordered, "components": ["base", "seasonality", "events", *[c["id"] for c in channels]], "totals": totals}


def get_response_curves(user_id: int, fit_id: int) -> list[dict[str, Any]]:
    fit = _fit(user_id, fit_id)
    curves = _artifact(fit_id, "response_curve")
    multipliers = curves["multipliers"]
    now = multipliers.index(1.0)
    decomp = _artifact(fit_id, "decomposition")
    days = (len(decomp["dates"]) * decomp["step_days"]) or 1
    table = {t["id"]: t for t in get_roi(user_id, fit_id)}
    out = []
    for index, ch in enumerate(_channels(fit)):
        c, t = curves["channels"].get(ch["name"]), table.get(ch["id"])
        if c is None or t is None:
            continue
        points = [{"spend": s / days, "mean": m / days, "low": lo / days, "high": hi / days}
                  for s, m, lo, hi in zip(c["spend"], c["revenue_mean"], c["revenue_lower"], c["revenue_upper"])]
        out.append({**ch, "index": index, "curve": points, "current_spend": points[now]["spend"], "current_response": points[now]["mean"],
                    "mroi": t["mroi"], "roi": t["roi"], "evidence": t["evidence"]})
    return out


def complete(user_id: int, project_id: int) -> dict[str, Any]:
    get_project(user_id, project_id)
    db = get_db()
    row = db.execute_one(
        "SELECT status, unreliable_acknowledged_at FROM models WHERE project_id = %s AND user_id = %s"
        " AND status IN ('ready', 'not_converged') ORDER BY model_id DESC LIMIT 1",
        (project_id, user_id),
    )
    if row is None or (row["status"] != "ready" and row["unreliable_acknowledged_at"] is None):
        raise ApiError("Chưa có lần fit hoàn tất để báo cáo.", 409)
    ProjectStepRepository(db).set_status(project_id, "reporting", "done")
    log_activity(user_id, "decision", "report_done", "Hoàn tất bước báo cáo", project_id=project_id)
    return {"ok": True}


def _period_label(start: str | None, end: str | None) -> str:
    if not start and not end:
        return "toàn bộ dữ liệu"
    return f"giai đoạn {start or '…'} → {end or '…'}"


def build_report_pdf(user_id: int, fit_id: int, start: str | None = None, end: str | None = None) -> tuple[bytes, str]:
    fit = _fit(user_id, fit_id)
    meta = get_meta(user_id, fit_id)
    if not meta["reliable"] and not meta["acknowledged_unreliable"]:
        raise ApiError("Lần fit này chưa đạt chẩn đoán; hãy chọn vẫn xem kết quả ở tab Chẩn đoán trước khi xuất.", 409)
    report = {
        "meta": meta,
        "summary": get_summary(user_id, fit_id, start, end),
        "roi": get_roi(user_id, fit_id, start, end),
        "fit_vs_actual": get_fit_vs_actual(user_id, fit_id, start, end),
        "decomposition": get_decomposition(user_id, fit_id, start, end),
        "response_curves": get_response_curves(user_id, fit_id),
        "period_label": _period_label(start, end),
        "generated_at": date.today().strftime("%d/%m/%Y"),
    }
    data = render_report_pdf(report)
    log_activity(user_id, "export", "report_pdf", f"Xuất báo cáo PDF lần fit #{meta['number']}", project_id=fit["project_id"])
    name = meta.get("company") or meta.get("project_name") or "du-an"
    return data, f"Bao cao MMM - {name} - fit {meta['number']}.pdf"
