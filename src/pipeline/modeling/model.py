"""The PyMC model: baseline (trend, seasonality, events) plus channels with adstock, saturation and ROI.

revenue_t / scale ~ StudentT(nu, baseline_t + sum_c roi_c * spend_c / scale * shape_c,t, sigma_rel * max(baseline_t, MIN_BASE))

``shape_c`` is the saturated adstock normalised to sum to 1 over time (see ``transforms``),
so roi_c is incremental revenue divided by spend, with the prior the user confirmed in step 3.
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pymc as pm
import pytensor.tensor as pt

from src.pipeline.modeling import registry
from src.pipeline.modeling.design import ChannelDesign, Design, trend_columns
from src.pipeline.modeling.transforms import EPS

NOISE_SCALE = 0.3  # sigma_rel ~ HalfNormal: noise relative to the baseline
MIN_BASE = 0.05  # floor of the baseline when it scales the noise
TREND_SD = 0.3
INTERCEPT_MEAN = 0.5
INTERCEPT_SD = 0.5
NU_OFFSET = 1.0

# Registry default priors as (PyMC distribution, kwargs), per function code; kept for scripts and old callers.
# The fit itself reads each channel's priors from the design (captured in the confirmed configuration).
def _default_priors(kind: str) -> dict[str, dict[str, tuple[Any, dict[str, float]]]]:
    return {
        code: {p.name: (getattr(pm, p.distribution), dict(p.params)) for p in registry.get(kind, code).params}
        for code in registry.codes(kind)
    }


ADSTOCK_PRIORS = _default_priors("adstock")
SATURATION_PRIORS = _default_priors("saturation")


def param_name(kind: str, channel: ChannelDesign) -> str:
    return f"{kind}_{channel.id}"


def _adstock(channel: ChannelDesign, params: dict[str, Any]) -> Any:
    lags = pt.arange(channel.max_lag, dtype="float64")
    if channel.adstock == "geometric":
        raw = params["alpha"] ** lags
    else:
        raw = pt.exp(-(((lags + EPS) / params["scale"]) ** params["shape"]))
    return pt.dot(channel.lagged, raw / raw.sum())


def _saturate(channel: ChannelDesign, m: Any, params: dict[str, Any]) -> Any:
    if channel.saturation == "hill":
        mp = (m + EPS) ** params["slope"]
        return mp / (mp + params["ec"] ** params["slope"])
    e = pt.exp(-params["lam"] * m)
    return (1.0 - e) / (1.0 + e)


def _channel_contribution(channel: ChannelDesign, y_scale: float) -> Any:
    params: dict[str, Any] = {}
    for name in (*registry.param_names("adstock", channel.adstock), *registry.param_names("saturation", channel.saturation)):
        prior = channel.param_prior(name)
        params[name] = getattr(pm, prior["distribution"])(param_name(name, channel), **prior["params"])
    roi = pm.LogNormal(param_name("roi", channel), mu=channel.prior_mu, sigma=channel.prior_sigma)
    f = _saturate(channel, _adstock(channel, params) / channel.peak_spend, params)
    return roi * channel.total_spend / y_scale * f / f.sum()


def build_model(design: Design, anchor_trend: bool = True) -> pm.Model:
    """The full model for one fit.

    With ``anchor_trend`` the weight of the first trend node is fixed at 0, so the intercept is the
    baseline at the start of the window and is not confounded with the trend level.
    """
    n_nodes, n_ctrl = design.trend_basis.shape[1], design.controls.shape[1]
    n_trend = n_nodes - 1 if anchor_trend else n_nodes
    with pm.Model() as model:
        base = pm.Normal("intercept", INTERCEPT_MEAN, INTERCEPT_SD) + pt.dot(trend_columns(design, n_trend), pm.Normal("trend_w", 0.0, TREND_SD, shape=n_trend))
        if n_ctrl:
            base = base + pt.dot(design.controls, pm.Normal("control", 0.0, design.control_sd, shape=n_ctrl))
        mu = base
        for channel in design.channels:
            mu = mu + _channel_contribution(channel, design.y_scale)
        nu = pm.Gamma("nu_excess", 2.0, 0.1) + NU_OFFSET
        sigma_rel = pm.HalfNormal("sigma_rel", NOISE_SCALE)
        pm.StudentT("revenue", nu=nu, mu=mu, sigma=sigma_rel * pt.maximum(base, MIN_BASE), observed=design.y)
    return model


def draws_to_arrays(posterior: Any, design: Design) -> dict[str, np.ndarray]:
    """Posterior as flat arrays (draws × chains stacked into S), one entry per variable."""
    out: dict[str, np.ndarray] = {}
    for name in posterior.data_vars:
        arr = np.asarray(posterior[name])
        out[name] = arr.reshape(-1, *arr.shape[2:])
    return out
