"""Column rules applied after type casting: drop unwanted columns and fill missing values with 0."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

logger = logging.getLogger(__name__)

DEFAULT_RULES_PATH = Path(__file__).parent / "config" / "column_rules.yaml"


def load_rules(path: str | Path | None = None) -> dict[str, Any]:
    with open(path or DEFAULT_RULES_PATH, "r", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def apply_column_rules(df: pd.DataFrame, rules: dict[str, Any] | None = None) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Return a new frame without the dropped columns and with NA filled by 0, plus a small report."""
    rules = load_rules() if rules is None else rules
    drop_suffixes = tuple(rules.get("drop_suffixes") or ())
    zero_suffixes = tuple(rules.get("fill_zero_suffixes") or ())
    zero_columns = set(rules.get("fill_zero_columns") or ())

    dropped = [c for c in df.columns if drop_suffixes and str(c).lower().endswith(drop_suffixes)]
    out = df.drop(columns=dropped)
    filled: dict[str, int] = {}
    for col in out.columns:
        is_target = col in zero_columns or (zero_suffixes and str(col).lower().endswith(zero_suffixes))
        if not is_target:
            continue
        n_missing = int(out[col].isna().sum())
        if n_missing:
            out[col] = out[col].fillna(0)
            filled[str(col)] = n_missing
    if dropped:
        logger.info("Column rules: dropped %s", dropped)
    if filled:
        logger.info("Column rules: filled with 0 %s", filled)
    return out, {"dropped": dropped, "filled_zero": filled}
