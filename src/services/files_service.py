from __future__ import annotations

import re
import unicodedata
from pathlib import PurePath
from typing import Any
from urllib.parse import quote

from src.api.errors import ApiError
from src.database import get_db
from src.services.activity_service import log_activity
from src.services.file_storage import get_storage

MEDIA_TYPES = {
    "csv": "text/csv; charset=utf-8",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "xls": "application/vnd.ms-excel",
    "parquet": "application/vnd.apache.parquet",
}
DEFAULT_MEDIA_TYPE = "application/octet-stream"
MISSING_BYTES = "Tệp gốc không còn trên kho lưu trữ."
MISSING_OBJECT_CODES = ("404", "NoSuchKey", "NotFound")


def _row(r: dict[str, Any]) -> dict[str, Any]:
    ok = r["status"] not in ("failed", "error")
    return {
        "id": r["dataset_id"],
        "name": r["file_name"],
        "uploaded_at": r["created_at"].isoformat(),
        "size_bytes": r["file_size_bytes"],
        "rows": r["n_rows"],
        "cols": r["n_columns"],
        "date_from": r["date_range_start"].isoformat() if r["date_range_start"] else None,
        "date_to": r["date_range_end"].isoformat() if r["date_range_end"] else None,
        "project_id": r["project_id"],
        "project_name": r["project_name"],
        "read_ok": ok,
        "read_error": None if ok else (r["error_message"] or "Không đọc được tệp."),
    }


def list_files(user_id: int, q: str = "", project_id: int | None = None) -> list[dict[str, Any]]:
    clauses = ["d.user_id = %s", "d.parent_dataset_id IS NULL"]
    params: list[Any] = [user_id]
    if q.strip():
        clauses.append("lower(d.file_name) LIKE %s")
        params.append(f"%{q.strip().lower()}%")
    if project_id is not None:
        clauses.append("EXISTS (SELECT 1 FROM projects x WHERE x.dataset_id = d.dataset_id AND x.project_id = %s)")
        params.append(project_id)
    rows = get_db().execute(
        f"""
        SELECT d.dataset_id, d.file_name, d.created_at, d.file_size_bytes, d.n_rows, d.n_columns,
               d.date_range_start, d.date_range_end, d.status, d.error_message,
               latest.project_id, latest.name AS project_name
        FROM datasets d
        LEFT JOIN LATERAL (
            SELECT p.project_id, p.name FROM projects p
            WHERE p.dataset_id = d.dataset_id AND p.archived_at IS NULL
            ORDER BY p.updated_at DESC, p.project_id DESC LIMIT 1
        ) latest ON TRUE
        WHERE {' AND '.join(clauses)}
        ORDER BY d.created_at DESC, d.dataset_id DESC
        """,
        params,
    )
    return [_row(dict(r)) for r in rows]


def delete_file(user_id: int, dataset_id: int) -> None:
    db = get_db()
    f = db.execute_one(
        "SELECT dataset_id, file_name, storage_backend, storage_key, parent_dataset_id FROM datasets WHERE dataset_id = %s AND user_id = %s",
        (dataset_id, user_id),
    )
    if f is None:
        raise ApiError("Không tìm thấy tệp.", 404)
    if f["parent_dataset_id"] is not None:
        raise ApiError("Đây là một phiên bản sửa của tệp gốc, không xóa riêng được. Hãy hoàn tác ở Bước 2 hoặc xóa tệp gốc.", 409)
    used = db.execute_one(
        "SELECT name FROM projects WHERE dataset_id = %s ORDER BY updated_at DESC LIMIT 1", (dataset_id,)
    )
    if used is not None:
        raise ApiError(
            f"Tệp đang được dự án “{used['name']}” dùng. Hãy đổi dự án sang tệp khác trước khi xóa.", 409
        )
    child_keys = [r["storage_key"] for r in db.execute(
        "SELECT storage_key FROM datasets WHERE parent_dataset_id = %s AND storage_key IS NOT NULL", (dataset_id,))]
    db.execute_write("DELETE FROM datasets WHERE dataset_id = %s AND user_id = %s", (dataset_id, user_id))
    for key in child_keys:
        get_storage().delete(key)
    if f["storage_key"]:
        get_storage().delete(f["storage_key"])
    log_activity(user_id, "data", "file_deleted", f"Xóa tệp {f['file_name']}", entity_type="dataset", entity_id=dataset_id)


def media_type(file_format: str | None, file_name: str) -> str:
    fmt = (file_format or "").strip().lower().lstrip(".")
    if fmt not in MEDIA_TYPES:
        fmt = PurePath(file_name).suffix.lower().lstrip(".")
    return MEDIA_TYPES.get(fmt, DEFAULT_MEDIA_TYPE)


def _ascii_name(name: str) -> str:
    plain = unicodedata.normalize("NFKD", name.replace("đ", "d").replace("Đ", "D"))
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    plain = "".join(c if 32 <= ord(c) < 127 else "_" for c in plain).strip()
    return plain or "file"


def content_disposition(file_name: str) -> str:
    name = re.sub(r'["\\\x00-\x1f\x7f]', "", file_name).strip() or "file"
    return f"attachment; filename=\"{_ascii_name(name)}\"; filename*=UTF-8''{quote(name, safe='')}"


def _is_missing_object(exc: Exception) -> bool:
    if isinstance(exc, FileNotFoundError):
        return True
    response = getattr(exc, "response", None)
    code = response.get("Error", {}).get("Code") if isinstance(response, dict) else None
    return code in MISSING_OBJECT_CODES


def download_file(user_id: int, dataset_id: int) -> tuple[bytes, str, str]:
    f = get_db().execute_one(
        "SELECT file_name, file_format, storage_key FROM datasets WHERE dataset_id = %s AND user_id = %s",
        (dataset_id, user_id),
    )
    if f is None:
        raise ApiError("Không tìm thấy tệp.", 404)
    if not f["storage_key"]:
        raise ApiError(MISSING_BYTES, 404)
    try:
        data = get_storage().read_bytes(f["storage_key"])
    except Exception as exc:
        if _is_missing_object(exc):
            raise ApiError(MISSING_BYTES, 404) from None
        raise
    return data, f["file_name"], media_type(f["file_format"], f["file_name"])
