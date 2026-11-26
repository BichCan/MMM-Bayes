from __future__ import annotations

from typing import Any

from src.database import DuplicateError, PriorCategoryRepository, PriorRepository, TransformFunctionRepository, get_db
from src.pipeline.modeling import distributions, registry
from src.services.admin.common import audit, code, conflict, invalid, iso, not_found, page_result, paging, text

ENTITY = "prior"
SCOPES = ("global", "industry", "channel", "industry_channel")
SOURCES = ("default", "learned", "manual")
STATUSES = ("draft", "active", "archived")
DEFAULT_PAGE_SIZE = 50
STORED_FIELDS = ("name", "category_id", "target", "distribution", "params", "scope", "industry", "channel", "source", "status", "description")


def _repo() -> PriorRepository:
    return PriorRepository(get_db())


def prior_summary(distribution: str, params: dict[str, Any]) -> dict[str, float] | None:
    try:
        s = distributions.summary(distribution, distributions.validate(distribution, params))
    except distributions.DistributionError:
        return None
    return {"median": s["median"], "hdi_low": s["hdi_low"], "hdi_high": s["hdi_high"]}


def prior_view(row: dict[str, Any], used_by: list[dict[str, str]]) -> dict[str, Any]:
    return {
        "id": row["id"], "code": row["code"], "name": row["name"],
        "category": {"id": row["category_id"], "code": row["category_code"], "name": row["category_name"]},
        "target": row["target"], "distribution": row["distribution"], "params": row["params"], "scope": row["scope"],
        "industry": row.get("industry"), "channel": row.get("channel"), "source": row["source"], "status": row["status"],
        "description": row.get("description"), "summary": prior_summary(row["distribution"], row["params"]),
        "used_by": used_by, "created_by": row.get("created_by"), "updated_by": row.get("updated_by"),
        "created_at": iso(row.get("created_at")), "updated_at": iso(row.get("updated_at")),
    }


def _used_by() -> dict[int, list[dict[str, str]]]:
    return TransformFunctionRepository(get_db()).prior_users()


def list_priors(query: dict[str, Any]) -> dict[str, Any]:
    p, size = paging(query.get("page"), query.get("page_size"), DEFAULT_PAGE_SIZE)
    filters = _filters(query)
    rows, total = _repo().search((query.get("q") or "").strip() or None, filters, size, (p - 1) * size)
    users = _used_by()
    return page_result([prior_view(r, users.get(r["id"], [])) for r in rows], total, p, size)


def _filters(query: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, allowed in (("status", STATUSES), ("source", SOURCES), ("scope", SCOPES)):
        value = query.get(key) or None
        if value is not None and value not in allowed:
            raise invalid(f"Giá trị lọc {key} không hợp lệ.")
        out[key] = value
    category = query.get("category_id")
    try:
        out["category_id"] = int(category) if category not in (None, "") else None
    except (TypeError, ValueError):
        raise invalid("category_id phải là số nguyên.") from None
    return out


def _found(prior_id: int) -> dict[str, Any]:
    row = _repo().find(prior_id)
    if row is None:
        raise not_found("prior")
    return row


def get_prior(prior_id: int) -> dict[str, Any]:
    return {"prior": prior_view(_found(prior_id), _used_by().get(prior_id, []))}


def _choice(body: dict[str, Any], key: str, allowed: tuple[str, ...], label: str) -> str:
    if body.get(key) not in allowed:
        raise invalid(f"{label} không hợp lệ. Chọn một trong: {', '.join(allowed)}.")
    return body[key]


def _category_id(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) and not (isinstance(value, str) and value.isdigit()):
        raise invalid("Phân loại không hợp lệ.")
    category_id = int(value)
    if PriorCategoryRepository(get_db()).find(category_id) is None:
        raise invalid("Phân loại không hợp lệ.")
    return category_id


def validate_fields(body: dict[str, Any]) -> dict[str, Any]:
    try:
        params = distributions.validate(body.get("distribution"), body.get("params"))
    except distributions.DistributionError as exc:
        raise invalid(str(exc)) from None
    scope = _choice(body, "scope", SCOPES, "Phạm vi")
    industry = text(body, "industry", "Ngành", 120, required=scope in ("industry", "industry_channel"))
    channel = text(body, "channel", "Kênh", 120, required=scope in ("channel", "industry_channel"))
    return {
        "name": text(body, "name", "Tên prior", 200), "category_id": _category_id(body.get("category_id")),
        "target": text(body, "target", "Tham số áp dụng (target)", 100), "distribution": body["distribution"], "params": params,
        "scope": scope, "industry": industry if scope in ("industry", "industry_channel") else None,
        "channel": channel if scope in ("channel", "industry_channel") else None,
        "source": _choice(body, "source", SOURCES, "Nguồn"), "status": _choice(body, "status", STATUSES, "Trạng thái"),
        "description": text(body, "description", "Mô tả", 2000, required=False),
    }


def _stored(row: dict[str, Any]) -> dict[str, Any]:
    return {"code": row["code"], **{k: row.get(k) for k in STORED_FIELDS}}


def create_prior(actor_id: int, body: dict[str, Any]) -> dict[str, Any]:
    new_code = code(body, "Mã prior")
    fields = validate_fields(body)
    try:
        prior_id = _repo().create(new_code, fields, actor_id)
    except DuplicateError:
        raise conflict(f"Mã prior “{new_code}” đã tồn tại.") from None
    audit(actor_id, "create", ENTITY, prior_id, None, {"code": new_code, **fields})
    return get_prior(prior_id)


def _check_still_fits(prior_id: int, distribution: str) -> None:
    for fn in TransformFunctionRepository(get_db()).list_all():
        for p in fn["params"]:
            if p.get("prior_id") != prior_id or not registry.has(fn["kind"], fn["code"]):
                continue
            spec = next((x for x in registry.get(fn["kind"], fn["code"]).params if x.name == p["name"]), None)
            if spec is not None and not distributions.fits_domain(distribution, spec.domain):
                raise invalid(f"Prior đang gán cho tham số {p['name']} của hàm {fn['code']}; phân phối {distribution} không phù hợp.")


def update_prior(actor_id: int, prior_id: int, body: dict[str, Any]) -> dict[str, Any]:
    before = _stored(_found(prior_id))
    fields = validate_fields(body)
    _check_still_fits(prior_id, fields["distribution"])
    _repo().update(prior_id, fields, actor_id)
    audit(actor_id, "update", ENTITY, prior_id, before, {"code": before["code"], **fields})
    return get_prior(prior_id)


def delete_prior(actor_id: int, prior_id: int) -> None:
    before = _stored(_found(prior_id))
    users = _used_by().get(prior_id, [])
    if users:
        names = ", ".join(u["code"] for u in users)
        raise conflict(f"Prior đang được hàm {names} dùng. Hãy chuyển sang lưu trữ (archived) thay vì xóa.")
    _repo().delete(prior_id)
    audit(actor_id, "delete", ENTITY, prior_id, before, None)


def preview(body: dict[str, Any]) -> dict[str, Any]:
    try:
        return distributions.preview(body.get("distribution"), body.get("params"))
    except distributions.DistributionError as exc:
        raise invalid(str(exc)) from None
