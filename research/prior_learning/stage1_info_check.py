"""Kiểm tra dữ liệu giai đoạn 1 có đủ thông tin cho cách hai giai đoạn không (chỉ mô tả, KHÔNG lọc cặp).

Đọc lại đầu ra giai đoạn 1 (roi_draws.csv, roi_prior_draws.csv, summary.json), không fit lại mô hình.
Ba nhóm chỉ số, ứng với ba giả định xấp xỉ của giai đoạn 2:

1. Lượng thông tin của từng cặp công ty × kênh (giả định "dữ liệu lấn át prior"):
   - info_kl: KL(posterior || prior) của log ROI, ước lượng = trung bình trên mẫu posterior của
     log L_i(θ) = log p_post(θ) − log p_prior(clip θ), đúng công thức likelihood giai đoạn 2 (stage2_lik.py).
     Bắt được cả kiểu học "thu hẹp" lẫn "dịch chuyển" (D44 đã chỉ ra đo độ co hẹp bỏ sót kiểu dịch chuyển).
   - c_var_log = 1 − Var_post / Var_prior (độ co hẹp, thang log) và shift_z = (TB_post − TB_prior) / SD_prior.
   - ratio_roi: tỷ số độ rộng HDI 94% ROI posterior / prior (như stage2_lik.load_pairs).
2. Hình dạng hậu nghiệm (giả định về dạng mật độ): skew_log, số thành phần GMM được chọn, và ks_gmm =
   khoảng cách Kolmogorov–Smirnov giữa mẫu posterior và hỗn hợp chuẩn mà giai đoạn 2 thực sự dùng.
3. Tương quan giữa các kênh trong cùng công ty (giả định độc lập giữa các cặp: giai đoạn 2 cộng
   log L_i của từng cặp như thể độc lập).

Mốc tham chiếu (chỉ để đọc, không phải ngưỡng loại): KL giữa hai phân phối chuẩn cùng trung bình, phương sai
posterior bằng một nửa prior (c = 0,5: dữ liệu đóng góp bằng prior) là 0,5·(ln 2 − 0,5) ≈ 0,097 nat.

Chạy (env bayes, thư mục research/prior_learning):
  python stage1_info_check.py                  # tag mặc định main_custom
  python stage1_info_check.py --tag main_custom_events
Đầu ra: outputs/stage2/info_check_<tag>/{pairs.csv, corr.csv, summary.json}
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm, skew

from data_io import HERE, load_config
from stage2_lik import lik_params_cached, loglik_np, pair_params

KL_REF_HALF_VAR = 0.5 * (np.log(2.0) - 0.5)   # ≈ 0,097 nat, xem docstring
CORR_STRONG = 0.5                              # |r| ≥ 0,5: tương quan mạnh theo quy ước Cohen (1988)


def mix_cdf(x: np.ndarray, w: np.ndarray, m: np.ndarray, s: np.ndarray) -> np.ndarray:
    return (w * norm.cdf((np.asarray(x, float)[:, None] - m) / s)).sum(axis=1)


def ks_to_mixture(sample: np.ndarray, w, m, s) -> float:
    x = np.sort(np.asarray(sample, float))
    n = len(x)
    f = mix_cdf(x, w, m, s)
    return float(max(np.max(np.arange(1, n + 1) / n - f), np.max(f - np.arange(n) / n)))


def metrics_from_params(post_log: np.ndarray, P: dict) -> dict:
    """Chỉ số của một cặp từ mẫu posterior log ROI và tham số GMM của cặp đó (như giai đoạn 2 dùng)."""
    return dict(
        info_kl=float(np.mean(loglik_np(post_log, P))),
        c_var_log=float(1 - P["post_var"] / P["prior_var"]),
        shift_z=float((P["post_mean"] - P["prior_mean"]) / np.sqrt(P["prior_var"])),
        skew_log=float(skew(post_log)),
        k_gmm_post=int(P["kp"]),
        ks_gmm=ks_to_mixture(post_log, P["wp"], P["mp"], P["sp"]),
    )


def pair_metrics(post_log: np.ndarray, prior_log: np.ndarray, kmax: int, q, seed: int = 0) -> dict:
    """Như metrics_from_params nhưng tự khớp GMM (dùng trong test)."""
    return metrics_from_params(post_log, pair_params(post_log, prior_log, kmax, q, seed))


def channel_corr(post: pd.DataFrame, roi_floor: float) -> pd.DataFrame:
    """Tương quan Pearson của log ROI posterior giữa các kênh trong một công ty (ghép theo chỉ số mẫu)."""
    wide = post.pivot(index="draw", columns="channel", values="roi").dropna()
    lw = np.log(np.maximum(wide, roi_floor))
    r = lw.corr().to_numpy()
    ch = list(lw.columns)
    return pd.DataFrame([dict(ch1=ch[i], ch2=ch[j], corr=float(r[i, j]))
                         for i in range(len(ch)) for j in range(i + 1, len(ch))],
                        columns=["ch1", "ch2", "corr"])


def company_corr(cdir: Path, roi_floor: float) -> pd.DataFrame:
    s = json.loads((cdir / "summary.json").read_text(encoding="utf-8"))
    rd = pd.read_csv(cdir / "roi_draws.csv")
    corr = channel_corr(rd[rd["kind"] == "posterior"], roi_floor)
    for col in ("ch1", "ch2"):
        corr[col] = corr[col].str.replace("_spend", "", regex=False)
    corr.insert(0, "cid", s["company_id"])
    return corr


def _q(x: pd.Series) -> dict:
    return {k: round(float(v), 4) for k, v in zip(["q10", "q50", "q90"], np.quantile(x, [.1, .5, .9]))}


def summarize(pairs: pd.DataFrame, corr: pd.DataFrame, in_ids: set) -> dict:
    """Tóm tắt trên các cặp được đưa vào giai đoạn 2 (D48); corr chỉ tính giữa các kênh đều vào giai đoạn 2."""
    d = pairs[pairs["in_stage2"]]
    c = corr[[(a, b) in in_ids and (a, e) in in_ids for a, b, e in zip(corr["cid"], corr["ch1"], corr["ch2"])]]
    by_co = c.assign(absr=c["corr"].abs()).groupby("cid")["absr"].max()
    return dict(
        n_pairs_all=int(len(pairs)), n_pairs_stage2=int(len(d)), n_companies=int(d["cid"].nunique()),
        info_kl=_q(d["info_kl"]),
        share_kl_below_ref=round(float((d["info_kl"] < KL_REF_HALF_VAR).mean()), 4),
        kl_ref_nat=round(KL_REF_HALF_VAR, 4),
        c_var_log=_q(d["c_var_log"]), shift_z=_q(d["shift_z"]), ratio_roi=_q(d["ratio_roi"]),
        abs_skew_log=_q(d["skew_log"].abs()), ks_gmm=_q(d["ks_gmm"]),
        k_gmm_post_counts={int(k): int(v) for k, v in d["k_gmm_post"].value_counts().sort_index().items()},
        n_channel_pairs=int(len(c)),
        share_abs_corr_ge_strong=round(float((c["corr"].abs() >= CORR_STRONG).mean()), 4) if len(c) else None,
        abs_corr=_q(c["corr"].abs()) if len(c) else None,
        mean_corr=round(float(c["corr"].mean()), 4) if len(c) else None,
        n_companies_max_abs_corr_ge_strong=int((by_co >= CORR_STRONG).sum()),
        corr_strong_def=CORR_STRONG,
    )


def run(stage1_dir: Path, o: dict, cache: Path) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Dùng lại GMM của giai đoạn 2 (cache _lik_cache_<tag>.npz); nếu chưa có cache thì khớp và lưu."""
    dirs = sorted(p.parent for p in stage1_dir.glob("*/summary.json"))
    if not dirs:
        raise SystemExit(f"{stage1_dir}: không có kết quả giai đoạn 1")
    print(f"[1/3] Nạp mẫu và tham số GMM ({len(dirs)} công ty; cache: {cache.name}"
          f"{'' if cache.exists() else ', CHƯA CÓ: sẽ khớp GMM, có thể mất vài phút'})", flush=True)
    df, params = lik_params_cached(stage1_dir, cache, o["roi_floor"], o["gmm_kmax"], o["clamp_prior_quantiles"])
    from stage2_lik import load_pairs
    _, post, _ = load_pairs(stage1_dir, o["roi_floor"])
    print(f"[2/3] Tính chỉ số cho {len(df)} cặp", flush=True)
    rows = [metrics_from_params(p, P) for p, P in zip(post, params)]
    pairs = pd.concat([df[["cid", "group", "channel", "share", "ratio_roi", "n_post"]].rename(columns={"share": "spend_share"}),
                       pd.DataFrame(rows)], axis=1)
    pairs.insert(4, "in_stage2", pairs["spend_share"] >= o["min_spend_share"])
    print("[3/3] Tính tương quan giữa các kênh", flush=True)
    corr = pd.concat([company_corr(d, o["roi_floor"]) for d in dirs], ignore_index=True)
    in_ids = set(zip(pairs.loc[pairs["in_stage2"], "cid"], pairs.loc[pairs["in_stage2"], "channel"]))
    return pairs, corr, summarize(pairs, corr, in_ids)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tag", default="main_custom")
    a = ap.parse_args()
    cfg = load_config()
    o = cfg["stage2"]
    root = HERE / cfg["outputs_dir"]
    pairs, corr, summ = run(root / "stage1" / a.tag, o, root / "stage2" / f"_lik_cache_{a.tag}.npz")
    out = root / "stage2" / f"info_check_{a.tag}"
    out.mkdir(parents=True, exist_ok=True)
    pairs.to_csv(out / "pairs.csv", index=False)
    corr.to_csv(out / "corr.csv", index=False)
    (out / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summ, ensure_ascii=False, indent=2))
    low = pairs[pairs["in_stage2"]].nsmallest(10, "info_kl")
    print("\n10 cặp ít thông tin nhất (vào giai đoạn 2):")
    print(low[["cid", "channel", "spend_share", "info_kl", "c_var_log", "shift_z", "ratio_roi"]].to_string(index=False))
    print(f"\nĐã ghi {out}")


if __name__ == "__main__":
    main()
