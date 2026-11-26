"""Acceptance checks of the engine that need real fits (spec section 9).

Runs, one fit at a time, and stores every result as soon as it is ready so a stopped run can resume:

- companies: three companies of the prior-learning study with the default prior; D17 and the
  comparison of the median ROI with stage 1 (``research/prior_learning/outputs/stage1/main_custom``).
- synthetic: revenue simulated from the model with known ROI (3 channels, 2 years, daily), 10 repetitions;
  share of (channel, repetition) pairs whose true ROI is inside the 94% HDI, and D17 of every fit.
- repro: repetition 0 fitted twice with the same seed; largest difference of the mean ROI.
- stage1prior: the three companies again, each channel with a LogNormal fitted to the stage-1 prior draws of its ROI
  (``roi_prior_draws.csv``: median and 94% HDI width on the log scale). This is the comparison that tests the
  engine; the 0.15 threshold is judged here. Stage 1 put its priors on beta and the Hill parameters, so its implied
  ROI prior is not exactly LogNormal: the two priors are close, not identical.
- learned: the three companies with the learned prior the app gives a new user. They are among the companies the
  prior was learned from, so only D17 and the run time are read from these fits, not the ROI.

Usage (from the repository root):  uv run python scripts/acceptance_fits.py [--part all|companies|synthetic|repro|stage1prior|learned]
Results: reports/acceptance/acceptance_fits.json (summary printed at the end, or with --summary only).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.pipeline.modeling import transforms  # noqa: E402
from src.pipeline.modeling.design import _lagged, build_design  # noqa: E402
from src.pipeline.modeling.engine import FitData  # noqa: E402
from src.pipeline.modeling.model import build_model, draws_to_arrays  # noqa: E402
from src.pipeline.modeling.posterior import _stats, hdi  # noqa: E402
from src.pipeline.modeling.pymc_engine import DEFAULT_THRESHOLDS, PyMCEngine, _sampler_kwargs, engine_options  # noqa: E402
from src.services import features_frame as ff  # noqa: E402
from src.services import priors  # noqa: E402

OUT = ROOT / "reports" / "acceptance" / "acceptance_fits.json"
TRAIN_DIR = ROOT / "data" / "processed" / "train_ingested"
STAGE1_DIR = ROOT / "research" / "prior_learning" / "outputs" / "stage1" / "main_custom"
COMPANIES = ["cbfad6a94039777963af80fff33d7502", "21ae5756595080e735f52426db421505", "672c53b9737cabcda47d2e2132db9239"]
SAMPLER = {"chains": 4, "warmup": 1000, "draws": 1000, "target_accept": 0.99}
HDI_PROB = 0.94
MAX_LAG = 28
N_REPS = 10
SYNTH_DAYS = 730
SYNTH_SPEND = {"ch1": 150.0, "ch2": 80.0, "ch3": 40.0}
MIN_CONTRACTION = 0.5
MAX_LOG_DEVIATION = 0.15
MIN_COVERAGE = 0.8
REPRO_TOLERANCE = 1e-6
ROI_FLOOR = 0.001  # as in the study: smaller prior draws count as this before taking logs
HDI_Z = 1.881  # half-width of a 94% interval of a normal, in standard deviations
WORST_PARAMETERS = 5


def _channel(cid: str, name: str, prior: dict[str, Any] | None = None) -> dict[str, Any]:
    prior = prior or priors.default_prior()
    return {"id": cid, "name": name, "max_lag": MAX_LAG, "adstock": "geometric", "saturation": "hill",
            "roi_prior": {"source": prior["source"]}, "roi_prior_resolved": prior}


def _config(channels: list[dict[str, Any]], calendar: bool) -> dict[str, Any]:
    events = [{"name": name, "rule": rule} for name, rule in ff.RESEARCH_EVENTS] if calendar else []
    return {"channels": channels, "calendar": events, "events": [], "regime": None,
            "sampler": SAMPLER, "hdi_prob": HDI_PROB, "thresholds": DEFAULT_THRESHOLDS}


def fit(config: dict[str, Any], data: FitData, seed: int) -> dict[str, Any]:
    """One fit through the engine's own design, model, sampler settings and summary."""
    import pymc as pm

    started = time.time()
    design = build_design(config, data, min_spend_share=float(engine_options().get("drop_channel_below_share", 0.001)))
    with build_model(design):
        idata = pm.sample(random_seed=seed, **_sampler_kwargs(config["sampler"], engine_options()))
    draws = draws_to_arrays(idata.posterior, design)
    report = PyMCEngine()._summarise(idata, design, config, lambda *a: None).diagnostics
    roi = {}
    for c in design.channels:
        d = draws[f"roi_{c.id}"]
        s = _stats(d, HDI_PROB)
        roi[c.id] = {"mean": float(np.mean(d)), "median": float(np.median(d)), "hdi_low": s["ci_lower"], "hdi_high": s["ci_upper"]}
    intercept = next((p for p in report["parameters"] if p["name"] == "Hệ số chặn"), None)
    priors_used = {c["id"]: {k: c["roi_prior_resolved"].get(k) for k in ("source", "mu", "sigma", "fallback_reason")} for c in config["channels"]}
    return {"seconds": round(time.time() - started), "d17": report["summary"], "intercept": intercept,
            "worst_parameters": report["parameters"][:WORST_PARAMETERS], "priors": priors_used,
            "skipped": design.skipped, "roi": roi, "n": len(design.dates)}


