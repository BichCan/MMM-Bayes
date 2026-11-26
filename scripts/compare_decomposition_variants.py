"""So sánh các biến thể bắt đỉnh mùa mua sắm của scripts/decomposition_figure.py (--tag base/xmas/evsd1/xmas_evsd1).

Dùng: python scripts/compare_decomposition_variants.py <company_id>
In và ghi reports/decomposition/<company_id>__compare.csv:
  fitted_over_actual (tổng doanh thu mô hình / thực tế), coverage94, % đóng góp sự kiện và kênh,
  ROI trung bình từng kênh, % lệch ROI so với biến thể base, và tỉ lệ đỉnh khớp được trong cửa sổ 15/11-31/12.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
ORDER = ["base", "xmas", "evsd1", "xmas_evsd1"]


def main() -> None:
    cid = sys.argv[1]
    rows, roi = [], {}
    for tag in ORDER:
        d = ROOT / "reports" / "decomposition" / f"{cid}__{tag}"
        if not (d / "roi.json").exists():
            print(f"thiếu biến thể {tag} ({d})"); continue
        dec = json.loads((d / "decomposition.json").read_text(encoding="utf-8"))
        chk = json.loads((d / "check.json").read_text(encoding="utf-8"))
        r = {x["channel_name"]: x["roi_mean"] for x in json.loads((d / "roi.json").read_text(encoding="utf-8")) if x.get("channel_name")}
        roi[tag] = r
        dates = pd.to_datetime(dec["dates"]); a = np.asarray(dec["actual"]); f = np.asarray(dec["fitted"])
        peak = ((dates.month == 11) & (dates.day >= 15)) | (dates.month == 12)
        fit_tot = f.sum()
        ch = sum(np.asarray(v) for v in dec["channels"].values())
        rows.append(dict(variant=tag, events=" + ".join(chk.get("events", [])), event_sd=chk.get("event_sd"),
                         fitted_over_actual=round(f.sum() / a.sum(), 3), peak_fitted_over_actual=round(f[peak].sum() / a[peak].sum(), 3),
                         coverage94=round(chk["coverage94"], 3),
                         events_pct=round(100 * np.sum(dec["events"]) / fit_tot, 1), channels_pct=round(100 * ch.sum() / fit_tot, 1),
                         seasonality_pct=round(100 * np.sum(dec["seasonality"]) / fit_tot, 1), baseline_pct=round(100 * np.sum(dec["baseline"]) / fit_tot, 1)))
    out = pd.DataFrame(rows).set_index("variant")
    if "base" in roi:
        for c in [k for k in roi["base"] if k != "total"]:
            short = c.replace("_spend", "")
            out[f"roi_{short}"] = [round(roi[t].get(c, np.nan), 2) for t in out.index]
            out[f"dev%_{short}"] = [round(100 * (roi[t].get(c, np.nan) / roi["base"][c] - 1), 1) for t in out.index]
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 50)
    print(out.T.to_string())
    out.to_csv(ROOT / "reports" / "decomposition" / f"{cid}__compare.csv", encoding="utf-8-sig")
    print("Đã ghi", ROOT / "reports" / "decomposition" / f"{cid}__compare.csv")


if __name__ == "__main__":
    main()
