from __future__ import annotations

import json
from datetime import date, timedelta
from typing import Any

from src.api.errors import ApiError
from src.database import ProjectStepRepository, get_db
from src.pipeline.optimization import budget_allocation as ba
from src.services import report_service as rs
from src.services.activity_service import log_activity
from src.services.projects_service import get_project

SUGGESTED_DAYS = 60
EVENT_SOURCES = ("calendar", "user")
SCENARIO_TOTAL_TOLERANCE = 1.0


def _day(value: Any, label: str) -> date:
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise ApiError(f"{label} không phải ngày hợp lệ (YYYY-MM-DD).", 400) from None


def _range(start: Any, end: Any) -> tuple[date, date]:
    if not start or not end:
        raise ApiError("Hãy chọn từ ngày và đến ngày.", 400)
    a, b = _day(start, "Từ ngày"), _day(end, "Đến ngày")
    if b < a:
        raise ApiError("Ngày kết thúc phải sau hoặc bằng ngày bắt đầu.", 400)
    return a, b


class _Context:
    def __init__(self, user_id: int, fit_id: int) -> None:
        self.fit = rs._fit(user_id, fit_id)
        self.meta = rs.get_meta(user_id, fit_id)
        self.z = ba.z_for(self.meta["hdi_prob"])
        self.channels = rs.get_response_curves(user_id, fit_id)
        if not self.channels:
            raise ApiError(f"Lần fit {fit_id} chưa có kết quả để tối ưu.", 404)
        decomp = rs._artifact(fit_id, "decomposition")
        self.last_date = date.fromisoformat(decomp["dates"][-1]) + timedelta(days=decomp["step_days"] - 1)
        days = len(decomp["dates"]) * decomp["step_days"] or 1
        self.base_daily = (sum(decomp["baseline"]) + sum(decomp["controls"])) / days
        self.curves = [
            ba.Curve(c["id"], c["name"], *(_arr(c["curve"], k) for k in ("spend", "mean", "low", "high"))) for c in self.channels
        ]

    def current(self, days: int) -> dict[str, float]:
        return {c["id"]: c["current_spend"] * days for c in self.channels}


def _arr(points: list[dict[str, float]], key: str) -> Any:
    import numpy as np

    return np.array([p[key] for p in points], dtype=float)


def get_defaults(user_id: int, fit_id: int) -> dict[str, Any]:
    ctx = _Context(user_id, fit_id)
    start = ctx.last_date + timedelta(days=1)
    return {
        "from": start.isoformat(),
        "to": (start + timedelta(days=SUGGESTED_DAYS - 1)).isoformat(),
        "channels": [{"id": c["id"], "name": c["name"], "index": c["index"], "evidence": c["evidence"], "group": c["group"],
                      "current_daily": round(c["current_spend"], 2)} for c in ctx.channels],
    }


def _constraints(body: dict[str, Any]) -> dict[str, tuple[float, float]]:
    out = {}
    for c in body.get("constraints") or []:
        lo, hi = c.get("min", 0), c.get("max")
        if not isinstance(lo, (int, float)) or not isinstance(hi, (int, float)) or isinstance(lo, bool) or isinstance(hi, bool):
            raise ApiError("Ràng buộc kênh phải là số.", 400)
        out[str(c.get("channel"))] = (float(lo), float(hi))
    return out


def _mroi(ctx: _Context, spend: dict[str, float], days: int) -> dict[str, dict[str, float]]:
    out = {}
    for ch, curve in zip(ctx.channels, ctx.curves):
        g = curve.slope(spend.get(ch["id"], 0.0) / days)
        m = ch["mroi"]
        k = g / m["mean"] if m["mean"] else 1.0
        out[ch["id"]] = {"mean": round(g, 2), "hdi_low": round(m["hdi_low"] * k, 2), "hdi_high": round(m["hdi_high"] * k, 2)}
    return out


def _check_total(body: dict[str, Any]) -> float:
    budget = body.get("budget")
    if not isinstance(budget, (int, float)) or isinstance(budget, bool) or budget <= 0:
        raise ApiError("Tổng ngân sách phải lớn hơn 0.", 400)
    return float(budget)