def stage1_priors(company_id: str) -> dict[str, dict[str, Any]]:
    """LogNormal with the median and the 94% HDI width (log scale) of the stage-1 prior draws of each channel's ROI."""
    draws = pd.read_csv(STAGE1_DIR / company_id / "roi_prior_draws.csv")
    out = {}
    for channel, g in draws.groupby("channel"):
        logs = np.log(np.maximum(g["roi"].to_numpy(dtype=float), ROI_FLOOR))
        low, high = hdi(logs, HDI_PROB)
        out[channel] = {"source": "manual", "mu": float(np.median(logs)), "sigma": float((high - low) / (2 * HDI_Z))}
    return out


def learned_priors(raw: pd.DataFrame, spend: dict[str, np.ndarray]) -> dict[str, dict[str, Any]]:
    """The prior the app resolves for a new user: learned by (industry, channel), default when none applies."""
    industry = str(raw["vertical"].iloc[0])
    total = sum(float(x.sum()) for x in spend.values())
    table = priors.load_learned()
    return {c: priors.resolve_roi_prior({"name": c, "column": c, "group": False}, industry, {"source": "learned"}, float(x.sum()) / total, table)
            for c, x in spend.items()}


def company_data(company_id: str, prior: str = "default") -> tuple[dict[str, Any], FitData]:
    raw = pd.read_csv(TRAIN_DIR / f"{company_id}.csv", low_memory=False).sort_values("date")
    spend_cols = [c for c in raw.columns if c.endswith("_spend")]
    spend = {c: raw[c].fillna(0.0).to_numpy(dtype=float) for c in spend_cols}
    kept = [c for c in spend_cols if spend[c].sum() > 0 and np.ptp(spend[c]) > 0]
    revenue = (raw["all_purchases_original_price"] - raw["all_purchases_gross_discount"]).to_numpy(dtype=float)
    data = FitData(dates=[str(d)[:10] for d in raw["date"]], revenue=revenue, spend={c: spend[c] for c in kept}, step_days=1)
    kept_spend = {c: spend[c] for c in kept}
    chosen = {"default": {}, "stage1": stage1_priors(company_id) if prior == "stage1" else {},
              "learned": learned_priors(raw, kept_spend) if prior == "learned" else {}}[prior]
    return _config([_channel(c, c, chosen.get(c)) for c in kept], calendar=True), data


def stage1_reference(company_id: str) -> dict[str, dict[str, float]]:
    draws = pd.read_csv(STAGE1_DIR / company_id / "roi_draws.csv")
    medians = draws[draws["kind"] == "posterior"].groupby("channel")["roi"].median()
    summary = json.loads((STAGE1_DIR / company_id / "summary.json").read_text(encoding="utf-8"))
    return {ch: {"median": float(medians[ch]), "contraction": 1.0 - float(r["log_hdi_width_ratio_post_over_prior"])}
            for ch, r in summary["roi"].items()}


def synthetic(rep: int) -> tuple[dict[str, Any], FitData, dict[str, float]]:
    """Revenue generated by the model itself; the true ROI of each channel is drawn from the default prior."""
    rng = np.random.default_rng(1000 + rep)
    n = SYNTH_DAYS
    t = np.arange(n, dtype=float)
    prior = priors.default_prior()
    baseline = 1000.0 * (1.0 + 0.2 * t / n + 0.10 * np.sin(2 * np.pi * t / 365.25) + 0.05 * np.sin(2 * np.pi * t / 7))
    revenue, spend, truth = baseline.copy(), {}, {}
    for cid, level in SYNTH_SPEND.items():
        noise = np.zeros(n)
        for i in range(1, n):
            noise[i] = 0.9 * noise[i - 1] + rng.normal(0, 0.25)
        x = level * np.exp(noise) * rng.uniform(0.6, 1.4, n)
        params = {"alpha": rng.uniform(0.3, 0.7), "ec": rng.uniform(0.3, 0.7), "slope": rng.uniform(1.0, 2.5)}
        truth[cid] = float(np.exp(rng.normal(prior["mu"], prior["sigma"])))
        shape = transforms.channel_shape(_lagged(x, MAX_LAG), float(x.max()), "geometric", "hill", params)[:, 0]
        revenue += truth[cid] * x.sum() * shape
        spend[cid] = x
    revenue += rng.normal(0, 0.08, n) * baseline
    dates = [str(d.date()) for d in pd.date_range("2023-01-01", periods=n, freq="D")]
    config = _config([_channel(cid, cid) for cid in SYNTH_SPEND], calendar=False)
    return config, FitData(dates=dates, revenue=revenue, spend=spend, step_days=1), truth


