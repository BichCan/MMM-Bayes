"""Chẩn đoán hội tụ theo D17, tự cài để không phụ thuộc API arviz (bản 1.x đổi tên hàm).

R-hat: rank-normalized split R-hat, lấy max của bản bulk và bản tail (Vehtari và cộng sự, 2021).
ESS bulk: ESS của mẫu đã rank-normalize; ESS tail: min ESS của hai chỉ báo x <= q05 và x <= q95.
Đầu vào: mảng (chain, draw).
"""
from __future__ import annotations

import numpy as np
from scipy.stats import norm, rankdata


def _split(x: np.ndarray) -> np.ndarray:
    n = x.shape[1] // 2
    return np.concatenate([x[:, :n], x[:, -n:]], axis=0)


def _z(x: np.ndarray) -> np.ndarray:
    r = rankdata(x, method="average").reshape(x.shape)
    return norm.ppf((r - 0.375) / (x.size + 0.25))


def _rhat_raw(x: np.ndarray) -> float:
    x = _split(x)
    m, n = x.shape
    w = x.var(axis=1, ddof=1).mean()
    b = n * x.mean(axis=1).var(ddof=1)
    if w <= 0:
        return np.nan
    return float(np.sqrt(((n - 1) / n * w + b / n) / w))


def rhat(x: np.ndarray) -> float:
    x = np.asarray(x, dtype=float)
    bulk = _rhat_raw(_z(x))
    tail = _rhat_raw(_z(np.abs(x - np.median(x))))
    return float(np.nanmax([bulk, tail]))


def _autocov(x: np.ndarray) -> np.ndarray:
    n = len(x)
    f = np.fft.rfft(x - x.mean(), n=2 * n)
    ac = np.fft.irfft(f * np.conj(f))[:n] / n
    return ac


def _ess_raw(x: np.ndarray) -> float:
    x = _split(x)
    m, n = x.shape
    if np.all(x == x[0, 0]):
        return np.nan
    acov = np.array([_autocov(c) for c in x])
    chain_var = acov[:, 0] * n / (n - 1)
    mean_var = chain_var.mean()
    var_plus = mean_var * (n - 1) / n + x.mean(axis=1).var(ddof=1) if m > 1 else mean_var
    rho = np.zeros(n)
    rho[0] = 1.0
    t = 1
    while t < n - 1:
        rho[t] = 1 - (mean_var - acov[:, t].mean()) / var_plus
        rho[t + 1] = 1 - (mean_var - acov[:, t + 1].mean()) / var_plus
        if rho[t] + rho[t + 1] < 0:
            break
        t += 2
    last = t - 1
    # dãy cặp đơn điệu giảm (Geyer)
    for k in range(3, last, 2):
        s_prev = rho[k - 2] + rho[k - 1]
        if rho[k - 1] + rho[k] > s_prev:
            rho[k - 1] = s_prev / 2
            rho[k] = s_prev / 2
    tau = -1 + 2 * rho[:last + 1].sum() + (rho[last + 1] if last + 1 < n else 0)
    tau = max(tau, 1 / np.log10(m * n))
    return float(m * n / tau)


def ess_bulk(x: np.ndarray) -> float:
    return _ess_raw(_z(np.asarray(x, dtype=float)))


def ess_tail(x: np.ndarray) -> float:
    x = np.asarray(x, dtype=float)
    q05, q95 = np.quantile(x, [0.05, 0.95])
    return float(np.nanmin([_ess_raw((x <= q05).astype(float)), _ess_raw((x <= q95).astype(float))]))


def hdi(x: np.ndarray, prob: float = 0.94) -> tuple[float, float]:
    x = np.sort(np.asarray(x, dtype=float).ravel())
    x = x[np.isfinite(x)]
    n = len(x)
    m = int(np.ceil(prob * n))
    i = int(np.argmin(x[m - 1:] - x[: n - m + 1]))
    return float(x[i]), float(x[i + m - 1])
