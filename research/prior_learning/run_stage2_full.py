"""Bước 2: fit giai đoạn 2 trên MỌI công ty (main) và xuất prior học được cho công ty mới.

Chạy (môi trường bayes, thư mục research/prior_learning):
    python run_stage2_full.py

Làm 3 việc:
  1. Kiểm tra D43: config.yaml và docs/model/prior-learning.md đã commit, không đổi (stage2_meta.py tự từ chối nếu chưa).
  2. Chạy `stage2_meta.py --mode full` (4 chain x 1000 tune + 2000 draws, target_accept 0.99, seed 2026; ~11-24 phút).
  3. Đọc lại đầu ra, in D17 và kiểm tra learned_priors.csv (đủ 3 ngành x 7 kênh, HDI hợp lệ, không NaN).
Đầu ra: outputs/stage2/main/full/{learned_priors.csv, variance_components.csv, summary.json, idata.nc}
Nếu D17 không đạt: KHÔNG đổi seed; báo lại để quyết (cùng cách D56: target_accept 0,995, 3000 draws).
"""
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
OUT = HERE / "outputs" / "stage2" / "main" / "full"


def main() -> int:
    r = subprocess.run([sys.executable, "stage2_meta.py", "--mode", "full"], cwd=HERE)
    if r.returncode != 0:
        print("stage2_meta.py lỗi hoặc bị từ chối (xem thông báo phía trên).")
        return r.returncode
    s = json.loads((OUT / "summary.json").read_text(encoding="utf-8"))
    d = s["D17"]
    print("\n=== D17 ===", {k: d[k] for k in d if k in ("max_rhat", "min_ess_bulk", "min_ess_tail", "divergences", "pass")})
    p = pd.read_csv(OUT / "learned_priors.csv")
    ok = (p[["median", "hdi_low", "hdi_high"]].notna().all().all()
          and (p["hdi_low"] < p["median"]).all() and (p["median"] < p["hdi_high"]).all())
    print(f"=== learned_priors.csv: {len(p)} dòng ({p['industry'].nunique()} ngành x {p['channel'].nunique()} kênh), hợp lệ: {ok} ===")
    print(p.round(2).to_string(index=False))
    print("\n=== variance_components.csv ===")
    print(pd.read_csv(OUT / "variance_components.csv").round(3).to_string(index=False))
    return 0 if (d["pass"] and ok) else 1


if __name__ == "__main__":
    sys.exit(main())
