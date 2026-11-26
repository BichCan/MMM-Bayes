from __future__ import annotations

from typing import Any

from src.api.errors import ApiError
from src.database import DuplicateError, PriorRepository, TransformFunctionRepository, get_db
from src.pipeline.modeling import distributions, registry
from src.services.admin.common import audit, conflict, invalid, not_found, text

ENTITY = "transform"


def _repo() -> TransformFunctionRepository:
    return TransformFunctionRepository(get_db())


def _prior_ref(prior: dict[str, Any] | None) -> dict[str, Any] | None:
    if prior is None:
        return None
    return {k: prior[k] for k in ("id", "code", "name", "distribution", "params")}


def transform_view(row: dict[str, Any], priors: dict[int, dict[str, Any]], usage: dict[tuple[str, str], int]) -> dict[str, Any]:
    return {
        "id": row["id"], "kind": row["kind"], "code": row["code"], "name": row["name"], "formula": row.get("formula"),
        "description": row.get("description"),
        "params": [{"name": p["name"], "label": p.get("label") or p["name"], "prior": _prior_ref(priors.get(p.get("prior_id")))} for p in row["params"]],
        "is_enabled": row["is_enabled"], "is_default": row["is_default"], "sort_order": row["sort_order"],
        "in_engine": registry.has(row["kind"], row["code"]), "usage_count": usage.get((row["kind"], row["code"]), 0),
    }


