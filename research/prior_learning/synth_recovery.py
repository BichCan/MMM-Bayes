"""Kiểm tra phục hồi trên dữ liệu giả lập cho giai đoạn 2 (Nhật ký D54; docs/model/prior-learning.md bước 5).

Không dùng ROI posterior thật. Chỉ dùng CẤU TRÚC thật (ngành, kênh, công ty, tỷ trọng chi của 113 cặp sau D48)
và MẪU PRIOR thật của từng cặp (roi_prior_draws.csv), nên không cần commit chốt trước.

Mỗi lần lặp:
  1. Đặt tham số thật (kịch bản trong SCENARIOS), rút θ_i thật theo đúng mô hình D54.
  2. Giả lập "giai đoạn 1": số đo y_i ~ N(θ_i, s_i²), s_i ~ U(s_lo, s_hi); posterior_i ∝ prior thật_i(θ) · N(y_i; θ, s_i²)
     tính trên lưới rồi rút 4.000 mẫu, như roi_draws.csv.
  3. Chạy nguyên quy trình giai đoạn 2 (khớp hỗn hợp chuẩn, chia prior, NUTS).
  4. Ghi: giá trị thật có nằm trong khoảng 90% không, D17.
Đạt khi tỷ lệ phủ của mỗi tham số gần 90% qua các lần lặp, θ_i phủ gần 90%, và D17 đạt.
Với τ thật = 0 (kịch bản no_industry), xem trung vị và phân vị 95% của τ có co về gần 0 không.

Chạy (bayes, research/prior_learning):
  python synth_recovery.py --reps 1          # thử nhanh
  python synth_recovery.py --reps 10         # mặc định 2 kịch bản × 10 lần
"""
from __future__ import annotations

import argparse
import os
import time

import numpy as np
import pandas as pd

from data_io import HERE, load_config
from stage2_lik import fit_gmm_1d, mix_logpdf_np, pair_params, stack
from stage2_meta import SCALARS, build_model, d17, flat, load_data, sample, stage2_opts

# Giá trị thật đặt TRƯỚC, không lấy từ kết quả giai đoạn 1. mu0 = log 2 (ROI 2, như prior mặc định).
SCENARIOS = {
    "base": dict(mu0=np.log(2), tau_industry=0.3, tau_channel=0.6, tau_cell=0.2, tau_company=0.4, b_spend=-0.3, sigma=0.6),
    "no_industry": dict(mu0=np.log(2), tau_industry=0.0, tau_channel=0.6, tau_cell=0.2, tau_company=0.4, b_spend=-0.3, sigma=0.6),
}


