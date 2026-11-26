"""Giai đoạn 1 (docs/model/prior-learning.md, mục 4): fit MMM PyMC-Marketing cho MỘT công ty, chỉ trên train.

Đầu ra trong outputs/stage1/<tag>/<company_id>/:
  roi_draws.csv  : mẫu ROI từng kênh, kind = prior (prior predictive) hoặc posterior
  summary.json   : chẩn đoán D17, thời gian, kênh, tóm tắt ROI, kiểm tra prior predictive của doanh thu
ROI = tổng đóng góp kênh (thang gốc) trên kỳ train / tổng chi của kênh trên kỳ train.
Prior và posterior dùng CÙNG công thức, để giai đoạn 2 chia prior ra được (D44).

Ví dụ:
  uv run python stage1_fit.py cbfad6a94039777963af80fff33d7502 --channels baseline --tag bridge
  uv run python stage1_fit.py 7b931b65f91d4ae452ad55dd221c1072 --channels all --tag pilot
  thêm --quick để chạy thử nhanh (2 chain, 200 + 200)
"""
from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd

from data_io import HERE, load_company, load_config
from diagnostics import ess_bulk, ess_tail, hdi, rhat


def setup_compiler(cfg: dict) -> None:
    """Phải gọi TRƯỚC khi import pytensor/pymc."""
    cxx = (cfg.get("compute") or {}).get("cxx")
    if cxx:
        cxx = str(cxx).replace("\\", "/")
        flags = [f for f in os.environ.get("PYTENSOR_FLAGS", "").split(",") if f and not f.startswith("cxx=")]
        os.environ["PYTENSOR_FLAGS"] = ",".join(flags + [f"cxx={cxx}"])
        os.environ["PATH"] = str(Path(cxx).parent) + os.pathsep + os.environ.get("PATH", "")


def baseline_channels(df: pd.DataFrame, channels: list[str], min_share: float = 0.5, max_n: int = 3) -> list[str]:
    """Đúng quy tắc của notebook baseline: chi ở >= 50% số ngày, lấy tối đa 3 kênh chi nhiều nhất."""
    share = {c: float((df[c].fillna(0) > 0).mean()) for c in channels}
    ok = [c for c in channels if share[c] >= min_share]
    return sorted(ok, key=lambda c: -float(df[c].fillna(0).sum()))[:max_n]


