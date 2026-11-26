"""LOCO cho một cấu trúc giai đoạn 2 (D55, thu hẹp theo D61: chỉ structure_channel_only), chia đôi công ty để chạy hai nơi.

Giống hệt `stage2_meta.py --mode loco --variant <biến thể>`, chỉ khác: mỗi phần chạy một nửa trong 28 công ty
(xếp a-z rồi lấy xen kẽ: phần 1 = vị trí 0, 2, 4...; phần 2 = vị trí 1, 3, 5...), ghi vào thư mục riêng, rồi chép
kết quả sang reports/stage2_structure/<biến thể>/part<k>/ để commit được (outputs/ không lên GitHub).
Dừng giữa chừng thì chạy lại đúng lệnh: công ty đã xong được giữ, chỉ chạy phần còn lại.

Chạy (env bayes, thư mục research/prior_learning):
  Máy cá nhân:  python run_structure_loco.py --part 1
  Codespaces:   python run_structure_loco.py --part 2
Gộp hai phần và so với cấu trúc đầy đủ:  python merge_structure_loco.py
Lần fit trượt D17: chạy lại một lần, ví dụ  python run_structure_loco.py --part 1 --redo <cid> --target-accept 0.995 --draws 3000
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import time
from pathlib import Path

import stage2_meta as sm

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--part", type=int, choices=[1, 2], required=True)
    ap.add_argument("--variant", default="structure_channel_only")
    ap.add_argument("--redo", nargs="*", default=None, help="chạy lại các công ty này (thuộc phần này)")
    ap.add_argument("--target-accept", type=float, default=None)
    ap.add_argument("--draws", type=int, default=None)
    a = ap.parse_args()
    cfg = sm.load_config()
    cxx = cfg.get("compute", {}).get("cxx")
    if cxx and Path(cxx).exists():                       # đường dẫn g++ của máy Windows; trên Linux để PyTensor tự tìm
        os.environ.setdefault("PYTENSOR_FLAGS", f"cxx={cxx}")
    o = sm.stage2_opts(cfg, a.variant)
    pre = sm.check_precommit(False)
    df_all, params, d = sm.load_data(cfg, o, "main_custom")
    industries = sorted(df_all["group"].unique())
    channels = sorted(df_all["channel"].unique())
    comps = sorted(d["cid"].unique())
    mine = comps[a.part - 1::2]
    if a.redo:
        bad = [c for c in a.redo if c not in mine]
        if bad:
            raise SystemExit(f"{bad} không thuộc phần {a.part}")
    if a.target_accept:
        o["sampler"]["target_accept"] = a.target_accept
    if a.draws:
        o["sampler"]["draws"] = a.draws
    out = HERE / cfg["outputs_dir"] / "stage2" / a.variant / f"loco_part{a.part}"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"run_info_{time.strftime('%Y%m%d_%H%M%S')}.json").write_text(
        json.dumps(dict(precommit=pre, variant=a.variant, part=a.part, companies=mine, redo=a.redo, opts=o),
                   ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(f"Phần {a.part}: {len(mine)}/{len(comps)} công ty, biến thể {a.variant}", flush=True)
    seed = o["sampler"]["random_seed"]
    if a.redo:
        sm.run_loco(cfg, o, df_all, params, d, industries, channels, out, seed, a.redo, True)
    else:
        sm.run_loco(cfg, o, df_all, params, d, industries, channels, out, seed, mine, False)
    dest = REPO / "reports" / "stage2_structure" / a.variant / f"part{a.part}"
    dest.mkdir(parents=True, exist_ok=True)
    for f in out.glob("*.csv"):
        shutil.copy2(f, dest / f.name)
    for f in out.glob("run_info_*.json"):
        shutil.copy2(f, dest / f.name)
    print("Đã chép kết quả sang", dest)


if __name__ == "__main__":
    main()
