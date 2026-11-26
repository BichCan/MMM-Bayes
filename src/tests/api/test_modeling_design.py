from __future__ import annotations

import numpy as np
import pytest

from src.pipeline.modeling import design as dz
from src.pipeline.modeling import posterior, transforms
from src.pipeline.modeling.engine import FitData, FitError


def _config(**over) -> dict:
    base = {
        "channels": [
            {"id": "ch1", "name": "Meta", "max_lag": 4, "adstock": "geometric", "saturation": "hill", "roi_prior": {"source": "learned"}},
            {"id": "ch2", "name": "TV", "max_lag": 3, "adstock": "weibull", "saturation": "logistic",
             "roi_prior": {"source": "manual", "median": 1.5, "hdi_low": 0.8, "hdi_high": 2.6}},
        ],
        "calendar": [{"name": "Black Friday", "rule": {"type": "nth_weekday", "weekday": 5, "nth": 4, "month": 11, "offset_days": 0, "duration_days": 4}}],
        "events": [{"name": "Viral", "date": "2025-03-10"}],
        "regime": {"start_date": "2025-06-02", "reason": None},
    }
    return {**base, **over}


def _data(n: int = 80, step: int = 7, seed: int = 0) -> FitData:
    rng = np.random.default_rng(seed)
    start = np.datetime64("2024-10-07")
    dates = [str(start + np.timedelta64(step * i, "D")) for i in range(n)]
    return FitData(
        dates=dates, revenue=1000 + 100 * rng.random(n),
        spend={"ch1": 10 + 5 * rng.random(n), "ch2": np.where(np.arange(n) % 5 == 0, 40.0, 0.0)}, step_days=step,
    )


def test_design_scales_revenue_and_builds_controls():
    d = dz.build_design(_config(), _data())
    assert np.median(d.y) == pytest.approx(1.0)
    assert d.y_scale == pytest.approx(np.median(_data().revenue))
    assert d.trend_basis.shape == (80, 6)
    assert np.allclose(d.trend_basis.sum(axis=1), 1.0)
    assert len(d.control_sd) == d.controls.shape[1]
    assert set(d.control_sd) <= {dz.SEASONALITY_SD, dz.EVENT_SD}
    assert "Sự kiện lịch · Black Friday" in d.control_names
    assert "Sự kiện · Viral" in d.control_names
    assert "Đổi chế độ doanh thu" in d.control_names
    assert d.controls.shape[1] == len(d.control_names)
    assert d.channels[1].manual_prior and not d.channels[0].manual_prior


def test_lagged_matrix_shifts_spend():
    x = np.array([1.0, 2.0, 3.0, 4.0])
    m = dz._lagged(x, 3)
    assert m[:, 0].tolist() == [1, 2, 3, 4]
    assert m[:, 1].tolist() == [0, 1, 2, 3]
    assert m[:, 2].tolist() == [0, 0, 1, 2]


def test_events_outside_the_data_are_reported_not_silently_added():
    d = dz.build_design(_config(events=[], regime={"start_date": "2030-01-01", "reason": None}), _data(n=30))
    assert "Đổi chế độ doanh thu" in d.skipped
    assert all("Sự kiện · " not in n for n in d.control_names)


@pytest.mark.parametrize("break_it,expected", [
    (lambda d: FitData(d.dates, d.revenue, {**d.spend, "ch1": np.zeros(80)}, 7), "Meta"),
    (lambda d: FitData(d.dates, d.revenue, {**d.spend, "ch2": np.full(80, 5.0)}, 7), "TV"),
])
def test_channel_without_variation_is_a_data_error(break_it, expected):
    with pytest.raises(FitError) as err:
        dz.build_design(_config(), break_it(_data()))
    assert err.value.category == "data" and err.value.target == expected and err.value.step == "data_quality"


def test_missing_revenue_is_a_data_error_not_zero():
    d = _data()
    revenue = d.revenue.copy()
    revenue[3] = np.nan
    with pytest.raises(FitError) as err:
        dz.build_design(_config(), FitData(d.dates, revenue, d.spend, 7))
    assert "thiếu" in err.value.title


def test_short_series_is_rejected():
    with pytest.raises(FitError):
        dz.build_design(_config(), _data(n=10))


def test_adstock_weights_sum_to_one_and_decay():
    w = transforms.adstock_weights("geometric", 5, {"alpha": np.array([0.5, 0.9])})
    assert w.shape == (5, 2)
    assert w.sum(axis=0) == pytest.approx([1, 1])
    assert w[0, 0] > w[1, 0] > w[4, 0]
    wb = transforms.adstock_weights("weibull", 6, {"shape": np.array([1.5]), "scale": np.array([3.0])})
    assert wb.sum() == pytest.approx(1)


