"""Mapping tên cột CSV → trường schema MMM bằng fuzzy matching hai tầng.

Quy tắc (không tự sửa dữ liệu, chỉ quyết định cột nào được đổi tên):

- **Tự gán (auto):** điểm ≥ ``auto_threshold`` VÀ cách trường nhì ít nhất
  ``margin``. Chỉ những cột gần như khớp hoàn toàn mới được gán tự động.
- **Vùng nghi ngờ (review):** ``review_threshold`` ≤ điểm < ``auto_threshold``,
  hoặc đủ điểm nhưng biên cách biệt quá nhỏ. Cột KHÔNG được đổi tên; được
  liệt kê kèm ứng viên để người dùng xác nhận.
- **Không khớp:** điểm < ``review_threshold``. Cột giữ nguyên, được báo cáo.

Một trường chỉ nhận một cột: nếu hai cột cùng đòi một trường, cả hai đều
vào vùng nghi ngờ.
"""

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import pandas as pd

import yaml

from .fuzzy_matcher import rank_fields
from ..schemas_mmm.schema_loader import SchemaLoader

logger = logging.getLogger(__name__)

_DEFAULT_SCHEMA_PATH = (
    Path(__file__).parent.parent / "schemas_mmm" / "schema.yaml"
)

AUTO_THRESHOLD = 0.95
REVIEW_THRESHOLD = 0.80
MARGIN = 0.05


@dataclass
class MappingResult:
    """Kết quả mapping chi tiết.

    Attributes:
        df_mapped: DataFrame sau khi đổi tên các cột tự gán.
        mapping: ``{csv_column: schema_field}`` cho các cột tự gán.
        unmapped: Cột không được đổi tên (gồm cả cột nghi ngờ).
        review: ``{csv_column: [(field, score), ...]}`` top-3 ứng viên,
            cho các cột cần người dùng xác nhận.
    """

    df_mapped: pd.DataFrame
    mapping: dict[str, str]
    unmapped: list[str]
    review: dict[str, list[tuple[str, float]]] = field(default_factory=dict)
    excluded: list[str] = field(default_factory=list)


def _load_aliases(
    schema_path: Optional[str | Path] = None,
) -> dict[str, list[str]]:
    """Load aliases từ schema.yaml."""
    loader = SchemaLoader(schema_path or _DEFAULT_SCHEMA_PATH)
    return loader.get_aliases()


def _load_excluded(schema_path: Optional[str | Path] = None) -> list[str]:
    """Danh sách cột raw bị loại có chủ đích (khai báo trong schema.yaml)."""
    with open(schema_path or _DEFAULT_SCHEMA_PATH, encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    return list(data.get("excluded_source_columns") or [])


def map_dataframe_detailed(
    df: pd.DataFrame,
    auto_threshold: float = AUTO_THRESHOLD,
    review_threshold: float = REVIEW_THRESHOLD,
    margin: float = MARGIN,
    aliases: dict[str, list[str]] | None = None,
    schema_path: Optional[str | Path] = None,
) -> MappingResult:
    """Mapping hai tầng; trả về cả cột nghi ngờ để người dùng xác nhận."""
    if aliases is None:
        aliases = _load_aliases(schema_path)

    excluded_set = set(_load_excluded(schema_path))
    excluded = [c for c in df.columns if c in excluded_set]
    df = df.drop(columns=excluded)

    candidates: dict[str, list[tuple[str, float]]] = {
        col: rank_fields(col, aliases) for col in df.columns
    }

    auto: dict[str, str] = {}
    review: dict[str, list[tuple[str, float]]] = {}

    for col, ranked in candidates.items():
        if not ranked:
            continue
        top_field, top_score = ranked[0]
        second_score = ranked[1][1] if len(ranked) > 1 else 0.0

        if top_score < review_threshold:
            continue  # không khớp

        confident = top_score >= auto_threshold and (top_score - second_score) >= margin
        if confident:
            auto[col] = top_field
        else:
            review[col] = [(f, s) for f, s in ranked[:3] if s >= review_threshold]

    # Một trường chỉ được nhận một cột tự gán. Nếu trùng, đưa cả nhóm vào review.
    by_field: dict[str, list[str]] = {}
    for col, fld in auto.items():
        by_field.setdefault(fld, []).append(col)
    for fld, cols in by_field.items():
        if len(cols) > 1:
            for col in cols:
                auto.pop(col)
                review[col] = [(fld, candidates[col][0][1])]

    df_mapped = df.rename(columns=auto)
    unmapped = [c for c in df.columns if c not in auto]

    return MappingResult(
        df_mapped=df_mapped,
        mapping=auto,
        unmapped=unmapped,
        review=review,
        excluded=excluded,
    )


def map_dataframe(
    df: pd.DataFrame,
    threshold: float = AUTO_THRESHOLD,
    aliases: dict[str, list[str]] | None = None,
    schema_path: Optional[str | Path] = None,
) -> tuple[pd.DataFrame, dict, list]:
    """Giữ API cũ: trả về (df_mapped, mapping, unmapped).

    ``threshold`` là ngưỡng tự gán. Cột nghi ngờ nằm trong ``unmapped``.
    """
    result = map_dataframe_detailed(
        df,
        auto_threshold=threshold,
        aliases=aliases,
        schema_path=schema_path,
    )
    return result.df_mapped, result.mapping, result.unmapped
