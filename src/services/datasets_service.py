from __future__ import annotations

import hashlib
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from psycopg2.extras import RealDictCursor

from src.api.errors import ApiError
from src.database import DatasetRepository, ProjectStepRepository, get_db
from src.services import csv_inspect as ci
from src.services.activity_service import log_activity
from src.services.file_storage import get_storage, open_local
from src.services.files_service import list_files
from src.services.projects_service import get_project

ROLE_LABELS = {"date": "Ngày", "revenue": "Doanh thu", "discount": "Giảm giá"}
DB_ROLE = {"date": "date", "revenue": "gross_price", "discount": "discount"}
UI_ROLE = {v: k for k, v in DB_ROLE.items()}
KIND_OK = {"date": "date", "revenue": "number", "discount": "number", "channel": "number"}


def upload_file(user_id: int, filename: str, data: bytes) -> dict[str, Any]:
    filename = Path(filename or "").name
    if not filename.lower().endswith(".csv"):
        raise ApiError("Chỉ nhận tệp .csv.", 400)
    if not data:
        raise ApiError("Tệp rỗng.", 400)
    if len(data) > ci.MAX_BYTES:
        raise ApiError(f"Tệp quá lớn (tối đa {ci.MAX_BYTES // 1024 // 1024} MB).", 413)

    storage = get_storage()
    key = storage.save(user_id, filename, data)
    dataset_id = DatasetRepository(get_db()).create(
        user_id=user_id,
        name=Path(filename).stem,
        file_name=filename,
        file_path=storage.uri(key),
        file_size_bytes=len(data),
        file_hash=hashlib.sha256(data).hexdigest(),
        storage_backend=storage.name,
        storage_key=key,
    )
    _inspect(dataset_id, storage, key)
    log_activity(user_id, "data", "file_uploaded", f"Tải tệp {filename}", entity_type="dataset", entity_id=dataset_id)
    return next(f for f in list_files(user_id) if f["id"] == dataset_id)


def _inspect(dataset_id: int, storage: Any, key: str) -> None:
    db = get_db()
    try:
        with open_local(storage, key) as path:
            enc, sep = ci.sniff(path)
            df = ci.read_frame(path, enc, sep)
        cols = ci.profile(df)
    except ci.CsvReadError as exc:
        db.execute_write(
            "UPDATE datasets SET status = 'failed', error_message = %s, updated_at = CURRENT_TIMESTAMP WHERE dataset_id = %s",
            (str(exc), dataset_id),
        )
        return
    date_col = next((c for c in cols if c["dtype"] == "date" and c["min"]), None)
    db.execute_write(
        """
        UPDATE datasets
        SET status = 'ready', error_message = NULL, n_rows = %s, n_columns = %s,
            date_range_start = %s, date_range_end = %s, updated_at = CURRENT_TIMESTAMP
        WHERE dataset_id = %s
        """,
        (len(df), len(cols), date_col and date_col["min"], date_col and date_col["max"], dataset_id),
    )
    for c in cols:
        db.execute_write(
            """
            INSERT INTO dataset_columns (dataset_id, original_name, data_type, n_missing, pct_missing,
                                         n_unique, min_value, max_value, mean_value, std_value)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING column_id
            """,
            (dataset_id, c["name"], c["dtype"], c["n_missing"], c["pct_missing"], c["n_unique"],
             c["min"], c["max"], c["mean"], c["std"]),
        )


def _project_dataset_row(user_id: int, project_id: int) -> dict[str, Any] | None:
    get_project(user_id, project_id)
    return get_db().execute_one(
        """
        SELECT d.* FROM datasets d JOIN projects p ON p.dataset_id = d.dataset_id
        WHERE p.project_id = %s AND d.user_id = %s
        """,
        (project_id, user_id),
    )


def _columns(dataset: dict[str, Any]) -> list[dict[str, Any]]:
    rows = get_db().execute(
        "SELECT column_id, original_name, data_type FROM dataset_columns WHERE dataset_id = %s ORDER BY column_id",
        (dataset["dataset_id"],),
    )
    samples: dict[str, str] = {}
    try:
        storage = get_storage()
        with open_local(storage, dataset["storage_key"]) as path:
            enc, sep = ci.sniff(path)
            head = ci.read_frame(path, enc, sep, nrows=200)
        for name in head.columns:
            non_null = head[name].dropna()
            samples[name] = str(non_null.iloc[0])[:60] if len(non_null) else "—"
    except (ci.CsvReadError, FileNotFoundError, KeyError, TypeError):
        pass
    return [
        {"name": r["original_name"], "dtype": r["data_type"], "sample": samples.get(r["original_name"], "—"), "_id": r["column_id"]}
        for r in rows
    ]