def simulate(d, prior_gmm, true, rng, s_lo, s_hi, n_post, grid):
    inds, chs, comps = sorted(d["group"].unique()), sorted(d["channel"].unique()), sorted(d["cid"].unique())
    a = dict(zip(inds, rng.normal(0, true["tau_industry"], len(inds)) if true["tau_industry"] > 0 else np.zeros(len(inds))))
    g = dict(zip(chs, rng.normal(0, true["tau_channel"], len(chs))))
    dd = {(v, c): rng.normal(0, true["tau_cell"]) for v in inds for c in chs}
    u = dict(zip(comps, rng.normal(0, true["tau_company"], len(comps))))
    theta = np.array([true["mu0"] + a[r.group] + g[r.channel] + dd[(r.group, r.channel)] + u[r.cid] + true["b_spend"] * r.x
                      for r in d.itertuples()]) + true["sigma"] * rng.standard_normal(len(d))
    s = rng.uniform(s_lo, s_hi, len(d))
    y = theta + s * rng.standard_normal(len(d))
    posts = []
    step = grid[1] - grid[0]
    for i in range(len(d)):
        w, m, sd = prior_gmm[i]
        lp = mix_logpdf_np(grid, w, m, sd) - 0.5 * ((y[i] - grid) / s[i]) ** 2
        p = np.exp(lp - lp.max())
        p /= p.sum()
        posts.append(rng.choice(grid, n_post, p=p) + rng.uniform(-step / 2, step / 2, n_post))
    realized = dict(tau_industry=float(np.std(list(a.values()))), tau_channel=float(np.std(list(g.values()))),
                    tau_cell=float(np.std(list(dd.values()))), tau_company=float(np.std(list(u.values()))))
    return theta, posts, realized


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=10)
    ap.add_argument("--scenarios", nargs="*", default=list(SCENARIOS))
    ap.add_argument("--variant", default=None)
    ap.add_argument("--tag", default="main_custom")
    ap.add_argument("--s-range", nargs=2, type=float, default=[0.15, 1.2], help="sai số đo s_i trên thang log ROI")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--name", default="synth_recovery", help="tên file kết quả (không ghi đè lượt khác)")
    a = ap.parse_args()
    cfg = load_config()
    os.environ.setdefault("PYTENSOR_FLAGS", f"cxx={cfg['compute']['cxx']}")
    o = stage2_opts(cfg, a.variant)
    df_all, params, d = load_data(cfg, o, a.tag)
    industries, channels = sorted(df_all["group"].unique()), sorted(df_all["channel"].unique())
    center = float(np.log(d["share"]).mean())
    d = d.assign(x=np.log(d["share"]) - center)
    prior_gmm = [(params[i]["wq"], params[i]["mq"], params[i]["sq"]) for i in d["pid"]]
    grid = np.arange(np.log(o["roi_floor"]), 6.0, 0.005)
    out = HERE / cfg["outputs_dir"] / "stage2" / "synth"
    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(a.seed)
    rows = []
    for sc in a.scenarios:
        true = SCENARIOS[sc]
        for rep in range(a.reps):
            t0 = time.time()
            theta, posts, realized = simulate(d, prior_gmm, true, rng, *a.s_range, 4000, grid)
            # mẫu prior: dùng lại GMM prior thật (giống nhau mọi lần); chỉ khớp lại phần posterior
            P = []
            for i, pid in enumerate(d["pid"]):
                pp = dict(params[pid])
                wp, mp, sp, kp = fit_gmm_1d(posts[i], o["gmm_kmax"], seed=i)
                lo, hi = np.quantile(posts[i], o["clamp_prior_quantiles"])
                pp.update(wp=wp, mp=mp, sp=sp, kp=kp, lo=float(lo), hi=float(hi))
                P.append(pp)
            A = stack(P, o["gmm_kmax"])
            idata = sample(build_model(d, A, o, industries, channels), o, a.seed + rep)
            dg = d17(idata, cfg)
            row = dict(scenario=sc, rep=rep, minutes=round((time.time() - t0) / 60, 1), **{f"d17_{k}": v for k, v in dg.items()})
            row.update({f"{k}_realized": v for k, v in realized.items()})   # độ lệch chuẩn thực tế của các hệ số đã rút
            for n in SCALARS:
                if n in idata.posterior:
                    x = flat(idata, n)
                    q05, med, q95 = np.quantile(x, [.05, .5, .95])
                    row.update({f"{n}_true": true[n], f"{n}_med": med, f"{n}_q95": q95,
                                f"{n}_cov90": bool(q05 <= true[n] <= q95)})
            th = flat(idata, "theta")
            lo, hi = np.quantile(th, [.05, .95], axis=0)
            row["theta_cov90"] = float(np.mean((lo <= theta) & (theta <= hi)))
            row["theta_rmse"] = float(np.sqrt(np.mean((np.median(th, 0) - theta) ** 2)))
            rows.append(row)
            pd.DataFrame(rows).to_csv(out / f"{a.name}.csv", index=False)
            print(f"[{sc} {rep + 1}/{a.reps}] D17 {'đạt' if dg['pass'] else 'KHÔNG đạt'} (div {dg['divergences']}), "
                  f"θ phủ 90%: {row['theta_cov90']:.2f}, {row['minutes']} phút", flush=True)
    r = pd.DataFrame(rows)
    cols = [c for c in r.columns if c.endswith("_cov90")]
    print("\nTỷ lệ phủ 90% theo kịch bản (mục tiêu ~0,90):")
    print(r.groupby("scenario")[cols + ["d17_pass"]].mean().round(2).T.to_string())
    print("\nTrung vị posterior (trung bình qua các lần) so với giá trị thật:")
    med = [c for c in r.columns if c.endswith("_med") or c.endswith("_true")]
    print(r.groupby("scenario")[sorted(med)].mean().round(3).T.to_string())


if __name__ == "__main__":
    main()
