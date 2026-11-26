"""Nạp dữ liệu một công ty cho giai đoạn 1 (docs/model/prior-learning.md, mục 4 và bước 2).

Chỉ đọc file đầu ra ingestion, không sửa dữ liệu. Mọi điều bất thường được ghi vào `info`
để báo cáo, không tự điền hay tự bỏ ngày.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import yaml

HERE = Path(__file__).resolve().parent


def load_config(path: str | Path = HERE / "config.yaml") -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def find_file(folder: Path, company_id: str) -> Path:
    hits = sorted(folder.glob(f"{company_id}.csv")) or sorted(folder.glob(f"*{company_id}*.csv"))
    if len(hits) != 1:
        raise FileNotFoundError(f"{folder}: tìm thấy {len(hits)} file cho {company_id} (cần đúng 1)")
    return hits[0]


def list_companies(cfg: dict, base_dir: Path = HERE) -> list[str]:
    folder = (base_dir / cfg["data"]["train_dir"]).resolve()
    return sorted(p.stem for p in folder.glob("*.csv"))


def load_company(company_id: str, cfg: dict, split: str = "train", channels: list[str] | None = None,
                 base_dir: Path = HERE) -> tuple[pd.DataFrame, dict]:
    """Trả về (df, info). df có cột: date, y, các cột chi tiêu, các biến kiểm soát.

    channels=None: chọn kênh trên chính dữ liệu này (dùng cho train) và bỏ kênh tổng chi = 0 hoặc
    chi không đổi. Với val, truyền danh sách kênh lấy từ train để hai tập dùng cùng kênh.
    """
    dcfg = cfg["data"]
    folder = (base_dir / dcfg[f"{split}_dir"]).resolve()
    raw = pd.read_csv(find_file(folder, company_id), low_memory=False)
    raw.columns = [c.strip().lower() for c in raw.columns]

    id_col, date_col = dcfg["id_col"], dcfg["date_col"]
    if id_col in raw.columns and not (raw[id_col].astype(str) == company_id).all():
        raise ValueError(f"{company_id}: cột {id_col} chứa id khác tên file")

    raw[date_col] = pd.to_datetime(raw[date_col], errors="raise")
    raw = raw.sort_values(date_col).reset_index(drop=True)
    dup = raw[date_col].duplicated()
    if dup.any():
        raise ValueError(f"{company_id}: {int(dup.sum())} ngày bị trùng, ví dụ {raw.loc[dup, date_col].iloc[0].date()}")

    full = pd.date_range(raw[date_col].min(), raw[date_col].max(), freq="D")
    missing = full.difference(pd.DatetimeIndex(raw[date_col]))

    t = cfg["target"]
    y = raw[t["plus"]] - raw[t["minus"]]

    suffix = cfg["channels"]["suffix"]
    all_spend = [c for c in raw.columns if c.endswith(suffix)]
    dropped = {}
    if channels is None:
        channels = []
        for c in all_spend:
            x = raw[c].fillna(0.0)
            if cfg["channels"].get("drop_if_total_zero", True) and float(x.sum()) == 0.0:
                dropped[c] = "tổng chi bằng 0"
            elif cfg["channels"].get("drop_if_constant", True) and float(x.std(ddof=0)) == 0.0:
                dropped[c] = "chi không đổi"
            else:
                channels.append(c)
    else:
        absent = [c for c in channels if c not in raw.columns]
        if absent:
            raise KeyError(f"{company_id} ({split}): thiếu cột kênh {absent}")

    controls = [c for c in cfg.get("controls", [])]
    absent_ctrl = [c for c in controls if c not in raw.columns]
    if absent_ctrl:
        raise KeyError(f"{company_id} ({split}): thiếu biến kiểm soát {absent_ctrl}")

    df = pd.DataFrame({"date": raw[date_col], "y": y})
    for c in channels + controls:
        df[c] = raw[c].values

    first = raw.iloc[0]
    info = dict(
        company_id=company_id, split=split, n_rows=len(df),
        start=str(df["date"].min().date()), end=str(df["date"].max().date()),
        missing_dates=[str(d.date()) for d in missing],
        y_na=int(df["y"].isna().sum()), y_nonpositive=int((df["y"] <= 0).sum()),
        spend_na={c: int(raw[c].isna().sum()) for c in channels if raw[c].isna().any()},
        active_share={c: round(float((raw[c].fillna(0) > 0).mean()), 3) for c in channels},  # tỷ lệ ngày có chi
        channels=channels, dropped_channels=dropped, controls=controls,
        group=first.get(dcfg["group_col"], None), currency=first.get(dcfg["currency_col"], None),
    )
    return df, info


if __name__ == "__main__":
    cfg = load_config()
    rows = []
    for cid in list_companies(cfg):
        df, info = load_company(cid, cfg)
        rows.append({k: info[k] for k in ("company_id", "group", "currency", "n_rows", "start", "end", "y_na",
                                           "y_nonpositive")}
                    | {"n_missing_dates": len(info["missing_dates"]), "channels": ",".join(info["channels"]),
                       "dropped": ",".join(info["dropped_channels"])})
    print(pd.DataFrame(rows).to_string(index=False))
