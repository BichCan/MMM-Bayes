"""Results of a fit computed from posterior draws (numpy only, no PyMC import).

``draws`` maps each model variable to an array whose first axis is the stacked
draws (chains × draws). Money values are in the revenue currency.
"""
from __future__ import annotations

from typing import Any

import numpy as np

from src.pipeline.modeling import transforms
from src.pipeline.modeling.design import ChannelDesign, Design, trend_columns
from src.pipeline.modeling.model import MIN_BASE, NU_OFFSET, param_name
from src.pipeline.modeling.transforms import ADSTOCK_PARAMS, SATURATION_PARAMS

MAX_DRAWS_FOR_CURVES = 400
CURVE_MULTIPLIERS = tuple(round(0.1 * i, 1) for i in range(0, 21))  # 0 … 2 × the observed spend
MARGINAL_STEP = 0.01
TOTAL_LEVEL = "total"  # ``model_roi.level`` of the row that sums every channel draw by draw
TOTAL_CHANNEL = "__total__"


def hdi(x: np.ndarray, prob: float) -> tuple[float, float]:
    """Shortest interval holding ``prob`` of the draws."""
    s = np.sort(np.asarray(x, dtype=float))
    k = max(1, int(np.ceil(prob * len(s))))
    if k >= len(s):
        return float(s[0]), float(s[-1])
    widths = s[k - 1:] - s[: len(s) - k + 1]
    i = int(np.argmin(widths))
    return float(s[i]), float(s[i + k - 1])


def _stats(x: np.ndarray, prob: float) -> dict[str, float]:
    lo, hi = hdi(x, prob)
    return {"mean": float(np.mean(x)), "std": float(np.std(x)), "median": float(np.median(x)), "ci_lower": lo, "ci_upper": hi}


def _params(draws: dict[str, np.ndarray], channel: ChannelDesign, thin: slice | None = None) -> dict[str, np.ndarray]:
    names = (*ADSTOCK_PARAMS[channel.adstock], *SATURATION_PARAMS[channel.saturation])
    return {k: (draws[param_name(k, channel)][thin] if thin else draws[param_name(k, channel)]) for k in names}