def available_in_engine(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    listed = {(r["kind"], r["code"]) for r in rows}
    return [f for f in registry.listing() if (f["kind"], f["code"]) not in listed]


def _views(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    ids = sorted({p["prior_id"] for r in rows for p in r["params"] if p.get("prior_id") is not None})
    priors, usage = PriorRepository(get_db()).find_many(ids), _repo().usage_counts()
    return [transform_view(r, priors, usage) for r in rows]


def list_transforms() -> dict[str, Any]:
    rows = _repo().list_all()
    return {"items": _views(rows), "available_in_engine": available_in_engine(rows)}


def _found(transform_id: int) -> dict[str, Any]:
    row = _repo().find(transform_id)
    if row is None:
        raise not_found("hàm biến đổi")
    return row


def _view_of(transform_id: int) -> dict[str, Any]:
    return _views([_found(transform_id)])[0]


def _param(kind: str, code: str, item: Any, spec: registry.EngineParam, priors: PriorRepository) -> dict[str, Any]:
    if not isinstance(item, dict):
        raise invalid("Mỗi tham số phải có name, label, prior_id.")
    prior_id = item.get("prior_id")
    if prior_id is not None:
        if isinstance(prior_id, bool) or not isinstance(prior_id, int):
            raise invalid(f"prior_id của tham số {spec.name} phải là số nguyên.")
        prior = priors.find(prior_id)
        if prior is None:
            raise invalid(f"Không tìm thấy prior #{prior_id} cho tham số {spec.name}.")
        if not distributions.fits_domain(prior["distribution"], spec.domain):
            raise invalid(f"Prior {prior['code']} ({prior['distribution']}) không phù hợp miền giá trị của tham số {spec.name} ({kind} {code}).")
    label = item.get("label") if isinstance(item.get("label"), str) and item["label"].strip() else spec.name
    return {"name": spec.name, "label": label.strip()[:120], "prior_id": prior_id}


def validate_params(kind: str, code: str, items: Any) -> list[dict[str, Any]]:
    specs = registry.get(kind, code).params
    if not isinstance(items, list):
        raise invalid("params phải là danh sách.")
    by_name = {i.get("name"): i for i in items if isinstance(i, dict)}
    expected = [s.name for s in specs]
    if sorted(n for n in by_name if n is not None) != sorted(expected) or len(items) != len(expected):
        raise invalid(f"Hàm {code} có đúng các tham số: {', '.join(expected)}.")
    priors = PriorRepository(get_db())
    return [_param(kind, code, by_name[s.name], s, priors) for s in specs]


def create_transform(actor_id: int, body: dict[str, Any]) -> dict[str, Any]:
    kind, code = body.get("kind"), body.get("code")
    if kind not in registry.KINDS:
        raise invalid("kind phải là adstock hoặc saturation.")
    if not isinstance(code, str) or not registry.has(kind, code):
        raise ApiError(f"Hàm “{code}” chưa có trong engine. Hãy code và đăng ký hàm vào registry trước.", 400)
    fn = registry.get(kind, code)
    name = text(body, "name", "Tên hàm", 120)
    formula = text(body, "formula", "Công thức", 500, required=False) or fn.formula
    description = text(body, "description", "Mô tả", 2000, required=False)
    params = validate_params(kind, code, body.get("params"))
    rows = _repo().list_all()
    order = max((r["sort_order"] for r in rows if r["kind"] == kind), default=0) + 1
    try:
        transform_id = _repo().create(kind, code, name, formula, description, params, order)
    except DuplicateError:
        raise conflict("Hàm này đã có trong danh mục.") from None
    view = _view_of(transform_id)
    audit(actor_id, "create", ENTITY, transform_id, None, _snapshot(view))
    return {"transform": view}


def _flag(body: dict[str, Any], key: str) -> bool:
    if not isinstance(body.get(key), bool):
        raise invalid(f"{key} phải là true hoặc false.")
    return body[key]


def _sort_order(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 10000:
        raise invalid("sort_order phải là số nguyên từ 0 đến 10000.")
    return value


def check_switches(current: dict[str, Any], enabled: bool, default: bool, others_enabled: int) -> None:
    if default and not enabled:
        raise conflict("Hàm mặc định phải đang bật.")
    if current["is_default"] and not default:
        raise conflict("Phải luôn có một hàm mặc định. Hãy đặt hàm khác làm mặc định trước.")
    if current["is_enabled"] and not enabled and others_enabled == 0:
        raise conflict("Không thể tắt hàm cuối cùng đang bật của nhóm này.")
    if enabled and not registry.has(current["kind"], current["code"]):
        raise conflict("Hàm không còn trong engine nên không bật được.")


def update_transform(actor_id: int, transform_id: int, body: dict[str, Any]) -> dict[str, Any]:
    row = _found(transform_id)
    if not registry.has(row["kind"], row["code"]):
        raise conflict("Hàm không còn trong engine; chỉ có thể xóa khỏi danh mục.")
    enabled, default = _flag(body, "is_enabled"), _flag(body, "is_default")
    others = sum(1 for r in _repo().list_all() if r["kind"] == row["kind"] and r["id"] != transform_id and r["is_enabled"])
    check_switches(row, enabled, default, others)
    fields = {
        "name": text(body, "name", "Tên hàm", 120), "formula": text(body, "formula", "Công thức", 500, required=False),
        "description": text(body, "description", "Mô tả", 2000, required=False),
        "params": validate_params(row["kind"], row["code"], body.get("params")),
        "is_enabled": enabled, "is_default": default, "sort_order": _sort_order(body.get("sort_order", row["sort_order"])),
    }
    before = _snapshot(_view_of(transform_id))
    _repo().update(transform_id, row["kind"], fields)
    view = _view_of(transform_id)
    audit(actor_id, "update", ENTITY, transform_id, before, _snapshot(view))
    return {"transform": view}


def delete_transform(actor_id: int, transform_id: int) -> None:
    view = _view_of(transform_id)
    if view["is_default"]:
        raise conflict("Không thể xóa hàm đang là mặc định.")
    if view["usage_count"]:
        raise conflict(f"Có {view['usage_count']} dự án đang dùng hàm này. Hãy tắt hàm thay vì xóa.")
    _repo().delete(transform_id)
    audit(actor_id, "delete", ENTITY, transform_id, _snapshot(view), None)


def _snapshot(view: dict[str, Any]) -> dict[str, Any]:
    keep = ("kind", "code", "name", "formula", "description", "is_enabled", "is_default", "sort_order")
    params = [{"name": p["name"], "label": p["label"], "prior_id": (p["prior"] or {}).get("id")} for p in view["params"]]
    return {**{k: view[k] for k in keep}, "params": params}
