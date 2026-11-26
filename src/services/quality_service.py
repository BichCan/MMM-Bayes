from __future__ import annotations

import hashlib
import io
import json
import re
from pathlib import Path
from typing import Any

import pandas as pd
from psycopg2.extras import RealDictCursor

from src.api.errors import ApiError
from src.database import ProjectStepRepository, get_db
from src.services import csv_inspect as ci
from src.services import quality_frame as qf
from src.services.activity_service import log_activity
from src.services.datasets_service import _project_dataset_row, _saved_mapping
from src.services.file_storage import get_storage, open_local

PAGE_SIZE = 50
DB_ACTION = {
    "replace_median": "set_value",
    "fill_missing_dates": "edit_cells",
}
DB_ACTIONS = {
    "fill_zero", "fill_mean", "fill_median", "interpolate", "keep", "delete_rows",
    "merge_duplicates", "keep_first", "set_value", "clip", "edit_cells",
}


def _context(user_id: int, project_id: int) -> tuple[dict[str, Any], qf.Roles]:
    original = _project_dataset_row(user_id, project_id)
    if original is None:
        raise ApiError("Dự án chưa có tập dữ liệu. Hãy chọn tệp ở Bước 1.", 404)
    m = _saved_mapping(project_id)
    if m is None or not m["date"] or not m["revenue"]:
        raise ApiError("Hãy lưu ánh xạ cột trước khi kiểm tra chất lượng.", 400)
    roles = qf.Roles(
        date=m["date"], revenue=m["revenue"], discount=m["discount"],
        channels=[(c["column"], c["name"]) for c in m["channels"]],
    )
    return original, roles


def _fixes(project_id: int, active_only: bool = True) -> list[dict[str, Any]]:
    rows = get_db().execute(
        f"""
        SELECT fix_id, from_dataset_id, to_dataset_id, action, row_selector, columns, value, n_rows, created_at, undone_at
        FROM data_fixes WHERE project_id = %s {'AND undone_at IS NULL' if active_only else ''}
        ORDER BY fix_id
        """,
        (project_id,),
    )
    return [dict(r) for r in rows]


def _working_id(original: dict[str, Any], fixes: list[dict[str, Any]]) -> int:
    return fixes[-1]["to_dataset_id"] if fixes else original["dataset_id"]


def _load(dataset_id: int, roles: qf.Roles) -> pd.DataFrame:
    d = get_db().execute_one("SELECT * FROM datasets WHERE dataset_id = %s", (dataset_id,))
    storage = get_storage()
    with open_local(storage, d["storage_key"]) as path:
        if d["parent_dataset_id"] is not None:
            return pd.read_parquet(path)
        try:
            enc, sep = ci.sniff(path)
            raw = ci.read_frame(path, enc, sep)
        except ci.CsvReadError as exc:
            raise ApiError(f"Không đọc được tệp: {exc}", 400) from exc
    missing = [c for c in [roles.date, *roles.numeric_cols] if c not in raw.columns]
    if missing:
        raise ApiError(f"Tệp không còn cột “{missing[0]}”. Hãy lưu lại ánh xạ cột.", 400)
    return qf.prepare_original(raw, roles)


class _State:
    def __init__(self, user_id: int, project_id: int) -> None:
        self.project_id = project_id
        self.original, self.roles = _context(user_id, project_id)
        self.fixes = _fixes(project_id)
        self.working_id = _working_id(self.original, self.fixes)
        self.df = _load(self.working_id, self.roles)
        self.kept = {
            f"{c['row_id']}:{c['col']}"
            for f in self.fixes if (f["value"] or {}).get("ui_type") == "keep"
            for c in (f["row_selector"] or {}).get("cells", [])
        }
        self.handled = {c for f in self.fixes for c in (f["columns"] or [])}

    def next_row_id(self) -> int:
        used = [int(self.df[qf.ROW].max()), int(self.original["n_rows"] or 0)]
        for f in _fixes(self.project_id, active_only=False):
            patch = (f["value"] or {}).get("patch") or {}
            used += [int(r[qf.ROW]) for r in patch.get("inserted", [])]
        return max(used) + 1


def _write_version(user_id: int, original: dict[str, Any], df: pd.DataFrame, version: int) -> tuple[str, bytes]:
    buf = io.BytesIO()
    df.to_parquet(buf, index=False)
    data = buf.getvalue()
    key = get_storage().save(user_id, f"{Path(original['file_name']).stem}_v{version}.parquet", data)
    return key, data


def _dates_of(df: pd.DataFrame, roles: qf.Roles) -> tuple[Any, Any]:
    d = df[roles.date].dropna()
    return (d.min(), d.max()) if len(d) else (None, None)


