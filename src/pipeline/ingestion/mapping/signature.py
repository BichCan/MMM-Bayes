import hashlib
import re
from typing import Optional
from unidecode import unidecode

def normalize_column_name (column: str) -> str:
    if not column:
        return ""
    text = unidecode(str(column).lower())

    text = re.sub(r"[^a-z0-9]", "",text)
    return text

def compute_signature(columns: list[str]) -> str:
    if not columns:
        return ""
    
    normalized = sorted([normalize_column_name(c) for c in columns])
    joined = "|".join(normalized)
    
    return hashlib.md5(joined.encode("utf-8")).hexdigest()

def jaccard_similarity(set_a: set, set_b: set) -> float:
    if not set_a and not set_b:
        return 1.0
    if not set_a or not set_b:
        return 0.0
    
    intersection = len(set_a & set_b)
    union = len(set_a | set_b)
    
    return intersection / union if union > 0 else 0.0

def compare_signatures(
    columns_a: list[str],
    columns_b: list[str]
) -> float:
    set_a = {normalize_column_name(c) for c in columns_a}
    set_b = {normalize_column_name(c) for c in columns_b}
    
    return jaccard_similarity(set_a, set_b)

def find_best_signature_match(
    target_columns: list[str],
    candidates: list[dict],
    column_key: str = "columns_signature"
) -> tuple[Optional[dict], float]:
    if not candidates:
        return None, 0.0
    
    best_candidate = None
    best_score = 0.0
    
    for candidate in candidates:
        candidate_cols = candidate.get(column_key, [])
        score = compare_signatures(target_columns, candidate_cols)
        
        if score > best_score:
            best_score = score
            best_candidate = candidate
    
    return best_candidate, best_score

