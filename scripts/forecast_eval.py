"""Đánh giá dự báo trên tập val/test của engine ứng dụng: prior học được LOCO so với prior mặc định (docs/model/prior-learning.md mục 7.4).

Với công ty k và loại prior p:
  --split val : fit trên train, dự báo 90 ngày val.
  --split test: fit trên train + val, dự báo 181 ngày test. Chỉ chạy khi đã có kết quả val của cả hai prior.
  p = default: LogNormal(ln 2; 0,252) cho mọi kênh (prior mặc định của ứng dụng).
  p = loco   : prior học được từ 27 công ty còn lại (reports/loco_priors/<k>.csv do
               research/prior_learning/loco_prior_table.py tạo), gán theo đúng luật của ứng dụng
               (src/services/priors.resolve_roi_prior); kênh không khớp được thì dùng mặc định.
Thiết kế, mô hình, sampler giống scripts/acceptance_fits.py (4 chain × 1.000 + 1.000, target_accept 0,99, L = 28).

Dự báo có điều kiện theo chi tiêu thật của kỳ dự báo, theo đúng phương trình của mô hình:
  - xu hướng giữ nguyên giá trị ở nút cuối của kỳ fit (engine đã giả định phẳng sau nút cuối);
  - Fourier và sự kiện lịch tính theo ngày dương lịch, cùng gốc thời gian và cùng bậc với kỳ fit;
  - adstock dùng chi tiêu nối liền kỳ fit và kỳ dự báo; chuẩn hóa Σf lấy trên kỳ fit của từng mẫu;
  - doanh thu dự báo = (μ + σ_rel · max(nền, 0,05) · t_ν) · thang, rút từng mẫu hậu nghiệm.
Script kiểm tra: thiết kế dựng lại cho kỳ fit trùng đúng thiết kế đã fit (Fourier, sự kiện, ma trận trễ).

Chỉ số trên kỳ dự báo: CRPS trung bình (từ mẫu), CRPS tương đối = CRPS trung bình / doanh thu thực trung bình,
độ phủ khoảng 80% và 94%, MAE và WAPE của trung vị, sai lệch tổng doanh thu cả kỳ.

Dùng (thư mục gốc repo, env có pymc):
  python scripts/forecast_eval.py <cid> --prior default --split val
  python scripts/forecast_eval.py --all --prior default --split val     # 6 công ty trong scripts/forecast_eval_companies.json
Kết quả: reports/forecast_eval/<cid>__<prior>__<split>/{metrics.json, forecast.csv}. Đã có metrics.json thì bỏ qua (--redo để chạy lại).
Quy tắc đặt trước: lần fit trượt D17 được chạy lại MỘT lần với --redo --draws 2000; vẫn trượt thì báo cáo nhưng
loại công ty đó khỏi so sánh cặp (compare_forecast_eval.py tự loại).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import acceptance_fits as af  # noqa: E402  (đặt sys.path gốc repo và nạp engine)
from src.pipeline.modeling import design as design_mod  # noqa: E402
from src.pipeline.modeling import posterior, transforms  # noqa: E402
from src.pipeline.modeling.engine import FitData  # noqa: E402
from src.pipeline.modeling.model import MIN_BASE, NU_OFFSET, build_model, draws_to_arrays, param_name  # noqa: E402
from src.pipeline.modeling import diagnostics  # noqa: E402
from src.pipeline.modeling.pymc_engine import DEFAULT_THRESHOLDS, _parameter_table, _sampler_kwargs, engine_options  # noqa: E402
from src.services import priors  # noqa: E402

ROOT = af.ROOT
DATA = ROOT / "data" / "processed"
OUT = ROOT / "reports" / "forecast_eval"
LOCO_DIR = ROOT / "reports" / "loco_priors"
EVAL_LIST = HERE / "forecast_eval_companies.json"
SEED = 2026
RAW_RENAME = {"mmm_timeseries_id": "timeseries_id", "organisation_vertical": "vertical", "organisation_subvertical": "subvertical",
              "territory_name": "territory", "date_day": "date", "currency_code": "currency", "google_paid_search_spend": "google_search_spend"}


# ---------- dữ liệu ----------
def _raw(split: str, cid: str) -> pd.DataFrame:
    """Tập chưa qua ingestion (test chỉ có dạng này), đổi tên cột theo đầu ra ingestion."""
    df = pd.read_csv(DATA / split / f"{cid}.csv", low_memory=False).rename(columns=RAW_RENAME)
    df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")
    return df.sort_values("date").reset_index(drop=True)


def _ingested(split: str, cid: str) -> pd.DataFrame:
    df = pd.read_csv(DATA / f"{split}_ingested" / f"{cid}.csv", low_memory=False)
    df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")
    return df.sort_values("date").reset_index(drop=True)


def _revenue(df: pd.DataFrame) -> np.ndarray:
    return (df["all_purchases_original_price"] - df["all_purchases_gross_discount"]).to_numpy(dtype=float)


def check_raw_matches_ingested(cid: str) -> None:
    """Cách đọc tập test (bản thô, đổi tên cột) phải cho đúng doanh thu và chi tiêu như bản ingestion, kiểm trên val."""
    raw, ing = _raw("val", cid), _ingested("val", cid)
    assert list(raw["date"]) == list(ing["date"]), "ngày của val thô và val ingestion khác nhau"
    assert np.allclose(_revenue(raw), _revenue(ing), equal_nan=True), "doanh thu val thô khác val ingestion"
    for c in [c for c in ing.columns if c.endswith("_spend")]:
        assert np.allclose(raw[c].fillna(0.0), ing[c].fillna(0.0)), f"chi tiêu {c} của val thô khác val ingestion"


def load_windows(cid: str, split: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(kỳ fit, kỳ dự báo) cho một công ty."""
    train, val = _ingested("train", cid), _ingested("val", cid)
    if split == "val":
        fit, horizon = train, val
    else:
        check_raw_matches_ingested(cid)
        fit, horizon = pd.concat([train, val], ignore_index=True), _raw("test", cid)
    dates = pd.to_datetime(pd.concat([fit["date"], horizon["date"]]))
    gaps = int((dates.diff().dropna() != pd.Timedelta(days=1)).sum())
    assert gaps == 0, f"{cid}: chuỗi fit + dự báo không liền ngày ({gaps} chỗ hở)"
    assert not np.isnan(_revenue(horizon)).any(), f"{cid}: doanh thu kỳ dự báo có giá trị thiếu"
    return fit, horizon


