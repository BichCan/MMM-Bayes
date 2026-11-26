"""Hình phân rã doanh thu của một công ty bằng engine ứng dụng (nền, mùa vụ, sự kiện, từng kênh).

Fit một công ty trên tập train bằng đúng thiết kế, mô hình và sampler của engine (như scripts/acceptance_fits.py),
rồi lấy phân rã từ src.pipeline.modeling.posterior.decomposition (trung bình hậu nghiệm theo ngày, đơn vị tiền tệ) và vẽ.
Không sửa file nào có sẵn. Kết quả ghi vào reports/decomposition/<company_id>/:
decomposition.json, decomposition.png, check.json (có chẩn đoán D17), roi.json.

Dùng (từ thư mục gốc của repo, trong môi trường đã cài pymc):
  python scripts/decomposition_figure.py cbfad6a94039777963af80fff33d7502
  python scripts/decomposition_figure.py cbfad6a94039777963af80fff33d7502 --prior learned   # prior học được thay cho mặc định
Thử nghiệm bắt đỉnh mùa mua sắm (mỗi biến thể ghi vào reports/decomposition/<id>__<tag>/):
  python scripts/decomposition_figure.py <id> --tag base
  python scripts/decomposition_figure.py <id> --christmas --tag xmas            # bật thêm cửa sổ Christmas 1/12-26/12
  python scripts/decomposition_figure.py <id> --event-sd 1.0 --tag evsd1         # nới prior hiệu ứng sự kiện (mặc định 0.3)
  python scripts/decomposition_figure.py <id> --christmas --event-sd 1.0 --tag xmas_evsd1
  python scripts/compare_decomposition_variants.py <id>
Chạy lại cả bản chính và 4 biến thể để có D17 (khoảng 22 phút trên Codespaces):
  python scripts/decomposition_figure.py <id>
  rồi 4 lệnh biến thể ở trên (base, xmas, evsd1, xmas_evsd1), sau cùng compare_decomposition_variants.py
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
import acceptance_fits as af  # noqa: E402  (đặt sys.path gốc repo và nạp engine)
from src.pipeline.modeling import posterior  # noqa: E402
from src.pipeline.modeling.design import build_design  # noqa: E402
from src.pipeline.modeling.model import build_model, draws_to_arrays  # noqa: E402
from src.pipeline.modeling import diagnostics  # noqa: E402
from src.pipeline.modeling.pymc_engine import DEFAULT_THRESHOLDS, _parameter_table, _sampler_kwargs, engine_options  # noqa: E402

NAMES = {"google_shopping_spend": "Google Shopping", "google_search_spend": "Google Search", "google_paid_search_spend": "Google Search",
         "google_pmax_spend": "Google PMax", "google_display_spend": "Google Display", "google_video_spend": "Google Video",
         "meta_facebook_spend": "Meta Facebook", "meta_instagram_spend": "Meta Instagram", "meta_other_spend": "Meta khác",
         "tiktok_spend": "TikTok"}
COLORS = ["#4C78A8", "#F58518", "#54A24B", "#B279A2", "#E45756", "#72B7B2", "#9D755D", "#BAB0AC", "#FF9DA6"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("company_id")
    ap.add_argument("--prior", choices=["default", "learned"], default="default")
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--christmas", action="store_true", help="bật thêm sự kiện Christmas (1/12-26/12) của EXAMPLE_EVENTS")
    ap.add_argument("--event-sd", type=float, default=None, help="độ lệch chuẩn prior của hiệu ứng sự kiện (engine: 0.3)")
    ap.add_argument("--tag", default="", help="hậu tố thư mục kết quả, để không ghi đè bản chính")
    ap.add_argument("--draws", type=int, default=None, help="số mẫu mỗi chain (engine: 1.000); D56: lần fit trượt D17 chạy lại MỘT lần với 2000")
    a = ap.parse_args()
    import pymc as pm
    from src.pipeline.modeling import design as design_mod
    from src.services import features_frame as ff

    if a.event_sd is not None:
        design_mod.EVENT_SD = a.event_sd  # _controls đọc hằng số này lúc dựng thiết kế
    config, data = af.company_data(a.company_id, a.prior)
    if a.draws:
        config["sampler"] = {**config["sampler"], "draws": a.draws}
    if a.christmas:
        config["calendar"] = list(config["calendar"]) + [{"name": n, "rule": r} for n, r in ff.EXAMPLE_EVENTS if n.startswith("Christmas")]
    print("[biến thể] sự kiện:", [e["name"] for e in config["calendar"]], "| EVENT_SD =", design_mod.EVENT_SD)
    t0 = time.time()
    design = build_design(config, data, min_spend_share=float(engine_options().get("drop_channel_below_share", 0.001)))
    with build_model(design):
        idata = pm.sample(random_seed=a.seed, **_sampler_kwargs(config["sampler"], engine_options()))
    print(f"fit xong sau {time.time() - t0:.0f} s")
    # Chẩn đoán D17 giống PyMCEngine._summarise và scripts/forecast_eval.py (cùng bảng tham số, cùng ngưỡng)
    parameters, divergences = _parameter_table(idata, design)
    d17 = diagnostics.evaluate(parameters, divergences, config.get("thresholds") or DEFAULT_THRESHOLDS)
    print("D17:", "đạt" if d17["summary"]["passed"] else "KHÔNG đạt", json.dumps(d17["summary"], ensure_ascii=False, default=str))
    draws = draws_to_arrays(idata.posterior, design)
    dec = posterior.decomposition(draws, design, af.HDI_PROB)

    out = af.ROOT / "reports" / "decomposition" / (a.company_id + (f"__{a.tag}" if a.tag else ""))
    out.mkdir(parents=True, exist_ok=True)
    (out / "decomposition.json").write_text(json.dumps(dec, ensure_ascii=False), encoding="utf-8")
    roi = [{k: r.get(k) for k in ("channel_name", "roi_mean", "roi_ci_lower", "roi_ci_upper", "contribution_pct_mean")}
           for r in posterior.roi_rows(draws, design, af.HDI_PROB)]
    (out / "roi.json").write_text(json.dumps(roi, ensure_ascii=False, indent=1), encoding="utf-8")
    comp = [np.asarray(dec["baseline"]), np.asarray(dec["seasonality"]), np.asarray(dec["events"])] + [np.asarray(v) for v in dec["channels"].values()]
    err = float(np.abs(sum(comp) - np.asarray(dec["fitted"])).max())
    (out / "check.json").write_text(json.dumps(dict(prior=a.prior, seconds=round(time.time() - t0), n_days=len(dec["dates"]),
                                                    events=[e["name"] for e in config["calendar"]], event_sd=design_mod.EVENT_SD,
                                                    fitted_over_actual=float(np.sum(dec["fitted"]) / np.sum(dec["actual"])),
                                                    coverage94=dec["coverage"], max_abs_diff_sum_vs_fitted=err,
                                                    channels=list(dec["channels"]), seed=a.seed, sampler=config["sampler"],
                                                    d17=d17["summary"], worst_parameters=d17["parameters"][:5]),
                                               ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(f"độ phủ khoảng dự báo 94% trên train: {dec['coverage']:.3f}; sai lệch tổng thành phần so với fitted: {err:.2e} (phải rất nhỏ)")

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    idx = pd.to_datetime(dec["dates"])
    r = lambda v: pd.Series(np.asarray(v, dtype=float), index=idx).rolling(7, center=True, min_periods=1).mean() / 1e3  # nghìn tiền tệ/ngày
    fig, ax = plt.subplots(5, 1, figsize=(10, 11), sharex=True, gridspec_kw={"height_ratios": [1.3, 1, 1, 1, 1.6]})
    ax[0].plot(r(dec["actual"]), color="black", lw=1.1, label="Doanh thu thực thu")
    ax[0].plot(r(dec["fitted"]), color="#d62728", lw=1.1, label="Mô hình (tổng các thành phần)")
    ax[0].legend(frameon=False, fontsize=9, ncol=2, loc="upper left"); ax[0].set_ylabel("Doanh thu\n(nghìn/ngày)")
    ax[1].plot(r(dec["baseline"]), color="#555555"); ax[1].set_ylabel("Nền\n(hằng số + xu hướng)")
    ax[2].plot(r(dec["seasonality"]), color="#2ca02c"); ax[2].axhline(0, color="k", lw=.4); ax[2].set_ylabel("Mùa vụ\n(năm và tuần)")
    ax[3].plot(r(dec["events"]), color="#9467bd"); ax[3].axhline(0, color="k", lw=.4); ax[3].set_ylabel("Sự kiện\n(Black Friday,\nCyber Monday)")
    names = list(dec["channels"])
    ax[4].stackplot(idx, *[r(dec["channels"][n]).values for n in names], labels=[NAMES.get(n, n) for n in names], colors=COLORS[:len(names)])
    ax[4].legend(frameon=False, fontsize=9, ncol=2, loc="upper left"); ax[4].set_ylabel("Các kênh\nquảng cáo (xếp chồng)")
    ax[4].set_xlabel("Ngày (trung bình trượt 7 ngày, tập huấn luyện)")
    for a_ in ax:
        a_.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(); fig.savefig(out / "decomposition.png", dpi=200)
    print("Đã ghi", out)


if __name__ == "__main__":
    main()
