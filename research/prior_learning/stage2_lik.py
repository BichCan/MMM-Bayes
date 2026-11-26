"""Likelihood của từng cặp công ty × kênh cho giai đoạn 2 (D44 phương án b, D52; Lunn và cộng sự 2013 mục 3.2.2).

    log L_i(θ) = log p_post,i(θ) − log p_prior,i(clip(θ, lo_i, hi_i))

- θ là log ROI. ROI < roi_floor được đặt bằng roi_floor trước khi lấy log (ROI ≈ 0 về kinh tế; tránh log 0).
- p_post, p_prior: hỗn hợp chuẩn 1 chiều (1–gmm_kmax thành phần, chọn bằng BIC) khớp bằng EM trên mẫu
  posterior (roi_draws.csv) và 10.000 mẫu prior (roi_prior_draws.csv, D52).
- Chỉ kẹp log p_prior ngoài khoảng phân vị clamp_prior_quantiles của mẫu posterior (docs/model/prior-learning.md mục 5.1).
- L_i chỉ xác định đến một hằng số: chỉ so hai prior trên CÙNG một cặp.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

LOG2PI = float(np.log(2 * np.pi))


def _norm_logpdf(x, m, s):
    return -0.5 * ((x - m) / s) ** 2 - np.log(s) - 0.5 * LOG2PI


def _logsumexp(a, axis):
    mx = np.max(a, axis=axis, keepdims=True)
    return np.squeeze(mx, axis) + np.log(np.sum(np.exp(a - mx), axis=axis))


def fit_gmm_1d(x, kmax: int = 4, seed: int = 0, max_n: int = 5000, min_sd: float = 0.05):
    """Hỗn hợp chuẩn 1 chiều bằng EM, chọn số thành phần theo BIC. Trả về (w, m, s, K)."""
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    rng = np.random.default_rng(seed)
    if len(x) > max_n:
        x = rng.choice(x, max_n, replace=False)
    n, best = len(x), None
    for K in range(1, kmax + 1):
        m = np.quantile(x, (np.arange(K) + 0.5) / K)
        s = np.full(K, max(x.std() / K, min_sd))
        w = np.full(K, 1.0 / K)
        prev = -np.inf
        for _ in range(500):
            lp = np.log(w) + _norm_logpdf(x[:, None], m, s)
            ll = _logsumexp(lp, 1)
            r = np.exp(lp - ll[:, None])
            nk = r.sum(0) + 1e-12
            w = nk / n
            m = (r * x[:, None]).sum(0) / nk
            s = np.maximum(np.sqrt((r * (x[:, None] - m) ** 2).sum(0) / nk), min_sd)
            tot = ll.sum()
            if tot - prev < 1e-7 * n:
                break
            prev = tot
        tot = _logsumexp(np.log(w) + _norm_logpdf(x[:, None], m, s), 1).sum()
        bic = -2 * tot + (3 * K - 1) * np.log(n)
        if best is None or bic < best[0]:
            best = (bic, w.copy(), m.copy(), s.copy(), K)
    return best[1], best[2], best[3], best[4]


def _hdi_width(x, prob=0.94):
    x = np.sort(np.asarray(x, float)); n = len(x); k = int(np.ceil(prob * n))
    return float(np.min(x[k - 1:] - x[: n - k + 1]))


def mix_logpdf_np(theta, w, m, s):
    theta = np.asarray(theta, float)
    return _logsumexp(np.log(w) + _norm_logpdf(theta[..., None], m, s), -1)


def pair_params(post_log, prior_log, kmax, q, seed=0) -> dict:
    wp, mp, sp, kp = fit_gmm_1d(post_log, kmax, seed)
    wq, mq, sq, kq = fit_gmm_1d(prior_log, kmax, seed + 1)
    lo, hi = np.quantile(post_log, q)
    return dict(wp=wp, mp=mp, sp=sp, wq=wq, mq=mq, sq=sq, lo=float(lo), hi=float(hi), kp=kp, kq=kq,
                post_mean=float(np.mean(post_log)), post_var=float(np.var(post_log)),
                prior_mean=float(np.mean(prior_log)), prior_var=float(np.var(prior_log)))


def loglik_np(theta, P: dict):
    """log L của một cặp tại các giá trị θ (mảng bất kỳ)."""
    th = np.asarray(theta, float)
    return mix_logpdf_np(th, P["wp"], P["mp"], P["sp"]) - mix_logpdf_np(np.clip(th, P["lo"], P["hi"]), P["wq"], P["mq"], P["sq"])


def stack(params: list[dict], kmax: int) -> dict:
    """Ghép tham số các cặp thành mảng (N, kmax); thành phần thừa có trọng số ~0."""
    N = len(params)
    out = {k: np.zeros((N, kmax)) for k in ("wp", "mp", "sp", "wq", "mq", "sq")}
    for k in ("wp", "wq"):
        out[k][:] = 1e-300
    for k in ("sp", "sq"):
        out[k][:] = 1.0
    for i, P in enumerate(params):
        for k in ("wp", "mp", "sp", "wq", "mq", "sq"):
            out[k][i, : len(P[k])] = P[k]
    out["lo"] = np.array([P["lo"] for P in params])
    out["hi"] = np.array([P["hi"] for P in params])
    return out


def loglik_pt(theta, A: dict):
    """Cùng công thức, viết bằng PyTensor cho pm.Potential. theta: vector (N,)."""
    import pytensor.tensor as pt

    def mix(th, w, m, s):
        lp = np.log(w) + (-0.5 * ((th[:, None] - m) / s) ** 2 - np.log(s) - 0.5 * LOG2PI)
        return pt.logsumexp(lp, axis=1)

    return mix(theta, A["wp"], A["mp"], A["sp"]) - mix(pt.clip(theta, A["lo"], A["hi"]), A["wq"], A["mq"], A["sq"])


def load_pairs(stage1_dir: Path, roi_floor: float) -> tuple[pd.DataFrame, list[np.ndarray], list[np.ndarray]]:
    """Mọi cặp (chưa lọc D48). Trả về bảng cặp, mẫu log ROI posterior và prior của từng cặp."""
    rows, post, prior = [], [], []
    for sp in sorted(stage1_dir.glob("*/summary.json")):
        s = json.loads(sp.read_text(encoding="utf-8"))
        d = sp.parent
        if not (d / "roi_prior_draws.csv").exists():
            raise SystemExit(f"{d.name}: thiếu roi_prior_draws.csv, chạy resample_prior.py trước (D52)")
        rd = pd.read_csv(d / "roi_draws.csv")
        rq = pd.read_csv(d / "roi_prior_draws.csv")
        for ch, v in s["roi"].items():
            p = rd[(rd["channel"] == ch) & (rd["kind"] == "posterior")]["roi"].to_numpy()
            q = rq[rq["channel"] == ch]["roi"].to_numpy()
            rows.append(dict(cid=s["company_id"], group=s["group"], channel=ch.replace("_spend", ""),
                             share=v["spend_share"], spend=v["spend_train"], n_post=len(p), n_prior=len(q),
                             ratio_roi=_hdi_width(p) / _hdi_width(q)))   # chỉ dùng cho độ nhạy D44 (a)
            post.append(np.log(np.maximum(p, roi_floor)))
            prior.append(np.log(np.maximum(q, roi_floor)))
    return pd.DataFrame(rows), post, prior


def lik_params_cached(stage1_dir: Path, cache: Path, roi_floor: float, kmax: int, q) -> tuple[pd.DataFrame, list[dict]]:
    df, post, prior = load_pairs(stage1_dir, roi_floor)
    key = dict(roi_floor=roi_floor, kmax=kmax, q=list(q), n=len(df))
    if cache.exists():
        z = np.load(cache, allow_pickle=True)
        if json.loads(str(z["key"])) == key:
            return df, list(z["params"])
    params = [pair_params(p, r, kmax, q, seed=i) for i, (p, r) in enumerate(zip(post, prior))]
    cache.parent.mkdir(parents=True, exist_ok=True)
    np.savez(cache, key=json.dumps(key), params=np.array(params, dtype=object))
    return df, params