def _saved_mapping(project_id: int) -> dict[str, Any] | None:
    rows = get_db().execute(
        """
        SELECT m.mapping_id, m.role, m.channel_name, m.updated_at, c.original_name
        FROM column_mappings m JOIN dataset_columns c ON c.column_id = m.column_id
        WHERE m.project_id = %s ORDER BY m.mapping_id
        """,
        (project_id,),
    )
    if not rows:
        return None
    mapping: dict[str, Any] = {"date": None, "revenue": None, "discount": None, "channels": []}
    for r in rows:
        if r["role"] == "channel":
            mapping["channels"].append({"id": r["mapping_id"], "name": r["channel_name"], "column": r["original_name"]})
        else:
            mapping[UI_ROLE[r["role"]]] = r["original_name"]
    mapping["saved_at"] = max(r["updated_at"] for r in rows).isoformat()
    return mapping


def _groups(project_id: int) -> list[dict[str, Any]]:
    rows = get_db().execute(
        """
        SELECT g.group_id, g.name, g.column_name, g.status,
               COALESCE(array_agg(gm.mapping_id ORDER BY gm.mapping_id) FILTER (WHERE gm.mapping_id IS NOT NULL), '{}') AS members
        FROM channel_groups g LEFT JOIN channel_group_members gm ON gm.group_id = g.group_id
        WHERE g.project_id = %s GROUP BY g.group_id ORDER BY g.group_id
        """,
        (project_id,),
    )
    return [
        {"id": r["group_id"], "name": r["name"], "column_name": r["column_name"], "channel_ids": list(r["members"]), "status": r["status"]}
        for r in rows
    ]


def get_project_dataset(user_id: int, project_id: int) -> dict[str, Any] | None:
    d = _project_dataset_row(user_id, project_id)
    if d is None:
        return None
    columns = _columns(d)
    public = [{k: v for k, v in c.items() if k != "_id"} for c in columns]
    try:
        with open_local(get_storage(), d["storage_key"]) as path:
            encoding, delimiter = ci.sniff(path)
    except (ci.CsvReadError, FileNotFoundError, TypeError):
        encoding, delimiter = "utf-8", ","
    return {
        "id": d["dataset_id"],
        "project_id": project_id,
        "file_id": d["dataset_id"],
        "file_name": d["file_name"],
        "encoding": encoding.upper(),
        "delimiter": delimiter,
        "rows": d["n_rows"],
        "columns": public,
        "mapping": _saved_mapping(project_id) or ci.suggest_mapping(public),
        "groups": _groups(project_id),
    }


def attach_file(user_id: int, project_id: int, file_id: Any) -> dict[str, Any]:
    project = get_project(user_id, project_id)
    db = get_db()
    f = db.execute_one(
        "SELECT dataset_id, file_name, status, error_message FROM datasets WHERE dataset_id = %s AND user_id = %s",
        (file_id, user_id),
    )
    if f is None:
        raise ApiError("Không tìm thấy tệp.", 404)
    if f["status"] in ("failed", "error"):
        raise ApiError(f"Tệp không đọc được: {f['error_message']}", 400)
    current = db.execute_one("SELECT dataset_id FROM projects WHERE project_id = %s", (project_id,))["dataset_id"]
    if current != f["dataset_id"]:
        _reset_quality(project_id)
        with db.transaction() as conn, conn.cursor() as cur:
            cur.execute("DELETE FROM channel_groups WHERE project_id = %s", (project_id,))
            cur.execute("DELETE FROM column_mappings WHERE project_id = %s", (project_id,))
            cur.execute(
                "UPDATE projects SET dataset_id = %s, updated_at = CURRENT_TIMESTAMP WHERE project_id = %s",
                (f["dataset_id"], project_id),
            )
        log_activity(
            user_id, "data", "dataset_attached", f"Chọn tệp {f['file_name']} cho dự án",
            project_id=project["id"], entity_type="dataset", entity_id=f["dataset_id"],
        )
    return get_project_dataset(user_id, project_id)  # type: ignore[return-value]


def list_columns(user_id: int, project_id: int, unmapped: bool = False) -> list[dict[str, Any]]:
    d = get_project_dataset(user_id, project_id)
    if d is None:
        raise ApiError("Dự án chưa chọn tệp dữ liệu.", 404)
    cols = d["columns"]
    if not unmapped:
        return cols
    m = d["mapping"]
    used = {m["date"], m["revenue"], m["discount"], *(c["column"] for c in m["channels"])}
    return [c for c in cols if c["name"] not in used]