def _thin(n_draws: int) -> slice:
    return slice(None, None, max(1, n_draws // MAX_DRAWS_FOR_CURVES))


def channel_contributions(draws: dict[str, np.ndarray], design: Design, thin: slice) -> np.ndarray:
    """Contribution of each channel in currency, shape (channels, periods, draws)."""
    out = []
    for c in design.channels:
        shape = transforms.channel_shape(c.lagged, c.peak_spend, c.adstock, c.saturation, _params(draws, c, thin))
        out.append(draws[param_name("roi", c)][thin][None, :] * c.total_spend * shape)
    return np.stack(out)


def marginal_roi(channel: ChannelDesign, draws: dict[str, np.ndarray], thin: slice) -> np.ndarray:
    """Extra revenue per extra unit of spend at the observed level (1% more spend), per draw."""
    params = _params(draws, channel, thin)
    roi = draws[param_name("roi", channel)][thin]

    def total(multiplier: float) -> np.ndarray:
        return transforms.saturate(channel.saturation, transforms.adstock(channel.lagged * multiplier, channel.adstock, params) / channel.peak_spend, params).sum(axis=0)

    base = total(1.0)
    return roi * (total(1.0 + MARGINAL_STEP) - base) / (MARGINAL_STEP * base)


def total_row(draws: dict[str, np.ndarray], design: Design, prob: float) -> dict[str, Any]:
    """All channels together, computed per draw so the interval is the HDI of the total, not a sum of bounds.

    ROI is Σ roi·spend / Σ spend and the contribution share is Σ roi·spend / observed revenue.
    """
    incremental = sum(draws[param_name("roi", c)] * c.total_spend for c in design.channels)
    spend = float(sum(c.total_spend for c in design.channels))
    roi = incremental / spend
    r, s = _stats(roi, prob), _stats(incremental / (float(np.sum(design.y)) * design.y_scale) * 100, prob)
    return {
        "channel_name": TOTAL_CHANNEL, "level": TOTAL_LEVEL, "level_value": None, "hdi_prob": prob,
        "roi_mean": r["mean"], "roi_std": r["std"], "roi_ci_lower": r["ci_lower"], "roi_ci_upper": r["ci_upper"],
        "mroi_mean": None, "mroi_ci_lower": None, "mroi_ci_upper": None,
        "incremental_revenue": float(np.mean(incremental)), "spend": spend,
        "period_start": design.dates[0], "period_end": design.dates[-1],
        "prob_roi_gt_1": float(np.mean(roi > 1)), "evidence_status": None,
        "contribution_pct_mean": s["mean"], "contribution_pct_ci_lower": s["ci_lower"], "contribution_pct_ci_upper": s["ci_upper"],
    }


def roi_rows(draws: dict[str, np.ndarray], design: Design, prob: float) -> list[dict[str, Any]]:
    """Rows for ``model_roi``: one per channel (ROI, marginal ROI, contribution share, all with HDI) and one for the total."""
    thin = _thin(len(draws["intercept"]))
    total_revenue = float(np.sum(design.y)) * design.y_scale  # observed revenue of the fit window
    rows = []
    for c in design.channels:
        roi = draws[param_name("roi", c)]
        mroi = marginal_roi(c, draws, thin)
        share = roi * c.total_spend / total_revenue * 100
        r, m, s = _stats(roi, prob), _stats(mroi, prob), _stats(share, prob)
        rows.append({
            "channel_name": c.name, "level": "global", "level_value": None, "hdi_prob": prob,
            "roi_mean": r["mean"], "roi_std": r["std"], "roi_ci_lower": r["ci_lower"], "roi_ci_upper": r["ci_upper"],
            "mroi_mean": m["mean"], "mroi_ci_lower": m["ci_lower"], "mroi_ci_upper": m["ci_upper"],
            "incremental_revenue": float(np.mean(roi) * c.total_spend), "spend": c.total_spend,
            "period_start": design.dates[0], "period_end": design.dates[-1],
            "prob_roi_gt_1": float(np.mean(roi > 1)), "evidence_status": None,
            "contribution_pct_mean": s["mean"], "contribution_pct_ci_lower": s["ci_lower"], "contribution_pct_ci_upper": s["ci_upper"],
        })
    if rows:
        rows.append(total_row(draws, design, prob))
    return rows


def coefficient_rows(draws: dict[str, np.ndarray], design: Design, prob: float) -> list[dict[str, Any]]:
    """Per-channel parameters (ROI, adstock, saturation) with posterior summaries."""
    rows = []
    for c in design.channels:
        for kind in ("roi", *ADSTOCK_PARAMS[c.adstock], *SATURATION_PARAMS[c.saturation]):
            group = {"roi": "roi", **{k: "adstock" for k in ADSTOCK_PARAMS[c.adstock]}, **{k: "saturation" for k in SATURATION_PARAMS[c.saturation]}}[kind]
            rows.append({"channel_name": c.name, "parameter_name": f"{group}_{kind}" if group != "roi" else "roi", "level": "global", **_stats(draws[param_name(kind, c)], prob)})
    return rows


def _summary(x: np.ndarray, prob: float) -> dict[str, float]:
    lo, hi = hdi(x, prob)
    return {"mean": float(np.mean(x)), "ci_lower": lo, "ci_upper": hi}


def decomposition(draws: dict[str, np.ndarray], design: Design, prob: float = 0.94) -> dict[str, Any]:
    """Posterior-mean revenue split by period (baseline, seasonality, events, each channel) in currency.

    Also holds the posterior-predictive band of the fitted revenue per period, its coverage of the
    actual revenue, and the total of every component over the window with its HDI.
    """
    thin = _thin(len(draws["intercept"]))
    scale = design.y_scale
    base = draws["intercept"][thin][None, :] + trend_columns(design, draws["trend_w"].shape[1]) @ draws["trend_w"][thin].T
    seasonality, events = np.zeros_like(base), np.zeros_like(base)
    if design.controls.shape[1]:
        weights = draws["control"][thin].T
        seasonal = np.array([n.startswith("Mùa vụ") for n in design.control_names])
        seasonality = design.controls[:, seasonal] @ weights[seasonal]
        events = design.controls[:, ~seasonal] @ weights[~seasonal]
    channels = channel_contributions(draws, design, thin)  # currency
    mu = base + seasonality + events + channels.sum(axis=0) / scale
    sigma = draws["sigma_rel"][thin][None, :] * np.maximum(base + seasonality + events, MIN_BASE)
    nu = (draws["nu_excess"][thin] + NU_OFFSET)[None, :]
    predicted = (mu + sigma * np.random.default_rng(0).standard_t(nu, size=mu.shape)) * scale
    low, high = np.quantile(predicted, [(1 - prob) / 2, 1 - (1 - prob) / 2], axis=1)
    actual = design.y * scale
    return {
        "dates": design.dates, "step_days": design.step_days, "actual": actual.tolist(),
        "fitted": (mu.mean(axis=1) * scale).tolist(), "pred_low": low.tolist(), "pred_high": high.tolist(),
        "coverage": float(np.mean((actual >= low) & (actual <= high))), "hdi_prob": prob,
        "baseline": (base.mean(axis=1) * scale).tolist(),
        "seasonality": (seasonality.mean(axis=1) * scale).tolist(), "events": (events.mean(axis=1) * scale).tolist(),
        "controls": ((seasonality + events).mean(axis=1) * scale).tolist(),
        "channels": {c.name: channels[i].mean(axis=1).tolist() for i, c in enumerate(design.channels)},
        "totals": {
            "baseline": _summary(base.sum(axis=0) * scale, prob), "seasonality": _summary(seasonality.sum(axis=0) * scale, prob),
            "events": _summary(events.sum(axis=0) * scale, prob),
            "channels": {c.name: _summary(channels[i].sum(axis=0), prob) for i, c in enumerate(design.channels)},
        },
    }


def response_curves(draws: dict[str, np.ndarray], design: Design) -> dict[str, Any]:
    """Incremental revenue over the observed window if spend were scaled by each multiplier."""
    thin = _thin(len(draws["intercept"]))
    out: dict[str, Any] = {"multipliers": list(CURVE_MULTIPLIERS), "channels": {}}
    for c in design.channels:
        params, roi = _params(draws, c, thin), draws[param_name("roi", c)][thin]
        base = transforms.saturate(c.saturation, transforms.adstock(c.lagged, c.adstock, params) / c.peak_spend, params).sum(axis=0)
        mean, lo, hi = [], [], []
        for k in CURVE_MULTIPLIERS:
            f = transforms.saturate(c.saturation, transforms.adstock(c.lagged * k, c.adstock, params) / c.peak_spend, params).sum(axis=0)
            revenue = roi * c.total_spend * f / base
            low, high = hdi(revenue, 0.94)
            mean.append(float(revenue.mean())), lo.append(low), hi.append(high)
        out["channels"][c.name] = {"spend": [c.total_spend * k for k in CURVE_MULTIPLIERS], "revenue_mean": mean, "revenue_lower": lo, "revenue_upper": hi}
    return out