def run_optimize(user_id: int, fit_id: int, body: dict[str, Any]) -> dict[str, Any]:
    ctx = _Context(user_id, fit_id)
    start, end = _range(body.get("from"), body.get("to"))
    days = (end - start).days + 1
    budget = _check_total(body)
    try:
        proposed = ba.allocate(ctx.curves, budget, days, _constraints(body), reference=ctx.current(days))
    except ba.Infeasible as exc:
        raise ApiError(str(exc), 422) from None
    current = ctx.current(days)
    cmp = ba.compare(ctx.curves, ctx.base_daily, days, current, proposed, ctx.z)
    mroi = _mroi(ctx, proposed, days)
    limits = _constraints(body)
    channels = []
    for ch, curve in zip(ctx.channels, ctx.curves):
        p, lim = proposed[ch["id"]], limits.get(ch["id"])
        notes = []
        if p >= curve.max_spend * days - 0.5:
            notes.append("Chạm giới hạn vùng mô hình có bằng chứng (2 lần chi tiêu đã huấn luyện)")
        elif lim and p >= lim[1] - 0.5:
            notes.append("Chạm ngưỡng tối đa")
        elif lim and p <= lim[0] + 0.5:
            notes.append("Chạm ngưỡng tối thiểu")
        if ch["evidence"] == "insufficient":
            notes.append("Không đủ bằng chứng: nên giữ gần mức hiện tại")
        channels.append({"id": ch["id"], "name": ch["name"], "index": ch["index"], "current": round(current[ch["id"]]), "proposed": round(p),
                         "mroi_at_proposed": mroi[ch["id"]], "evidence": ch["evidence"], "note": ", ".join(notes)})
    log_activity(user_id, "decision", "budget_optimized", f"Tính phân bổ đề xuất cho {days} ngày", project_id=ctx.fit["project_id"],
                 entity_type="model", entity_id=fit_id)
    ProjectStepRepository(get_db()).set_status(ctx.fit["project_id"], "optimization", "done")
    return {"days": days, "budget": round(budget), "expected_current": _rounded(cmp["current"]), "expected_proposed": _rounded(cmp["proposed"]),
            "delta": {"pct": cmp["delta_pct"], "abs": _rounded(cmp["delta_abs"])}, "p_better": cmp["p_better"], "channels": channels}


def _rounded(band: dict[str, float]) -> dict[str, int]:
    return {k: round(v) for k, v in band.items()}


def run_simulate(user_id: int, fit_id: int, body: dict[str, Any]) -> dict[str, Any]:
    ctx = _Context(user_id, fit_id)
    start, end = _range(body.get("from"), body.get("to"))
    days = (end - start).days + 1
    amounts: dict[str, float] = {}
    for a in body.get("allocation") or []:
        value = a.get("amount")
        if not isinstance(value, (int, float)) or isinstance(value, bool) or value < 0:
            raise ApiError("Số tiền của mỗi kênh phải là số không âm.", 400)
        amounts[str(a.get("channel"))] = float(value)
    cmp = ba.compare(ctx.curves, ctx.base_daily, days, ctx.current(days), amounts, ctx.z)
    return {"expected": _rounded(cmp["proposed"]), "delta": {"pct": cmp["delta_pct"], "abs": _rounded(cmp["delta_abs"])},
            "p_better": cmp["p_better"], "mroi": _mroi(ctx, amounts, days)}


def _scenario(r: dict[str, Any]) -> dict[str, Any]:
    return {**r["payload"], "id": r["scenario_id"], "name": r["name"], "created_at": r["created_at"].isoformat()}


def _check_allocation_total(payload: dict[str, Any]) -> None:
    budget, rows = payload.get("budget"), payload.get("allocation")
    if not isinstance(budget, (int, float)) or isinstance(budget, bool) or not isinstance(rows, list):
        return
    amounts = [r.get("manual", r.get("proposed")) for r in rows if isinstance(r, dict)]
    if any(not isinstance(a, (int, float)) or isinstance(a, bool) or a < 0 for a in amounts):
        raise ApiError("Số tiền của mỗi kênh phải là số không âm.", 400)
    total = sum(amounts)
    if abs(total - budget) > SCENARIO_TOTAL_TOLERANCE:
        raise ApiError(f"Tổng phân bổ ({round(total):,}) không khớp ngân sách ({round(budget):,}). Hãy cân lại trước khi lưu.".replace(",", "."), 400)


def delete_scenario(user_id: int, project_id: int, scenario_id: int) -> None:
    get_project(user_id, project_id)
    db = get_db()
    row = db.execute_one("SELECT name FROM budget_scenarios WHERE scenario_id = %s AND project_id = %s", (scenario_id, project_id))
    if row is None:
        raise ApiError("Không tìm thấy kịch bản.", 404)
    db.execute_write("DELETE FROM budget_scenarios WHERE scenario_id = %s AND project_id = %s", (scenario_id, project_id))
    log_activity(user_id, "export", "scenario_deleted", f"Xóa kịch bản “{row['name']}”", project_id=project_id)


def list_scenarios(user_id: int, project_id: int) -> list[dict[str, Any]]:
    get_project(user_id, project_id)
    return [_scenario(r) for r in get_db().execute("SELECT * FROM budget_scenarios WHERE project_id = %s ORDER BY scenario_id DESC", (project_id,))]


def create_scenario(user_id: int, project_id: int, body: dict[str, Any]) -> dict[str, Any]:
    get_project(user_id, project_id)
    name = str(body.get("name") or "").strip()
    if not name:
        raise ApiError("Hãy đặt tên cho kịch bản.", 400)
    payload = {k: v for k, v in body.items() if k not in ("name", "id", "created_at")}
    _check_allocation_total(payload)
    db = get_db()
    scenario_id = db.execute_write(
        "INSERT INTO budget_scenarios (project_id, name, payload, created_by) VALUES (%s, %s, %s::jsonb, %s) RETURNING scenario_id",
        (project_id, name, json.dumps(payload, ensure_ascii=False), user_id))
    row = db.execute_one("SELECT * FROM budget_scenarios WHERE scenario_id = %s", (scenario_id,))
    log_activity(user_id, "export", "scenario_saved", f"Lưu kịch bản “{name}”", project_id=project_id)
    return _scenario(row)