def test_channel_shape_sums_to_one_so_total_contribution_is_roi_times_spend():
    d = dz.build_design(_config(), _data())
    c = d.channels[0]
    shape = transforms.channel_shape(c.lagged, c.peak_spend, "geometric", "hill", {"alpha": np.array([0.4]), "ec": np.array([0.5]), "slope": np.array([1.5])})
    assert shape.sum(axis=0) == pytest.approx([1.0])
    assert (shape >= 0).all()


def test_pytensor_formulas_match_numpy():
    pt = pytest.importorskip("pytensor.tensor")
    from src.pipeline.modeling.model import _adstock, _saturate

    d = dz.build_design(_config(), _data())
    for c, params in ((d.channels[0], {"alpha": 0.4, "ec": 0.5, "slope": 1.5}), (d.channels[1], {"shape": 1.5, "scale": 2.0, "lam": 3.0})):
        tensors = {k: pt.constant(v) for k, v in params.items()}
        got = _saturate(c, _adstock(c, tensors) / c.peak_spend, tensors).eval()
        want = transforms.saturate(c.saturation, transforms.adstock(c.lagged, c.adstock, params) / c.peak_spend, params)[:, 0]
        assert got == pytest.approx(want)


def test_hdi_is_the_shortest_interval():
    x = np.concatenate([np.zeros(90), np.linspace(1, 100, 10)])
    lo, hi = posterior.hdi(x, 0.9)
    assert (lo, hi) == (0.0, 0.0)


def _draws(design: dz.Design, s: int = 200, seed: int = 1) -> dict[str, np.ndarray]:
    rng = np.random.default_rng(seed)
    out = {"intercept": 1 + 0.01 * rng.standard_normal(s),
           "trend_w": 0.01 * rng.standard_normal((s, design.trend_basis.shape[1] - 1)),
           "control": 0.01 * rng.standard_normal((s, design.controls.shape[1])),
           "sigma_rel": np.abs(0.2 + 0.01 * rng.standard_normal(s)), "nu_excess": rng.gamma(2.0, 10.0, s)}
    for c in design.channels:
        out[f"roi_{c.id}"] = np.exp(rng.normal(0.5, 0.2, s))
        for k in transforms.ADSTOCK_PARAMS[c.adstock] + transforms.SATURATION_PARAMS[c.saturation]:
            out[f"{k}_{c.id}"] = rng.uniform(0.3, 0.8, s) if k in ("alpha", "ec") else rng.uniform(1.0, 3.0, s)
    return out


def test_roi_rows_and_artifacts_are_consistent():
    d = dz.build_design(_config(), _data())
    draws = _draws(d)
    rows = posterior.roi_rows(draws, d, 0.94)
    assert [r["channel_name"] for r in rows] == ["Meta", "TV", posterior.TOTAL_CHANNEL]
    assert [r["level"] for r in rows] == ["global", "global", posterior.TOTAL_LEVEL]
    for r in rows:
        assert r["roi_ci_lower"] <= r["roi_mean"] <= r["roi_ci_upper"]
        assert 0 <= r["prob_roi_gt_1"] <= 1
        assert r["incremental_revenue"] == pytest.approx(r["roi_mean"] * r["spend"])
    dec = posterior.decomposition(draws, d)
    assert len(dec["dates"]) == len(dec["fitted"]) == 80
    assert dec["channels"]["Meta"][0] >= 0
    n = len(dec["dates"])
    assert len(dec["seasonality"]) == len(dec["events"]) == len(dec["pred_low"]) == n
    assert np.allclose(np.array(dec["controls"]), np.array(dec["seasonality"]) + np.array(dec["events"]))
    assert all(lo <= hi for lo, hi in zip(dec["pred_low"], dec["pred_high"]))
    assert 0.0 <= dec["coverage"] <= 1.0
    for key in ("baseline", "seasonality", "events"):
        t = dec["totals"][key]
        assert t["ci_lower"] <= t["mean"] <= t["ci_upper"]
    assert dec["totals"]["baseline"]["mean"] == pytest.approx(sum(dec["baseline"]), rel=1e-6)
    assert set(dec["totals"]["channels"]) == {"Meta", "TV"}
    assert sum(dec["channels"]["Meta"]) == pytest.approx(np.mean(draws["roi_ch1"]) * d.channels[0].total_spend, rel=0.15)
    curves = posterior.response_curves(draws, d)
    meta = curves["channels"]["Meta"]
    assert meta["revenue_mean"][0] == pytest.approx(0.0, abs=1e-3)
    assert meta["revenue_mean"][10] == pytest.approx(np.mean(draws["roi_ch1"]) * d.channels[0].total_spend, rel=0.15)
    assert meta["revenue_mean"][-1] >= meta["revenue_mean"][10]


