import json, sys
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker
rows = json.load(open(sys.argv[1]))
rows.sort(key=lambda r: r["share"])
IND = {"Apparel": "#4C78A8", "Beauty & Fitness": "#E45756", "Home & Garden": "#54A24B"}
fig, ax = plt.subplots(figsize=(9, 9.5))
ax.axvspan(0.2, 2.45, color="#e5f4e4", zorder=0)
ax.axvline(1.0, color="#333", lw=0.8, ls="--", zorder=1)
ax.axvline(0.0, color="#999", lw=0.6, zorder=1)
for i, r in enumerate(rows):
    c = IND[r["group"]]
    ax.plot([r["q05"], r["q95"]], [i, i], color=c, lw=2.2, solid_capstyle="round", zorder=2)
    ax.plot(r["q50"], i, "o", color="white", mec=c, mew=2, ms=6.5, zorder=3)
    ax.text(2.52, i, f"{r['share'] * 100:.1f}%".replace('.', ','), va="center", fontsize=9)
ax.set_yticks(range(len(rows)), [r["cid"] for r in rows], fontsize=8.5)
ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:.1f}".replace(".", ",")))
ax.set_xlim(-0.35, 2.45); ax.set_ylim(-0.8, len(rows) - 0.2)
ax.text(2.52, len(rows) - 0.3, "Tỉ lệ mẫu\ntrong [0,2; 5]", fontsize=9, va="bottom", fontweight="bold")
ax.text(0.22, -0.65, "vùng hợp lý [0,2; 5] (kéo dài đến 5)", fontsize=8.5, color="#2d6a2d")
ax.text(1.02, len(rows) - 0.55, "= trung vị doanh thu thật", fontsize=8.5, color="#333")
ax.set_xlabel("Mức doanh thu trung bình theo tiên nghiệm / trung vị doanh thu thật của tập train")
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
from matplotlib.lines import Line2D
h = [Line2D([0], [0], color=c, lw=2.2, label=k) for k, c in IND.items()]
h += [Line2D([0], [0], color="#777", lw=2.2, label="khoảng 5%–95%"),
      Line2D([0], [0], marker="o", color="white", mec="#777", mew=2, ms=6.5, lw=0, label="trung vị")]
ax.legend(handles=h, loc="lower center", bbox_to_anchor=(0.45, 1.0), ncol=5, frameon=False, fontsize=8.5)
fig.tight_layout(); fig.subplots_adjust(right=0.86)
fig.savefig(sys.argv[2], dpi=200)