def _insert_version(user_id: int, original: dict[str, Any], df: pd.DataFrame, roles: qf.Roles) -> int:
    db = get_db()
    version = (db.execute_one("SELECT COALESCE(MAX(version), 1) + 1 AS v FROM datasets WHERE parent_dataset_id = %s", (original["dataset_id"],)))["v"]
    key, data = _write_version(user_id, original, df, version)
    start, end = _dates_of(df, roles)
    return db.execute_write(
        """
        INSERT INTO datasets (user_id, name, file_name, file_path, file_size_bytes, file_hash, file_format,
                              storage_backend, storage_key, status, n_rows, n_columns,
                              date_range_start, date_range_end, parent_dataset_id, version)
        VALUES (%s, %s, %s, %s, %s, %s, 'parquet', %s, %s, 'ready', %s, %s, %s, %s, %s, %s)
        RETURNING dataset_id
        """,
        (user_id, f"{original['name']} (bản sửa {version})"[:255], f"{Path(original['file_name']).stem}_v{version}.parquet",
         get_storage().uri(key), len(data), hashlib.sha256(data).hexdigest(), get_storage().name, key,
         len(df), df.shape[1] - 1, start, end, original["dataset_id"], version),
    )


def clear_revenue_decisions(project_id: int) -> None:
    get_db().execute_write("DELETE FROM revenue_anomalies WHERE project_id = %s", (project_id,))


def _set_step_dataset(project_id: int, dataset_id: int, status: str = "in_progress") -> None:
    ProjectStepRepository(get_db()).set_status(project_id, "data_quality", status, dataset_id=dataset_id)


def structural(user_id: int, project_id: int) -> list[dict[str, Any]]:
    s = _State(user_id, project_id)
    return qf.structural_issues(s.df, s.roles)


def reliability(user_id: int, project_id: int) -> list[dict[str, Any]]:
    s = _State(user_id, project_id)
    return qf.reliability(s.df, s.roles)


def missing(user_id: int, project_id: int) -> list[dict[str, Any]]:
    s = _State(user_id, project_id)
    return qf.missing_summary(s.df, s.roles, s.handled)


def outliers(user_id: int, project_id: int, method: str = "iqr", k: float | None = None) -> list[dict[str, Any]]:
    s = _State(user_id, project_id)
    found = qf.outliers(s.df, s.roles, "mad" if method == "mad" else "iqr", k or 3.0)
    return [o for o in found if f"{o['row_id']}:{o['col']}" not in s.kept]


def list_actions(user_id: int, project_id: int) -> list[dict[str, Any]]:
    _context(user_id, project_id)
    out = []
    for i, f in enumerate(reversed(_fixes(project_id))):
        out.append({"id": f["fix_id"], "at": f["created_at"].isoformat(), "summary": (f["value"] or {}).get("summary", f["action"]),
                    "undoable": i == 0})
    return out


