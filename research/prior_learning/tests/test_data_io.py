from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from data_io import load_company, load_config

CID = "abc123"


def _cfg(tmp_path: Path) -> dict:
    cfg = load_config()
    cfg["data"]["train_dir"] = str(tmp_path / "train")
    cfg["data"]["val_dir"] = str(tmp_path / "val")
    return cfg


def _write(tmp_path: Path, split: str, df: pd.DataFrame) -> None:
    (tmp_path / split).mkdir(parents=True, exist_ok=True)
    df.to_csv(tmp_path / split / f"{CID}.csv", index=False)


def _frame(n=10, start="2022-01-01"):
    rng = np.random.default_rng(0)
    return pd.DataFrame({
        "timeseries_id": CID, "vertical": "Apparel", "currency": "GBP",
        "date": pd.date_range(start, periods=n).strftime("%Y-%m-%d"),
        "all_purchases_original_price": 100.0 + np.arange(n),
        "all_purchases_gross_discount": 10.0,
        "google_search_spend": rng.gamma(2, 5, n),
        "tiktok_spend": 0.0,                 # tổng chi = 0 -> bỏ
        "meta_other_spend": 3.0,             # chi không đổi -> bỏ
        "christmas_window": 0, "black_friday_window": 0,
    })


def test_target_and_channel_drop(tmp_path):
    _write(tmp_path, "train", _frame())
    df, info = load_company(CID, _cfg(tmp_path), base_dir=Path("/"))
    assert np.allclose(df["y"], 90.0 + np.arange(10))
    assert info["channels"] == ["google_search_spend"]
    assert set(info["dropped_channels"]) == {"tiktok_spend", "meta_other_spend"}
    assert info["group"] == "Apparel" and info["currency"] == "GBP"
    assert info["missing_dates"] == []


def test_missing_date_is_reported_not_filled(tmp_path):
    _write(tmp_path, "train", _frame().drop(index=4))
    df, info = load_company(CID, _cfg(tmp_path), base_dir=Path("/"))
    assert len(df) == 9
    assert info["missing_dates"] == ["2022-01-05"]


def test_duplicate_date_raises(tmp_path):
    f = _frame()
    _write(tmp_path, "train", pd.concat([f, f.iloc[[3]]]))
    with pytest.raises(ValueError, match="trùng"):
        load_company(CID, _cfg(tmp_path), base_dir=Path("/"))


def test_val_uses_train_channels(tmp_path):
    _write(tmp_path, "train", _frame())
    _write(tmp_path, "val", _frame(5, "2022-01-11"))
    cfg = _cfg(tmp_path)
    _, info_tr = load_company(CID, cfg, base_dir=Path("/"))
    df_va, info_va = load_company(CID, cfg, split="val", channels=info_tr["channels"], base_dir=Path("/"))
    assert info_va["channels"] == info_tr["channels"]
    assert info_va["dropped_channels"] == {}


def test_wrong_id_raises(tmp_path):
    f = _frame()
    f["timeseries_id"] = "other"
    _write(tmp_path, "train", f)
    with pytest.raises(ValueError, match="id khác"):
        load_company(CID, _cfg(tmp_path), base_dir=Path("/"))
