"""Adstock and saturation in numpy; the PyMC model uses the same formulas on tensors.

``params`` hold one value per posterior draw (arrays of shape (S,)) or scalars, so the
same functions serve point checks and whole-posterior post-processing.
"""
from __future__ import annotations

import numpy as np

from src.pipeline.modeling import registry

# Keeps x ** p differentiable at x = 0 (the gradient of 0 ** p with respect to p is NaN).
EPS = 1e-8

# Parameter names per function, from the engine registry (the one list of implemented functions).
ADSTOCK_PARAMS = {code: registry.param_names("adstock", code) for code in registry.codes("adstock")}
SATURATION_PARAMS = {code: registry.param_names("saturation", code) for code in registry.codes("saturation")}


def adstock_weights(kind: str, max_lag: int, params: dict[str, np.ndarray]) -> np.ndarray:
    """Normalised lag weights, shape (max_lag, S): lag 0 first, each column sums to 1."""
    lags = np.arange(max_lag, dtype=float)[:, None]
    if kind == "geometric":
        raw = np.power(np.atleast_1d(params["alpha"])[None, :], lags)
    elif kind == "weibull":
        raw = np.exp(-np.power((lags + EPS) / np.atleast_1d(params["scale"])[None, :], np.atleast_1d(params["shape"])[None, :]))
    else:
        raise ValueError(f"unknown adstock: {kind}")
    return raw / raw.sum(axis=0, keepdims=True)


def adstock(lagged: np.ndarray, kind: str, params: dict[str, np.ndarray]) -> np.ndarray:
    """Adstocked spend, shape (n, S)."""
    return lagged @ adstock_weights(kind, lagged.shape[1], params)


def saturate(kind: str, m: np.ndarray, params: dict[str, np.ndarray]) -> np.ndarray:
    """Saturation of media in [0, 1]; ``m`` has shape (n, S) or (n, 1)."""
    if kind == "hill":
        ec, slope = np.atleast_1d(params["ec"])[None, :], np.atleast_1d(params["slope"])[None, :]
        mp = np.power(m + EPS, slope)
        return mp / (mp + np.power(ec, slope))
    if kind == "logistic":
        e = np.exp(-np.atleast_1d(params["lam"])[None, :] * m)
        return (1.0 - e) / (1.0 + e)
    raise ValueError(f"unknown saturation: {kind}")


def channel_response(lagged: np.ndarray, peak: float, a_kind: str, s_kind: str, params: dict[str, np.ndarray]) -> np.ndarray:
    """Saturated adstock of the spend scaled by its peak, shape (n, S): the channel's curve before the coefficient."""
    return saturate(s_kind, adstock(lagged, a_kind, params) / peak, params)


def channel_shape(lagged: np.ndarray, peak: float, a_kind: str, s_kind: str, params: dict[str, np.ndarray]) -> np.ndarray:
    """Saturated adstock normalised to sum to 1 over time, shape (n, S).

    Multiplying by roi * spend / revenue_scale gives the channel's contribution, so
    the total over all periods equals roi * spend, which is what ROI means.
    """
    f = channel_response(lagged, peak, a_kind, s_kind, params)
    return f / f.sum(axis=0, keepdims=True)
