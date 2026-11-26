from __future__ import annotations

from typing import Any

from src.database import DuplicateError, SamplerProfileRepository, get_db
from src.services.admin.common import audit, code, conflict, invalid, not_found, text

ENTITY = "sampler_profile"
LIMITS = {"chains": (1, 8), "warmup": (50, 10000), "draws": (50, 10000)}
TARGET_ACCEPT = (0.5, 0.999)
CORES = (1, 64)
COMPILE_MODES = (None, "NUMBA")


def _repo() -> SamplerProfileRepository:
    return SamplerProfileRepository(get_db())


def profile_view(row: dict[str, Any]) -> dict[str, Any]:
    cores = row["cores"]
    return {
        "id": row["id"], "code": row["code"], "name": row["name"], "chains": int(row["chains"]), "warmup": int(row["warmup"]),
        "draws": int(row["draws"]), "target_accept": float(row["target_accept"]),
        "cores": cores if cores == "auto" else int(cores), "compile_mode": row.get("compile_mode"), "is_default": row["is_default"],
    }


def list_profiles() -> list[dict[str, Any]]:
    return [profile_view(r) for r in _repo().list_all()]


def _int_in(body: dict[str, Any], key: str, low: int, high: int) -> int:
    value = body.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise invalid(f"{key} phải là số nguyên từ {low} đến {high}.")
    return value


def _cores(value: Any) -> str:
    if value == "auto":
        return "auto"
    if isinstance(value, bool) or not isinstance(value, int) or not CORES[0] <= value <= CORES[1]:
        raise invalid(f"cores phải là \"auto\" hoặc số nguyên từ {CORES[0]} đến {CORES[1]}.")
    return str(value)


def validate_profile(body: dict[str, Any]) -> dict[str, Any]:
    target = body.get("target_accept")
    if isinstance(target, bool) or not isinstance(target, (int, float)) or not TARGET_ACCEPT[0] <= target <= TARGET_ACCEPT[1]:
        raise invalid("target_accept phải từ 0,5 đến 0,999.")
    if body.get("compile_mode") not in COMPILE_MODES:
        raise invalid("compile_mode phải để trống (null) hoặc là NUMBA.")
    is_default = body.get("is_default", False)
    if not isinstance(is_default, bool):
        raise invalid("is_default phải là true hoặc false.")
    return {
        "name": text(body, "name", "Tên bộ cấu hình", 120),
        **{k: _int_in(body, k, low, high) for k, (low, high) in LIMITS.items()},
        "target_accept": round(float(target), 3), "cores": _cores(body.get("cores")),
        "compile_mode": body.get("compile_mode"), "is_default": is_default,
    }


def _found(profile_id: int) -> dict[str, Any]:
    row = _repo().find(profile_id)
    if row is None:
        raise not_found("bộ cấu hình lấy mẫu")
    return profile_view(row)


def create_profile(actor_id: int, body: dict[str, Any]) -> dict[str, Any]:
    new_code = code(body, "Mã bộ cấu hình")
    fields = validate_profile(body)
    try:
        profile_id = _repo().save(None, new_code, fields)
    except DuplicateError:
        raise conflict(f"Mã “{new_code}” đã tồn tại.") from None
    profile = _found(profile_id)
    audit(actor_id, "create", ENTITY, profile_id, None, profile)
    return {"profile": profile}


def update_profile(actor_id: int, profile_id: int, body: dict[str, Any]) -> dict[str, Any]:
    before = _found(profile_id)
    fields = validate_profile(body)
    if before["is_default"] and not fields["is_default"]:
        raise conflict("Phải luôn có một bộ mặc định. Hãy đặt bộ khác làm mặc định.")
    _repo().save(profile_id, None, fields)
    profile = _found(profile_id)
    audit(actor_id, "update", ENTITY, profile_id, before, profile)
    return {"profile": profile}


def delete_profile(actor_id: int, profile_id: int) -> None:
    before = _found(profile_id)
    if before["is_default"]:
        raise conflict("Không thể xóa bộ cấu hình mặc định.")
    _repo().delete(profile_id)
    audit(actor_id, "delete", ENTITY, profile_id, before, None)
