from __future__ import annotations

import numpy as np
import pytest

from src.pipeline.modeling import design as dz
from src.pipeline.modeling import distributions, registry, transforms
from src.pipeline.modeling.engine import FitData, FitError


def _config(**channel) -> dict:
    ch = {"id": "ch1", "name": "Meta", "max_lag": 4, "adstock": "geometric", "saturation": "hill", "roi_prior": {"source": "learned"}, **channel}
    return {"channels": [ch], "calendar": [], "events": [], "regime": None}


def _data(n: int = 40) -> FitData:
    rng = np.random.default_rng(0)
    dates = [str(np.datetime64("2025-01-06") + np.timedelta64(7 * i, "D")) for i in range(n)]
    return FitData(dates=dates, revenue=1000 + 100 * rng.random(n), spend={"ch1": 10 + 5 * rng.random(n)}, step_days=7)


def test_registry_lists_the_four_implemented_functions():
    assert registry.codes("adstock") == ("geometric", "weibull")
    assert registry.codes("saturation") == ("hill", "logistic")
    assert {(f["kind"], f["code"]) for f in registry.listing()} == {
        ("adstock", "geometric"), ("adstock", "weibull"), ("saturation", "hill"), ("saturation", "logistic")}
    assert registry.DEFAULT_CODES == {"adstock": "geometric", "saturation": "hill"}


def test_parameter_names_are_unique_across_kinds_because_they_name_model_variables():
    names = [p for f in registry.listing() for p in f["params"]]
    assert len(names) == len(set(names))


def test_default_priors_are_the_former_hard_coded_ones_and_valid():
    assert registry.default_priors("adstock", "geometric") == {"alpha": {"distribution": "Beta", "params": {"alpha": 2.0, "beta": 2.0}}}
    assert registry.default_priors("adstock", "weibull")["scale"] == {"distribution": "Gamma", "params": {"alpha": 2.0, "beta": 0.5}}
    assert registry.default_priors("saturation", "hill")["slope"] == {"distribution": "Gamma", "params": {"alpha": 3.0, "beta": 2.0}}
    assert registry.default_priors("saturation", "logistic") == {"lam": {"distribution": "Gamma", "params": {"alpha": 3.0, "beta": 1.0}}}
    for fns in registry.ENGINE_FUNCTIONS.values():
        for f in fns.values():
            for p in f.params:
                distributions.validate(p.distribution, dict(p.params))
                assert distributions.fits_domain(p.distribution, p.domain)


def test_numpy_formulas_cover_every_registered_function():
    lagged = dz._lagged(np.array([1.0, 0, 0, 2, 0, 1]), 3)
    for a in registry.codes("adstock"):
        for s in registry.codes("saturation"):
            params = {n: np.array([0.5]) for n in (*transforms.ADSTOCK_PARAMS[a], *transforms.SATURATION_PARAMS[s])}
            assert np.allclose(transforms.channel_shape(lagged, 2.0, a, s, params).sum(axis=0), 1.0)
    assert transforms.ADSTOCK_PARAMS == {"geometric": ("alpha",), "weibull": ("shape", "scale")}
    assert transforms.SATURATION_PARAMS == {"hill": ("ec", "slope"), "logistic": ("lam",)}


def test_unknown_function_raises_key_error():
    assert not registry.has("adstock", "delayed")
    with pytest.raises(KeyError):
        registry.get("adstock", "delayed")


def test_design_uses_registry_defaults_when_the_configuration_has_no_priors():
    c = dz.build_design(_config(), _data()).channels[0]
    assert c.param_priors == {**registry.default_priors("adstock", "geometric"), **registry.default_priors("saturation", "hill")}


def test_design_takes_priors_captured_in_the_configuration():
    captured = {"alpha": {"distribution": "Beta", "params": {"alpha": 3, "beta": 1}, "prior_code": "adstock.geometric.alpha"}}
    c = dz.build_design(_config(param_priors=captured), _data()).channels[0]
    assert c.param_prior("alpha") == {"distribution": "Beta", "params": {"alpha": 3.0, "beta": 1.0}}
    assert c.param_prior("slope") == registry.default_priors("saturation", "hill")["slope"]


@pytest.mark.parametrize(
    "channel",
    [
        {"adstock": "delayed"},
        {"param_priors": {"alpha": {"distribution": "Gamma", "params": {"alpha": 2, "beta": 1}}}},
        {"param_priors": {"alpha": {"distribution": "Beta", "params": {"alpha": -1, "beta": 1}}}},
    ],
)
def test_design_rejects_unknown_functions_and_unusable_priors(channel):
    with pytest.raises(FitError):
        dz.build_design(_config(**channel), _data())


def test_model_samples_parameters_from_the_captured_priors():
    import pymc as pm

    from src.pipeline.modeling.model import ADSTOCK_PRIORS, SATURATION_PRIORS, build_model

    captured = {"alpha": {"distribution": "Beta", "params": {"alpha": 5, "beta": 1}},
                "slope": {"distribution": "LogNormal", "params": {"mu": 0.0, "sigma": 0.5}}}
    model = build_model(dz.build_design(_config(param_priors=captured), _data()))
    ops = {v.name: v.owner.op for v in model.free_RVs}
    assert type(ops["slope_ch1"]).__name__.startswith("LogNormal")
    assert type(ops["ec_ch1"]).__name__.startswith("Beta")
    assert ADSTOCK_PRIORS["geometric"]["alpha"] == (pm.Beta, {"alpha": 2.0, "beta": 2.0})
    assert SATURATION_PRIORS["logistic"]["lam"] == (pm.Gamma, {"alpha": 3.0, "beta": 1.0})


def test_identification_prior_variance_reads_the_channel_prior():
    from src.pipeline.modeling import identification

    assert identification.prior_variance("Beta", {"alpha": 2.0, "beta": 2.0}) == pytest.approx(0.05)
    with pytest.raises(ValueError):
        identification.prior_variance("Weird", {})


def test_sampler_kwargs_prefer_the_captured_profile_over_engine_options():
    from src.pipeline.modeling.pymc_engine import _sampler_kwargs

    base = {"chains": 2, "warmup": 100, "draws": 50, "target_accept": 0.9}
    options = {"cores": "auto", "compile_mode": "NUMBA"}
    old = _sampler_kwargs(base, options)
    assert old["compile_kwargs"] == {"mode": "NUMBA"}
    new = _sampler_kwargs({**base, "cores": 1, "compile_mode": None}, options)
    assert new["cores"] == 1 and "compile_kwargs" not in new
    assert new["tune"] == 100 and new["draws"] == 50 and new["target_accept"] == 0.9
