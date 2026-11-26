from __future__ import annotations

from typing import Any

from src.api.errors import ApiError
from src.database import CatalogueRepository, OrganisationRepository, ProjectRepository, get_db
from src.services.activity_service import log_activity
from src.services.overview_service import classify_project, fetch_project_rows

STEPS = (
    ("upload", "upload_mapping"),
    ("quality", "data_quality"),
    ("features", "feature_engineering"),
    ("modeling", "modeling"),
    ("reporting", "reporting"),
    ("optimization", "optimization"),
)
NEW_SUBINDUSTRY = "__new__"
NEW_INDUSTRY = "__new__"
MAX_CATALOGUE_NAME = 100
CURRENCIES = ["GBP", "USD", "EUR", "AUD", "CAD", "VND"]
PRIOR_MODEL_VERSION = "chưa có mô hình nền"


def _current_step(step_status: dict[str, str]) -> str:
    for ui_id, db_step in STEPS:
        if step_status.get(db_step, "not_started") != "done":
            return ui_id
    return STEPS[-1][0]


def _company(row: dict[str, Any]) -> dict[str, str] | None:
    if row.get("org_name") is None:
        return None
    return {
        "name": row["org_name"],
        "industry": row.get("vertical_name") or row.get("vertical") or "",
        "subindustry": row.get("subvertical_name") or row.get("subvertical") or "",
    }


