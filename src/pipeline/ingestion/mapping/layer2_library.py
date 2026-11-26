"""Tầng 2 — Mapping library matching."""

from typing import Optional

from .signature import normalize_column_name
from .storage.library_store import load_mapping_library


DEFAULT_THRESHOLD = 0.90


def match_library(
    df_columns: list[str],
    threshold: float = DEFAULT_THRESHOLD,
) -> Optional[dict]:
    """Tìm template từ library khớp với file."""
    library = load_mapping_library()
    if not library:
        return None
    
    current_norm = {normalize_column_name(c) for c in df_columns}
    best_template = None
    best_score = 0.0
    
    for template in library:
        sig_cols = template.get("signature_columns", [])
        if not sig_cols:
            continue
        sig_norm = {normalize_column_name(c) for c in sig_cols}
        if not sig_norm:
            continue
        matched = current_norm & sig_norm
        score = len(matched) / len(sig_norm)
        if score > best_score:
            best_score = score
            best_template = template
    
    if best_score >= threshold and best_template:
        mapping = _resolve_mapping(df_columns, best_template.get("mapping", {}))
        return {
            "mapping": mapping,
            "source": best_template.get("source"),
            "name": best_template.get("name"),
            "confidence": best_score,
        }
    return None


def _resolve_mapping(df_columns: list[str], library_mapping: dict) -> dict:
    """Chuyển library mapping (có alias) sang mapping thực tế."""
    result = {}
    cols_norm = {normalize_column_name(c): c for c in df_columns}
    
    for field, aliases in library_mapping.items():
        if isinstance(aliases, str):
            aliases = [aliases]
        for alias in aliases:
            alias_norm = normalize_column_name(alias)
            if alias_norm in cols_norm:
                result[cols_norm[alias_norm]] = field
                break
    return result