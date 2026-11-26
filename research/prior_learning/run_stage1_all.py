"""Chạy giai đoạn 1 cho mọi công ty trong train_ingested, lần lượt từng công ty.

- Công ty đã có summary.json thì bỏ qua, nên chạy lại lệnh này sẽ tiếp tục từ chỗ dừng.
- Công ty lỗi được ghi vào _failed.txt và KHÔNG làm dừng cả lô; không bỏ âm thầm.
- Nhật ký từng công ty: outputs/stage1/<tag>/_logs/<company_id>.log

Cách dùng (trong research/prior_learning):
  python run_stage1_all.py                     # mặc định: mô hình tự dựng (D49), tag "main_custom", phương án A; chạy trong (bayes)
  uv run python run_stage1_all.py --engine pymc-marketing   # PyMC-Marketing, tag "main"
  uv run python run_stage1_all.py --only 1006734b6f3558576fbb8b5f7fe01463 7b931b65f91d4ae452ad55dd221c1072
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from data_io import HERE, list_companies, load_config


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", choices=["custom", "pymc-marketing"], default="custom",
                    help="custom = mô hình tự dựng (D49, chạy trong env conda bayes); pymc-marketing = stage1_fit.py (env uv)")
    ap.add_argument("--tag", default=None)
    ap.add_argument("--channels", choices=["all", "baseline"], default="all")
    ap.add_argument("--only", nargs="*", help="chỉ chạy các công ty này")
    ap.add_argument("--target-accept", type=float, default=None)
    ap.add_argument("--event-cols", nargs="*", default=[])
    ap.add_argument("--us-holidays-usd", action="store_true")
    a = ap.parse_args()

    cfg = load_config()
    a.tag = a.tag or ("main_custom" if a.engine == "custom" else "main")
    script = "stage1_fit_custom.py" if a.engine == "custom" else "stage1_fit.py"
    root = HERE / cfg["outputs_dir"] / "stage1" / a.tag
    logs = root / "_logs"
    logs.mkdir(parents=True, exist_ok=True)
    companies = a.only or list_companies(cfg)
    todo = [c for c in companies if not (root / c / "summary.json").exists()]
    print(f"{len(companies)} công ty, đã xong {len(companies) - len(todo)}, còn {len(todo)}")

    failed = []
    for i, cid in enumerate(todo, 1):
        t0 = time.time()
        print(f"[{datetime.now():%H:%M}] ({i}/{len(todo)}) {cid} ...", flush=True)
        with open(logs / f"{cid}.log", "w", encoding="utf-8") as fh:
            rc = subprocess.call([sys.executable, str(HERE / script), cid, "--channels", a.channels,
                                  "--tag", a.tag] + (["--target-accept", str(a.target_accept)] if a.target_accept else [])
                                 + (["--event-cols", *a.event_cols] if a.event_cols else [])
                                 + (["--us-holidays-usd"] if a.us_holidays_usd else []), stdout=fh, stderr=subprocess.STDOUT, cwd=HERE)
        mins = (time.time() - t0) / 60
        if rc == 0 and (root / cid / "summary.json").exists():
            print(f"    xong sau {mins:.0f} phút", flush=True)
        else:
            failed.append(cid)
            print(f"    LỖI (mã {rc}) sau {mins:.0f} phút, xem {logs / (cid + '.log')}", flush=True)
            with open(root / "_failed.txt", "a", encoding="utf-8") as fh:
                fh.write(f"{datetime.now():%Y-%m-%d %H:%M} {cid} rc={rc}\n")
    print(f"Kết thúc. Lỗi: {len(failed)} {failed}")


if __name__ == "__main__":
    main()
