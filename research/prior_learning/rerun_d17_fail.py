"""Chạy lại các công ty KHÔNG đạt D17 ở giai đoạn 1, với nhiều mẫu hơn (mặc định 2.000 mỗi chain), không đổi mô hình.

- Tìm trong outputs/stage1/<tag>/*/summary.json các công ty có D17.pass = false.
- Chuyển kết quả cũ sang outputs/stage1/<tag>/_d17_fail_backup/<company_id>/ (giữ lại làm bằng chứng, không xóa).
- Chạy lại stage1_fit_custom.py với --draws và --target-accept, ghi vào đúng chỗ cũ.

Cách dùng (cửa sổ (bayes), thư mục research/prior_learning):
  python rerun_d17_fail.py                 # tag main_custom, 2000 mẫu, target_accept 0.99
  python rerun_d17_fail.py --dry-run       # chỉ liệt kê công ty sẽ chạy lại
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="main_custom")
    ap.add_argument("--draws", type=int, default=2000)
    ap.add_argument("--target-accept", type=float, default=0.99)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    root = HERE / "outputs" / "stage1" / a.tag
    fails = []
    for p in sorted(root.glob("*/summary.json")):
        s = json.loads(p.read_text(encoding="utf-8"))
        if not s["D17"]["pass"]:
            fails.append((s["company_id"], s["D17"]))
    print(f"{len(fails)} công ty không đạt D17:")
    for cid, d in fails:
        print(f"  {cid}  R-hat {d['max_rhat']:.4f}  ESS bulk {d['min_ess_bulk']:.0f}  tail {d['min_ess_tail']:.0f}  divergence {d['divergences']}")
    if a.dry_run or not fails:
        return

    backup = root / "_d17_fail_backup"
    backup.mkdir(exist_ok=True)
    for cid, _ in fails:
        ev = json.loads((root / cid / "summary.json").read_text(encoding="utf-8")).get("events_extra") or {}
        ev_args = (["--event-cols", *ev["event_cols"]] if ev.get("event_cols") else []) + \
                  (["--us-holidays-usd"] if ev.get("us_holidays") else [])        # chạy lại với đúng cờ sự kiện cũ
        dst = backup / cid
        if dst.exists():
            shutil.rmtree(dst)
        shutil.move(str(root / cid), str(dst))
        t0 = time.time()
        print(f"Chạy lại {cid} ({a.draws} mẫu/chain, target_accept {a.target_accept}) ...", flush=True)
        rc = subprocess.call([sys.executable, str(HERE / "stage1_fit_custom.py"), cid, "--channels", "all",
                              "--tag", a.tag, "--draws", str(a.draws), "--target-accept", str(a.target_accept)] + ev_args, cwd=HERE)
        s = json.loads((root / cid / "summary.json").read_text(encoding="utf-8")) if rc == 0 else None
        print(f"  xong sau {(time.time() - t0) / 60:.0f} phút; D17: {s['D17'] if s else 'LỖI, mã ' + str(rc)}")


if __name__ == "__main__":
    main()
