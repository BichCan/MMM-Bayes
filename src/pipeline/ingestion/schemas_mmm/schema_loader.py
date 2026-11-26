"""Module load và validate schema cho MMM pipeline."""

from pathlib import Path
from typing import Any, Optional
import yaml


class SchemaLoader:
    """Load và quản lý schema từ file YAML."""

    def __init__(self, schema_path: str | Path):
        self.schema_path = Path(schema_path)
        if not self.schema_path.exists():
            raise FileNotFoundError(f"Schema not found: {schema_path}")
        self.schema = self._load()

    def _load(self) -> dict:
        """Load schema từ YAML."""
        with open(self.schema_path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f)

    def get_field(self, field_name: str) -> Optional[dict]:
        """Lấy thông tin của một trường."""
        info = self.schema.get("fields", {}).get(field_name)
        return info if info else None

    def get_required_fields(self) -> list[str]:
        """Lấy danh sách trường bắt buộc."""
        return [
            name for name, info in self.schema.get("fields", {}).items()
            if info and info.get("required", False)
        ]

    def get_required_after_metadata(self) -> list[str]:
        """Trường bắt buộc SAU KHI inject metadata từ DB.

        Dùng cho validation phase='full'. Các trường này có source='database'
        và phải xuất hiện trong DataFrame sau bước metadata injection.

        Returns:
            Danh sách tên field cần có mặt sau metadata injection.
        """
        return [
            name for name, info in self.schema.get("fields", {}).items()
            if info and info.get("required_after_metadata", False)
        ]

    def get_optional_fields(self) -> list[str]:
        """Lấy danh sách trường tùy chọn."""
        return [
            name for name, info in self.schema.get("fields", {}).items()
            if info and not info.get("required", False)
        ]

    def get_all_fields(self) -> list[str]:
        """Lấy tất cả trường (chỉ những field có định nghĩa hợp lệ)."""
        return [
            name for name, info in self.schema.get("fields", {}).items()
            if info
        ]

    def get_aliases(self) -> dict[str, list[str]]:
        """Lấy mapping aliases cho fuzzy matching."""
        aliases = {}
        for name, info in self.schema.get("fields", {}).items():
            if info:
                aliases[name] = info.get("aliases", [])
        return aliases

    def get_field_type(self, field_name: str) -> Optional[str]:
        """Lấy kiểu dữ liệu của trường."""
        info = self.get_field(field_name)
        return info.get("type") if info else None

    def get_validation_rules(self) -> list[dict]:
        """Lấy tất cả validation rules."""
        return self.schema.get("validation_rules", [])

    def get_derived_fields(self) -> dict[str, dict]:
        """Lấy tất cả derived fields."""
        return self.schema.get("derived_fields", {})
