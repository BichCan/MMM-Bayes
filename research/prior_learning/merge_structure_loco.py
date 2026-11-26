"""Gộp hai phần LOCO của một cấu trúc (run_structure_loco.py) và so với cấu trúc đầy đủ (bản chính).

Chạy trên máy cá nhân (cần outputs/stage2/main/loco/loco_pairs.csv của bản chính):
  python merge_structure_loco.py [--variant structure_channel_only]
Ghi vào reports/stage2_structure/<biến thể>/:
  loco_pairs.csv, loco_d17.csv   : gộp hai phần (28 công ty, 113 cặp)
  compare_with_main.csv          : mỗi cặp một dòng, lpd và độ phủ của cấu trúc này cạnh bản chính
  compare_by_channel.csv, summary.json
Cách đọc: lpd_full_minus_alt > 0 nghĩa là cấu trúc đầy đủ (có ngành) dự đoán ROI của công ty mới tốt hơn ở cặp đó.
lpd chỉ so được trong cùng một cặp, nên tổng hợp bằng trung bình và trung vị của hiệu theo cặp, và tỷ lệ cặp dương.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", default="structure_channel_only")
    a = ap.parse_args()
    base = REPO / "reports" / "stage2_structure" / a.variant
    parts = sorted(base.glob("part*"))
    pairs = pd.concat([pd.read_csv(p / "loco_pairs.csv") for p in parts], ignore_index=True)
    d17 = pd.concat([pd.read_csv(p / "loco_d17.csv") for p in parts], ignore_index=True)
    dup = d17["cid"].duplicated().sum()
    assert dup == 0, f"{dup} công ty có mặt ở cả hai phần"
    pairs.to_csv(base / "loco_pairs.csv", index=False)
    d17.to_csv(base / "loco_d17.csv", index=False)
    main_pairs = pd.read_csv(HERE / "outputs" / "stage2" / "main" / "loco" / "loco_pairs.csv")
    keys = ["cid", "channel"]
    m = main_pairs.merge(pairs, on=keys, suffixes=("_full", "_alt"))
    m["lpd_full_minus_alt"] = m["lpd_learned_full"] - m["lpd_learned_alt"]
    ok = set(d17.loc[d17["pass"], "cid"])
    m["d17_both"] = m["cid"].isin(ok) & m["d17_pass_full"].astype(bool)
    cols = keys + ["group_full", "share_full", "lpd_learned_full", "lpd_learned_alt", "lpd_full_minus_alt", "lpd_default_full",
                   "covered_learned_full", "covered_learned_alt", "width_learned_full", "width_learned_alt", "d17_both"]
    m[cols].to_csv(base / "compare_with_main.csv", index=False)
    v = m[m["d17_both"]]
    by = v.groupby("channel").agg(n=("cid", "size"), lpd_diff_mean=("lpd_full_minus_alt", "mean"),
                                  lpd_diff_median=("lpd_full_minus_alt", "median"),
                                  share_full_better=("lpd_full_minus_alt", lambda s: float((s > 0).mean())),
                                  cover_full=("covered_learned_full", "mean"), cover_alt=("covered_learned_alt", "mean"),
                                  width_full=("width_learned_full", "median"), width_alt=("width_learned_alt", "median"))
    by.to_csv(base / "compare_by_channel.csv")
    summ = dict(variant=a.variant, n_companies=int(d17["cid"].nunique()), d17_pass=int(d17["pass"].sum()),
                n_pairs=len(m), n_pairs_d17_both=len(v),
                lpd_full_minus_alt_mean=float(v["lpd_full_minus_alt"].mean()),
                lpd_full_minus_alt_median=float(v["lpd_full_minus_alt"].median()),
                share_pairs_full_better=float((v["lpd_full_minus_alt"] > 0).mean()),
                cover_full=float(v["covered_learned_full"].dropna().mean()), cover_alt=float(v["covered_learned_alt"].dropna().mean()),
                width_full_median=float(v["width_learned_full"].median()), width_alt_median=float(v["width_learned_alt"].median()))
    by_ind = v.groupby("group_full")["lpd_full_minus_alt"].agg(["size", "mean", "median"]).round(3)
    summ["by_industry"] = by_ind.reset_index().to_dict("records")
    (base / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summ, ensure_ascii=False, indent=2))
    print(by.round(3).to_string())


if __name__ == "__main__":
    main()
