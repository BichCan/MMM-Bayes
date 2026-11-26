"""Giai đoạn 1 bằng MÔ HÌNH TỰ DỰNG (baseline H0), thay PyMC-Marketing theo D49 (sigma tỷ lệ mức nền phù hợp hơn).

Code mô hình lấy NGUYÊN VĂN từ notebook ablation/baseline_sigma_test.ipynb (đọc dữ liệu, chọn kênh, co giãn,
build_model), chỉ ghi đè cấu hình: H0 (s tự do, scale max, SIGMA_MODE="base"), 1 công ty, fit trên train.
Chạy trong env conda `bayes` (PyMC 5.25.1, cùng môi trường với ablation D45).

Đầu ra giống stage1_fit.py: outputs/stage1/<tag>/<company_id>/{roi_draws.csv, summary.json, diagnostics.csv}
ROI = tổng đóng góp kênh trên kỳ train / tổng chi kênh trên kỳ train, tính bằng cùng một hàm cho prior và posterior.

Ví dụ (trong research/prior_learning, cửa sổ có (bayes)):
  python stage1_fit_custom.py 7b931b65f91d4ae452ad55dd221c1072 --channels all --tag pilot_custom
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "ablation"))
from diagnostics import ess_bulk, ess_tail, hdi, rhat  # noqa: E402
from roi_from_trace import _cells, _pick, roi_draws  # noqa: E402

NB = HERE / "ablation" / "baseline_sigma_test.ipynb"
OUTPUTS = HERE / "outputs"


def load_env(company_id: str, mode: str) -> dict:
    cells = _cells(NB)
    g: dict = {"__name__": "nb"}
    exec(_pick(cells, "# ===== CẤU HÌNH"), g)
    # Ghi đè cấu hình: H0 đã chốt (D45), sigma tỷ lệ mức nền (D49), một công ty
    g.update(HILL_S="free", SPEND_SCALE="max", SIGMA_MODE="base", EXTRA_EVENTS=[], SMOKE_TEST=False,
             N_FOLDS_IN_TRAIN=0, RUN_PRIOR_CHECK=False, SERIES={company_id: company_id[:8]},
             TREND_ANCHOR=True)   # D51: neo nút trend đầu để intercept nhận dạng được
    if mode == "all":        # phương án A: mọi kênh có chi tiêu ở ít nhất 1 ngày của train
        g.update(MIN_SPEND_DAY_SHARE=1e-9, MAX_CHANNELS=99)
    else:                    # quy tắc baseline: >= 50% số ngày, tối đa 3 kênh
        g.update(MIN_SPEND_DAY_SHARE=0.5, MAX_CHANNELS=3)
    exec(_pick(cells, "if DISABLE_BLAS"), g)        # đặt cờ PyTensor và g++ TRƯỚC khi import pymc
    exec(_pick(cells, "def find_file("), g)
    exec(_pick(cells, "def build_frame("), g)
    exec(_pick(cells, "def prepare("), g)             # ô mô hình: import pymc, định nghĩa build_model
    return g


def add_events(g: dict, company_id: str, event_cols: list[str], us_holidays_usd: bool) -> dict:
    """Thêm cờ sự kiện vào sau 2 cờ gốc (Black Friday; Thanksgiving -> Cyber Monday), KHÔNG đổi 2 cờ gốc.

    - event_cols: cột 0/1 có sẵn trong dữ liệu của công ty (vd. christmas_window), hoặc cột người dùng tự gắn.
      Ngày không có trong dữ liệu coi là 0.
    - us_holidays_usd: thêm Memorial Day, Labor Day, July 4 (cửa sổ EVENT_WINDOWS của notebook) CHỈ khi công ty dùng USD (D46).
    Trả về mô tả các cờ đã thêm để ghi vào summary.json.
    """
    if not event_cols and not us_holidays_usd:
        return {}
    C = g["C"]
    sub = g["df"][g["df"][C["ts"]] == company_id].drop_duplicates(C["date"]).set_index(C["date"])
    missing = [c for c in event_cols if c not in sub.columns]
    if missing:
        raise SystemExit(f"{company_id}: không có cột sự kiện {missing} trong dữ liệu")
    cur = str(sub["currency"].iloc[0]) if "currency" in sub.columns else None
    us = ["memorial_day", "labor_day", "july4"] if (us_holidays_usd and cur == "USD") else []
    base_fn = g["event_flags"]

    def event_flags(dates):
        E = base_fn(dates)
        idx = pd.DatetimeIndex(dates)
        cols = [sub[c].reindex(idx).fillna(0).astype(float).to_numpy() for c in event_cols]
        for name in us:
            a, b = g["EVENT_WINDOWS"][name]
            cols.append(np.array([float(g["holiday_date"](name, d.year) + pd.Timedelta(days=a) <= d
                                        <= g["holiday_date"](name, d.year) + pd.Timedelta(days=b)) for d in idx]))
        return np.column_stack([E] + cols) if cols else E

    g["event_flags"] = event_flags          # prepare() tra tên này trong g lúc chạy nên dùng bản mới
    return dict(event_cols=list(event_cols), us_holidays=us, currency=cur)


def params(group, names=("lam", "K", "s", "beta")) -> dict:
    return {n: np.asarray(group[n].values) for n in names if n in group}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("company_id")
    ap.add_argument("--channels", choices=["all", "baseline"], default="all")
    ap.add_argument("--tag", default="main_custom")
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--prior-samples", type=int, default=1000)
    ap.add_argument("--target-accept", type=float, default=None, help="mặc định lấy TARGET_ACCEPT của notebook (0,9)")
    ap.add_argument("--draws", type=int, default=None, help="số mẫu mỗi chain (mặc định DRAWS của notebook, 1000)")
    ap.add_argument("--event-cols", nargs="*", default=[],
                    help="cột 0/1 trong dữ liệu dùng làm cờ sự kiện thêm (vd. christmas_window); mặc định không thêm")
    ap.add_argument("--us-holidays-usd", action="store_true", help="D46: thêm lễ Mỹ chỉ cho công ty dùng USD")
    ap.add_argument("--min-spend-share-fit", type=float, default=0.001,
                    help="D50: bỏ kênh có chi < tỷ lệ này của tổng chi train TRƯỚC khi fit (mặc định 0,1%%; 0 = không bỏ)")
    a = ap.parse_args()

    g = load_env(a.company_id, a.channels)
    events_extra = add_events(g, a.company_id, a.event_cols, a.us_holidays_usd)
    if a.target_accept:
        g["TARGET_ACCEPT"] = a.target_accept
    pm, pytensor = g["pm"], g["pytensor"]
    if not pytensor.config.cxx:
        raise SystemExit("PyTensor không tìm thấy g++: kiểm tra CXX_PATH trong notebook.")
    f = g["FR"][a.company_id]
    origin = f["T_train"]
    # D50: bỏ kênh gần như không chi (không có thông tin, gây divergence), ghi lại kênh bị bỏ
    sp = f["X"][:origin].sum(axis=0)
    keep = [i for i in range(len(f["channels"])) if sp[i] / sp.sum() >= a.min_spend_share_fit]
    dropped_fit = {f["channels"][i]: float(sp[i] / sp.sum()) for i in range(len(f["channels"])) if i not in keep}
    f = dict(f, X=f["X"][:, keep], channels=[f["channels"][i] for i in keep])
    d = g["prepare"](f, origin)
    channels = list(f["channels"])
    out = OUTPUTS / "stage1" / a.tag / a.company_id
    out.mkdir(parents=True, exist_ok=True)

    model = g["build_model"](d, media=True)
    t0 = time.time()
    with model:
        pri = pm.sample_prior_predictive(draws=a.prior_samples, random_seed=g["SEED"], var_names=["lam", "K", "s", "beta", "mu"])
    t_prior = time.time() - t0
    prior = pri.prior
    pp = params(prior)
    roi_prior = np.stack([roi_draws(g, d, pp, c, None).ravel() for c in range(len(channels))], axis=1)
    level = (prior["mu"].values[..., :origin] * d["y_scale"]).mean(axis=-1).ravel()
    y_tr = f["y"][:origin]
    med_y = float(np.nanmedian(y_tr[y_tr > 0]))
    prior_check = dict(median_y_train=med_y, prior_mean_level_q05_q50_q95=[float(v) for v in np.quantile(level, [.05, .5, .95])],
                       share_in_0_2x_5x=float(np.mean((level > 0.2 * med_y) & (level < 5 * med_y))))

    kw = dict(chains=2, tune=200, draws=200) if a.quick else dict(chains=g["CHAINS"], tune=g["TUNE"], draws=a.draws or g["DRAWS"])
    t0 = time.time()
    import os
    with model:
        idata = pm.sample(target_accept=g["TARGET_ACCEPT"], random_seed=g["SEED"], progressbar=True,
                          cores=min(kw["chains"], os.cpu_count() or 1), blas_cores=None, max_treedepth=g["MAX_TREEDEPTH"],
                          compile_kwargs=({"mode": g["PYTENSOR_MODE"]} if g["PYTENSOR_MODE"] else {}), **kw)
    t_fit = time.time() - t0
    post = idata.posterior
    roi_post = np.stack([roi_draws(g, d, params(post), c, None).ravel() for c in range(len(channels))], axis=1)

    diag = {}
    for v in ("intercept", "lam", "K", "s", "beta", "sigma_rel", "nu_m1", "trend_w", "seas_w", "ev_w"):
        if v not in post:
            continue
        arr = post[v].values.reshape(post.sizes["chain"], post.sizes["draw"], -1)
        for j in range(arr.shape[2]):
            diag[f"{v}[{j}]" if arr.shape[2] > 1 else v] = (rhat(arr[:, :, j]), ess_bulk(arr[:, :, j]), ess_tail(arr[:, :, j]))
    dtab = pd.DataFrame(diag, index=["rhat", "ess_bulk", "ess_tail"]).T
    dtab.to_csv(out / "diagnostics.csv")
    st = idata.sample_stats
    ndiv = int(st["diverging"].sum())
    # Chẩn đoán divergence: divergence ở chain nào, và tham số nào khác thường tại các mẫu divergent
    div_info = {}
    if ndiv:
        dv = st["diverging"].values.astype(bool)                      # (chain, draw)
        div_info["per_chain"] = [int(x) for x in dv.sum(axis=1)]
        rows_d = []
        for v in ("lam", "K", "s", "beta", "sigma_rel", "nu_m1", "intercept"):
            if v not in post:
                continue
            arr = post[v].values.reshape(dv.shape[0], dv.shape[1], -1)
            for j in range(arr.shape[2]):
                x = arr[:, :, j]
                name = f"{v}[{channels[j]}]" if v in ("lam", "K", "s", "beta") else v
                q = float(np.mean(x[~dv][:, None] < x[dv][None, :]))  # phân vị trung bình của mẫu divergent
                rows_d.append(dict(param=name, divergent_mean=float(x[dv].mean()), others_mean=float(x[~dv].mean()),
                                   divergent_quantile=q))
        dd = pd.DataFrame(rows_d)
        dd["extremeness"] = (dd["divergent_quantile"] - 0.5).abs()
        dd.sort_values("extremeness", ascending=False).to_csv(out / "divergence_params.csv", index=False)
        div_info["most_extreme_params"] = dd.sort_values("extremeness", ascending=False).head(6)[
            ["param", "divergent_quantile"]].round(3).to_dict("records")
    d17 = dict(max_rhat=float(dtab["rhat"].max()), min_ess_bulk=float(dtab["ess_bulk"].min()),
               min_ess_tail=float(dtab["ess_tail"].min()), divergences=ndiv)
    d17["pass"] = bool(d17["max_rhat"] < 1.01 and d17["min_ess_bulk"] >= 400 and d17["min_ess_tail"] >= 400 and ndiv == 0)
    nuts = dict(tree_depth_mean=float(st["tree_depth"].mean()), n_steps_mean=float(st["n_steps"].mean()),
                share_at_max_treedepth=float((st["tree_depth"] >= g["MAX_TREEDEPTH"]).mean()))

    spend = f["X"][:origin].sum(axis=0)
    rows, roi_sum = [], {}
    for c, ch in enumerate(channels):
        rp, rq = roi_post[:, c], roi_prior[:, c]
        lp, lq = np.log(np.maximum(rp, 1e-12)), np.log(np.maximum(rq, 1e-12))
        hp, hq = hdi(lp), hdi(lq)
        roi_sum[ch] = dict(median=float(np.median(rp)), hdi94=list(hdi(rp)), prior_median=float(np.median(rq)),
                           prior_hdi94=list(hdi(rq)), log_hdi_width_ratio_post_over_prior=float((hp[1] - hp[0]) / (hq[1] - hq[0])),
                           spend_train=float(spend[c]), spend_share=float(spend[c] / spend.sum()))
        rows += [dict(channel=ch, kind="posterior", draw=i, roi=v) for i, v in enumerate(rp)]
        rows += [dict(channel=ch, kind="prior", draw=i, roi=v) for i, v in enumerate(rq)]
    pd.DataFrame(rows).to_csv(out / "roi_draws.csv", index=False)

    raw = g["df"][g["df"][g["C"]["ts"]] == a.company_id].iloc[0]
    summary = dict(company_id=a.company_id, group=raw.get("vertical"), currency=raw.get("currency"), tag=a.tag,
                   engine="custom (baseline H0, sigma tỷ lệ mức nền, trend neo nút đầu)", channel_mode=a.channels, channels=channels,
                   min_spend_share_fit=a.min_spend_share_fit, dropped_before_fit=dropped_fit,
                   events="Black Friday; Thanksgiving -> Cyber Monday (như baseline)", events_extra=events_extra,
                   n_days=int(origin),
                   sampler=kw | {"target_accept": g["TARGET_ACCEPT"], "max_treedepth": g["MAX_TREEDEPTH"]}, quick=a.quick,
                   seconds_prior=round(t_prior), seconds_fit=round(t_fit), nuts=nuts, D17=d17, divergence_info=div_info,
                   prior_check=prior_check, x_scale=[float(v) for v in d["x_scale"]], y_scale=float(d["y_scale"]), roi=roi_sum)
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: summary[k] for k in ("channels", "dropped_before_fit", "seconds_fit", "nuts", "D17", "divergence_info", "prior_check")}, ensure_ascii=False, indent=2))
    print(pd.DataFrame(roi_sum).T[["median", "hdi94", "log_hdi_width_ratio_post_over_prior", "spend_share"]].to_string())
    print("Đã ghi", out)


if __name__ == "__main__":
    main()
