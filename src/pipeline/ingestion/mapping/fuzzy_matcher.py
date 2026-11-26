# fuzzy_matcher.py

from rapidfuzz import fuzz
from .signature import normalize_column_name


def match_column(
    column: str,
    aliases: dict[str, list[str]],
    threshold: float = 0.90,
) -> tuple[str, float] | None:
    col_norm = normalize_column_name(column)
    if not col_norm:
        return None
    
    best_field = None
    best_score = 0.0
    
    for field, alias_list in aliases.items():
        for alias in alias_list:
            alias_norm = normalize_column_name(alias)
            if not alias_norm:
                continue
            
            # Dùng ratio — chặt hơn token_set_ratio
            score = fuzz.ratio(col_norm, alias_norm) / 100.0
            
            if score > best_score:
                best_score = score
                best_field = field
    
    if best_field and best_score >= threshold:
        return best_field, best_score
    return None


def rank_fields(
    column: str,
    aliases: dict[str, list[str]],
) -> list[tuple[str, float]]:
    """Trả về (field, điểm) của mỗi trường, sắp xếp giảm dần theo điểm.

    Điểm của một trường là điểm alias khớp nhất với tên cột. Dùng để
    quyết định auto-map, vùng nghi ngờ hoặc không khớp (xem simple_mapper).
    """
    col_norm = normalize_column_name(column)
    if not col_norm:
        return []

    ranked: list[tuple[str, float]] = []
    for field, alias_list in aliases.items():
        best = 0.0
        for alias in alias_list:
            alias_norm = normalize_column_name(alias)
            if alias_norm:
                best = max(best, fuzz.ratio(col_norm, alias_norm) / 100.0)
        ranked.append((field, best))

    ranked.sort(key=lambda x: x[1], reverse=True)
    return ranked