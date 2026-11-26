"""Tầng 3 — Auto-detection qua fuzzy matching."""

import logging
from typing import Optional

from .alias_registry import load_aliases
from .fuzzy_matcher import FuzzyMatcher

logger = logging.getLogger(__name__)

DEFAULT_THRESHOLD = 0.85
REQUIRED_FIELDS = {"date", "all_purchases"}


def auto_detect_mapping(
    df_columns: list[str],
    threshold: float = DEFAULT_THRESHOLD,
    alias_path: Optional[str] = None,
) -> Optional[dict]:
    """Tự động phát hiện mapping cho file."""
    aliases = load_aliases(alias_path)
    matcher = FuzzyMatcher(default_threshold=threshold)
    
    mapping = {}
    scores = {}
    details = {}
    assigned_targets = set()
    
    for col in df_columns:
        result = matcher.match_column(col, aliases.get_all_aliases(), threshold)
        if result:
            if result.field in assigned_targets:
                logger.warning(
                    "Conflict: Column '%s' also matched '%s', but was marked as unmapped "
                    "because another column already claimed it. User must resolve.",
                    col,
                    result.field,
                )
            else:
                mapping[col] = result.field
                scores[col] = result.score
                details[col] = {
                    "field": result.field, "alias": result.alias,
                    "score": result.score, "algorithm": result.algorithm,
                }
                assigned_targets.add(result.field)
    
    if not mapping:
        return None
    
    mapped_fields = set(mapping.values())
    missing_required = REQUIRED_FIELDS - mapped_fields
    
    return {
        "mapping": mapping,
        "confidence": _avg_score(scores),
        "is_complete": len(missing_required) == 0,
        "missing_required": list(missing_required),
        "per_column_scores": scores,
        "details": details,
    }


def _avg_score(scores: dict) -> float:
    if not scores:
        return 0.0
    return sum(scores.values()) / len(scores)