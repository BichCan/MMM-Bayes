"""D52: lấy lại mẫu prior cho giai đoạn 1, KHÔNG fit lại (Nhật ký D44, D52; Lunn và cộng sự [40] mục 3.2.2 khuyên khoảng 10.000 mẫu).

Với mỗi công ty đã có outputs/stage1/<tag>/<cid>/summary.json:
  - dựng lại đúng mô hình như stage1_fit_custom.py (cùng notebook, cùng ghi đè cấu hình, ĐÚNG danh sách kênh trong summary),
  - kiểm tra x_scale khớp với summary (bảo đảm cùng dữ liệu, cùng co giãn),
  - lấy N mẫu prior của lam, K, s, beta và tính ROI prior bằng cùng hàm roi_draws,
  - ghi roi_prior_draws.csv (KHÔNG ghi đè roi_draws.csv cũ) và thêm mục "prior_resample" vào summary.json.

Chạy trong (bayes), thư mục research/prior_learning:
  python resample_prior.py                       # mọi công ty của tag main_custom, 10.000 mẫu
  python resample_prior.py --only 7b931b65f91d4ae452ad55dd221c1072   # thử 1 công ty trước
"""
from __future__ import annotations

import argparse
import json
import time

import numpy as np
import pandas as pd

from stage1_fit_custom import OUTPUTS, add_events, load_env, params
from diagnostics import hdi
from roi_from_trace import roi_draws


def run_one(cid: str, tag: str, n: int, seed: int) -> dict:
    out = OUTPUTS / "stage1" / tag / cid
    sm = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    g = load_env(cid, sm.get("channel_mode", "all"))
    ev = sm.get("events_extra") or {}                       # dựng lại đúng các cờ sự kiện lúc fit
    add_events(g, cid, ev.get("event_cols", []), bool(ev.get("us_holidays")))
    pm = g["pm"]
    f = g["FR"][cid]
    origin = f["T_train"]
    idx = [f["channels"].index(ch) for ch in sm["channels"]]          # đúng kênh và thứ tự như lúc fit
    f = dict(f, X=f["X"][:, idx], channels=list(sm["channels"]))
    d = g["prepare"](f, origin)
    if not np.allclose(d["x_scale"], sm["x_scale"], rtol=1e-6):
        raise RuntimeError(f"{cid}: x_scale không khớp summary, dữ liệu hoặc kênh đã khác lúc fit")
    model = g["build_model"](d, media=True)
    t0 = time.time()
    with model:
        pri = pm.sample_prior_predictive(draws=n, random_seed=seed, var_names=["lam", "K", "s", "beta"])
    pp = params(pri.prior)
    rows, res = [], {}
    for c, ch in enumerate(f["channels"]):
        r = roi_draws(g, d, pp, c, None).ravel()
        old = sm["roi"][ch]
        res[ch] = dict(prior_median=float(np.median(r)), prior_hdi94=list(hdi(r)),
                       old_prior_median=old["prior_median"],
                       rel_diff_median=float(np.median(r) / old["prior_median"] - 1) if old["prior_median"] else None)
        rows.append(pd.DataFrame(dict(channel=ch, draw=np.arange(len(r)), roi=r)))
    pd.concat(rows).to_csv(out / "roi_prior_draws.csv", index=False)
    sm["prior_resample"] = dict(n=n, seed=seed, file="roi_prior_draws.csv", seconds=round(time.time() - t0), roi=res,
                                note="D52: mẫu prior dùng cho mẫu số posterior/prior ở giai đoạn 2; roi_draws.csv giữ nguyên")
    (out / "summary.json").write_text(json.dumps(sm, ensure_ascii=False, indent=2), encoding="utf-8")
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="main_custom")
    ap.add_argument("--n", type=int, default=10000)
    ap.add_argument("--seed", type=int, default=52)
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--redo", action="store_true", help="làm lại cả công ty đã có roi_prior_draws.csv")
    a = ap.parse_args()
    root = OUTPUTS / "stage1" / a.tag
    cids = a.only or sorted(p.name for p in root.iterdir() if (p / "summary.json").exists())
    bad = []
    for i, cid in enumerate(cids, 1):
        if not a.redo and (root / cid / "roi_prior_draws.csv").exists():
            print(f"({i}/{len(cids)}) {cid}: đã có, bỏ qua")
            continue
        try:
            res = run_one(cid, a.tag, a.n, a.seed)
            worst = max(abs(v["rel_diff_median"] or 0) for v in res.values())
            print(f"({i}/{len(cids)}) {cid}: {len(res)} kênh, lệch trung vị prior so với 1.000 mẫu cũ tối đa {worst:.1%}", flush=True)
        except Exception as e:  # không dừng cả lô, nhưng báo rõ
            bad.append(cid)
            print(f"({i}/{len(cids)}) {cid}: LỖI {type(e).__name__}: {e}", flush=True)
    print(f"Kết thúc. Lỗi: {len(bad)} {bad}")


if __name__ == "__main__":
    main()