def data_table(user_id: int, project_id: int, filter: str = "all", q: str = "", page: int = 1, focus: int | None = None) -> dict[str, Any]:
    s = _State(user_id, project_id)
    r, df = s.roles, s.df
    ids = qf.issue_row_ids(df, r, s.kept)
    view = qf.ordered(df, r)
    pick = {"issues": ids["structural"] | ids["missing"] | ids["outlier"], "missing": ids["missing"], "outliers": ids["outlier"]}.get(filter)
    if pick is not None:
        view = view[view[qf.ROW].isin(pick)]
    q = q.strip()
    if q:
        dmy = view[r.date].map(lambda d: qf.dmy(d) if isinstance(d, str) else "")
        view = view[view[r.date].fillna("").str.contains(q, regex=False) | dmy.str.contains(q, regex=False)]
    total = len(view)
    page = max(1, int(page or 1))
    if focus is not None:
        hit = view.index[view[qf.ROW] == focus]
        if len(hit):
            page = int(list(view.index).index(hit[0]) // PAGE_SIZE) + 1
    chunk = view.iloc[(page - 1) * PAGE_SIZE: page * PAGE_SIZE]
    rows = []
    for _, row in chunk.iterrows():
        rid = int(row[qf.ROW])
        item: dict[str, Any] = {"id": rid, "date": qf.clean(row[r.date])}
        item.update({c: qf.clean(row[c]) for c in r.numeric_cols})
        item["flags"] = {"structural": rid in ids["structural"], "missing": rid in ids["missing"], "outlier": rid in ids["outlier"]}
        rows.append(item)
    return {
        "total": total,
        "stats": {c: {k: round(v, 2) for k, v in qf.col_stats(df, c).items()} for c in r.numeric_cols},
        "page": page,
        "page_size": PAGE_SIZE,
        "columns": [{"key": r.date, "label": "Ngày", "kind": "date"}] + [{"key": c, "label": r.label(c), "kind": r.kind(c)} for c in r.numeric_cols],
        "rows": rows,
    }


def _record(user_id: int, project_id: int, s: _State, new_df: pd.DataFrame, ui_type: str, summary: str, patch: dict[str, Any],
            selector: dict[str, Any], columns: list[str] | None, n_rows: int) -> int:
    to_id = _insert_version(user_id, s.original, new_df, s.roles)
    action = DB_ACTION.get(ui_type, ui_type)
    if action not in DB_ACTIONS:
        raise ApiError(f"Thao tác không hỗ trợ: {ui_type}", 400)
    fix_id = get_db().execute_write(
        """
        INSERT INTO data_fixes (project_id, from_dataset_id, to_dataset_id, action, row_selector, n_rows, user_id, columns, value)
        VALUES (%s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s::jsonb)
        RETURNING fix_id
        """,
        (project_id, s.working_id, to_id, action, json.dumps(selector), n_rows, user_id, columns or None,
         json.dumps({"ui_type": ui_type, "summary": summary, "patch": patch})),
    )
    _set_step_dataset(project_id, to_id)
    clear_revenue_decisions(project_id)
    get_db().execute_write("UPDATE projects SET updated_at = CURRENT_TIMESTAMP WHERE project_id = %s", (project_id,))
    log_activity(user_id, "data", f"quality_{ui_type}"[:50], summary, project_id=project_id, entity_type="data_fix", entity_id=fix_id)
    return fix_id


def act(user_id: int, project_id: int, body: dict[str, Any]) -> dict[str, Any]:
    s = _State(user_id, project_id)
    try:
        plan = qf.plan_action(s.df, s.roles, body, s.next_row_id())
    except qf.PlanError as exc:
        raise ApiError(str(exc), 400) from None
    result = {"summary": plan["summary"], "affected_cells": plan["affected_cells"], "affected_rows": plan["affected_rows"]}
    if body.get("dry_run"):
        return result
    if body.get("type") != "keep" and not plan["affected_cells"] and not plan["affected_rows"]:
        raise ApiError("Thao tác này không thay đổi ô nào.", 400)
    new_df = qf.apply_patch(s.df, plan["patch"])
    selector = {k: body[k] for k in ("type", "columns", "dates", "row_ids", "value", "clip_factor") if k in body}
    if body.get("type") == "keep":
        selector["cells"] = [{"row_id": int(c["row_id"]), "col": c["col"]} for c in (body.get("cells") or [])]
    fix_id = _record(user_id, project_id, s, new_df, body["type"], plan["summary"], plan["patch"], selector, body.get("columns"), plan["affected_rows"])
    return {**result, "action_id": fix_id}


def patch_cells(user_id: int, project_id: int, body: dict[str, Any]) -> dict[str, Any]:
    s = _State(user_id, project_id)
    patch: dict[str, Any] = {"cells": [], "deleted": [], "inserted": []}
    pos = {int(r): i for i, r in enumerate(s.df[qf.ROW])}
    try:
        for c in body.get("cells") or []:
            if c.get("col") not in s.roles.numeric_cols:
                raise qf.PlanError(f"Cột “{c.get('col')}” không sửa được.")
            if int(c["row_id"]) not in pos:
                raise ApiError(f"Không tìm thấy dòng {c['row_id']}.", 404)
            patch["cells"].append({"row_id": int(c["row_id"]), "col": c["col"], "before": qf.clean(s.df.at[pos[int(c["row_id"])], c["col"]]),
                                   "after": qf.parse_cell_value(c.get("value"))})
    except qf.PlanError as exc:
        raise ApiError(str(exc), 400) from None
    deleted = [int(i) for i in (body.get("delete_row_ids") or []) if int(i) in pos]
    patch["deleted"] = deleted
    if not patch["cells"] and not deleted:
        raise ApiError("Không có thay đổi nào để lưu.", 400)
    parts = ", ".join(p for p in (patch["cells"] and f"sửa {len(patch['cells'])} ô", deleted and f"xóa {len(deleted)} dòng") if p)
    summary = f"Sửa thủ công trong bảng dữ liệu: {parts}"
    new_df = qf.apply_patch(s.df, patch)
    n_rows = len({c["row_id"] for c in patch["cells"]} | set(deleted))
    fix_id = _record(user_id, project_id, s, new_df, "edit_cells", summary, patch, {"type": "edit_cells"}, None, n_rows)
    return {"action_id": fix_id, "summary": summary}


def undo(user_id: int, project_id: int, fix_id: int) -> None:
    _context(user_id, project_id)
    fixes = _fixes(project_id)
    if not any(f["fix_id"] == fix_id for f in fixes):
        raise ApiError("Không tìm thấy thao tác.", 404)
    target = fixes[-1]
    if target["fix_id"] != fix_id:
        raise ApiError("Chỉ hoàn tác được thao tác gần nhất. Hãy hoàn tác lần lượt từ thao tác mới nhất.", 409)
    get_db().execute_write("UPDATE data_fixes SET undone_at = CURRENT_TIMESTAMP, undone_by = %s WHERE fix_id = %s", (user_id, fix_id))
    _set_step_dataset(project_id, target["from_dataset_id"])
    clear_revenue_decisions(project_id)
    summary = (target["value"] or {}).get("summary", "")
    log_activity(user_id, "decision", "quality_undo", f"Hoàn tác: {summary}", project_id=project_id, entity_type="data_fix", entity_id=fix_id)


EXPORT_FORMATS = {"csv": "text/csv; charset=utf-8", "parquet": "application/octet-stream"}


def export_data(user_id: int, project_id: int, fmt: str = "csv") -> tuple[bytes, str, str]:
    if fmt not in EXPORT_FORMATS:
        raise ApiError("Định dạng xuất phải là csv hoặc parquet.", 400)
    s = _State(user_id, project_id)
    out = qf.ordered(s.df, s.roles).drop(columns=[qf.ROW])
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(s.original["file_name"]).stem).strip("_") or "data"
    name = f"{stem}_processed.{fmt}"
    if fmt == "csv":
        data = out.to_csv(index=False).encode("utf-8-sig")
    else:
        buf = io.BytesIO()
        out.to_parquet(buf, index=False)
        data = buf.getvalue()
    log_activity(user_id, "export", "data_exported", f"Xuất dữ liệu đã xử lý ({fmt.upper()}): {name}",
                 project_id=project_id, entity_type="dataset", entity_id=s.working_id)
    return data, name, EXPORT_FORMATS[fmt]


