"""Kiểm tra dự báo tiên nghiệm cho engine ứng dụng (mục E của doc tổng hợp; cùng tiêu chí với B8 / D47).

Với mỗi công ty trong scripts/forecast_eval_companies.json: dựng đúng thiết kế và mô hình của engine trên tập train
(prior ROI mặc định LogNormal, prior nền của engine), rút mẫu tiên nghiệm của doanh thu, tính mức doanh thu trung bình
của mỗi mẫu (trung bình theo ngày, đơn vị tiền) và tỉ lệ mẫu nằm trong [0,2; 5] lần trung vị doanh thu thật của train.
Không fit, vài phút cho cả 6 công ty.

Dùng (thư mục gốc repo, env có pymc):
  python scripts/engine_prior_check.py
Kết quả: reports/prior_check/engine_prior_check.json và .csv
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import forecast_eval as fe  # noqa: E402  (nạp engine và các hàm đọc dữ liệu giống lúc đánh giá dự báo)
from src.pipeline.modeling import design as design_mod  # noqa: E402
from src.pipeline.modeling.engine import FitData  # noqa: E402
from src.pipeline.modeling.model import build_model  # noqa: E402
from src.pipeline.modeling.pymc_engine import engine_options  # noqa: E402

N_DRAWS = 2000
LO, HI = 0.2, 5.0


def check(cid: str) -> dict:
    import pymc as pm

    fit, _ = fe.load_windows(cid, "val")  # kỳ fit = train
    spend_cols = [c for c in fit.columns if c.endswith("_spend")]
    kept = [c for c in spend_cols if fit[c].fillna(0.0).sum() > 0 and np.ptp(fit[c].fillna(0.0)) > 0]
    chosen = fe.channel_priors("default", cid, fit, kept)
    config = fe.af._config([fe.af._channel(c, c, chosen[c]) for c in kept], calendar=True)
    rev = fe._revenue(fit)
    data = FitData(dates=list(fit["date"]), revenue=rev, spend={c: fit[c].fillna(0.0).to_numpy(dtype=float) for c in kept}, step_days=1)
    design = design_mod.build_design(config, data, min_spend_share=float(engine_options().get("drop_channel_below_share", 0.001)))
    with build_model(design):
        pp = pm.sample_prior_predictive(draws=N_DRAWS, random_seed=fe.SEED)
    y = np.asarray(pp.prior_predictive["revenue"]).reshape(N_DRAWS, -1) * design.y_scale  # (mẫu, ngày), đơn vị tiền
    level = y.mean(axis=1)
    med = float(np.median(rev))
    ok = (level >= LO * med) & (level <= HI * med)
    q = np.quantile(level, [0.05, 0.5, 0.95])
    return dict(company=cid, median_y_train=med, n_draws=N_DRAWS, share_in_0_2x_5x=float(ok.mean()),
                share_negative_level=float((level < 0).mean()),
                level_q05=float(q[0]), level_q50=float(q[1]), level_q95=float(q[2]),
                channels=[c.id for c in design.channels])


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    cids = [c["cid"] for c in json.loads(fe.EVAL_LIST.read_text(encoding="utf-8"))["companies"]]
    rows = []
    for cid in cids:
        r = check(cid)
        rows.append(r)
        print(f"{cid[:8]}: {r['share_in_0_2x_5x']:.1%} mẫu hợp lý; mức âm {r['share_negative_level']:.1%}; "
              f"phân vị 5/50/95% = {r['level_q05']:.0f} / {r['level_q50']:.0f} / {r['level_q95']:.0f} (trung vị thật {r['median_y_train']:.0f})", flush=True)
    out = fe.ROOT / "reports" / "prior_check"
    out.mkdir(parents=True, exist_ok=True)
    (out / "engine_prior_check.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    pd.DataFrame(rows).drop(columns=["channels"]).to_csv(out / "engine_prior_check.csv", index=False)
    print("Đã ghi", out)


if __name__ == "__main__":
    main()
