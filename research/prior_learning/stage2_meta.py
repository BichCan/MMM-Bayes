"""Giai đoạn 2: mô hình phân cấp chéo trên log ROI (Nhật ký D53, D54; docs/model/prior-learning.md mục 5).

    θ_i = μ0 + α[ngành] + γ[kênh] + δ[ngành, kênh] + u[công ty] + b·x_i + σ·e_i
    dữ liệu: pm.Potential(Σ log L_i(θ_i))   (stage2_lik.py)

x_i = log(tỷ trọng chi của kênh trong công ty), trừ trung bình của tập đang fit.
Mỗi nhóm hệ số (α, γ, δ, u) có độ lệch chuẩn τ riêng học từ dữ liệu: nhóm nào ít tác dụng thì τ co về 0.

Chế độ (chạy trong env conda bayes, thư mục research/prior_learning):
  python stage2_meta.py --mode full                 # fit trên mọi công ty, xuất prior cho công ty mới
  python stage2_meta.py --mode loco                 # leave-one-company-out (D43, mục 7.1)
  python stage2_meta.py --mode loco --variant no_covariate    # phân tích độ nhạy (config.yaml stage2.sensitivity)
Dữ liệu thật chỉ chạy khi config.yaml và docs/model/prior-learning.md đã commit, không còn thay đổi (D43).
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import subprocess
import time
from pathlib import Path

import numpy as np
import pandas as pd

from data_io import HERE, load_config
from diagnostics import ess_bulk, ess_tail, hdi, rhat
from stage2_lik import lik_params_cached, loglik_np, stack

HDI_Z = 1.881   # z của HDI 94% phân phối chuẩn, như backend (lognormal_from)
SCALARS = ["mu0", "tau_industry", "tau_channel", "tau_cell", "tau_company", "b_spend", "sigma"]


# ---------- cấu hình ----------
def stage2_opts(cfg: dict, variant: str | None) -> dict:
    o = copy.deepcopy(cfg["stage2"])
    if variant:
        sens = o.get("sensitivity", {})
        if variant not in sens:
            raise SystemExit(f"Không có biến thể '{variant}' trong stage2.sensitivity: {list(sens)}")
        for k, v in sens[variant].items():
            if isinstance(v, dict) and isinstance(o.get(k), dict):
                o[k].update(v)
            else:
                o[k] = v
    return o


def check_precommit(force_skip: bool) -> dict:
    """D43: config và tài liệu phải đã commit và không đổi trước khi chạy dữ liệu thật."""
    repo = HERE.parents[1]
    files = ["docs/model/prior-learning.md", "research/prior_learning/config.yaml"]
    info = dict(checked=not force_skip)
    try:
        dirty = subprocess.run(["git", "-C", str(repo), "status", "--porcelain", "--", *files],
                               capture_output=True, text=True, check=True).stdout.strip()
        commit = subprocess.run(["git", "-C", str(repo), "log", "-1", "--format=%H %cI", "--", files[1]],
                                capture_output=True, text=True, check=True).stdout.strip()
    except Exception as e:  # noqa: BLE001
        dirty, commit = f"không chạy được git: {e}", ""
    info.update(commit=commit, dirty=dirty)
    if not force_skip and (dirty or not commit):
        raise SystemExit("D43: chưa có commit chốt trước, hoặc config.yaml / docs/model/prior-learning.md còn thay đổi chưa commit.\n"
                         f"{dirty or 'config.yaml chưa từng được commit'}")
    return info


# ---------- dữ liệu ----------
def load_data(cfg: dict, o: dict, tag: str):
    root = HERE / cfg["outputs_dir"]
    df, params = lik_params_cached(root / "stage1" / tag, root / "stage2" / f"_lik_cache_{tag}.npz",
                                   o["roi_floor"], o["gmm_kmax"], o["clamp_prior_quantiles"])
    df["pid"] = np.arange(len(df))
    keep = df["share"] >= o["min_spend_share"]                                     # D48
    if o.get("exclude_contraction_c"):                                              # độ nhạy D44 (a): thang ROI
        keep &= df["ratio_roi"] <= 1 - o["exclude_contraction_c"]
    return df, params, df[keep].reset_index(drop=True)


# ---------- mô hình ----------
def build_model(d: pd.DataFrame, A: dict, o: dict, industries: list, channels: list):
    import pymc as pm
    from stage2_lik import loglik_pt

    P = o["priors"]
    vi = d["group"].map({v: i for i, v in enumerate(industries)}).to_numpy()
    ci = d["channel"].map({c: i for i, c in enumerate(channels)}).to_numpy()
    comps = sorted(d["cid"].unique())
    ki = d["cid"].map({k: i for i, k in enumerate(comps)}).to_numpy()
    x = d["x"].to_numpy()
    coords = dict(industry=industries, channel=channels, company=comps, pair=np.arange(len(d)))
    with pm.Model(coords=coords) as m:
        import pytensor.tensor as pt
        st = o.get("structure", {})          # D55: bật/tắt từng tầng để so sánh cấu trúc

        def on(k):
            return bool(st.get(k, True))

        mu0 = pm.Normal("mu0", P["mu0"][0], P["mu0"][1])
        if not on("industry"):
            a = pt.zeros(len(industries))
        elif o["industry_effect"] == "random":
            if o.get("tau_industry_prior", "halfnormal") == "halfcauchy":   # Gelman 2006: ít nhóm (3 ngành)
                tau_a = pm.HalfCauchy("tau_industry", P["tau_industry"])
            else:
                tau_a = pm.HalfNormal("tau_industry", P["tau_industry"])
            a = pm.Deterministic("a", tau_a * pm.Normal("a_z", 0, 1, dims="industry"), dims="industry")
        else:   # hiệu ứng cố định (D42 cũ), dùng cho độ nhạy
            a = pm.Normal("a", 0, P["industry_fixed_sd"], dims="industry")
        if on("channel"):
            tau_g = pm.HalfNormal("tau_channel", P["tau_channel"])
            g = pm.Deterministic("g", tau_g * pm.Normal("g_z", 0, 1, dims="channel"), dims="channel")
        else:
            g = pt.zeros(len(channels))
        if on("cell"):
            tau_d = pm.HalfNormal("tau_cell", P["tau_cell"])
            dd = pm.Deterministic("d", tau_d * pm.Normal("d_z", 0, 1, dims=("industry", "channel")), dims=("industry", "channel"))
        else:
            dd = pt.zeros((len(industries), len(channels)))
        if on("company"):
            tau_u = pm.HalfNormal("tau_company", P["tau_company"])
            u = pm.Deterministic("u", tau_u * pm.Normal("u_z", 0, 1, dims="company"), dims="company")
        else:
            u = pt.zeros(len(comps))
        b = pm.Normal("b_spend", 0, P["b_spend"]) if o["covariate"] == "log_spend_share" else 0.0
        if o["sigma_prior"] == "halfcauchy":
            sigma = pm.HalfCauchy("sigma", P["sigma"])
        else:
            sigma = pm.HalfNormal("sigma", P["sigma"])
        if o["noise"] == "student_t":
            e = pm.StudentT("e_z", nu=o["noise_nu"], mu=0, sigma=1, dims="pair")
        else:
            e = pm.Normal("e_z", 0, 1, dims="pair")
        eta = mu0 + a[vi] + g[ci] + dd[vi, ci] + u[ki] + b * x
        theta = pm.Deterministic("theta", eta + sigma * e, dims="pair")
        pm.Potential("lik", loglik_pt(theta, A).sum())
    return m


def sample(m, o: dict, seed: int):
    import pymc as pm
    s = o["sampler"]
    with m:
        return pm.sample(chains=s["chains"], tune=s["tune"], draws=s["draws"], target_accept=s["target_accept"],
                         random_seed=seed, cores=min(s["chains"], os.cpu_count() or 1), progressbar=True)


def d17(idata, cfg: dict) -> dict:
    post = idata.posterior
    worst = dict(max_rhat=0.0, min_ess_bulk=np.inf, min_ess_tail=np.inf)
    for v in post.data_vars:
        if v == "theta" or (v in ("a", "g", "d", "u") and f"{v}_z" in post):   # Deterministic: đã kiểm qua biến gốc
            continue
        arr = post[v].values.reshape(post.sizes["chain"], post.sizes["draw"], -1)
        for j in range(arr.shape[2]):
            x = arr[:, :, j]
            rh = rhat(x)
            if rh > worst["max_rhat"]:
                worst["worst_rhat_param"] = f"{v}[{j}]" if arr.shape[2] > 1 else v
            worst["max_rhat"] = max(worst["max_rhat"], rh)
            worst["min_ess_bulk"] = min(worst["min_ess_bulk"], ess_bulk(x))
            worst["min_ess_tail"] = min(worst["min_ess_tail"], ess_tail(x))
    nd = int(idata.sample_stats["diverging"].sum())
    D = cfg["diagnostics"]
    worst = {k: (v if isinstance(v, str) else float(v)) for k, v in worst.items()}
    worst["divergences"] = nd
    st = idata.sample_stats            # target_accept cao làm bước nhỏ: theo dõi số bước và tỷ lệ chạm độ sâu cây tối đa
    if "tree_depth" in st:
        worst["tree_depth_mean"] = float(st["tree_depth"].mean())
    if "reached_max_treedepth" in st:
        worst["share_max_treedepth"] = float(st["reached_max_treedepth"].mean())
    worst["pass"] = bool(worst["max_rhat"] < D["rhat_max"] and worst["min_ess_bulk"] >= D["ess_min"]
                         and worst["min_ess_tail"] >= D["ess_min"] and nd <= D["divergences_max"])
    return worst


def flat(idata, name):
    v = idata.posterior[name]
    return v.values.reshape(-1, *v.shape[2:])


def new_company_draws(idata, o, industries, channels, v, c, x, seed):
    """Mẫu log ROI của một công ty MỚI thuộc ngành v, kênh c, với x (đã trừ tâm)."""
    rng = np.random.default_rng(seed)
    vi, ci = industries.index(v), channels.index(c)
    post = idata.posterior

    def part(name, *idx):   # tầng bị tắt (D55) thì bằng 0
        return flat(idata, name)[(slice(None),) + idx] if name in post else 0.0

    mu0 = flat(idata, "mu0")
    S = len(mu0)
    e = rng.standard_t(o["noise_nu"], S) if o["noise"] == "student_t" else rng.standard_normal(S)
    return (mu0 + part("a", vi) + part("g", ci) + part("d", vi, ci) + part("b_spend") * x
            + part("tau_company") * rng.standard_normal(S) + flat(idata, "sigma") * e)


def variance_components(idata) -> pd.DataFrame:
    """D55, Gelman 2005 mục 3.5: độ lệch chuẩn siêu quần thể (τ) và độ lệch chuẩn thực tế của các hệ số đang có."""
    rows = []
    for name, tau, label in (("a", "tau_industry", "ngành"), ("g", "tau_channel", "kênh"),
                             ("d", "tau_cell", "ngành × kênh"), ("u", "tau_company", "công ty")):
        if name not in idata.posterior:
            continue
        x = flat(idata, name)
        fin = x.reshape(len(x), -1).std(axis=1)
        r = dict(tang=label, n_levels=int(x.reshape(len(x), -1).shape[1]),
                 sd_finite_median=float(np.median(fin)), sd_finite_q05=float(np.quantile(fin, .05)),
                 sd_finite_q95=float(np.quantile(fin, .95)))
        if tau in idata.posterior:
            t = flat(idata, tau)
            r.update(tau_median=float(np.median(t)), tau_q05=float(np.quantile(t, .05)), tau_q95=float(np.quantile(t, .95)))
        rows.append(r)
    s = flat(idata, "sigma")
    rows.append(dict(tang="cặp (σ)", tau_median=float(np.median(s)), tau_q05=float(np.quantile(s, .05)),
                     tau_q95=float(np.quantile(s, .95))))
    return pd.DataFrame(rows)


def scalar_summary(idata) -> dict:
    out = {}
    for n in SCALARS:
        if n in idata.posterior:
            x = flat(idata, n)
            out[n] = dict(median=float(np.median(x)), q05=float(np.quantile(x, .05)), q95=float(np.quantile(x, .95)))
    return out


# ---------- chế độ ----------
def run_full(cfg, o, df_all, params, d, industries, channels, out, seed):
    center = float(np.log(d["share"]).mean())
    d = d.assign(x=np.log(d["share"]) - center)
    A = stack([params[i] for i in d["pid"]], o["gmm_kmax"])
    t0 = time.time()
    idata = sample(build_model(d, A, o, industries, channels), o, seed)
    diag = d17(idata, cfg)
    rows = []
    for v in industries:
        for c in channels:
            sub = d[d["channel"] == c]
            x_ref = float(np.median(sub["x"])) if len(sub) else 0.0
            r = np.exp(new_company_draws(idata, o, industries, channels, v, c, x_ref, seed))
            lo, hi = hdi(r)
            rows.append(dict(industry=v, channel=c, median=float(np.median(r)), hdi_low=lo, hdi_high=hi,
                             n_companies=int(((d["group"] == v) & (d["channel"] == c)).sum()),
                             n_companies_channel=int(len(sub)), share_ref=float(np.exp(x_ref + center))))
    pri = pd.DataFrame(rows)
    pri.to_csv(out / "learned_priors.csv", index=False)
    idata.to_netcdf(out / "idata.nc")
    vc = variance_components(idata)
    vc.to_csv(out / "variance_components.csv", index=False)
    print(vc.round(3).to_string(index=False))
    summ = dict(n_pairs=len(d), n_companies=int(d["cid"].nunique()), x_center=center, D17=diag,
                scalars=scalar_summary(idata), seconds=round(time.time() - t0))
    (out / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summ, ensure_ascii=False, indent=2))
    print(pri.round(3).to_string(index=False))


def run_loco(cfg, o, df_all, params, d, industries, channels, out, seed, only=None, redo=False):
    dp = cfg["default_prior_roi"]
    s_d = (np.log(dp["hdi_high"]) - np.log(dp["hdi_low"])) / (2 * HDI_Z)
    rng = np.random.default_rng(seed)
    rows, diags = [], []
    comps = only or sorted(d["cid"].unique())
    # Chạy tiếp nếu lượt trước bị dừng giữa chừng: giữ kết quả các công ty đã xong, chỉ fit phần còn lại.
    # Không đổi kết quả: mỗi công ty fit độc lập với cùng seed, cùng cấu hình.
    if (out / "loco_d17.csv").exists() and (out / "loco_pairs.csv").exists():
        old_d = pd.read_csv(out / "loco_d17.csv")
        old_p = pd.read_csv(out / "loco_pairs.csv")
        done = set(old_d["cid"]) & set(old_p["cid"])
        if redo and only:                     # chạy lại các công ty trong --only: bỏ kết quả cũ của chúng (bản cũ lưu *_before_redo.csv)
            old_d[old_d["cid"].isin(only)].to_csv(out / "loco_d17_before_redo.csv", index=False,
                                                  mode="a", header=not (out / "loco_d17_before_redo.csv").exists())
            old_p[old_p["cid"].isin(only)].to_csv(out / "loco_pairs_before_redo.csv", index=False,
                                                  mode="a", header=not (out / "loco_pairs_before_redo.csv").exists())
            done -= set(only)
        diags = old_d[old_d["cid"].isin(done)].to_dict("records")
        rows = old_p[old_p["cid"].isin(done)].to_dict("records")
        if done:
            print(f"Chạy tiếp: đã có {len(done)} công ty, còn {len([c for c in comps if c not in done])}", flush=True)
        comps = [c for c in comps if c not in done]
    for j, k in enumerate(comps, 1):
        t0 = time.time()
        tr, te = d[d["cid"] != k], d[d["cid"] == k]
        center = float(np.log(tr["share"]).mean())
        tr = tr.assign(x=np.log(tr["share"]) - center)
        te = te.assign(x=np.log(te["share"]) - center)
        A = stack([params[i] for i in tr["pid"]], o["gmm_kmax"])
        idata = sample(build_model(tr, A, o, industries, channels), o, seed)
        dg = d17(idata, cfg)
        diags.append(dict(cid=k, **dg))
        for _, r in te.iterrows():
            P = params[r["pid"]]
            th = new_company_draws(idata, o, industries, channels, r["group"], r["channel"], r["x"], seed)
            rk = np.random.default_rng([seed, int(k[:8], 16)])          # theo công ty: chạy tiếp vẫn tái lập được
            th_def = rk.normal(np.log(dp["median"]), s_d, len(th))
            ll, ld = loglik_np(th, P), loglik_np(th_def, P)
            lpd = float(np.log(np.mean(np.exp(ll - ll.max()))) + ll.max())
            lpd_def = float(np.log(np.mean(np.exp(ld - ld.max()))) + ld.max())
            # Độ phủ và độ rộng theo xấp xỉ chuẩn (mục 7.1, bước 3)
            prec = 1 / P["post_var"] - 1 / P["prior_var"]
            if prec > 0:
                s2 = 1 / prec
                yhat = s2 * (P["post_mean"] / P["post_var"] - P["prior_mean"] / P["prior_var"])
            else:
                s2, yhat = np.nan, np.nan
            half = HDI_Z * np.sqrt(np.var(th) + s2)
            half_def = HDI_Z * np.sqrt(s_d ** 2 + s2)
            rows.append(dict(cid=k, group=r["group"], channel=r["channel"], share=r["share"],
                             lpd_learned=lpd, lpd_default=lpd_def, lpd_diff=lpd - lpd_def,
                             yhat=yhat, shat=np.sqrt(s2), pred_mean=float(np.mean(th)), pred_sd=float(np.std(th)),
                             covered_learned=bool(abs(yhat - np.mean(th)) <= half) if np.isfinite(yhat) else None,
                             covered_default=bool(abs(yhat - np.log(dp["median"])) <= half_def) if np.isfinite(yhat) else None,
                             width_learned=2 * half, width_default=2 * half_def, d17_pass=dg["pass"]))
        pd.DataFrame(rows).to_csv(out / "loco_pairs.csv", index=False)
        pd.DataFrame(diags).to_csv(out / "loco_d17.csv", index=False)
        print(f"({j}/{len(comps)}) {k[:8]}: {len(te)} cặp, D17 {'đạt' if dg['pass'] else 'KHÔNG đạt'}, "
              f"{(time.time() - t0) / 60:.1f} phút", flush=True)
    res = pd.DataFrame(rows)
    if len(res):
        by = res.groupby("channel").agg(n=("cid", "size"), lpd_diff_mean=("lpd_diff", "mean"),
                                        share_better=("lpd_diff", lambda s: float((s > 0).mean())),
                                        cover_learned=("covered_learned", "mean"), cover_default=("covered_default", "mean"),
                                        width_learned=("width_learned", "median"), width_default=("width_default", "median"))
        by.to_csv(out / "loco_by_channel.csv")
        print(by.round(3).to_string())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["full", "loco"], required=True)
    ap.add_argument("--variant", default=None, help="tên biến thể trong config stage2.sensitivity")
    ap.add_argument("--tag", default="main_custom")
    ap.add_argument("--only", nargs="*", help="LOCO chỉ cho các công ty này (để thử)")
    ap.add_argument("--skip-precommit-check", action="store_true", help="CHỈ để thử code; kết quả bị đánh dấu")
    ap.add_argument("--redo", action="store_true", help="LOCO: chạy lại các công ty trong --only dù đã có kết quả")
    ap.add_argument("--target-accept", type=float, default=None, help="ghi đè sampler (chạy lại lần fit trượt D17)")
    ap.add_argument("--draws", type=int, default=None, help="ghi đè số mẫu mỗi chain")
    a = ap.parse_args()
    cfg = load_config()
    os.environ.setdefault("PYTENSOR_FLAGS", f"cxx={cfg['compute']['cxx']}")
    o = stage2_opts(cfg, a.variant)
    pre = check_precommit(a.skip_precommit_check)
    df_all, params, d = load_data(cfg, o, a.tag)
    industries = sorted(df_all["group"].unique())
    channels = sorted(df_all["channel"].unique())
    out = HERE / cfg["outputs_dir"] / "stage2" / (a.variant or "main") / a.mode
    out.mkdir(parents=True, exist_ok=True)
    if a.target_accept:
        o["sampler"]["target_accept"] = a.target_accept
    if a.draws:
        o["sampler"]["draws"] = a.draws
    info_path = out / "run_info.json"
    if info_path.exists():                     # không ghi đè thông tin của lượt đầu (bằng chứng chốt trước)
        info_path = out / f"run_info_{time.strftime('%Y%m%d_%H%M%S')}.json"
    info_path.write_text(json.dumps(dict(precommit=pre, variant=a.variant, opts=o, tag=a.tag,
                                                       n_pairs_all=len(df_all), n_pairs_used=len(d)),
                                                  ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    seed = o["sampler"]["random_seed"]
    if a.mode == "full":
        run_full(cfg, o, df_all, params, d, industries, channels, out, seed)
    else:
        run_loco(cfg, o, df_all, params, d, industries, channels, out, seed, a.only, a.redo)


if __name__ == "__main__":
    main()