def _role_columns(m: dict[str, Any] | None) -> tuple | None:
    if not m:
        return None
    return (m.get("date"), m.get("revenue"), m.get("discount") or None,
            tuple(sorted(c["column"] for c in m.get("channels", []) if c.get("column"))))


def _reset_quality(project_id: int) -> None:
    from src.services.quality_service import reset_project_quality

    reset_project_quality(project_id)


MODEL_CONFIG_PATH = Path(__file__).resolve().parents[2] / "configs" / "model_config.yaml"


@lru_cache(maxsize=1)
def _engine_config(_mtime_ns: int) -> dict[str, Any]:
    import yaml

    with MODEL_CONFIG_PATH.open(encoding="utf-8") as fh:
        return (yaml.safe_load(fh) or {}).get("engine", {})


def low_spend_channels(frame: Any, channels: list[dict[str, Any]], min_share: float) -> list[dict[str, Any]]:
    import pandas as pd

    from src.pipeline.modeling.design import low_spend_channels as low

    totals = {c["name"]: float(pd.to_numeric(frame[c["column"]], errors="coerce").fillna(0).clip(lower=0).sum()) for c in channels}
    shares = low(totals, min_share)
    return [{"name": c["name"], "column": c["column"], "share": shares[c["name"]]} for c in channels if c["name"] in shares]


def _low_spend_warning(dataset: dict[str, Any], channels: list[dict[str, Any]]) -> list[dict[str, Any]]:
    from src.pipeline.modeling.design import MIN_SPEND_SHARE

    min_share = float(_engine_config(MODEL_CONFIG_PATH.stat().st_mtime_ns).get("drop_channel_below_share", MIN_SPEND_SHARE))
    try:
        with open_local(get_storage(), dataset["storage_key"]) as path:
            enc, sep = ci.sniff(path)
            frame = ci.read_frame(path, enc, sep)
    except (ci.CsvReadError, FileNotFoundError, KeyError, TypeError):
        return []
    return low_spend_channels(frame, channels, min_share)


def mapping_low_spend(user_id: int, project_id: int, mapping: dict[str, Any]) -> list[dict[str, Any]]:
    if not mapping.get("saved_at"):
        return []
    row = _project_dataset_row(user_id, project_id)
    named = [{"name": c["name"], "column": c["column"]} for c in mapping.get("channels", []) if c.get("column")]
    return _low_spend_warning(row, named) if row and named else []


def get_dataset_view(user_id: int, project_id: int) -> dict[str, Any] | None:
    d = get_project_dataset(user_id, project_id)
    if d is None:
        return None
    return {**d, "low_spend_channels": mapping_low_spend(user_id, project_id, d["mapping"])}


