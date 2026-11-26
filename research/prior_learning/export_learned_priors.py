"""Xuất prior học được ở dạng backend dùng (không chạy lại sampling): đọc outputs/stage2/main/full/idata.nc.

Chạy (môi trường bayes, thư mục research/prior_learning):  python export_learned_priors.py
Đầu ra: outputs/stage2/main/full/learned_priors_export.csv

Mỗi hàng (ngành, kênh) và thêm ngành "(khác)" (công ty mới thuộc ngành chưa có trong 3 ngành đã học):
  mu_log = trung vị của θ ; sd_log = (q97 − q03)/(2·1.881)  -> LogNormal(mu_log, sd_log) khớp trung vị và HDI94 như backend (lognormal_from)
  sd_log_std = độ lệch chuẩn mẫu của θ (để so sánh, KHÔNG dùng làm prior)
  b_spend (trung vị, sd), x_center, share_ref: để backend hiệu chỉnh theo tỷ trọng chi của công ty mới: θ += b_spend·(log share − x_center − x_ref)
Công thức θ giống stage2_meta.new_company_draws; riêng "(khác)": α~N(0,τ_industry), δ~N(0,τ_cell).
"""
import json
from pathlib import Path

import arviz as az
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
OUT = HERE / "outputs" / "stage2" / "main" / "full"
Z = 1.881
OTHER = "(khác)"


def flat(idata, name):
    v = idata.posterior[name]
    return v.values.reshape(-1, *v.shape[2:])


def main():
    idata = az.from_netcdf(OUT / "idata.nc")
    post = idata.posterior
    info = json.loads((OUT / "run_info.json").read_text(encoding="utf-8"))
    o = info["opts"]
    summ = json.loads((OUT / "summary.json").read_text(encoding="utf-8"))
    x_center = summ["x_center"]
    ref = pd.read_csv(OUT / "learned_priors.csv")
    industries = [str(v) for v in post["industry"].values] if "industry" in post.coords else sorted(ref["industry"].unique())
    channels = [str(c) for c in post["channel"].values] if "channel" in post.coords else sorted(ref["channel"].unique())
    rng = np.random.default_rng(o["sampler"]["random_seed"])

    def part(name, *idx):
        return flat(idata, name)[(slice(None),) + idx] if name in post else 0.0

    def noise(S):
        return rng.standard_t(o["noise_nu"], S) if o["noise"] == "student_t" else rng.standard_normal(S)

    mu0, sigma = flat(idata, "mu0"), flat(idata, "sigma")
    S = len(mu0)
    b = flat(idata, "b_spend") if "b_spend" in post else np.zeros(S)
    tau_c = flat(idata, "tau_company") if "tau_company" in post else np.zeros(S)
    tau_a = flat(idata, "tau_industry") if "tau_industry" in post else np.zeros(S)
    tau_d = flat(idata, "tau_cell") if "tau_cell" in post else np.zeros(S)
    rows = []
    for v in industries + [OTHER]:
        for c in channels:
            sub = ref[ref["channel"] == c]
            if sub.empty:
                continue
            share_ref = float(sub["share_ref"].iloc[0])
            x_ref = float(np.log(share_ref) - x_center)
            ci = channels.index(c)
            if v == OTHER:
                a, d = tau_a * rng.standard_normal(S), tau_d * rng.standard_normal(S)
                n_pairs = 0
            else:
                vi = industries.index(v)
                a, d = part("a", vi), part("d", vi, ci)
                n_pairs = int(ref[(ref.industry == v) & (ref.channel == c)]["n_companies"].iloc[0])
            theta = mu0 + a + part("g", ci) + d + b * x_ref + tau_c * rng.standard_normal(S) + sigma * noise(S)
            q03, q50, q97 = np.quantile(theta, [0.03, 0.5, 0.97])
            rows.append(dict(industry=v, channel=c, median=float(np.exp(q50)), hdi_low=float(np.exp(q03)),
                             hdi_high=float(np.exp(q97)), mu_log=float(q50), sd_log=float((q97 - q03) / (2 * Z)),
                             sd_log_std=float(theta.std()), b_spend=float(np.median(b)), b_spend_sd=float(b.std()),
                             x_center=x_center, share_ref=share_ref, n_companies=n_pairs,
                             n_companies_channel=int(sub["n_companies_channel"].iloc[0]), is_other=v == OTHER))
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "learned_priors_export.csv", index=False)
    m = df[~df.is_other].merge(ref, on=["industry", "channel"], suffixes=("", "_ref"))
    print(f"{len(df)} hàng ({int(df.is_other.sum())} hàng '{OTHER}'). Lệch trung vị so với learned_priors.csv: "
          f"{(m['median'] / m['median_ref'] - 1).abs().max():.3%} (nhỏ vì cùng seed; chênh chỉ do thứ tự lấy mẫu)")
    print(df[["industry", "channel", "median", "hdi_low", "hdi_high", "mu_log", "sd_log", "sd_log_std"]].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
