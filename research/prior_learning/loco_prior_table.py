"""Bảng prior học được KHÔNG có một công ty (leave-one-company-out), ở đúng định dạng ứng dụng đọc.

Dùng cho đánh giá dự báo trên tập test (docs/model/prior-learning.md mục 7.4): công ty k được fit lại bằng engine
ứng dụng với prior học từ 27 công ty còn lại, nên không có rò rỉ thông tin của k vào prior của chính nó.

Cách làm giống hệt stage2_meta.run_full (cùng cấu hình bản chính, cùng seed), chỉ bỏ các cặp của công ty k:
  θ của công ty mới thuộc ngành v, kênh c = stage2_meta.new_company_draws(..., x_ref)
  với x_ref = trung vị tỷ trọng chi (log, đã trừ tâm) của kênh c trên 27 công ty.
  median = exp(trung vị θ); hdi_low/high = exp(phân vị 3%/97% θ); mu_log = trung vị θ;
  sd_log = (q97 − q03) / (2 × 1,881)  -> khớp cách backend quy đổi (lognormal_from), như export_learned_priors.py.

Chạy (env bayes, thư mục research/prior_learning):
  python loco_prior_table.py 1f064c830243a1e4f6cb97856b63a76e
  python loco_prior_table.py --all-eval          # 6 công ty đánh giá trong scripts/forecast_eval_companies.json
Đầu ra (ngoài outputs/ để commit được): <repo>/reports/loco_priors/<cid>.csv và <cid>.json (D17, thời gian).
Mỗi công ty mất khoảng 25 phút (như một lần fit giai đoạn 2 đầy đủ).
"""
from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd

import stage2_meta as sm

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
OUT = REPO / "reports" / "loco_priors"
EVAL_LIST = REPO / "scripts" / "forecast_eval_companies.json"


def one(cid: str, cfg: dict, o: dict, params: dict, d: pd.DataFrame, industries: list, channels: list) -> None:
    out_csv, out_json = OUT / f"{cid}.csv", OUT / f"{cid}.json"
    if out_csv.exists():
        print(f"{cid[:8]}: đã có {out_csv.name}, bỏ qua (xóa file để chạy lại)")
        return
    if cid not in set(d["cid"]):
        raise SystemExit(f"{cid} không có cặp nào trong dữ liệu giai đoạn 2")
    t0 = time.time()
    seed = o["sampler"]["random_seed"]
    tr = d[d["cid"] != cid]
    center = float(np.log(tr["share"]).mean())
    tr = tr.assign(x=np.log(tr["share"]) - center)
    A = sm.stack([params[i] for i in tr["pid"]], o["gmm_kmax"])
    idata = sm.sample(sm.build_model(tr, A, o, industries, channels), o, seed)
    diag = sm.d17(idata, cfg)
    rows = []
    for v in industries:
        for c in channels:
            sub = tr[tr["channel"] == c]
            if sub.empty:
                continue
            x_ref = float(np.median(sub["x"]))
            th = sm.new_company_draws(idata, o, industries, channels, v, c, x_ref, seed)
            q03, q50, q97 = np.quantile(th, [0.03, 0.5, 0.97])
            rows.append(dict(industry=v, channel=c, median=float(np.exp(q50)), hdi_low=float(np.exp(q03)),
                             hdi_high=float(np.exp(q97)), mu_log=float(q50), sd_log=float((q97 - q03) / (2 * sm.HDI_Z)),
                             n_companies=int(((sub["group"] == v)).sum()), n_companies_channel=int(len(sub)),
                             share_ref=float(np.exp(x_ref + center))))
    OUT.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(out_csv, index=False)
    held = d[d["cid"] == cid]
    info = dict(holdout=cid, industry=str(held["group"].iloc[0]), n_pairs_train=len(tr), n_companies_train=int(tr["cid"].nunique()),
                held_out_channels=sorted(held["channel"].unique()), D17=diag, seconds=round(time.time() - t0),
                variant="main", seed=seed)
    out_json.write_text(json.dumps(info, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(f"{cid[:8]}: {len(rows)} ô, D17 {'đạt' if diag['pass'] else 'KHÔNG đạt'}, {info['seconds'] / 60:.1f} phút -> {out_csv}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("company_ids", nargs="*")
    ap.add_argument("--all-eval", action="store_true", help="mọi công ty trong scripts/forecast_eval_companies.json")
    a = ap.parse_args()
    ids = list(a.company_ids)
    if a.all_eval:
        ids += [c["cid"] for c in json.loads(EVAL_LIST.read_text(encoding="utf-8"))["companies"]]
    if not ids:
        raise SystemExit("Cho ít nhất một company_id hoặc --all-eval")
    cfg = sm.load_config()
    os.environ.setdefault("PYTENSOR_FLAGS", f"cxx={cfg['compute']['cxx']}")
    o = sm.stage2_opts(cfg, None)
    df_all, params, d = sm.load_data(cfg, o, "main_custom")
    industries = sorted(df_all["group"].unique())
    channels = sorted(df_all["channel"].unique())
    for cid in dict.fromkeys(ids):
        one(cid, cfg, o, params, d, industries, channels)


if __name__ == "__main__":
    main()