def put_mapping(user_id: int, project_id: int, body: dict[str, Any]) -> dict[str, Any]:
    d = get_project_dataset(user_id, project_id)
    if d is None:
        raise ApiError("Dự án chưa chọn tệp dữ liệu.", 404)
    channels = [c for c in (body.get("channels") or []) if c.get("column")]
    missing = []
    if not body.get("date"):
        missing.append(ROLE_LABELS["date"])
    if not body.get("revenue"):
        missing.append(ROLE_LABELS["revenue"])
    if not channels:
        missing.append("Ít nhất 1 kênh chi tiêu")
    if missing:
        raise ApiError(f"Thiếu vai trò bắt buộc: {', '.join(missing)}.", 400)

    by_name = {c["name"]: c for c in d["columns"]}
    rows = [("date", ROLE_LABELS["date"], body["date"]), ("revenue", ROLE_LABELS["revenue"], body["revenue"])]
    if body.get("discount"):
        rows.append(("discount", ROLE_LABELS["discount"], body["discount"]))
    rows += [("channel", (c.get("name") or c["column"]), c["column"]) for c in channels]
    seen: dict[str, str] = {}
    for kind, label, col in rows:
        meta = by_name.get(col)
        if meta is None:
            raise ApiError(f"Cột “{col}” không có trong tệp.", 400)
        if meta["dtype"] != KIND_OK[kind]:
            raise ApiError(f"Cột “{col}” ({meta['dtype']}) không hợp lệ cho vai trò “{label}”.", 400)
        if col in seen:
            raise ApiError(f"Cột “{col}” đang gán cho cả “{seen[col]}” và “{label}”.", 400)
        seen[col] = label
    names = [(c.get("name") or "").strip() for c in channels]
    if not all(names):
        raise ApiError("Mỗi kênh chi tiêu cần có tên.", 400)
    if len({n.lower() for n in names}) != len(names):
        raise ApiError("Tên kênh bị trùng.", 400)

    if _role_columns(_saved_mapping(project_id)) != _role_columns(body):
        _reset_quality(project_id)
    ids = {
        r["original_name"]: r["column_id"]
        for r in get_db().execute("SELECT column_id, original_name FROM dataset_columns WHERE dataset_id = %s", (d["id"],))
    }
    with get_db().transaction() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM column_mappings WHERE project_id = %s AND role <> 'channel'", (project_id,))
        taken = [ids[body[r]] for r in ("date", "revenue", "discount") if body.get(r)]
        cur.execute("DELETE FROM column_mappings WHERE project_id = %s AND role = 'channel' AND column_id = ANY(%s)", (project_id, taken))
        for ui_role in ("date", "revenue", "discount"):
            if body.get(ui_role):
                cur.execute(
                    "INSERT INTO column_mappings (project_id, column_id, role) VALUES (%s, %s, %s)",
                    (project_id, ids[body[ui_role]], DB_ROLE[ui_role]),
                )
        keep = [ids[c["column"]] for c in channels]
        cur.execute("DELETE FROM column_mappings WHERE project_id = %s AND role = 'channel' AND column_id <> ALL(%s)", (project_id, keep))
        cur.execute(
            "UPDATE column_mappings SET channel_name = '__tmp_' || mapping_id WHERE project_id = %s AND role = 'channel'",
            (project_id,),
        )
        for c, name in zip(channels, names):
            cur.execute(
                """
                INSERT INTO column_mappings (project_id, column_id, role, channel_name) VALUES (%s, %s, 'channel', %s)
                ON CONFLICT (project_id, column_id) DO UPDATE SET channel_name = EXCLUDED.channel_name, updated_at = CURRENT_TIMESTAMP
                """,
                (project_id, ids[c["column"]], name),
            )
        cur.execute(
            """
            DELETE FROM channel_groups g WHERE g.project_id = %s
              AND (SELECT COUNT(*) FROM channel_group_members m WHERE m.group_id = g.group_id) < 2
            """,
            (project_id,),
        )
        cur.execute("UPDATE projects SET updated_at = CURRENT_TIMESTAMP WHERE project_id = %s", (project_id,))
    ProjectStepRepository(get_db()).set_status(project_id, "upload_mapping", "done", dataset_id=d["id"])
    log_activity(user_id, "data", "mapping_saved", f"Lưu ánh xạ {len(rows)} cột", project_id=project_id, entity_type="dataset", entity_id=d["id"])
    return get_dataset_view(user_id, project_id)  # type: ignore[return-value]


def components(user_id: int, project_id: int) -> dict[str, Any]:
    d = get_project_dataset(user_id, project_id)
    if d is None:
        raise ApiError("Dự án chưa chọn tệp dữ liệu.", 404)
    m = d["mapping"]
    applied = [g for g in d["groups"] if g["status"] == "applied"]
    grouped = {i for g in applied for i in g["channel_ids"]}
    count = len([c for c in m["channels"] if c["column"] and c["id"] not in grouped]) + len(applied)
    return {
        "target": {"enabled": bool(m["revenue"]), "reason": None if m["revenue"] else "Chưa gán cột doanh thu."},
        "discount": {
            "enabled": bool(m["discount"]),
            "reason": None if m["discount"] else "Không có cột giảm giá: mô hình không tách được tác động khuyến mãi.",
        },
        "channels": {"enabled": count > 0, "count": count, "reason": None},
    }


def _slug(name: str) -> str:
    import unicodedata

    text = unicodedata.normalize("NFD", name).encode("ascii", "ignore").decode().lower().replace("đ", "d")
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_") or "nhom"


def _require_dataset(user_id: int, project_id: int) -> None:
    if _project_dataset_row(user_id, project_id) is None:
        raise ApiError("Dự án chưa chọn tệp dữ liệu.", 404)


def _group(project_id: int, group_id: int) -> dict[str, Any]:
    g = next((x for x in _groups(project_id) if x["id"] == group_id), None)
    if g is None:
        raise ApiError("Không tìm thấy nhóm.", 404)
    return g