def test_contribution_pct_uses_observed_revenue_and_components_add_up():
    d = dz.build_design(_config(), _data())
    draws = _draws(d)
    rows = [r for r in posterior.roi_rows(draws, d, 0.94) if r["level"] == "global"]
    observed = float(np.sum(_data().revenue))
    assert observed != pytest.approx(d.y_scale * len(d.y), rel=1e-4)
    for r in rows:
        assert r["contribution_pct_mean"] == pytest.approx(r["incremental_revenue"] / observed * 100)
    dec = posterior.decomposition(draws, d)
    parts = sum(dec["totals"][k]["mean"] for k in ("baseline", "seasonality", "events")) + sum(r["incremental_revenue"] for r in rows)
    assert parts / observed * 100 == pytest.approx(sum(dec["fitted"]) / observed * 100, rel=1e-9)


def test_total_row_is_computed_per_draw_not_from_channel_bounds():
    d = dz.build_design(_config(), _data())
    draws = _draws(d)
    rng = np.random.default_rng(5)
    draws["roi_ch1"] = np.exp(rng.normal(0.5, 0.6, 200))
    draws["roi_ch2"] = 4.0 - draws["roi_ch1"] * d.channels[0].total_spend / d.channels[1].total_spend
    *channels, total = posterior.roi_rows(draws, d, 0.94)
    spend = sum(c.total_spend for c in d.channels)
    incremental = draws["roi_ch1"] * d.channels[0].total_spend + draws["roi_ch2"] * d.channels[1].total_spend
    assert total["spend"] == pytest.approx(spend) and total["mroi_mean"] is None
    assert total["roi_mean"] == pytest.approx(float(np.mean(incremental / spend)))
    assert total["incremental_revenue"] == pytest.approx(sum(r["incremental_revenue"] for r in channels))
    assert total["contribution_pct_mean"] == pytest.approx(sum(r["contribution_pct_mean"] for r in channels))
    width = total["contribution_pct_ci_upper"] - total["contribution_pct_ci_lower"]
    summed = sum(r["contribution_pct_ci_upper"] - r["contribution_pct_ci_lower"] for r in channels)
    assert width < 0.01 * summed
    assert total["roi_ci_lower"] <= total["roi_mean"] <= total["roi_ci_upper"]


def test_channel_contribution_identity_is_roi_times_spend():
    d = dz.build_design(_config(), _data())
    draws = _draws(d)
    contributions = posterior.channel_contributions(draws, d, slice(None))
    for i, c in enumerate(d.channels):
        assert np.allclose(contributions[i].sum(axis=0), draws[f"roi_{c.id}"] * c.total_spend, rtol=1e-9, atol=0)


def test_trend_first_node_is_anchored_at_zero():
    pytest.importorskip("pymc")
    from src.pipeline.modeling.model import build_model

    d = dz.build_design(_config(), _data())
    n_nodes = d.trend_basis.shape[1]
    anchored = build_model(d)
    assert anchored.initial_point()["trend_w"].shape == (n_nodes - 1,)
    assert build_model(d, anchor_trend=False).initial_point()["trend_w"].shape == (n_nodes,)
    cols = dz.trend_columns(d, n_nodes - 1)
    assert cols.shape == (len(d.y), n_nodes - 1) and np.all(cols[0] == 0)
    draws = _draws(d)
    dec = posterior.decomposition(draws, d)
    assert dec["baseline"][0] == pytest.approx(float(np.mean(draws["intercept"])) * d.y_scale)


def test_negligible_channels_are_dropped_and_reported():
    data = _data()
    tiny = np.zeros(80)
    tiny[::7] = 0.01
    data = FitData(data.dates, data.revenue, {**data.spend, "ch3": tiny}, 7)
    config = _config()
    config["channels"] = [*config["channels"], {"id": "ch3", "name": "Radio", "max_lag": 3, "adstock": "geometric", "saturation": "hill", "roi_prior": {"source": "hierarchical"}}]
    kept, dropped = dz.drop_negligible_channels(config, data)
    assert dropped == ["Radio"] and [c["id"] for c in kept["channels"]] == ["ch1", "ch2"]
    assert len(config["channels"]) == 3
    d = dz.build_design(config, data)
    assert [c.name for c in d.channels] == ["Meta", "TV"]
    assert any("Radio" in s and "0.1%" in s for s in d.skipped)
    assert dz.drop_negligible_channels(_config(), _data()) == (_config(), [])


def test_default_sampler_matches_the_agreed_settings(monkeypatch):
    from src.services import model_config

    monkeypatch.delenv("MMM_SAMPLER", raising=False)
    assert model_config.sampler_settings() == {"chains": 4, "warmup": 1000, "draws": 1000, "target_accept": 0.99}
    monkeypatch.setenv("MMM_SAMPLER", "fast")
    assert model_config.sampler_settings()["chains"] == 2


