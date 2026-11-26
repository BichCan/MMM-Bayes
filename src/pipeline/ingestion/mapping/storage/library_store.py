"""Đọc mapping library từ filesystem."""

from pathlib import Path
from typing import Optional

import yaml


DEFAULT_LIBRARY_PATH = "configs/mapping_library"


class LibraryStore:
    """Quản lý mapping library với cache."""
    
    def __init__(self, library_path: str | Path = DEFAULT_LIBRARY_PATH):
        self.library_path = Path(library_path)
        self._cache: Optional[list[dict]] = None
    
    def load_all(self, force_reload: bool = False) -> list[dict]:
        if self._cache is not None and not force_reload:
            return self._cache
        
        if not self.library_path.exists():
            self._cache = []
            return []
        
        templates = []
        for yaml_file in self.library_path.glob("*.yaml"):
            try:
                template = self._load_file(yaml_file)
                if template:
                    templates.append(template)
            except Exception as e:
                print(f"Cảnh báo: {yaml_file}: {e}")
        
        self._cache = templates
        return templates
    
    def _load_file(self, path: Path) -> Optional[dict]:
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        if not isinstance(data, dict):
            return None
        data["_file_path"] = str(path)
        data.setdefault("source", path.stem)
        return data
    
    def get_by_source(self, source: str) -> Optional[dict]:
        for t in self.load_all():
            if t.get("source") == source:
                return t
        return None
    
    def get_by_name(self, name: str) -> Optional[dict]:
        for t in self.load_all():
            if t.get("name") == name:
                return t
        return None
    
    def list_sources(self) -> list[str]:
        return [t.get("source", "") for t in self.load_all()]


def load_mapping_library(path: str | Path = DEFAULT_LIBRARY_PATH) -> list[dict]:
    store = LibraryStore(path)
    return store.load_all()