def _check_members(project_id: int, channel_ids: list[Any], group_id: int | None = None) -> list[int]:
    ids = [int(i) for i in channel_ids]
    found = {r["mapping_id"] for r in get_db().execute(
        "SELECT mapping_id FROM column_mappings WHERE project_id = %s AND role = 'channel' AND mapping_id = ANY(%s)",
        (project_id, ids),
    )}
    if found != set(ids):
        raise ApiError("Có kênh chưa được lưu trong ánh xạ. Hãy lưu ánh xạ trước.", 400)
    for other in _groups(project_id):
        if other["id"] != group_id and set(other["channel_ids"]) & set(ids):
            raise ApiError(f"Một kênh chỉ thuộc một nhóm: đã nằm trong nhóm “{other['name']}”.", 409)
    return ids


def create_group(user_id: int, project_id: int, body: dict[str, Any]) -> dict[str, Any]:
    _require_dataset(user_id, project_id)
    name = (body.get("name") or "").strip()
    if not name:
        raise ApiError("Hãy đặt tên nhóm.", 400)
    if len(body.get("channel_ids") or []) < 2:
        raise ApiError("Chọn ít nhất 2 kênh để gộp.", 400)
    if any(g["name"].lower() == name.lower() for g in _groups(project_id)):
        raise ApiError(f"Đã có nhóm tên “{name}”.", 409)
    ids = _check_members(project_id, body["channel_ids"])
    column_name = (body.get("column_name") or "").strip() or f"{_slug(name)}_spend"
    with get_db().transaction() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("SELECT 1 FROM channel_groups WHERE project_id = %s AND column_name = %s", (project_id, column_name))
        if cur.fetchone():
            raise ApiError(f"Tên cột “{column_name}” đã được nhóm khác dùng.", 409)
        cur.execute(
            "INSERT INTO channel_groups (project_id, name, column_name) VALUES (%s, %s, %s) RETURNING group_id",
            (project_id, name, column_name),
        )
        gid = cur.fetchone()["group_id"]
        for mid in ids:
            cur.execute("INSERT INTO channel_group_members (group_id, project_id, mapping_id) VALUES (%s, %s, %s)", (gid, project_id, mid))
    return _group(project_id, gid)


def update_group(user_id: int, project_id: int, group_id: int, body: dict[str, Any]) -> dict[str, Any]:
    _require_dataset(user_id, project_id)
    group = _group(project_id, group_id)
    name = group["name"] if body.get("name") is None else (body["name"].strip() or group["name"])
    column_name = group["column_name"] if body.get("column_name") is None else (body["column_name"].strip() or group["column_name"])
    status = body.get("status") or group["status"]
    if status not in ("draft", "applied"):
        raise ApiError("Trạng thái nhóm không hợp lệ.", 400)
    members = group["channel_ids"]
    if body.get("channel_ids") is not None:
        if len(body["channel_ids"]) < 2:
            raise ApiError("Nhóm cần ít nhất 2 kênh. Hãy bỏ nhóm nếu không muốn gộp nữa.", 400)
        members = _check_members(project_id, body["channel_ids"], group_id)
    with get_db().transaction() as conn, conn.cursor() as cur:
        cur.execute(
            "UPDATE channel_groups SET name = %s, column_name = %s, status = %s, updated_at = CURRENT_TIMESTAMP WHERE group_id = %s",
            (name, column_name, status, group_id),
        )
        if body.get("channel_ids") is not None:
            cur.execute("DELETE FROM channel_group_members WHERE group_id = %s", (group_id,))
            for mid in members:
                cur.execute("INSERT INTO channel_group_members (group_id, project_id, mapping_id) VALUES (%s, %s, %s)", (group_id, project_id, mid))
    if status != group["status"]:
        text = f"Áp dụng nhóm kênh “{name}” ({len(members)} kênh)" if status == "applied" else f"Chuyển nhóm “{name}” về nháp"
        log_activity(user_id, "decision", "channel_group_status", text, project_id=project_id, entity_type="channel_group", entity_id=group_id)
    return _group(project_id, group_id)


def delete_group(user_id: int, project_id: int, group_id: int) -> None:
    _require_dataset(user_id, project_id)
    group = _group(project_id, group_id)
    get_db().execute_write("DELETE FROM channel_groups WHERE group_id = %s AND project_id = %s", (group_id, project_id))
    if group["status"] == "applied":
        log_activity(user_id, "decision", "channel_group_removed", f"Bỏ nhóm kênh “{group['name']}”", project_id=project_id, entity_type="channel_group", entity_id=group_id)
