"""Tầng 1 — User template matching."""

from typing import Optional

from .signature import compute_signature, compare_signatures
from .storage.user_template_store import get_user_template_store


DEFAULT_THRESHOLD = 0.95


def match_user_template(
    df_columns: list[str],
    user_id: str,
    threshold: float = DEFAULT_THRESHOLD,
) -> Optional[dict]:
    """Tìm template đã lưu của user khớp với file hiện tại."""
    store = get_user_template_store(user_id)
    
    # Fast path
    signature_hash = compute_signature(df_columns)
    exact_match = store.get_by_signature(user_id, signature_hash)
    
    if exact_match:
        store.update_usage(user_id, exact_match.id)
        return {
            "mapping": exact_match.mapping,
            "template_id": exact_match.id,
            "template_name": exact_match.template_name,
            "confidence": 1.0,
            "match_type": "exact",
        }
    
    # Fuzzy fallback
    all_templates = store.get_by_user(user_id)
    if not all_templates:
        return None
    
    best_template = None
    best_score = 0.0
    
    for t in all_templates:
        score = compare_signatures(df_columns, t.columns_signature)
        if score > best_score:
            best_score = score
            best_template = t
    
    if best_score >= threshold and best_template:
        store.update_usage(user_id, best_template.id)
        return {
            "mapping": best_template.mapping,
            "template_id": best_template.id,
            "template_name": best_template.template_name,
            "confidence": best_score,
            "match_type": "fuzzy",
        }
    
    return None