# ---------- prior ----------
def channel_priors(prior: str, cid: str, fit: pd.DataFrame, kept: list[str]) -> dict[str, dict]:
    if prior == "default":
        return {c: priors.default_prior() for c in kept}
    path = LOCO_DIR / f"{cid}.csv"
    table = priors.load_learned(path)
    if table is None:
        raise SystemExit(f"Thiếu hoặc lỗi bảng prior LOCO {path}. Chạy research/prior_learning/loco_prior_table.py {cid} trước.")
    industry = str(fit["vertical"].iloc[0])
    total = sum(float(fit[c].fillna(0.0).sum()) for c in kept)
    return {c: priors.resolve_roi_prior({"name": c, "column": c, "group": False}, industry, {"source": "learned"},
                                        float(fit[c].fillna(0.0).sum()) / total, table) for c in kept}


# ---------- dự báo ----------
def forecast_draws(draws: dict, design, config: dict, fit: pd.DataFrame, horizon: pd.DataFrame, seed: int) -> np.ndarray:
    """Mẫu dự báo doanh thu (đơn vị tiền), shape (ngày dự báo, mẫu)."""
    n, h = len(design.dates), len(horizon)
    ext_dates = pd.DatetimeIndex(pd.to_datetime(list(fit["date"]) + list(horizon["date"])))
    # xu hướng: phẳng sau nút cuối = giá trị ở ngày cuối kỳ fit
    n_trend = draws["trend_w"].shape[1]
    trend_last = design_mod.trend_columns(design, n_trend)[-1] @ draws["trend_w"].T          # (S,)
    base = np.repeat((draws["intercept"] + trend_last)[None, :], h, axis=0)                 # (h, S)
    # Fourier và sự kiện: cùng gốc thời gian (ngày đầu kỳ fit) và cùng bậc Fourier năm như lúc fit
    if design.controls.shape[1]:
        span = int((pd.Timestamp(design.dates[-1]) - pd.Timestamp(design.dates[0])).days)
        order = design_mod._yearly_order(span)
        original = design_mod._yearly_order
        design_mod._yearly_order = lambda _span: order
        try:
            cols, names, _sds, _skipped = design_mod._controls(config, ext_dates, design.step_days)
        finally:
            design_mod._yearly_order = original
        ext = np.column_stack([cols[names.index(nm)] for nm in design.control_names])
        assert np.allclose(ext[:n], design.controls), "biến điều khiển dựng lại khác lúc fit"
        base = base + ext[n:] @ draws["control"].T
    mu = base.copy()
    for c in design.channels:
        x = np.concatenate([fit[c.id].fillna(0.0).to_numpy(dtype=float), horizon[c.id].fillna(0.0).to_numpy(dtype=float)])
        lagged = design_mod._lagged(x, c.max_lag)
        assert np.allclose(lagged[:n], c.lagged), f"ma trận trễ của {c.id} khác lúc fit"
        resp = transforms.channel_response(lagged, c.peak_spend, c.adstock, c.saturation, posterior._params(draws, c))
        norm = resp[:n].sum(axis=0, keepdims=True)                                          # Σf trên kỳ fit, từng mẫu
        mu = mu + draws[param_name("roi", c)][None, :] * c.total_spend / design.y_scale * resp[n:] / norm
    sigma = draws["sigma_rel"][None, :] * np.maximum(base, MIN_BASE)
    nu = (draws["nu_excess"] + NU_OFFSET)[None, :]
    rng = np.random.default_rng(seed)
    return (mu + sigma * rng.standard_t(nu, size=mu.shape)) * design.y_scale


