"""Mapping module — sử dụng aliases từ schema.yaml."""

from pathlib import Path

from .simple_mapper import map_dataframe, map_dataframe_detailed
from .signature import normalize_column_name

# Import SchemaLoader từ schemas_mmm
from ..schemas_mmm.schema_loader import SchemaLoader


# Đường dẫn mặc định đến schema
_DEFAULT_SCHEMA_PATH = (
    Path(__file__).parent.parent / "schemas_mmm" / "input_schema.yaml"
)


def get_all_aliases(schema_path: str | Path | None = None) -> dict[str, list[str]]:
    loader = SchemaLoader(schema_path or _DEFAULT_SCHEMA_PATH)
    return loader.get_aliases()


def get_default_aliases() -> dict[str, list[str]]:
    """Trả về aliases mặc định (tương thích ngược với DEFAULT_ALIASES)."""
    return get_all_aliases()


__all__ = [
    "map_dataframe",
    "map_dataframe_detailed",
    "get_all_aliases",
    "get_default_aliases",
    "normalize_column_name",
]