def test_diagnostics_with_numpy_values_serialise_to_json():
    import json

    from src.pipeline.modeling import diagnostics

    params = [{"name": "a", "rhat": np.float64(1.002), "ess_bulk": np.float64(900.0), "ess_tail": np.float64(800.0)}]
    report = diagnostics.evaluate(params, np.int64(0), {"rhat_max": 1.01, "ess_min": 400, "divergences_max": 0})
    assert json.loads(json.dumps(report))["summary"]["passed"] is True


def test_parameter_table_from_a_real_posterior_is_json_ready():
    import json

    pm = pytest.importorskip("pymc")
    from src.pipeline.modeling import diagnostics
    from src.pipeline.modeling.pymc_engine import _parameter_table

    d = dz.build_design(_config(), _data())
    with pm.Model():
        pm.Normal("intercept", 1.0, 0.5)
        pm.HalfNormal("sigma_rel", 0.3)
        pm.Normal("control", 0.0, 0.1, shape=2)
        pm.Normal("trend_w", 0.0, 0.3, shape=2)
        idata = pm.sample(draws=100, tune=100, chains=2, cores=1, progressbar=False, random_seed=1, compile_kwargs={"mode": "FAST_COMPILE"})
    rows, divergences = _parameter_table(idata, d)
    names = [r["name"] for r in rows]
    assert "Hệ số chặn" in names and "σ tương đối (nhiễu)" in names
    assert d.control_names[0] in names and "Trend · nút 2" in names and "Trend · nút 1" not in names
    report = diagnostics.evaluate(rows, divergences, {"rhat_max": 1.05, "ess_min": 20, "divergences_max": 5})
    assert json.loads(json.dumps(report))["summary"]["divergences"]["value"] == divergences


def test_weekly_seasonality_is_fourier_for_daily_data_and_absent_for_weekly():
    daily = dz.build_design({**_config(), "calendar": [], "events": [], "regime": None}, _data(step=1))
    weekly = dz.build_design({**_config(), "calendar": [], "events": [], "regime": None}, _data(step=7))
    assert sum(n.startswith("Mùa vụ tuần") for n in daily.control_names) == 2 * dz.WEEKLY_ORDER
    assert not any(n.startswith("Mùa vụ tuần") for n in weekly.control_names)


def test_weak_identification_flags_a_channel_the_data_did_not_move():
    from src.pipeline.modeling import identification

    d = dz.build_design(_config(), _data())
    draws = _draws(d)
    draws["alpha_ch1"] = np.full(200, 0.99) + 1e-4 * np.random.default_rng(0).standard_normal(200)
    thresholds = {"note": "Ngưỡng đề xuất", "beta_min": 0.10, "k_min": 0.15, "lambda_max": 0.95, "contraction_min": 0.10}
    out = identification.evaluate(draws, d, thresholds)
    assert out["status"] == "proposed" and out["note"] == "Ngưỡng đề xuất" and "note" not in out["thresholds"]
    flags = {f["code"] for f in out["channels"][0]["flags"]}
    assert "lambda_at_bound" in flags
    assert [c["channel"] for c in out["channels"]] == [c.name for c in d.channels]


def test_prior_variance_matches_closed_forms():
    from src.pipeline.modeling import identification
    from src.pipeline.modeling.model import SATURATION_PRIORS

    dist, kw = SATURATION_PRIORS["hill"]["ec"]
    assert identification.prior_variance(dist, kw) == pytest.approx(0.05)
    dist, kw = SATURATION_PRIORS["hill"]["slope"]
    assert identification.prior_variance(dist, kw) == pytest.approx(0.75)


def _daily(start: str, days: int) -> FitData:
    dates = [str(np.datetime64(start) + np.timedelta64(i, "D")) for i in range(days)]
    return FitData(dates=dates, revenue=np.full(days, 1000.0), spend={"ch1": 10.0 + np.arange(days) % 7, "ch2": 5.0 + np.arange(days) % 3}, step_days=1)


def test_research_events_enabled_by_the_user_flag_one_and_five_days_each_year():
    from src.services import features_frame as ff

    calendar = [{"name": n, "rule": r} for n, r in ff.RESEARCH_EVENTS]
    d = dz.build_design(_config(calendar=calendar, events=[], regime=None), _daily("2023-01-01", 3 * 365))
    for name, per_year in (("Black Friday", 1), ("Thanksgiving – Cyber Monday", 5)):
        flag = d.controls[:, d.control_names.index(f"Sự kiện lịch · {name}")]
        assert flag.sum() == 3 * per_year


def test_no_calendar_events_means_no_event_flags():
    d = dz.build_design(_config(calendar=[], events=[], regime=None), _daily("2023-01-01", 400))
    assert not any(n.startswith("Sự kiện") for n in d.control_names)
