"""Điều phối 4 tầng mapping resolution."""

from dataclasses import dataclass, field

from .layer1_user_template import match_user_template
from .layer2_library import match_library
from .layer3_auto_detect import auto_detect_mapping


DEFAULT_THRESHOLDS = {
    "user_template": 0.95,
    "library": 0.90,
    "auto_detect": 0.85,
}


@dataclass
class MappingResolution:
    mapping: dict = field(default_factory=dict)
    source: str = "manual"
    confidence: float = 0.0
    is_complete: bool = False
    details: dict = field(default_factory=dict)
    
    def to_dict(self) -> dict:
        return {
            "mapping": self.mapping, "source": self.source,
            "confidence": self.confidence,
            "is_complete": self.is_complete, "details": self.details,
        }


class MappingResolver:
    """Điều phối 4 tầng theo thứ tự ưu tiên."""
    
    def __init__(
        self,
        user_id: str,
        thresholds: dict = None,
        alias_path: str = None,
    ):
        self.user_id = user_id
        self.thresholds = {**DEFAULT_THRESHOLDS, **(thresholds or {})}
        self.alias_path = alias_path
    
    def resolve(self, df_columns: list[str]) -> MappingResolution:
        # Tầng 1
        r = self._try_layer1(df_columns)
        if r: return r
        
        # Tầng 2
        r = self._try_layer2(df_columns)
        if r: return r
        
        # Tầng 3
        r = self._try_layer3(df_columns)
        if r and r.is_complete: return r
        
        # Tầng 4
        return self._build_manual_result(df_columns, r)
    
    def _try_layer1(self, df_columns):
        match = match_user_template(
            df_columns, self.user_id,
            threshold=self.thresholds["user_template"],
        )
        if not match: return None
        return MappingResolution(
            mapping=match["mapping"], source="user_template",
            confidence=match["confidence"], is_complete=True,
            details={
                "template_id": match.get("template_id"),
                "template_name": match.get("template_name"),
                "match_type": match.get("match_type"),
            },
        )
    
    def _try_layer2(self, df_columns):
        match = match_library(df_columns, threshold=self.thresholds["library"])
        if not match: return None
        return MappingResolution(
            mapping=match["mapping"], source="library",
            confidence=match["confidence"], is_complete=True,
            details={
                "library_source": match.get("source"),
                "library_name": match.get("name"),
            },
        )
    
    def _try_layer3(self, df_columns):
        result = auto_detect_mapping(
            df_columns, threshold=self.thresholds["auto_detect"],
            alias_path=self.alias_path,
        )
        if not result: return None
        return MappingResolution(
            mapping=result["mapping"], source="auto_detect",
            confidence=result["confidence"],
            is_complete=result["is_complete"],
            details={
                "missing_required": result.get("missing_required", []),
                "per_column_scores": result.get("per_column_scores", {}),
            },
        )
    
    def _build_manual_result(self, df_columns, partial):
        return MappingResolution(
            mapping=partial.mapping if partial else {},
            source="manual",
            confidence=partial.confidence if partial else 0.0,
            is_complete=False,
            details={
                "suggested_mapping": partial.mapping if partial else {},
                "missing_required": partial.details.get("missing_required", [])
                    if partial else ["date", "all_purchases"],
                "csv_columns": df_columns,
            },
        )