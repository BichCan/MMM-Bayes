"""Phần dư và kiểm tra dự báo hậu nghiệm của mô hình cơ sở (chỉ để đánh giá, không đổi bản chính).

Fit lại MỘT công ty với đúng cấu hình giai đoạn 1 (như stage1_fit_custom.py: H0, target_accept 0,99, 1000 mẫu),
rồi tính:
  - phần dư chuẩn hóa z_t = (y_t - mu_t) / sigma_t (trung bình hậu nghiệm) trên train và val;
  - tự tương quan của z (độ trễ 1..28) và thống kê Ljung-Box (độ trễ 7, 14, 28);
  - kiểm tra dự báo hậu nghiệm: tỷ lệ ngày y thật nằm trong khoảng dự báo 94% (train, val);
  - hình phần dư theo thời gian, ACF, QQ-plot.
Không sửa file nào có sẵn. Ghi vào outputs/stage1/resid/<company_id>/.

Dùng:  python stage1_residuals.py 2d84710b67b855c77053d82382d354f8
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import stage1_fit_custom as s  # noqa: E402


def acf(z, nlag):
    z = z - z.mean()
    d = (z ** 2).sum()
    return np.array([(z[k:] * z[:-k]).sum() / d for k in range(1, nlag + 1)])


def ljung_box(z, lag):
    n = len(z)
    r = acf(z, lag)
    q = n * (n + 2) * np.sum(r ** 2 / (n - np.arange(1, lag + 1)))
    try:
        from scipy.stats import chi2
        p = float(chi2.sf(q, lag))
    except Exception:
        p = None
    return float(q), p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("company_id")
    ap.add_argument("--tag", default="resid")
    ap.add_argument("--min-spend-share-fit", type=float, default=0.001)
    ap.add_argument("--target-accept", type=float, default=0.99)
    ap.add_argument("--draws", type=int, default=1000)
    a = ap.parse_args()

    g = s.load_env(a.company_id, "all")
    s.add_events(g, a.company_id, [], False)
    pm = g["pm"]
    f = g["FR"][a.company_id]
    origin = f["T_train"]
    sp = f["X"][:origin].sum(axis=0)
    keep = [i for i in range(len(f["channels"])) if sp[i] / sp.sum() >= a.min_spend_share_fit]
    f = dict(f, X=f["X"][:, keep], channels=[f["channels"][i] for i in keep])
    d = g["prepare"](f, origin)
    model = g["build_model"](d, media=True)
    t0 = time.time()
    with model:
        idata = pm.sample(target_accept=a.target_accept, random_seed=g["SEED"], progressbar=True,
                          cores=min(g["CHAINS"], os.cpu_count() or 1), blas_cores=None,
                          max_treedepth=g["MAX_TREEDEPTH"], chains=g["CHAINS"], tune=g["TUNE"], draws=a.draws,
                          compile_kwargs=({"mode": g["PYTENSOR_MODE"]} if g["PYTENSOR_MODE"] else {}))
    print(f"fit xong sau {time.time() - t0:.0f} s")
    post = idata.posterior
    mu = post["mu"].values.reshape(-1, post["mu"].shape[-1])               # (mẫu, T)
    sg = post["sigma_t"].values.reshape(-1, post["sigma_t"].shape[-1])
    nu = post["nu"].values.reshape(-1)
    y = d["ys_arr"]
    y_raw = np.asarray(f["y"], dtype=float)
    T = len(y)
    mu_m, sg_m = mu.mean(axis=0), sg.mean(axis=0)
    z = (y - mu_m) / sg_m
    dates = pd.to_datetime(d["dates"])

    # dự báo hậu nghiệm: y_rep ~ StudentT(nu, mu, sigma_t), dùng tối đa 1000 mẫu
    rng = np.random.default_rng(2026)
    sel = rng.choice(len(nu), size=min(1000, len(nu)), replace=False)
    yrep = mu[sel] + sg[sel] * rng.standard_t(nu[sel][:, None], size=(len(sel), T))
    lo, hi = np.quantile(yrep, [0.03, 0.97], axis=0)
    ok = ~np.isnan(y_raw)
    tr = np.where(ok & (np.arange(T) < origin))[0]
    va = np.where(ok & (np.arange(T) >= origin))[0]
    cov = lambda ix: float(np.mean((y[ix] >= lo[ix]) & (y[ix] <= hi[ix]))) if len(ix) else None

    out = HERE / "outputs" / "stage1" / a.tag / a.company_id
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(dict(date=dates, y_scaled=y, mu=mu_m, sigma_t=sg_m, z=z, lo94=lo, hi94=hi,
                      split=np.where(np.arange(T) < origin, "train", "val"), observed=ok)).to_csv(out / "residuals.csv", index=False)
    res = dict(company_id=a.company_id, n_train=int(len(tr)), n_val=int(len(va)),
               coverage94_train=cov(tr), coverage94_val=cov(va),
               z_train_mean=float(z[tr].mean()), z_train_sd=float(z[tr].std()),
               z_train_quantiles_q01_q05_q50_q95_q99=[float(v) for v in np.quantile(z[tr], [.01, .05, .5, .95, .99])],
               z_val_mean=float(z[va].mean()) if len(va) else None, z_val_sd=float(z[va].std()) if len(va) else None,
               acf_lag1_7_14=[float(acf(z[tr], 28)[k - 1]) for k in (1, 7, 14)],
               ljung_box_train={str(L): ljung_box(z[tr], L) for L in (7, 14, 28)})
    (out / "residual_summary.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=2))

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(1, 3, figsize=(15, 3.8), gridspec_kw={"width_ratios": [2.2, 1.2, 1]})
        ax[0].plot(dates[tr], z[tr], lw=.6, color="#2a6f97"); ax[0].plot(dates[va], z[va], lw=.8, color="#e9a23b")
        ax[0].axhline(0, color="k", lw=.5); ax[0].set_title("Phần dư chuẩn hóa theo ngày (xanh: train, cam: val)")
        r = acf(z[tr], 28); ax[1].bar(range(1, 29), r, color="#2a6f97")
        ax[1].axhline(1.96 / np.sqrt(len(tr)), color="k", lw=.6, ls="--"); ax[1].axhline(-1.96 / np.sqrt(len(tr)), color="k", lw=.6, ls="--")
        ax[1].set_title("Tự tương quan (độ trễ 1–28)")
        zs = np.sort(z[tr]); q = (np.arange(1, len(zs) + 1) - .5) / len(zs)
        try:
            from scipy.stats import norm
            ax[2].plot(norm.ppf(q), zs, ".", ms=2, color="#2a6f97"); lim = [-4, 4]; ax[2].plot(lim, lim, "k", lw=.6)
        except Exception:
            ax[2].hist(zs, bins=40, color="#2a6f97")
        ax[2].set_title("QQ-plot so với chuẩn")
        for a_ in ax: a_.spines[["top", "right"]].set_visible(False)
        fig.tight_layout(); fig.savefig(out / "residuals.png", dpi=160)
    except Exception as e:
        print("Không vẽ được hình:", e)
    print("Đã ghi", out)


if __name__ == "__main__":
    main()