def build_mmm(cfg: dict, channels: list[str], controls: list[str], n_days: int, r: float):
    """r = trung vị doanh thu > 0 / max doanh thu (train). Baseline chia y cho trung vị, thư viện chia cho max,
    nên prior của baseline nhân r để cùng độ lớn trên thang của thư viện."""
    from pymc_extras.prior import Prior
    from pymc_marketing.mmm import MMM, GeometricAdstock, HillSaturation
    from pymc_marketing.mmm.additive_effect import FourierEffect, LinearTrendEffect
    from pymc_marketing.mmm.fourier import WeeklyFourier
    from pymc_marketing.mmm.linear_trend import LinearTrend

    if cfg["spend_scaling"] != "max":
        raise NotImplementedError("Chỉ cài scale 'max' (D45 đã chốt).")
    if cfg["saturation"]["fix_slope"]:
        raise NotImplementedError("D45 đã chốt slope tự do.")

    # Prior hình dạng theo baseline (D14, D45): kết luận ablation dùng chính các prior này
    adstock = GeometricAdstock(l_max=cfg["adstock"]["l_max"],
                               priors={"alpha": Prior("Beta", alpha=2, beta=2, dims="channel")})
    saturation = HillSaturation(priors={"slope": Prior("Gamma", alpha=3, beta=2, dims="channel"),
                                        "kappa": Prior("Beta", alpha=2, beta=2, dims="channel"),
                                        "beta": Prior("HalfNormal", sigma=0.5 * r, dims="channel")})
    # Student-t (D23). Baseline: nu = 1 + Gamma(2, 0.1); Prior không cộng hằng số được nên dùng Gamma(2, 0.1),
    # P(nu < 1) khoảng 0,5%. sigma giữ mặc định thư viện (HalfNormal(2) trên y chia max).
    # Prior phần nền quy đổi từ baseline (D14) sang thang chia max: intercept N(0,5; 0,5), Fourier N(0; 0,1),
    # cờ sự kiện N(0; 0,3), sigma HalfNormal(0,3) (baseline: sigma_rel x mức nền, mức nền ~1 trên thang trung vị).
    likelihood = Prior("StudentT", nu=Prior("Gamma", alpha=2, beta=0.1),
                       sigma=Prior("HalfNormal", sigma=0.3 * r), dims="date")
    mmm = MMM(date_column="date", channel_columns=channels, target_column="y",
              adstock=adstock, saturation=saturation, control_columns=controls or None,
              yearly_seasonality=cfg["seasonality"]["yearly_fourier_order"],
              model_config={"likelihood": likelihood,
                            "intercept": Prior("Normal", mu=0.5 * r, sigma=0.5 * r),
                            "gamma_control": Prior("Normal", mu=0, sigma=0.3 * r, dims="control"),
                            "gamma_fourier": Prior("Normal", mu=0, sigma=0.1 * r, dims="fourier_mode")})
    mmm.mu_effects.append(FourierEffect(fourier=WeeklyFourier(n_order=cfg["seasonality"]["weekly_fourier_order"],
                                                              prefix="weekly", prior=Prior("Normal", mu=0, sigma=0.1 * r))))
    n_cp = max(1, n_days // cfg["trend"]["changepoint_spacing_days"])
    # Trend thư viện = (tổng delta của các điểm gãy đã qua) x t, t trong [0, 1]. Chọn b để độ lệch trend cuối kỳ
    # khoảng 0,3 (thang trung vị) như nút trend của baseline: sd(tổng n_cp Laplace(b)) = b*sqrt(2*n_cp). Quy đổi xấp xỉ.
    b_delta = 0.3 * r / np.sqrt(2 * n_cp)
    trend = LinearTrend(n_changepoints=n_cp, prefix="trend",
                        priors={"delta": Prior("Laplace", mu=0, b=b_delta, dims="trend_changepoint")})
    mmm.mu_effects.append(LinearTrendEffect(trend=trend, prefix="trend"))
    return mmm


def baseline_event_flags(dates: pd.Series) -> pd.DataFrame:
    """Đúng 2 cờ của notebook baseline: Black Friday; Thanksgiving -> Cyber Monday."""
    d = pd.DatetimeIndex(dates)
    bf, tcm = np.zeros(len(d)), np.zeros(len(d))
    for i, dt in enumerate(d):
        nov = pd.Timestamp(dt.year, 11, 1)
        tg = nov + pd.Timedelta(days=(3 - nov.weekday()) % 7 + 21)
        bf[i] = float(dt == tg + pd.Timedelta(days=1))
        tcm[i] = float(tg <= dt <= tg + pd.Timedelta(days=4))
    return pd.DataFrame({"ev_black_friday": bf, "ev_thanksgiving_cyber_monday": tcm}, index=dates.index)


def _ds(node):
    return node.to_dataset() if hasattr(node, "to_dataset") else node


def roi_from(group, spend: pd.Series, channels: list[str]) -> np.ndarray:
    """(chain, draw, channel) ROI từ channel_contribution_original_scale (date x channel)."""
    da = _ds(group)["channel_contribution_original_scale"]
    tot = da.sum("date").transpose("chain", "draw", "channel").sel(channel=channels).values
    return tot / spend[channels].values[None, None, :]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("company_id")
    ap.add_argument("--channels", choices=["all", "baseline"], default="all")
    ap.add_argument("--tag", default="pilot")
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--prior-samples", type=int, default=1000)
    ap.add_argument("--events", choices=["config", "baseline"], default="config",
                    help="config = biến kiểm soát trong config.yaml; baseline = 2 cờ của notebook baseline (cho bridge)")
    a = ap.parse_args()

    cfg = load_config()
    setup_compiler(cfg)
    import pytensor
    print("pytensor cxx =", repr(pytensor.config.cxx))
    if not pytensor.config.cxx:
        raise SystemExit("Không tìm thấy g++: điền compute.cxx trong config.yaml (dùng dấu /).")

    df, info = load_company(a.company_id, cfg, split="train")
    channels = info["channels"] if a.channels == "all" else baseline_channels(df, info["channels"])
    controls = info["controls"]
    if a.events == "baseline":
        df = pd.concat([df.drop(columns=controls), baseline_event_flags(df["date"])], axis=1)
        controls = ["ev_black_friday", "ev_thanksgiving_cyber_monday"]
    X = df[["date"] + channels + controls].copy()
    y = df["y"].astype(float)
    spend = X[channels].fillna(0).sum()
    X[channels] = X[channels].fillna(0.0)

    out = (HERE / cfg["outputs_dir"] / "stage1" / a.tag / a.company_id)
    out.mkdir(parents=True, exist_ok=True)
    s = cfg["sampler"]
    kw = dict(chains=2, tune=200, draws=200) if a.quick else dict(chains=s["chains"], tune=s["tune"], draws=s["draws"])

    r = float(np.median(y[y > 0]) / y.max())
    mmm = build_mmm(cfg, channels, controls, len(df), r)
    mmm.build_model(X, y)
    mmm.add_original_scale_contribution_variable(var=["channel_contribution", "y"])

    t0 = time.time()
    # Gọi thẳng PyMC trên mô hình đã dựng: hàm bọc của thư viện đòi nhóm prior_predictive có chiều chain
    import pymc as pm
    with mmm.model:
        pp = pm.sample_prior_predictive(draws=a.prior_samples, random_seed=s["random_seed"],
                                        var_names=["channel_contribution_original_scale", "y_original_scale", "y"])
    t_prior = time.time() - t0
    prior = _ds(pp["prior"] if "prior" in pp else pp.prior)
    roi_prior = roi_from(prior, spend, channels)
    if "y_original_scale" in prior:
        y_prior = prior["y_original_scale"]
    else:
        ppg = _ds(pp["prior_predictive"] if "prior_predictive" in pp else pp.prior_predictive)
        y_prior = ppg["y_original_scale"] if "y_original_scale" in ppg else ppg["y"]
    prior_mean_level = y_prior.mean("date").values.ravel()
    med_y = float(np.median(y[y > 0]))
    prior_check = dict(median_y_train=med_y,
                       prior_mean_level_q05_q50_q95=[float(v) for v in np.quantile(prior_mean_level, [.05, .5, .95])],
                       share_in_0_2x_5x=float(np.mean((prior_mean_level > 0.2 * med_y) & (prior_mean_level < 5 * med_y))))

    t0 = time.time()
    mmm.fit(X, y, progressbar=True, random_seed=s["random_seed"], target_accept=s["target_accept"], **kw)
    t_fit = time.time() - t0
    post = _ds(mmm.idata["posterior"] if "posterior" in mmm.idata else mmm.idata.posterior)
    stats = _ds(mmm.idata["sample_stats"] if "sample_stats" in mmm.idata else mmm.idata.sample_stats)
    if "channel_contribution_original_scale" not in post:
        raise SystemExit("Posterior thiếu channel_contribution_original_scale: fit() đã dựng lại mô hình. Báo lại để sửa.")
    roi_post = roi_from(post, spend, channels)

    # Chẩn đoán D17 trên tham số không theo ngày (bỏ các biến có chiều date)
    diag = {}
    for v in post.data_vars:
        da = post[v]
        if "date" in da.dims:
            continue
        other = [d for d in da.dims if d not in ("chain", "draw")]
        arr = da.transpose("chain", "draw", *other).values.reshape(da.sizes["chain"], da.sizes["draw"], -1)
        for j in range(arr.shape[2]):
            x = arr[:, :, j]
            diag[f"{v}[{j}]" if arr.shape[2] > 1 else v] = (rhat(x), ess_bulk(x), ess_tail(x))
    dtab = pd.DataFrame(diag, index=["rhat", "ess_bulk", "ess_tail"]).T
    ndiv = int(stats["diverging"].sum())
    nuts = {k: float(stats[v].mean()) for k, v in (("tree_depth_mean", "tree_depth"), ("n_steps_mean", "n_steps"))
            if v in stats}
    if "tree_depth" in stats:
        nuts["share_at_max_treedepth"] = float((stats["tree_depth"] >= int(stats["tree_depth"].max())).mean())
    d17 = dict(max_rhat=float(dtab["rhat"].max()), min_ess_bulk=float(dtab["ess_bulk"].min()),
               min_ess_tail=float(dtab["ess_tail"].min()), divergences=ndiv)
    d17["pass"] = bool(d17["max_rhat"] < cfg["diagnostics"]["rhat_max"] and d17["min_ess_bulk"] >= cfg["diagnostics"]["ess_min"]
                       and d17["min_ess_tail"] >= cfg["diagnostics"]["ess_min"] and ndiv <= cfg["diagnostics"]["divergences_max"])
    dtab.to_csv(out / "diagnostics.csv")

    rows, roi_sum = [], {}
    for c_i, ch in enumerate(channels):
        rp, rq = roi_post[:, :, c_i].ravel(), roi_prior[:, :, c_i].ravel()
        lp, lq = np.log(np.maximum(rp, 1e-12)), np.log(np.maximum(rq, 1e-12))
        hp, hq = hdi(lp, cfg["stage2"]["hdi_prob"]), hdi(lq, cfg["stage2"]["hdi_prob"])
        roi_sum[ch] = dict(median=float(np.median(rp)), hdi94=list(hdi(rp)),
                           prior_median=float(np.median(rq)), prior_hdi94=list(hdi(rq)),
                           log_hdi_width_ratio_post_over_prior=float((hp[1] - hp[0]) / (hq[1] - hq[0])),
                           spend_train=float(spend[ch]))
        rows += [dict(channel=ch, kind="posterior", draw=i, roi=v) for i, v in enumerate(rp)]
        rows += [dict(channel=ch, kind="prior", draw=i, roi=v) for i, v in enumerate(rq)]
    pd.DataFrame(rows).to_csv(out / "roi_draws.csv", index=False)

    summary = dict(company_id=a.company_id, group=info["group"], currency=info["currency"], tag=a.tag,
                   channel_mode=a.channels, channels=channels, controls=controls, n_days=len(df),
                   sampler=kw | {"target_accept": s["target_accept"]}, quick=a.quick,
                   seconds_prior=round(t_prior), seconds_fit=round(t_fit), nuts=nuts, scale_ratio_r=r,
                   events=a.events, D17=d17,
                   prior_check=prior_check, roi=roi_sum)
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: summary[k] for k in ("channels", "seconds_fit", "nuts", "D17", "prior_check")}, ensure_ascii=False, indent=2))
    print(pd.DataFrame(roi_sum).T[["median", "hdi94", "log_hdi_width_ratio_post_over_prior"]].to_string())
    print("Đã ghi", out)


if __name__ == "__main__":
    main()