def crps_samples(samples: np.ndarray, y: np.ndarray) -> np.ndarray:
    """CRPS từng ngày từ mẫu: E|X − y| − ½ E|X − X'| (samples: ngày × mẫu)."""
    m = samples.shape[1]
    term1 = np.abs(samples - y[:, None]).mean(axis=1)
    s = np.sort(samples, axis=1)
    i = np.arange(1, m + 1)
    term2 = (2 * i - m - 1) @ s.T * 2 / m ** 2                                              # E|X − X'|
    return term1 - 0.5 * term2


def metrics(pred: np.ndarray, y: np.ndarray) -> dict:
    q = np.quantile(pred, [0.03, 0.10, 0.50, 0.90, 0.97], axis=1)
    crps = crps_samples(pred, y)
    total = pred.sum(axis=0)
    return dict(n_days=len(y), mean_actual=float(y.mean()), crps_mean=float(crps.mean()), crps_rel=float(crps.mean() / y.mean()),
                cov80=float(np.mean((y >= q[1]) & (y <= q[3]))), cov94=float(np.mean((y >= q[0]) & (y <= q[4]))),
                mae_median=float(np.abs(q[2] - y).mean()), wape_median=float(np.abs(q[2] - y).sum() / y.sum()),
                total_actual=float(y.sum()), total_pred_median=float(np.median(total)),
                total_bias_pct=float((np.median(total) / y.sum() - 1) * 100),
                total_in_94=bool(np.quantile(total, 0.03) <= y.sum() <= np.quantile(total, 0.97)))


def _git_commit() -> str:
    try:
        return subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    except Exception:  # noqa: BLE001
        return ""


