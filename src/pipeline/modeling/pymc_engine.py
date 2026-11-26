"""Engine that fits the Bayesian MMM with PyMC (NUTS) and summarises the posterior."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

import yaml

from src.pipeline.modeling import diagnostics, identification, posterior, registry
from src.pipeline.modeling.design import MIN_SPEND_SHARE, Design, build_design
from src.pipeline.modeling.engine import FitData, FitError, FitResult, ProgressFn
from src.pipeline.modeling.model import build_model, draws_to_arrays
from src.pipeline.modeling.transforms import ADSTOCK_PARAMS, SATURATION_PARAMS

CONFIG_PATH = Path(__file__).resolve().parents[3] / "configs" / "model_config.yaml"
DEFAULT_HDI_PROB = 0.94
DEFAULT_THRESHOLDS = {"rhat_max": 1.01, "ess_min": 400, "divergences_max": 0}
STAGE_PREPARE, STAGE_START, STAGE_SAMPLE, STAGE_RESULTS, STAGE_DIAGNOSE = range(5)

PARAM_LABELS = registry.param_labels()
_INDEXED = re.compile(r"^(?P<base>[A-Za-z_]+)\[(?P<i>\d+)\]$")


def engine_options() -> dict[str, Any]:
    with CONFIG_PATH.open(encoding="utf-8") as fh:
        return (yaml.safe_load(fh) or {}).get("engine", {})


def weak_thresholds() -> dict[str, Any]:
    with CONFIG_PATH.open(encoding="utf-8") as fh:
        return (yaml.safe_load(fh) or {})["weak_identification"]


def parameter_labels(design: Design) -> dict[str, str]:
    """Readable names for the diagnostics table, keyed by model variable name."""
    labels = {"intercept": "Hệ số chặn", "sigma_rel": "σ tương đối (nhiễu)", "nu_excess": "ν (Student-t)"}
    for c in design.channels:
        labels[f"roi_{c.id}"] = f"ROI · {c.name}"
        for k in (*ADSTOCK_PARAMS[c.adstock], *SATURATION_PARAMS[c.saturation]):
            labels[f"{k}_{c.id}"] = f"{PARAM_LABELS[k]} · {c.name}"
    return labels


def label_of(var: str, labels: dict[str, str], design: Design) -> str:
    m = _INDEXED.match(var)
    if not m:
        return labels.get(var, var)
    i = int(m["i"])
    if m["base"] == "control":
        return design.control_names[i]
    if m["base"] == "trend_w":
        return f"Trend · nút {i + 2}"  # nút 1 được neo bằng 0, không lấy mẫu
    return var


class _Progress:
    """Turns PyMC's per-draw callback into stage progress, divergence count and cancel checks."""

    def __init__(self, progress: ProgressFn, total: int) -> None:
        self._progress, self._total = progress, max(1, total)
        self._seen = 0
        self.divergences = 0

    def __call__(self, trace: Any, draw: Any) -> None:
        self._seen += 1
        stats = draw.stats[0] if draw.stats else {}
        if not draw.tuning and stats.get("diverging"):
            self.divergences += 1
        self._progress(STAGE_SAMPLE, self._seen / self._total, {"divergences": self.divergences})


def _sampler_kwargs(sampler: dict[str, Any], options: dict[str, Any]) -> dict[str, Any]:
    """PyMC sample() arguments. ``cores`` and ``compile_mode`` come from the sampler profile captured in the
    configuration when it has them, else from the engine options (configurations confirmed before profiles existed)."""
    chains = int(sampler["chains"])
    cores = sampler["cores"] if "cores" in sampler else options.get("cores", "auto")
    compile_mode = sampler["compile_mode"] if "compile_mode" in sampler else options.get("compile_mode")
    kwargs: dict[str, Any] = {
        "draws": int(sampler["draws"]), "tune": int(sampler["warmup"]), "chains": chains,
        "cores": min(chains, os.cpu_count() or 1) if cores == "auto" else int(cores),
        "target_accept": float(sampler["target_accept"]), "progressbar": False,
    }
    if compile_mode:
        kwargs["compile_kwargs"] = {"mode": compile_mode}
    return kwargs


def _parameter_table(idata: Any, design: Design) -> tuple[list[dict[str, Any]], int]:
    import arviz as az

    summary = az.summary(idata)
    labels = parameter_labels(design)
    rows = [
        {"name": label_of(str(var), labels, design), "rhat": r["r_hat"], "ess_bulk": r["ess_bulk"], "ess_tail": r["ess_tail"]}
        for var, r in summary.iterrows()
    ]
    return rows, int(idata.sample_stats["diverging"].sum())


class PyMCEngine:
    """Fits the model and returns diagnostics, ROI rows and result artifacts."""

    name = "pymc"

    def fit(self, config: dict[str, Any], data: FitData, progress: ProgressFn, seed: int | None) -> FitResult:
        import pymc as pm

        progress(STAGE_PREPARE, 0.0, {})
        design = build_design(config, data, min_spend_share=float(engine_options().get("drop_channel_below_share", MIN_SPEND_SHARE)))
        progress(STAGE_PREPARE, 1.0, {})
        progress(STAGE_START, 0.0, {})
        model = build_model(design)
        sampler = config.get("sampler") or {}
        kwargs = _sampler_kwargs(sampler, engine_options())
        tracker = _Progress(progress, kwargs["chains"] * (kwargs["draws"] + kwargs["tune"]))
        with model:
            idata = pm.sample(random_seed=seed, callback=tracker, **kwargs)
        return self._summarise(idata, design, config, progress)

    def _summarise(self, idata: Any, design: Design, config: dict[str, Any], progress: ProgressFn) -> FitResult:
        progress(STAGE_RESULTS, 0.0, {})
        draws = draws_to_arrays(idata.posterior, design)
        prob = float(config.get("hdi_prob") or DEFAULT_HDI_PROB)
        roi = posterior.roi_rows(draws, design, prob)
        coefficients = posterior.coefficient_rows(draws, design, prob)
        artifacts = {
            "decomposition": json.dumps(posterior.decomposition(draws, design, prob)).encode("utf-8"),
            "response_curve": json.dumps(posterior.response_curves(draws, design)).encode("utf-8"),
        }
        progress(STAGE_RESULTS, 1.0, {})
        progress(STAGE_DIAGNOSE, 0.0, {})
        parameters, divergences = _parameter_table(idata, design)
        report = diagnostics.evaluate(parameters, divergences, config.get("thresholds") or DEFAULT_THRESHOLDS)
        if design.skipped:
            report["skipped_components"] = design.skipped
        report["weak_identification"] = identification.evaluate(draws, design, weak_thresholds())
        return FitResult(
            diagnostics=report, n_observations=len(design.dates), n_parameters=len(parameters),
            library_versions=_versions(), coefficients=coefficients, roi=roi, artifacts=artifacts,
        )


def _versions() -> dict[str, str]:
    from src.services.fit_runner import library_versions

    return library_versions()


__all__ = ["FitError", "PyMCEngine", "engine_options"]
