"""Bảng so sánh dự báo: prior LOCO so với prior mặc định, theo công ty (đọc reports/forecast_eval/*/metrics.json).

Dùng: python scripts/compare_forecast_eval.py [--split val|test]
Ghi reports/forecast_eval/summary_<split>.csv và in bảng. Cột:
  crps_rel_default, crps_rel_loco : CRPS trung bình / doanh thu thực trung bình (thấp hơn là tốt hơn)
  crps_diff_pct                   : (CRPS loco / CRPS mặc định − 1) × 100; âm nghĩa là prior LOCO dự báo tốt hơn
  cov94_*, cov80_*                : độ phủ khoảng 94%, 80% (gần 0,94 / 0,80 là tốt)
  wape_*                          : sai số tuyệt đối của trung vị / tổng doanh thu
  d17_both                        : cả hai lần fit đạt D17; công ty không đạt bị loại khỏi dòng tổng hợp
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "forecast_eval"
EVAL = json.loads((ROOT / "scripts" / "forecast_eval_companies.json").read_text(encoding="utf-8"))["companies"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["val", "test"], default="val")
    a = ap.parse_args()
    rows = []
    for c in EVAL:
        r = {"company": c["cid"][:8], "industry": c["industry"]}
        for p in ("default", "loco"):
            f = OUT / f"{c['cid']}__{p}__{a.split}" / "metrics.json"
            if not f.exists():
                continue
            m = json.loads(f.read_text(encoding="utf-8"))
            r.update({f"crps_rel_{p}": m["metrics"]["crps_rel"], f"cov94_{p}": m["metrics"]["cov94"], f"cov80_{p}": m["metrics"]["cov80"],
                      f"wape_{p}": m["metrics"]["wape_median"], f"bias_pct_{p}": m["metrics"]["total_bias_pct"], f"d17_{p}": m["d17"]["passed"],
                      f"n_learned_{p}": sum(v["source"] == "learned" for v in m["priors"].values())})
        rows.append(r)
    df = pd.DataFrame(rows)
    if {"crps_rel_default", "crps_rel_loco"} <= set(df.columns):
        df["crps_diff_pct"] = (df["crps_rel_loco"] / df["crps_rel_default"] - 1) * 100
        df["d17_both"] = df.get("d17_default", False).fillna(False).astype(bool) & df.get("d17_loco", False).fillna(False).astype(bool)
        ok = df[df["d17_both"] & df["crps_diff_pct"].notna()]
        summary = {"company": "TỔNG HỢP", "industry": f"{len(ok)} công ty đạt D17 cả hai",
                   "crps_rel_default": ok["crps_rel_default"].mean(), "crps_rel_loco": ok["crps_rel_loco"].mean(),
                   "crps_diff_pct": ok["crps_diff_pct"].mean(), "cov94_default": ok["cov94_default"].mean(), "cov94_loco": ok["cov94_loco"].mean(),
                   "cov80_default": ok["cov80_default"].mean(), "cov80_loco": ok["cov80_loco"].mean(),
                   "wape_default": ok["wape_default"].mean(), "wape_loco": ok["wape_loco"].mean()}
        print(f"Prior LOCO có CRPS thấp hơn ở {int((ok['crps_diff_pct'] < 0).sum())}/{len(ok)} công ty; "
              f"trung vị chênh lệch {np.median(ok['crps_diff_pct']) if len(ok) else float('nan'):.1f}%")
        df = pd.concat([df, pd.DataFrame([summary])], ignore_index=True)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 40)
    print(df.round(3).to_string(index=False))
    df.to_csv(OUT / f"summary_{a.split}.csv", index=False, encoding="utf-8-sig")
    print("Đã ghi", OUT / f"summary_{a.split}.csv")


if __name__ == "__main__":
    main()
