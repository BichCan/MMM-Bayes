"""Prior distributions the engine can use, their parameters, and numpy/scipy views of them.

Codes are PyMC class names (``pm.<code>``), with PyMC's parametrisation: Gamma(alpha, beta) has rate beta,
LogNormal(mu, sigma) is on the log scale. Nothing here imports PyMC, so the admin preview and the
identification checks run without it.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy import optimize, stats

POSITIVE_MIN = 1e-4  # lower bound of a positive parameter (bounds are inclusive)
HDI_PROB = 0.94
PREVIEW_POINTS = 200
PREVIEW_TAIL = 0.001  # the preview grid runs from this quantile to 1 - this quantile

DOMAINS = ("real", "positive", "unit")  # values a distribution produces: any real, > 0, in (0, 1)


class DistributionError(ValueError):
    """The distribution is unknown or its parameters are invalid; the message is shown to the user."""


@dataclass(frozen=True)
class ParamSpec:
    name: str
    label: str
    min: float | None
    max: float | None
    default: float


@dataclass(frozen=True)
class Distribution:
    code: str
    label: str
    support: str
    domain: str
    params: tuple[ParamSpec, ...]

    @property
    def param_names(self) -> tuple[str, ...]:
        return tuple(p.name for p in self.params)


_SIGMA = ParamSpec("sigma", "Độ lệch chuẩn (sigma)", POSITIVE_MIN, 100.0, 1.0)
DISTRIBUTIONS: dict[str, Distribution] = {
    d.code: d
    for d in (
        Distribution("Normal", "Chuẩn (Normal)", "Số thực", "real",
                     (ParamSpec("mu", "Trung bình (mu)", None, None, 0.0), _SIGMA)),
        Distribution("HalfNormal", "Nửa chuẩn (HalfNormal)", "Số dương", "positive", (_SIGMA,)),
        Distribution("LogNormal", "Log-chuẩn (LogNormal)", "Số dương", "positive",
                     (ParamSpec("mu", "Trung bình của log (mu)", -10.0, 10.0, 0.0),
                      ParamSpec("sigma", "Độ lệch chuẩn của log (sigma)", POSITIVE_MIN, 5.0, 1.0))),
        Distribution("Beta", "Beta", "Khoảng (0, 1)", "unit",
                     (ParamSpec("alpha", "alpha", POSITIVE_MIN, 1000.0, 2.0), ParamSpec("beta", "beta", POSITIVE_MIN, 1000.0, 2.0))),
        Distribution("Gamma", "Gamma", "Số dương", "positive",
                     (ParamSpec("alpha", "alpha (hình dạng)", POSITIVE_MIN, 1000.0, 2.0),
                      ParamSpec("beta", "beta (tốc độ)", POSITIVE_MIN, 1000.0, 1.0))),
    )
}


def catalogue() -> list[dict[str, Any]]:
    """The distributions as the admin API lists them."""
    return [
        {"code": d.code, "label": d.label, "support": d.support,
         "params": [{"name": p.name, "label": p.label, "min": p.min, "max": p.max, "default": p.default} for p in d.params]}
        for d in DISTRIBUTIONS.values()
    ]


def get(code: Any) -> Distribution:
    dist = DISTRIBUTIONS.get(code) if isinstance(code, str) else None
    if dist is None:
        raise DistributionError(f"Phân phối không hợp lệ. Chọn một trong: {', '.join(DISTRIBUTIONS)}.")
    return dist


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) else None


def validate(code: Any, params: Any) -> dict[str, float]:
    """The parameters as floats, exactly the names the distribution takes, each inside its bounds.

    Raises:
        DistributionError: unknown distribution, missing or extra parameter, non-number, out of bounds.
    """
    dist = get(code)
    if not isinstance(params, dict):
        raise DistributionError("Tham số phải là một đối tượng tên → giá trị.")
    extra = sorted(set(params) - set(dist.param_names))
    if extra:
        raise DistributionError(f"{dist.code} không có tham số: {', '.join(extra)}.")
    out: dict[str, float] = {}
    for spec in dist.params:
        value = _number(params.get(spec.name))
        if value is None:
            raise DistributionError(f"Tham số {spec.name} của {dist.code} phải là số hữu hạn.")
        if (spec.min is not None and value < spec.min) or (spec.max is not None and value > spec.max):
            raise DistributionError(f"Tham số {spec.name} của {dist.code} phải trong khoảng {_bounds(spec)}.")
        out[spec.name] = value
    return out


def _bounds(spec: ParamSpec) -> str:
    low = "-∞" if spec.min is None else f"{spec.min:g}"
    high = "∞" if spec.max is None else f"{spec.max:g}"
    return f"[{low}, {high}]"


def fits_domain(code: str, domain: str) -> bool:
    """Whether every value of the distribution is a valid value of a parameter living on ``domain``."""
    produced = get(code).domain
    if domain == "real":
        return True
    if domain == "positive":
        return produced in ("positive", "unit")
    return produced == "unit"


def frozen(code: str, params: dict[str, float]) -> Any:
    """The scipy distribution with PyMC's parametrisation (parameters must be validated)."""
    if code == "Normal":
        return stats.norm(loc=params["mu"], scale=params["sigma"])
    if code == "HalfNormal":
        return stats.halfnorm(scale=params["sigma"])
    if code == "LogNormal":
        return stats.lognorm(s=params["sigma"], scale=math.exp(params["mu"]))
    if code == "Beta":
        return stats.beta(params["alpha"], params["beta"])
    if code == "Gamma":
        return stats.gamma(a=params["alpha"], scale=1.0 / params["beta"])
    raise DistributionError(f"Phân phối không hợp lệ: {code}.")


def variance(code: str, params: dict[str, float]) -> float:
    return float(frozen(code, params).var())


def hdi(rv: Any, prob: float = HDI_PROB) -> tuple[float, float]:
    """Shortest interval holding ``prob`` of a unimodal distribution."""
    tail = 1.0 - prob

    def width(p: float) -> float:
        return float(rv.ppf(p + prob) - rv.ppf(p))

    found = optimize.minimize_scalar(width, bounds=(0.0, tail), method="bounded", options={"xatol": 1e-7})
    best = min((0.0, tail, float(found.x)), key=width)
    return float(rv.ppf(best)), float(rv.ppf(best + prob))


def summary(code: str, params: dict[str, float]) -> dict[str, float]:
    """Mean, median and 94% HDI."""
    rv = frozen(code, params)
    low, high = hdi(rv)
    return {"mean": float(rv.mean()), "median": float(rv.median()), "hdi_low": low, "hdi_high": high}


def preview(code: Any, params: Any) -> dict[str, Any]:
    """Density on a grid covering all but ``PREVIEW_TAIL`` of each tail, with the summary.

    Raises:
        DistributionError: the distribution or its parameters are invalid.
    """
    clean = validate(code, params)
    rv = frozen(code, clean)
    x = np.linspace(float(rv.ppf(PREVIEW_TAIL)), float(rv.ppf(1.0 - PREVIEW_TAIL)), PREVIEW_POINTS)
    density = np.nan_to_num(rv.pdf(x), nan=0.0, posinf=0.0, neginf=0.0)
    return {"x": x.tolist(), "density": density.tolist(), "summary": summary(code, clean)}