def run(user_id: int, project_id: int) -> dict[str, Any]:
    original, _ = _context(user_id, project_id)
    _set_step_dataset(project_id, _working_id(original, _fixes(project_id)))
    log_activity(user_id, "data", "quality_run", "Chạy kiểm tra chất lượng dữ liệu", project_id=project_id)
    return {"ok": True}


def complete(user_id: int, project_id: int) -> dict[str, Any]:
    s = _State(user_id, project_id)
    if qf.structural_issues(s.df, s.roles):
        raise ApiError("Còn lỗi cấu trúc, chưa thể tiếp tục.", 409)
    blocking, warnings = qf.revenue_readiness(s.df, s.roles)
    blocking = blocking or qf.incomplete_reason(s.df, s.roles)
    if blocking:
        raise ApiError(blocking, 409)
    _set_step_dataset(project_id, s.working_id, "done")
    log_activity(user_id, "decision", "quality_done", "Hoàn tất bước chất lượng dữ liệu", project_id=project_id)
    return {"ok": True, "warnings": warnings}


def reset_project_quality(project_id: int) -> None:
    drop_project_versions(project_id)
    clear_revenue_decisions(project_id)
    get_db().execute_write(
        "UPDATE project_steps SET dataset_id = NULL WHERE project_id = %s AND step = 'data_quality'", (project_id,)
    )


VERSIONS_SQL = "SELECT d.dataset_id, d.storage_key FROM datasets d JOIN data_fixes f ON f.to_dataset_id = d.dataset_id WHERE f.project_id = %s"
NOT_USED_BY_MODELS = " AND NOT EXISTS (SELECT 1 FROM models m WHERE m.dataset_id = d.dataset_id)"


def delete_versions(cur: Any, ids: list[int]) -> None:
    if ids:
        cur.execute("UPDATE project_steps SET dataset_id = NULL WHERE dataset_id = ANY(%s)", (ids,))
        cur.execute("DELETE FROM datasets WHERE dataset_id = ANY(%s)", (ids,))


def delete_stored(keys: list[str | None]) -> None:
    storage = get_storage()
    for key in keys:
        if key:
            storage.delete(key)


def drop_project_versions(project_id: int) -> None:
    db = get_db()
    rows = db.execute(VERSIONS_SQL + NOT_USED_BY_MODELS, (project_id,))
    if not rows:
        return
    with db.transaction() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        delete_versions(cur, [r["dataset_id"] for r in rows])
    delete_stored([r["storage_key"] for r in rows])