def _decorate(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not rows:
        return []
    ids = [r["project_id"] for r in rows]
    steps: dict[int, dict[str, str]] = {i: {} for i in ids}
    for s in get_db().execute(
        "SELECT project_id, step, status FROM project_steps WHERE project_id = ANY(%s)", (ids,)
    ):
        steps[s["project_id"]][s["step"]] = s["status"]
    companies = {
        r["project_id"]: r
        for r in get_db().execute(
            """
            SELECT p.project_id, o.name AS org_name, o.vertical, o.subvertical,
                   v.name AS vertical_name, sv.name AS subvertical_name
            FROM projects p
            JOIN organisations o ON o.organisation_id = p.organisation_id
            LEFT JOIN verticals v ON v.vertical_id = o.vertical_id
            LEFT JOIN subverticals sv ON sv.subvertical_id = o.subvertical_id
            WHERE p.project_id = ANY(%s)
            """,
            (ids,),
        )
    }
    out = []
    for r in rows:
        current = _current_step(steps[r["project_id"]])
        out.append(
            {
                "id": r["project_id"],
                "name": r["name"],
                "description": r.get("description") or "",
                "status": classify_project(r),
                "current_step": current,
                "steps": {ui_id: steps[r["project_id"]].get(db_step, "not_started") for ui_id, db_step in STEPS},
                "step_index": [s[0] for s in STEPS].index(current) + 1,
                "company": _company(companies[r["project_id"]]) if r["project_id"] in companies else None,
                "updated_at": r["updated_at"].isoformat() if r.get("updated_at") else None,
            }
        )
    return out


def list_projects(user_id: int, q: str = "", status: str = "", step: str = "", limit: int | None = None) -> dict[str, Any]:
    items = _decorate(fetch_project_rows(user_id))
    q = q.strip().lower()
    if q:
        items = [p for p in items if q in p["name"].lower()]
    if status:
        items = [p for p in items if p["status"] == status]
    if step:
        items = [p for p in items if p["current_step"] == step]
    total = len(items)
    return {"items": items[:limit] if limit else items, "total": total}


def get_project(user_id: int, project_id: int) -> dict[str, Any]:
    rows = fetch_project_rows(user_id, project_id)
    if not rows:
        raise ApiError("Không tìm thấy dự án.", 404)
    return _decorate(rows)[0]


def create_project(user_id: int, name: str, description: str = "") -> dict[str, Any]:
    name = name.strip()
    if not name:
        raise ApiError("Hãy nhập tên dự án.", 400)
    project_id = _projects().create(user_id=user_id, organisation_id=None, name=name, description=description.strip() or None)
    log_activity(user_id, "data", "project_created", f"Tạo dự án “{name}”", project_id=project_id, entity_type="project", entity_id=project_id)
    return get_project(user_id, project_id)


MAX_PROJECT_NAME = 255


def update_project(user_id: int, project_id: int, body: dict[str, Any]) -> dict[str, Any]:
    project = get_project(user_id, project_id)
    name = project["name"]
    if "name" in body:
        name = str(body.get("name") or "").strip()
        if not name:
            raise ApiError("Hãy nhập tên dự án.", 400)
        if len(name) > MAX_PROJECT_NAME:
            raise ApiError(f"Tên dự án tối đa {MAX_PROJECT_NAME} ký tự.", 400)
    description = project.get("description") or ""
    if "description" in body:
        description = str(body.get("description") or "").strip()
    get_db().execute_write(
        "UPDATE projects SET name = %s, description = %s, updated_at = CURRENT_TIMESTAMP WHERE project_id = %s AND user_id = %s",
        (name, description or None, project_id, user_id),
    )
    if name != project["name"]:
        log_activity(user_id, "data", "project_renamed", f"Đổi tên dự án “{project['name']}” thành “{name}”",
                     project_id=project_id, entity_type="project", entity_id=project_id)
    return get_project(user_id, project_id)


def delete_project(user_id: int, project_id: int) -> None:
    project = get_project(user_id, project_id)
    from psycopg2.extras import RealDictCursor

    from src.services import quality_service as qs

    with get_db().transaction() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("SELECT a.path FROM model_artifacts a JOIN models m ON m.model_id = a.model_id WHERE m.project_id = %s AND m.user_id = %s",
                    (project_id, user_id))
        keys = [r["path"] for r in cur.fetchall()]
        cur.execute(qs.VERSIONS_SQL, (project_id,))
        versions = cur.fetchall()
        cur.execute("DELETE FROM models WHERE project_id = %s AND user_id = %s", (project_id, user_id))
        qs.delete_versions(cur, [r["dataset_id"] for r in versions])
        cur.execute("DELETE FROM projects WHERE project_id = %s AND user_id = %s", (project_id, user_id))
    qs.delete_stored(keys + [r["storage_key"] for r in versions])
    log_activity(user_id, "data", "project_deleted", f"Xóa dự án “{project['name']}”", entity_type="project", entity_id=project_id)


def _projects() -> ProjectRepository:
    return ProjectRepository(get_db())


def hierarchy_catalog() -> dict[str, Any]:
    rows = get_db().execute(
        """
        SELECT v.vertical_id, v.name AS vertical_name, sv.subvertical_id, sv.name AS subvertical_name,
               (SELECT COUNT(*) FROM organisations o
                 WHERE o.subvertical_id = sv.subvertical_id AND o.is_active) AS n_companies
        FROM verticals v
        LEFT JOIN subverticals sv ON sv.vertical_id = v.vertical_id
        ORDER BY lower(v.name), lower(sv.name)
        """
    )
    industries: dict[int, dict[str, Any]] = {}
    for r in rows:
        ind = industries.setdefault(
            r["vertical_id"], {"id": str(r["vertical_id"]), "name": r["vertical_name"], "subindustries": []}
        )
        if r["subvertical_id"] is not None:
            ind["subindustries"].append(
                {"id": str(r["subvertical_id"]), "name": r["subvertical_name"], "n_companies": int(r["n_companies"])}
            )
    return {"model_version": PRIOR_MODEL_VERSION, "industries": list(industries.values()), "currencies": CURRENCIES}


def _empty_profile() -> dict[str, Any]:
    return {
        "name": "", "industry_id": "", "new_industry_name": "", "subindustry_id": "", "new_subindustry_name": "",
        "currency": "", "saved_at": None, "prior_source": None,
    }


def _prior_source(subvertical_id: int | None, vertical_name: str) -> dict[str, Any]:
    if subvertical_id is None:
        return {"type": "industry_only", "industry": vertical_name}
    n = get_db().execute_one(
        "SELECT COUNT(*) AS n FROM organisations WHERE subvertical_id = %s AND is_active", (subvertical_id,)
    )["n"]
    return {"type": "subindustry", "n_companies": int(n), "model_version": PRIOR_MODEL_VERSION}


def get_company_profile(user_id: int, project_id: int) -> dict[str, Any]:
    get_project(user_id, project_id)
    row = get_db().execute_one(
        """
        SELECT o.name, o.currency, o.vertical_id, o.subvertical_id, o.updated_at, v.name AS vertical_name
        FROM projects p
        JOIN organisations o ON o.organisation_id = p.organisation_id
        LEFT JOIN verticals v ON v.vertical_id = o.vertical_id
        WHERE p.project_id = %s
        """,
        (project_id,),
    )
    if row is None:
        return _empty_profile()
    return {
        "name": row["name"],
        "industry_id": str(row["vertical_id"]) if row["vertical_id"] is not None else "",
        "subindustry_id": str(row["subvertical_id"]) if row["subvertical_id"] is not None else "",
        "new_industry_name": "",
        "new_subindustry_name": "",
        "currency": row["currency"],
        "saved_at": row["updated_at"].isoformat(),
        "prior_source": _prior_source(row["subvertical_id"], row["vertical_name"] or ""),
    }


def _id(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def put_company_profile(user_id: int, project_id: int, body: dict[str, Any]) -> dict[str, Any]:
    project = get_project(user_id, project_id)
    name = (body.get("name") or "").strip()
    sub_raw = body.get("subindustry_id")
    new_sub = (body.get("new_subindustry_name") or "").strip()
    new_industry = (body.get("new_industry_name") or "").strip()
    is_new_industry = body.get("industry_id") == NEW_INDUSTRY
    currency = (body.get("currency") or "").strip().upper()
    missing = []
    if not name:
        missing.append("Tên doanh nghiệp")
    if not body.get("industry_id"):
        missing.append("Ngành")
    if is_new_industry and not new_industry:
        missing.append("Tên ngành mới")
    if not sub_raw:
        missing.append("Ngành phụ")
    if sub_raw == NEW_SUBINDUSTRY and not new_sub:
        missing.append("Tên ngành phụ mới")
    if not currency:
        missing.append("Tiền tệ")
    if missing:
        raise ApiError(f"Thiếu trường bắt buộc: {', '.join(missing)}.", 400)
    if len(currency) != 3:
        raise ApiError("Mã tiền tệ gồm 3 chữ cái, ví dụ VND.", 400)
    if is_new_industry and sub_raw != NEW_SUBINDUSTRY:
        raise ApiError("Ngành mới chưa có ngành phụ nào: hãy nhập tên ngành phụ mới.", 400)
    for label, value in (("Tên ngành mới", new_industry), ("Tên ngành phụ mới", new_sub)):
        if len(value) > MAX_CATALOGUE_NAME:
            raise ApiError(f"{label} tối đa {MAX_CATALOGUE_NAME} ký tự.", 400)

    db = get_db()
    catalogue = CatalogueRepository(db)
    if is_new_industry:
        vertical_id = catalogue.get_or_create_vertical(new_industry, created_by=user_id)
        vertical = db.execute_one("SELECT vertical_id, name FROM verticals WHERE vertical_id = %s", (vertical_id,))
    else:
        vertical = db.execute_one("SELECT vertical_id, name FROM verticals WHERE vertical_id = %s", (_id(body["industry_id"]),))
    if vertical is None:
        raise ApiError("Ngành không tồn tại.", 400)
    if sub_raw == NEW_SUBINDUSTRY:
        subvertical_id = catalogue.get_or_create_subvertical(vertical["vertical_id"], new_sub, created_by=user_id)
    else:
        found = db.execute_one(
            "SELECT subvertical_id FROM subverticals WHERE subvertical_id = %s AND vertical_id = %s",
            (_id(sub_raw), vertical["vertical_id"]),
        )
        if found is None:
            raise ApiError("Ngành phụ không thuộc ngành đã chọn.", 400)
        subvertical_id = found["subvertical_id"]
    sub_name = db.execute_one("SELECT name FROM subverticals WHERE subvertical_id = %s", (subvertical_id,))["name"]

    if project["company"] is None:
        org_id = OrganisationRepository(db).create(
            owner_user_id=user_id, name=name, vertical=vertical["name"], subvertical=sub_name, currency=currency
        )
        _projects().set_organisation(project_id, org_id)
    else:
        db.execute_write(
            """
            UPDATE organisations o
            SET name = %s, vertical = %s, subvertical = %s, vertical_id = %s, subvertical_id = %s,
                currency = %s, updated_at = CURRENT_TIMESTAMP
            FROM projects p
            WHERE p.project_id = %s AND p.organisation_id = o.organisation_id
            """,
            (name, vertical["name"], sub_name, vertical["vertical_id"], subvertical_id, currency, project_id),
        )
        db.execute_write("UPDATE projects SET updated_at = CURRENT_TIMESTAMP WHERE project_id = %s", (project_id,))
    log_activity(
        user_id, "data", "company_profile_saved", f"Lưu hồ sơ doanh nghiệp: {vertical['name']} › {sub_name}",
        project_id=project_id, entity_type="project", entity_id=project_id,
    )
    return get_company_profile(user_id, project_id)
