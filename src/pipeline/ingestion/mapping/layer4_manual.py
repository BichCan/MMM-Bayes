"""Tầng 4 — Manual mapping fallback."""

from typing import Optional

from ..schemas_mmm.mmm_schema import MMM_SCHEMA, REQUIRED_FIELDS
from .signature import compute_signature
from .storage.user_template_store import get_user_template_store


def prepare_manual_mapping(
    df_columns: list[str],
    suggested_mapping: Optional[dict] = None,
    missing_required: Optional[list[str]] = None,
) -> dict:
    """Chuẩn bị dữ liệu cho UI."""
    return {
        "csv_columns": df_columns,
        "suggested_mapping": suggested_mapping or {},
        "missing_required": missing_required or [],
        "schema_fields": list(MMM_SCHEMA.keys()),
    }


def save_manual_mapping(
    user_id: str,
    df_columns: list[str],
    mapping: dict,
    template_name: str,
    source: str = "manual",
) -> str:
    """Lưu mapping do user chọn thành template."""
    store = get_user_template_store(user_id)
    signature_hash = compute_signature(df_columns)
    record = store.save(
        user_id=user_id, template_name=template_name,
        columns_signature=df_columns,
        signature_hash=signature_hash,
        mapping=mapping, source=source,
    )
    return record.id


def validate_manual_mapping(mapping: dict) -> dict:
    """Kiểm tra mapping hợp lệ."""
    errors, warnings = [], []
    mapped_fields = set(mapping.values())
    required_fields = {
        f for f, spec in MMM_SCHEMA.items()
        if spec.get("required", False)
    }
    
    missing = required_fields - mapped_fields
    if missing:
        errors.append(f"Thiếu trường bắt buộc: {missing}")
    
    valid_fields = set(MMM_SCHEMA.keys())
    invalid = mapped_fields - valid_fields
    if invalid:
        errors.append(f"Trường không có trong schema: {invalid}")
    
    field_counts = {}
    for field in mapping.values():
        field_counts[field] = field_counts.get(field, 0) + 1
    duplicates = [f for f, c in field_counts.items() if c > 1]
    if duplicates:
        warnings.append(f"Trường được map nhiều lần: {duplicates}")
    
    return {
        "is_valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
    }