"""Phân rã doanh thu theo ngày của MỘT công ty thành nền, mùa vụ, sự kiện và từng kênh (chỉ để minh họa, không đổi bản chính).

Fit lại công ty với đúng cấu hình giai đoạn 1 (như stage1_fit_custom.py: H0, target_accept 0,99, 1000 mẫu), rồi dựng lại
từng thành phần của mu theo từng mẫu hậu nghiệm:
  nền      = intercept + xu hướng (nút đầu cố định 0, phẳng sau nút cuối)
  mùa vụ   = Fourier năm (bậc 3) + tuần (bậc 2)
  sự kiện  = Black Friday, Thanksgiving -> Cyber Monday
  kênh c   = beta_c * hill(adstock_c)
Các thành phần cộng lại bằng mu; lấy trung bình hậu nghiệm rồi nhân y_scale để về đơn vị tiền tệ.
Không sửa file nào có sẵn. Ghi vào outputs/stage1/decomp/<company_id>/ (components.csv, decomposition.png, check.json).

Dùng:  python stage1_decomposition.py 1006734b6f3558576fbb8b5f7fe01463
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

NAMES = {"google_shopping_spend": "Google Shopping", "google_search_spend": "Google Search", "google_pmax_spend": "Google PMax",
         "google_display_spend": "Google Display", "google_video_spend": "Google Video", "meta_facebook_spend": "Meta Facebook",
         "meta_instagram_spend": "Meta Instagram", "meta_other_spend": "Meta khác", "tiktok_spend": "TikTok"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("company_id")
    ap.add_argument("--tag", default="decomp")
    ap.add_argument("--min-spend-share-fit", type=float, default=0.001)
    ap.add_argument("--target-accept", type=float, default=0.99)
    ap.add_argument("--draws", type=int, default=1000)
    ap.add_argument("--n-use", type=int, default=500, help="số mẫu hậu nghiệm dùng để dựng thành phần")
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
    PN = g["PN"]

    def grab(name):
        v = post[name].values
        return v.reshape(-1, *v.shape[2:])

    n_all = grab(PN["intercept"]).shape[0]
    sel = np.random.default_rng(2026).choice(n_all, size=min(a.n_use, n_all), replace=False)
    icp = grab(PN["intercept"])[sel]; tw = grab(PN["trend"])[sel]; sw = grab(PN["seas"])[sel]; ew = grab(PN["event"])[sel]
    lam = grab(PN["lam"])[sel]; K = grab(PN["K"])[sel]; beta = grab(PN["beta"])[sel]
    ss = grab(PN["s"])[sel] if PN["s"] in post else np.full_like(K, float(g["HILL_S"]))
    mu_post = grab("mu")[sel]

    Xs, T = d["Xs"], d["Xs"].shape[0]
    t = np.arange(T, dtype=float)
    F = np.hstack([g["fourier"](t, 365.25, 3), g["fourier"](t, 7, 2)])
    E = g["event_flags"](d["dates"])
    B = g["trend_basis"](T, origin - 1, g["TREND_NODE_DAYS"])
    L = g["L_MAX"]
    if g.get("TREND_ANCHOR", True):
        tw = np.concatenate([np.zeros((tw.shape[0], 1)), tw], axis=1)

    nen = icp[:, None] + tw @ B.T                      # (mẫu, T)
    mua = sw @ F.T
    sk = ew @ E.T
    kenh = []
    for c in range(Xs.shape[1]):
        lagm = g["lag_matrix"](Xs[:, c])
        w = lam[:, c][:, None] ** np.arange(L)[None, :]
        w = w / w.sum(axis=1, keepdims=True)
        ad = w @ lagm.T                                # (mẫu, T)
        ad = np.maximum(ad, 1e-6)
        kenh.append(beta[:, c][:, None] * ad ** ss[:, c][:, None] / (ad ** ss[:, c][:, None] + K[:, c][:, None] ** ss[:, c][:, None]))
    recon = nen + mua + sk + sum(kenh)
    err = float(np.abs(recon - mu_post).max())
    print(f"kiểm tra dựng lại: sai lệch lớn nhất giữa tổng thành phần và mu = {err:.2e} (phải rất nhỏ)")

    ys = d["y_scale"]
    comp = {"nen": nen.mean(axis=0) * ys, "mua_vu": mua.mean(axis=0) * ys, "su_kien": sk.mean(axis=0) * ys}
    for c, k in enumerate(kenh):
        comp[f["channels"][c]] = k.mean(axis=0) * ys
    df = pd.DataFrame(comp)
    df.insert(0, "date", pd.to_datetime(d["dates"]))
    df["y_that"] = np.asarray(f["y"], dtype=float)
    df["mu"] = mu_post.mean(axis=0) * ys
    df["split"] = np.where(np.arange(T) < origin, "train", "val")
    out = HERE / "outputs" / "stage1" / a.tag / a.company_id
    out.mkdir(parents=True, exist_ok=True)
    df.to_csv(out / "components.csv", index=False)
    (out / "check.json").write_text(json.dumps(dict(max_abs_diff_recon_vs_mu=err, y_scale=ys, n_draws_used=int(len(sel)),
                                                    channels=f["channels"]), ensure_ascii=False, indent=2), encoding="utf-8")

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    tr = df[df["split"] == "train"].set_index("date")
    r = lambda x: x.rolling(7, center=True, min_periods=1).mean() / 1e3        # trung bình 7 ngày, nghìn tiền tệ
    cur = ""
    try:
        cur = json.loads(next((HERE / "outputs" / "stage1" / "main_custom" / a.company_id).glob("summary.json")).read_text(encoding="utf-8")).get("currency", "") or ""
    except Exception:
        pass
    cols = ["#4C78A8", "#F58518", "#54A24B", "#B279A2", "#E45756", "#72B7B2", "#9D755D", "#BAB0AC", "#FF9DA6"]
    fig, ax = plt.subplots(5, 1, figsize=(10, 11), sharex=True, gridspec_kw={"height_ratios": [1.3, 1, 1, 1, 1.6]})
    ax[0].plot(r(tr["y_that"]), color="black", lw=1.1, label="Doanh thu thực thu")
    ax[0].plot(r(tr["mu"]), color="#d62728", lw=1.1, label="Mô hình (tổng các thành phần)")
    ax[0].legend(frameon=False, fontsize=9, ncol=2, loc="upper left"); ax[0].set_ylabel(f"Doanh thu\n(nghìn {cur}/ngày)")
    ax[1].plot(r(tr["nen"]), color="#555555"); ax[1].set_ylabel("Nền\n(hằng số + xu hướng)")
    ax[2].plot(r(tr["mua_vu"]), color="#2ca02c"); ax[2].axhline(0, color="k", lw=.4); ax[2].set_ylabel("Mùa vụ\n(năm và tuần)")
    ax[3].plot(r(tr["su_kien"]), color="#9467bd"); ax[3].axhline(0, color="k", lw=.4); ax[3].set_ylabel("Sự kiện\n(Black Friday,\nCyber Monday)")
    chs = f["channels"]
    ax[4].stackplot(tr.index, *[r(tr[c]).values for c in chs], labels=[NAMES.get(c, c) for c in chs], colors=cols[:len(chs)])
    ax[4].legend(frameon=False, fontsize=9, ncol=2, loc="upper left"); ax[4].set_ylabel("Các kênh\nquảng cáo (xếp chồng)")
    ax[4].set_xlabel("Ngày (trung bình trượt 7 ngày, tập huấn luyện)")
    for a_ in ax: a_.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(); fig.savefig(out / "decomposition.png", dpi=200)
    print("Đã ghi", out)


if __name__ == "__main__":
    main()
