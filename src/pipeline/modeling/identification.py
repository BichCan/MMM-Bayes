"""Weak-identification flags per channel, computed from posterior draws (numpy only).

A flag is a warning, never a correction: nothing is dropped or refitted. The thresholds are
proposals from ``configs/model_config.yaml`` and are reported with the flags.
"""
from __future__ import annotations

from typing import Any

import numpy as np

from src.pipeline.modeling import distributions, posterior, transforms
from src.pipeline.modeling.design import ChannelDesign, Design
from src.pipeline.modeling.model import param_name

UPPER_PERCENTILE = 97


def prior_variance(dist: Any, kwargs: dict[str, float]) -> float:
    """Variance of a prior given as a distribution code (``"Beta"``) or a PyMC class, with its parameters."""
    code = dist if isinstance(dist, str) else dist.__name__
    if code not in distributions.DISTRIBUTIONS:
        raise ValueError(f"no prior variance for {code}")
    return distributions.variance(code, kwargs)


def lognormal_variance(mu: float, sigma: float) -> float:
    return float((np.exp(sigma**2) - 1) * np.exp(2 * mu + sigma**2))


def channel_beta(draws: dict[str, np.ndarray], channel: ChannelDesign, y_scale: float, thin: slice) -> np.ndarray:
    """Coefficient of the saturated adstock (revenue scaled by its median): roi * spend / (y_scale * sum of the curve)."""
    params = posterior._params(draws, channel, thin)
    curve = transforms.channel_response(channel.lagged, channel.peak_spend, channel.adstock, channel.saturation, params)
    return draws[param_name("roi", channel)][thin] * channel.total_spend / (y_scale * curve.sum(axis=0))


def _flag(code: str, label: str, value: Any, threshold: float) -> dict[str, Any]:
    return {"code": code, "label": label, "value": value, "threshold": threshold}


def _contraction(channel: ChannelDesign, draws: dict[str, np.ndarray]) -> dict[str, float]:
    """How much narrower each posterior is than its prior (1 - posterior variance / prior variance)."""
    out = {"roi": 1 - float(np.var(draws[param_name("roi", channel)], ddof=1)) / lognormal_variance(channel.prior_mu, channel.prior_sigma)}
    for kind in (*transforms.ADSTOCK_PARAMS[channel.adstock], *transforms.SATURATION_PARAMS[channel.saturation]):
        prior = channel.param_prior(kind)
        out[kind] = 1 - float(np.var(draws[param_name(kind, channel)], ddof=1)) / prior_variance(prior["distribution"], prior["params"])
    return out


def evaluate(draws: dict[str, np.ndarray], design: Design, thresholds: dict[str, Any]) -> dict[str, Any]:
    thin = posterior._thin(len(draws["intercept"]))
    channels = []
    for c in design.channels:
        params = posterior._params(draws, c)
        beta = float(np.median(channel_beta(draws, c, design.y_scale, thin)))
        flags = []
        if beta < thresholds["beta_min"]:
            flags.append(_flag("beta_near_zero", "Hệ số β gần 0", beta, thresholds["beta_min"]))
        if c.saturation == "hill" and float(np.median(params["ec"])) < thresholds["k_min"]:
            flags.append(_flag("k_too_small", "Điểm bão hòa K quá nhỏ", float(np.median(params["ec"])), thresholds["k_min"]))
        if c.adstock == "geometric":
            top = float(np.percentile(params["alpha"], UPPER_PERCENTILE))
            if top > thresholds["lambda_max"]:
                flags.append(_flag("lambda_at_bound", "Hệ số adstock λ chạm biên", top, thresholds["lambda_max"]))
        weak = sorted(k for k, v in _contraction(c, draws).items() if v < thresholds["contraction_min"])
        if weak:
            flags.append(_flag("prior_dominated", "Gần như trùng prior (dữ liệu chưa thu hẹp)", weak, thresholds["contraction_min"]))
        channels.append({"channel": c.name, "beta_median": beta, "flags": flags})
    return {"status": "proposed", "note": thresholds.get("note"), "thresholds": {k: v for k, v in thresholds.items() if k != "note"}, "channels": channels}