def _load() -> dict[str, Any]:
    return json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}


def _save(results: dict[str, Any]) -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")


def _run(results: dict[str, Any], key: str, make) -> None:
    if key in results:
        print(f"[skip] {key}", flush=True)
        return
    print(f"[start] {key}", flush=True)
    results[key] = make()
    _save(results)
    print(f"[done] {key}: {results[key]['seconds']} s, D17 passed = {results[key]['d17']['passed']}", flush=True)


def run_companies(results: dict[str, Any], prior: str = "default", prefix: str = "company") -> None:
    for cid in COMPANIES:
        def make(cid: str = cid) -> dict[str, Any]:
            config, data = company_data(cid, prior)
            return fit(config, data, seed=42) | {"stage1": stage1_reference(cid)}
        _run(results, f"{prefix}:{cid[:8]}", make)


def run_synthetic(results: dict[str, Any], reps: range) -> None:
    for rep in reps:
        def make(rep: int = rep) -> dict[str, Any]:
            config, data, truth = synthetic(rep)
            return fit(config, data, seed=rep + 1) | {"truth": truth}
        _run(results, f"synthetic:{rep}", make)


def run_repro(results: dict[str, Any]) -> None:
    def make() -> dict[str, Any]:
        config, data, truth = synthetic(0)
        return fit(config, data, seed=1) | {"truth": truth}
    _run(results, "repro:0", make)


def _stage1_comparison(results: dict[str, Any], prefix: str) -> dict[str, Any]:
    rows = []
    for key, r in results.items():
        if not key.startswith(prefix + ":"):
            continue
        for ch, ref in r["stage1"].items():
            if ch not in r["roi"]:
                continue
            dev = abs(np.log(r["roi"][ch]["median"]) - np.log(ref["median"]))
            rows.append({"company": key.split(":")[1], "channel": ch, "app_median": round(r["roi"][ch]["median"], 3), "stage1_median": round(ref["median"], 3),
                         "contraction": round(ref["contraction"], 3), "log_deviation": round(float(dev), 3),
                         "counted": ref["contraction"] >= MIN_CONTRACTION})
    counted = [x for x in rows if x["counted"]]
    return {"rows": rows, "counted": len(counted), "within": sum(x["log_deviation"] < MAX_LOG_DEVIATION for x in counted)}


def summarise(results: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    out["stage1_default_prior"] = _stage1_comparison(results, "company")
    out["stage1_matched_prior"] = _stage1_comparison(results, "stage1prior")
    out["d17"] = {k: {"passed": r["d17"]["passed"], "rhat": r["d17"]["rhat"]["value"], "ess": r["d17"]["ess"]["value"],
                      "divergences": r["d17"]["divergences"]["value"], "seconds": r["seconds"], "intercept": r.get("intercept"),
                      "worst_parameters": r.get("worst_parameters")} for k, r in results.items()}
    pairs = [(r["roi"][c]["hdi_low"] <= v <= r["roi"][c]["hdi_high"]) for k, r in results.items() if k.startswith("synthetic:") for c, v in r["truth"].items()]
    out["recovery"] = {"pairs": len(pairs), "covered": int(sum(pairs)), "share": round(sum(pairs) / len(pairs), 3) if pairs else None, "needed": MIN_COVERAGE}
    if "repro:0" in results and "synthetic:0" in results:
        a, b = results["synthetic:0"]["roi"], results["repro:0"]["roi"]
        diff = max(abs(a[c]["mean"] - b[c]["mean"]) for c in a)
        out["repro"] = {"max_abs_diff_mean_roi": diff, "passed": diff <= REPRO_TOLERANCE}
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--part", choices=["all", "companies", "synthetic", "repro", "stage1prior", "learned"], default="all")
    ap.add_argument("--summary", action="store_true", help="only print the summary of stored results")
    a = ap.parse_args()
    results = _load()
    if not a.summary:
        if a.part in ("all", "companies"):
            run_companies(results)
        if a.part in ("all", "synthetic", "repro"):
            run_synthetic(results, range(1))
        if a.part in ("all", "repro"):
            run_repro(results)
        if a.part in ("all", "synthetic"):
            run_synthetic(results, range(1, N_REPS))
        if a.part in ("all", "stage1prior"):
            run_companies(results, "stage1", "stage1prior")
        if a.part in ("all", "learned"):
            run_companies(results, "learned", "learned")
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(summarise(results), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
