"""Vẽ lại hình phân rã từ reports/decomposition/<id>/decomposition.json (không fit lại).
Dùng: python scripts/plot_decomposition.py <company_id> [--unit USD]"""
import argparse, json
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt

NAMES = {"google_search_spend": "Google Search", "google_shopping_spend": "Google Shopping", "google_pmax_spend": "Google PMax",
         "google_display_spend": "Google Display", "google_video_spend": "Google Video", "meta_facebook_spend": "Meta Facebook"}
COLORS = ["#4C78A8", "#F58518", "#54A24B", "#B279A2", "#E45756", "#72B7B2", "#9D755D", "#BAB0AC"]

def main():
    p = argparse.ArgumentParser(); p.add_argument("company_id"); p.add_argument("--unit", default="USD")
    p.add_argument("--root", default=str(Path(__file__).resolve().parents[1])); a = p.parse_args()
    d_ = Path(a.root) / "reports" / "decomposition" / a.company_id
    dec = json.loads((d_ / "decomposition.json").read_text(encoding="utf-8"))
    idx = pd.to_datetime(dec["dates"])
    r = lambda v: pd.Series(np.asarray(v, float), index=idx).rolling(7, center=True, min_periods=1).mean() / 1e3
    tot = float(np.sum(dec["fitted"]))
    sh = lambda v: 100 * float(np.sum(v)) / tot
    u = f"nghìn {a.unit}/ngày"
    names = list(dec["channels"]); ch_sum = np.sum([dec["channels"][n] for n in names], axis=0)
    fig, ax = plt.subplots(5, 1, figsize=(10, 11.5), sharex=True, gridspec_kw={"height_ratios": [1.3, 1, 1, 1, 1.6]})
    ax[0].plot(r(dec["actual"]), color="black", lw=1.1, label="Doanh thu thực thu")
    ax[0].plot(r(dec["fitted"]), color="#d62728", lw=1.3, label="Mô hình (tổng các thành phần)")
    ax[0].legend(frameon=False, fontsize=9, ncol=2, loc="lower center", bbox_to_anchor=(0.5, 1.0))
    ax[0].set_ylabel(f"Doanh thu\n({u})")
    ax[1].plot(r(dec["baseline"]), color="#555555"); ax[1].set_ylabel(f"Nền: hằng số + xu hướng\n({sh(dec['baseline']):.1f}%)")
    ax[2].plot(r(dec["seasonality"]), color="#2ca02c"); ax[2].axhline(0, color="k", lw=.4)
    ax[2].set_ylabel(f"Mùa vụ: năm và tuần\n({sh(dec['seasonality']):.1f}%)")
    ax[3].plot(r(dec["events"]), color="#9467bd"); ax[3].axhline(0, color="k", lw=.4)
    ax[3].set_ylabel(f"Sự kiện: Black Friday,\nCyber Monday ({sh(dec['events']):.1f}%)")
    ax[4].stackplot(idx, *[r(dec["channels"][n]).values for n in names],
                    labels=[f"{NAMES.get(n, n)} ({sh(dec['channels'][n]):.1f}%)" for n in names], colors=COLORS[:len(names)])
    ax[4].set_ylim(0, r(ch_sum).max() * 1.4)
    ax[4].legend(frameon=False, fontsize=8.5, ncol=3, loc="upper left")
    ax[4].set_ylabel(f"Các kênh quảng cáo,\nxếp chồng ({sh(ch_sum):.1f}%)")
    ax[4].set_xlabel(f"Ngày (trung bình trượt 7 ngày, tập huấn luyện). Mọi ô cùng đơn vị {u}; "
                     "% là tỉ trọng trong tổng doanh thu mô hình")
    for a_ in ax: a_.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(); fig.savefig(d_ / "decomposition_v2.png", dpi=200); print("Đã ghi", d_ / "decomposition_v2.png")

if __name__ == "__main__":
    main()