def run(cid: str, prior: str, split: str, redo: bool, draws: int | None = None) -> None:
    import pymc as pm

    out = OUT / f"{cid}__{prior}__{split}"
    if (out / "metrics.json").exists() and not redo:
        print(f"{cid[:8]} {prior} {split}: đã có kết quả, bỏ qua")
        return
    if split == "test":
        missing = [p for p in ("default", "loco") if not (OUT / f"{cid}__{p}__val" / "metrics.json").exists()]
        if missing:
            raise SystemExit(f"{cid[:8]}: chưa có kết quả val của prior {missing}; tập test chỉ chạy sau khi xong val.")
    t0 = time.time()
    fit, horizon = load_windows(cid, split)
    spend_cols = [c for c in fit.columns if c.endswith("_spend")]
    kept = [c for c in spend_cols if fit[c].fillna(0.0).sum() > 0 and np.ptp(fit[c].fillna(0.0)) > 0]
    chosen = channel_priors(prior, cid, fit, kept)
    config = af._config([af._channel(c, c, chosen[c]) for c in kept], calendar=True)
    if draws:
        config["sampler"] = {**config["sampler"], "draws": draws}
    data = FitData(dates=list(fit["date"]), revenue=_revenue(fit), spend={c: fit[c].fillna(0.0).to_numpy(dtype=float) for c in kept}, step_days=1)
    design = design_mod.build_design(config, data, min_spend_share=float(engine_options().get("drop_channel_below_share", 0.001)))
    with build_model(design):
        idata = pm.sample(random_seed=SEED, **_sampler_kwargs(config["sampler"], engine_options()))
    draws = draws_to_arrays(idata.posterior, design)
    # Đúng phần chẩn đoán của PyMCEngine._summarise (cùng bảng tham số, cùng ngưỡng D17), không qua phần ghi
    # phiên bản thư viện vốn kéo theo bộ ingestion của web app (rapidfuzz...).
    parameters, divergences = _parameter_table(idata, design)
    report = diagnostics.evaluate(parameters, divergences, config.get("thresholds") or DEFAULT_THRESHOLDS)
    pred = forecast_draws(draws, design, config, fit, horizon, SEED)
    y = _revenue(horizon)
    m = metrics(pred, y)
    roi = {c.id: {"median": float(np.median(draws[param_name("roi", c)])),
                  "q03": float(np.quantile(draws[param_name("roi", c)], 0.03)), "q97": float(np.quantile(draws[param_name("roi", c)], 0.97))}
           for c in design.channels}
    used = {c["id"]: {k: c["roi_prior_resolved"].get(k) for k in ("source", "median", "hdi_low", "hdi_high", "mu", "sigma", "fallback_reason")}
            for c in config["channels"]}
    out.mkdir(parents=True, exist_ok=True)
    q = np.quantile(pred, [0.03, 0.10, 0.50, 0.90, 0.97], axis=1)
    pd.DataFrame({"date": list(horizon["date"]), "actual": y, "q03": q[0], "q10": q[1], "median": q[2], "q90": q[3], "q97": q[4],
                  "crps": crps_samples(pred, y)}).to_csv(out / "forecast.csv", index=False)
    res = dict(company=cid, prior=prior, split=split, seed=SEED, sampler=config["sampler"], git_commit=_git_commit(), seconds=round(time.time() - t0),
               fit_window=[design.dates[0], design.dates[-1], len(design.dates)], horizon=[horizon["date"].iloc[0], horizon["date"].iloc[-1], len(horizon)],
               d17=report["summary"], worst_parameters=report["parameters"][:5], skipped=design.skipped,
               priors=used, roi=roi, metrics=m)
    (out / "metrics.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"{cid[:8]} {prior} {split}: CRPS tương đối {m['crps_rel']:.3f}, phủ 94% {m['cov94']:.2f}, "
          f"D17 {'đạt' if report['summary']['passed'] else 'KHÔNG đạt'}, {res['seconds'] / 60:.1f} phút", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("company_ids", nargs="*")
    ap.add_argument("--all", action="store_true", help="6 công ty trong scripts/forecast_eval_companies.json")
    ap.add_argument("--prior", choices=["default", "loco"], required=True)
    ap.add_argument("--split", choices=["val", "test"], required=True)
    ap.add_argument("--redo", action="store_true")
    ap.add_argument("--draws", type=int, default=None, help="số mẫu mỗi chain (mặc định 1.000); dùng 2000 khi chạy lại lần fit trượt D17")
    a = ap.parse_args()
    ids = list(a.company_ids) + ([c["cid"] for c in json.loads(EVAL_LIST.read_text(encoding="utf-8"))["companies"]] if a.all else [])
    if not ids:
        raise SystemExit("Cho ít nhất một company_id hoặc --all")
    sys.stdout.reconfigure(encoding="utf-8")
    for cid in dict.fromkeys(ids):
        run(cid, a.prior, a.split, a.redo, a.draws)


if __name__ == "__main__":
    main()
