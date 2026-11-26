"""Interface và implementation cho user template store."""

import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

import yaml


@dataclass
class TemplateRecord:
    id: str
    user_id: str
    template_name: str
    columns_signature: list[str]
    signature_hash: str
    mapping: dict
    source: str = "manual"
    usage_count: int = 0
    created_at: str = ""
    last_used_at: str = ""
    
    def to_dict(self) -> dict:
        return {
            "id": self.id, "user_id": self.user_id,
            "template_name": self.template_name,
            "columns_signature": self.columns_signature,
            "signature_hash": self.signature_hash,
            "mapping": self.mapping, "source": self.source,
            "usage_count": self.usage_count,
            "created_at": self.created_at,
            "last_used_at": self.last_used_at,
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> "TemplateRecord":
        return cls(
            id=data["id"], user_id=data["user_id"],
            template_name=data["template_name"],
            columns_signature=data["columns_signature"],
            signature_hash=data["signature_hash"],
            mapping=data["mapping"],
            source=data.get("source", "manual"),
            usage_count=data.get("usage_count", 0),
            created_at=data.get("created_at", ""),
            last_used_at=data.get("last_used_at", ""),
        )


class UserTemplateStore(ABC):
    @abstractmethod
    def get_by_user(self, user_id: str) -> list[TemplateRecord]: pass
    
    @abstractmethod
    def get_by_signature(self, user_id: str, h: str) -> Optional[TemplateRecord]: pass
    
    @abstractmethod
    def get_by_id(self, user_id: str, tid: str) -> Optional[TemplateRecord]: pass
    
    @abstractmethod
    def save(self, user_id, template_name, columns_signature,
             signature_hash, mapping, source="manual") -> TemplateRecord: pass
    
    @abstractmethod
    def update_usage(self, user_id: str, tid: str) -> None: pass
    
    @abstractmethod
    def delete(self, user_id: str, tid: str) -> bool: pass


class FilesystemUserTemplateStore(UserTemplateStore):
    def __init__(self, user_id: str, base_path: str = "data/user_templates"):
        self.user_id = user_id
        self.user_dir = Path(base_path) / str(user_id)
        self.user_dir.mkdir(parents=True, exist_ok=True)
    
    def get_by_user(self, user_id: str) -> list[TemplateRecord]:
        records = []
        for yaml_file in self.user_dir.glob("*.yaml"):
            try:
                with open(yaml_file, "r", encoding="utf-8") as f:
                    data = yaml.safe_load(f)
                if isinstance(data, dict):
                    records.append(TemplateRecord.from_dict(data))
            except Exception as e:
                print(f"Cảnh báo: {yaml_file}: {e}")
        records.sort(key=lambda r: r.last_used_at or "", reverse=True)
        return records
    
    def get_by_signature(self, user_id, h):
        for r in self.get_by_user(user_id):
            if r.signature_hash == h:
                return r
        return None
    
    def get_by_id(self, user_id, tid):
        file_path = self.user_dir / f"template_{tid}.yaml"
        if not file_path.exists():
            return None
        with open(file_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        return TemplateRecord.from_dict(data) if data else None
    
    def save(self, user_id, template_name, columns_signature,
             signature_hash, mapping, source="manual"):
        tid = str(uuid.uuid4())[:8]
        now = datetime.utcnow().isoformat()
        record = TemplateRecord(
            id=tid, user_id=user_id, template_name=template_name,
            columns_signature=columns_signature,
            signature_hash=signature_hash, mapping=mapping,
            source=source, usage_count=0,
            created_at=now, last_used_at=now,
        )
        file_path = self.user_dir / f"template_{tid}.yaml"
        with open(file_path, "w", encoding="utf-8") as f:
            yaml.dump(record.to_dict(), f, allow_unicode=True, sort_keys=False)
        return record
    
    def update_usage(self, user_id, tid):
        record = self.get_by_id(user_id, tid)
        if not record:
            return
        record.usage_count += 1
        record.last_used_at = datetime.utcnow().isoformat()
        file_path = self.user_dir / f"template_{tid}.yaml"
        with open(file_path, "w", encoding="utf-8") as f:
            yaml.dump(record.to_dict(), f, allow_unicode=True)
    
    def delete(self, user_id, tid):
        file_path = self.user_dir / f"template_{tid}.yaml"
        if file_path.exists():
            file_path.unlink()
            return True
        return False


# ============================================================
# Factory
# ============================================================

_BACKEND = "filesystem"
_CONFIG: dict = {}


def configure(backend: str, **kwargs) -> None:
    global _BACKEND, _CONFIG
    _BACKEND = backend
    _CONFIG = kwargs


def get_user_template_store(user_id: str) -> UserTemplateStore:
    if _BACKEND == "filesystem":
        return FilesystemUserTemplateStore(
            user_id=user_id,
            base_path=_CONFIG.get("base_path", "data/user_templates"),
        )
    raise ValueError(f"Backend không hỗ trợ: {_BACKEND}")