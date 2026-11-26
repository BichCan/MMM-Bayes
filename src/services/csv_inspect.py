from __future__ import annotations

import csv
import re
import warnings
from pathlib import Path
from typing import Any

import pandas as pd
from pandas.api.types import is_numeric_dtype

from src.pipeline.ingestion.readers.utils import clean_column_names, detect_encoding

MAX_BYTES = 50 * 1024 * 1024
DELIMITERS = [",", ";", "\t", "|"]
DATE_NAME = re.compile(r"(date|day|ngay|time)", re.I)
DATE_VALUE = re.compile(r"^\s*\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}")
ISO_VALUE = re.compile(r"^\s*\d{4}-\d{2}-\d{2}")


class CsvReadError(Exception):
    pass


def sniff(path: Path) -> tuple[str, str]:
    with open(path, "rb") as f:
        head = f.read(100_000)
    if not head.strip():
        raise CsvReadError("Tệp rỗng.")
    candidates: list[str] = []
    for enc in (detect_encoding(path), "utf-8-sig", "utf-8", "latin-1"):
        if enc and enc.lower() not in {c.lower() for c in candidates}:
            candidates.append(enc)
    for enc in candidates:
        try:
            text = head.decode(enc)
        except UnicodeDecodeError as exc:
            if exc.start >= len(head) - 4:
                text = head[: exc.start].decode(enc)
            else:
                continue
        first_lines = "\n".join(text.splitlines()[:5])
        try:
            sep = csv.Sniffer().sniff(first_lines, delimiters="".join(DELIMITERS)).delimiter
        except csv.Error:
            sep = max(DELIMITERS, key=first_lines.count)
        return ("utf-8" if enc.lower() in {"ascii", "utf-8-sig"} else enc.lower()), sep
    raise CsvReadError("Không nhận diện được bảng mã của tệp (đã thử UTF-8 và Latin-1).")


def read_frame(path: Path, encoding: str, sep: str, nrows: int | None = None) -> pd.DataFrame:
    try:
        df = pd.read_csv(path, encoding="utf-8-sig" if encoding == "utf-8" else encoding, sep=sep, nrows=nrows, low_memory=False)
    except UnicodeDecodeError as exc:
        raise CsvReadError(f"Tệp không phải mã hoá {encoding.upper()} (byte {exc.start}).") from exc
    except pd.errors.EmptyDataError as exc:
        raise CsvReadError("Tệp không có dữ liệu.") from exc
    except pd.errors.ParserError as exc:
        raise CsvReadError(f"Tệp CSV bị lỗi định dạng: {exc}") from exc
    df = clean_column_names(df)
    if df.shape[1] < 2:
        raise CsvReadError("Tệp chỉ có một cột; kiểm tra lại dấu phân cách.")
    if df.empty:
        raise CsvReadError("Tệp có tiêu đề nhưng không có hàng dữ liệu.")
    return df


def to_dates(series: pd.Series) -> pd.Series:
    text = series.dropna().astype(str)
    iso = bool(len(text)) and text.str.match(ISO_VALUE).mean() > 0.9
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return pd.to_datetime(series, errors="coerce", dayfirst=not iso)


def kind_of(series: pd.Series, name: str) -> str:
    non_null = series.dropna()
    if non_null.empty:
        return "text"
    if is_numeric_dtype(series):
        return "number"
    sample = non_null.astype(str).head(200)
    if sample.str.match(DATE_VALUE).mean() >= 0.9 or (DATE_NAME.search(name) and sample.str.len().max() <= 32):
        if to_dates(non_null).notna().mean() >= 0.95:
            return "date"
    return "text"


def _text(value: Any) -> str:
    return str(value)[:60]


def profile(df: pd.DataFrame) -> list[dict[str, Any]]:
    out = []
    for name in df.columns:
        s = df[name]
        kind = kind_of(s, name)
        non_null = s.dropna()
        n_missing = int(s.isna().sum())
        col: dict[str, Any] = {
            "name": name,
            "dtype": kind,
            "sample": _text(non_null.iloc[0]) if len(non_null) else "—",
            "n_missing": n_missing,
            "pct_missing": round(n_missing / len(df) * 100, 2) if len(df) else 0,
            "n_unique": int(non_null.nunique()),
            "min": None,
            "max": None,
            "mean": None,
            "std": None,
        }
        if kind == "date":
            d = to_dates(s).dropna()
            if len(d):
                col["min"], col["max"] = d.min().date().isoformat(), d.max().date().isoformat()
        elif kind == "number":
            col["min"], col["max"] = _text(non_null.min()), _text(non_null.max())
            col["mean"] = float(non_null.mean())
            col["std"] = float(non_null.std()) if len(non_null) > 1 else None
        out.append(col)
    return out


REVENUE_HINTS = ("revenue", "doanh_thu", "doanhthu", "sales", "original_price", "gross")
DISCOUNT_HINTS = ("discount", "giam_gia", "giamgia")
SPEND_HINTS = ("spend", "cost", "chi_tieu", "chitieu")
NOT_OWN_SPEND = ("competitor", "doi_thu", "doithu")


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def channel_label(column: str) -> str:
    base = re.sub(r"_(spend|cost)$", "", _norm(column))
    return " ".join(w.capitalize() for w in base.split("_")) or column


def suggest_mapping(columns: list[dict[str, Any]]) -> dict[str, Any]:
    dates = [c for c in columns if c["dtype"] == "date"]
    date = next((c for c in dates if DATE_NAME.search(c["name"])), dates[0] if dates else None)
    numbers = [c for c in columns if c["dtype"] == "number"]

    def pick(hints: tuple[str, ...], pool: list[dict[str, Any]]) -> dict[str, Any] | None:
        for hint in hints:
            for c in pool:
                if hint in _norm(c["name"]):
                    return c
        return None

    discount = pick(DISCOUNT_HINTS, numbers)
    pool = [c for c in numbers if c is not discount]
    spend = [
        c for c in pool
        if any(h in _norm(c["name"]) for h in SPEND_HINTS) and not any(h in _norm(c["name"]) for h in NOT_OWN_SPEND)
    ]
    revenue = pick(REVENUE_HINTS, [c for c in pool if c not in spend])
    return {
        "date": date["name"] if date else None,
        "revenue": revenue["name"] if revenue else None,
        "discount": discount["name"] if discount else None,
        "channels": [
            {"id": f"ch{i + 1}", "name": channel_label(c["name"]), "column": c["name"]}
            for i, c in enumerate(c for c in spend if c is not revenue)
        ],
        "saved_at": None,
    }
