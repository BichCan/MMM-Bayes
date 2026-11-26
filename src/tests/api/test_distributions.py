from __future__ import annotations

import math

import numpy as np
import pytest

from src.pipeline.modeling import distributions as dist


def test_catalogue_lists_the_five_distributions_with_their_parameters():
    by_code = {d["code"]: d for d in dist.catalogue()}
    assert set(by_code) == {"Normal", "HalfNormal", "LogNormal", "Beta", "Gamma"}
    names = {code: [p["name"] for p in d["params"]] for code, d in by_code.items()}
    assert names == {"Normal": ["mu", "sigma"], "HalfNormal": ["sigma"], "LogNormal": ["mu", "sigma"],
                     "Beta": ["alpha", "beta"], "Gamma": ["alpha", "beta"]}
    for d in by_code.values():
        assert d["label"] and d["support"]
        for p in d["params"]:
            assert set(p) == {"name", "label", "min", "max", "default"}
            dist.validate(d["code"], {q["name"]: q["default"] for q in d["params"]})
    assert by_code["Normal"]["params"][0]["min"] is None


@pytest.mark.parametrize(
    "code, params",
    [
        ("Cauchy", {"alpha": 1}),
        (None, {}),
        ("Beta", {"alpha": 2}),
        ("Beta", {"alpha": 2, "beta": 2, "gamma": 1}),
        ("Beta", {"alpha": 0, "beta": 2}),
        ("Beta", {"alpha": 2000, "beta": 2}),
        ("Gamma", {"alpha": True, "beta": 1}),
        ("Gamma", {"alpha": "2", "beta": 1}),
        ("Normal", {"mu": math.inf, "sigma": 1}),
        ("Normal", {"mu": math.nan, "sigma": 1}),
        ("HalfNormal", {"sigma": -1}),
        ("LogNormal", {"mu": 11, "sigma": 1}),
        ("LogNormal", [0, 1]),
    ],
)
def test_invalid_distribution_or_parameters_are_rejected(code, params):
    with pytest.raises(dist.DistributionError):
        dist.validate(code, params)


def test_bounds_are_inclusive_and_values_become_floats():
    assert dist.validate("Beta", {"alpha": dist.POSITIVE_MIN, "beta": 1000}) == {"alpha": dist.POSITIVE_MIN, "beta": 1000.0}
    assert dist.validate("Normal", {"mu": -1e9, "sigma": 2}) == {"mu": -1e9, "sigma": 2.0}


@pytest.mark.parametrize(
    "code, params, expected",
    [
        ("Beta", {"alpha": 2.0, "beta": 2.0}, 0.05),
        ("Gamma", {"alpha": 3.0, "beta": 2.0}, 0.75),
        ("Normal", {"mu": 1.0, "sigma": 3.0}, 9.0),
        ("HalfNormal", {"sigma": 2.0}, 4.0 * (1 - 2 / math.pi)),
        ("LogNormal", {"mu": 0.5, "sigma": 0.4}, (math.exp(0.16) - 1) * math.exp(1.0 + 0.16)),
    ],
)
def test_variance_matches_closed_forms(code, params, expected):
    assert dist.variance(code, params) == pytest.approx(expected)


def test_summary_of_lognormal_reproduces_median_and_a_94_percent_interval():
    s = dist.summary("LogNormal", {"mu": math.log(2.0), "sigma": 0.25})
    assert s["median"] == pytest.approx(2.0)
    assert s["mean"] == pytest.approx(2.0 * math.exp(0.25**2 / 2))
    rv = dist.frozen("LogNormal", {"mu": math.log(2.0), "sigma": 0.25})
    assert rv.cdf(s["hdi_high"]) - rv.cdf(s["hdi_low"]) == pytest.approx(0.94, abs=1e-6)
    assert s["hdi_high"] - s["hdi_low"] < rv.ppf(0.97) - rv.ppf(0.03)
    assert s["hdi_low"] < rv.ppf(0.03)


def test_hdi_of_symmetric_and_half_normal():
    lo, hi = dist.hdi(dist.frozen("Normal", {"mu": 1.0, "sigma": 2.0}))
    assert (lo + hi) / 2 == pytest.approx(1.0, abs=1e-4)
    assert hi - lo == pytest.approx(2 * 2.0 * 1.8808, rel=1e-3)
    lo, hi = dist.hdi(dist.frozen("HalfNormal", {"sigma": 1.0}))
    assert lo == pytest.approx(0.0, abs=1e-6)
    assert hi == pytest.approx(1.8808, rel=1e-3)


@pytest.mark.parametrize("code, params", [("Beta", {"alpha": 0.5, "beta": 0.5}), ("Gamma", {"alpha": 0.8, "beta": 1}), ("Normal", {"mu": 0, "sigma": 1})])
def test_preview_returns_a_finite_density_on_a_grid(code, params):
    out = dist.preview(code, params)
    assert len(out["x"]) == len(out["density"]) == dist.PREVIEW_POINTS
    assert np.all(np.isfinite(out["density"])) and min(out["density"]) >= 0
    assert np.all(np.diff(out["x"]) > 0)
    assert set(out["summary"]) == {"mean", "median", "hdi_low", "hdi_high"}


def test_preview_rejects_invalid_parameters():
    with pytest.raises(dist.DistributionError):
        dist.preview("Gamma", {"alpha": -1, "beta": 1})


@pytest.mark.parametrize(
    "code, domain, ok",
    [("Beta", "unit", True), ("Gamma", "unit", False), ("Gamma", "positive", True), ("Beta", "positive", True),
     ("Normal", "positive", False), ("HalfNormal", "positive", True), ("Normal", "real", True)],
)
def test_fits_domain(code, domain, ok):
    assert dist.fits_domain(code, domain) is ok
