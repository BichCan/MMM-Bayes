from __future__ import annotations

import numpy as np
import pytest

from src.api.errors import ApiError
from src.pipeline.optimization import budget_allocation as ba
from src.services import optimize_service as osv

Z = ba.z_for(0.94)


def _curve(cid, v, k, cur=10.0, band=0.2):
    x = np.linspace(0, 2 * cur, 21)
    y = v * x * x / (x * x + k * k)
    return ba.Curve(cid, cid.upper(), x, y, y * (1 - band), y * (1 + band))


def _curves():
    return [_curve("a", 100.0, 5.0), _curve("b", 40.0, 5.0)]


def test_allocation_sums_to_budget_and_favours_the_better_channel():
    out = ba.allocate(_curves(), 300.0, 10, {})
    assert sum(out.values()) == pytest.approx(300.0)
    assert out["a"] > out["b"]


def test_allocation_respects_bounds_and_the_modelled_range():
    out = ba.allocate(_curves(), 240.0, 10, {"a": (0.0, 50.0)})
    assert out["a"] <= 50.0 and sum(out.values()) == pytest.approx(240.0)
    with pytest.raises(ba.Infeasible):
        ba.allocate(_curves(), 500.0, 10, {})


def test_infeasible_when_minimums_exceed_budget():
    with pytest.raises(ba.Infeasible, match="tối thiểu"):
        ba.allocate(_curves(), 100.0, 10, {"a": (80.0, 100.0), "b": (80.0, 100.0)})


def test_proposal_is_not_worse_than_a_flat_split_and_has_a_band():
    curves, days = _curves(), 10
    flat = {"a": 100.0, "b": 100.0}
    best = ba.allocate(curves, 200.0, days, {})
    cmp = ba.compare(curves, 50.0, days, flat, best, Z)
    assert cmp["delta_abs"]["mean"] > 0 and cmp["p_better"] > 0.5
    assert cmp["delta_abs"]["hdi_low"] < cmp["delta_abs"]["mean"] < cmp["delta_abs"]["hdi_high"]
    assert cmp["current"]["hdi_low"] <= cmp["current"]["mean"] <= cmp["current"]["hdi_high"]


def test_same_allocation_means_no_change():
    cmp = ba.compare(_curves(), 0.0, 10, {"a": 50.0, "b": 50.0}, {"a": 50.0, "b": 50.0}, Z)
    assert cmp["delta_abs"]["mean"] == 0 and cmp["p_better"] == 0.5


def test_service_validates_input(monkeypatch):
    with pytest.raises(ApiError) as e:
        osv._range("2026-02-01", "2026-01-01")
    assert e.value.status_code == 400
    with pytest.raises(ApiError):
        osv._check_total({"budget": 0})
    with pytest.raises(ApiError):
        osv._constraints({"constraints": [{"channel": "a", "min": "x", "max": 1}]})


def test_optimize_returns_422_when_infeasible(monkeypatch):
    class Ctx:
        curves = _curves()
        channels = [{"id": "a", "name": "A", "index": 0, "evidence": "sufficient", "current_spend": 10.0,
                     "mroi": {"mean": 1.0, "hdi_low": 0.5, "hdi_high": 1.5}},
                    {"id": "b", "name": "B", "index": 1, "evidence": "sufficient", "current_spend": 10.0,
                     "mroi": {"mean": 1.0, "hdi_low": 0.5, "hdi_high": 1.5}}]
        z, base_daily = Z, 0.0
        fit = {"project_id": 1}

        def current(self, days):
            return {c["id"]: c["current_spend"] * days for c in self.channels}

    monkeypatch.setattr(osv, "_Context", lambda u, f: Ctx())
    monkeypatch.setattr(osv, "log_activity", lambda *a, **k: None)
    steps = []

    class Repo:
        def __init__(self, db):
            pass

        def set_status(self, project_id, step, status, **kw):
            steps.append((project_id, step, status))

    monkeypatch.setattr(osv, "ProjectStepRepository", Repo)
    monkeypatch.setattr(osv, "get_db", lambda: None)
    with pytest.raises(ApiError) as e:
        osv.run_optimize(1, 1, {"budget": 99999, "from": "2026-01-01", "to": "2026-01-10"})
    assert e.value.status_code == 422
    out = osv.run_optimize(1, 1, {"budget": 200, "from": "2026-01-01", "to": "2026-01-10",
                                  "constraints": [{"channel": "b", "min": 0, "max": 20}]})
    assert sum(c["proposed"] for c in out["channels"]) == 200 and out["days"] == 10
    assert out["channels"][1]["note"] == "Chạm ngưỡng tối đa"
    assert steps == [(1, "optimization", "done")]


def test_transfers_fix_a_greedy_stall_on_an_s_shaped_curve():
    x = np.linspace(0, 20, 21)
    flat_then_steep = np.where(x < 14, 0.5 * x, 7 + 12 * (x - 14))
    s_curve = ba.Curve("s", "S", x, flat_then_steep, flat_then_steep, flat_then_steep)
    gentle = _curve("g", 10.0, 5.0)
    out = ba.allocate([s_curve, gentle], 150.0, 10, {})
    value = lambda a: sum(c.at(a[c.id] / 10) * 10 for c in (s_curve, gentle))  # noqa: E731
    assert value(out) >= value({"s": 75.0, "g": 75.0})


def test_rounding_noise_is_not_a_change():
    curves = _curves()
    cmp = ba.compare(curves, 5000.0, 10, {"a": 100.0, "b": 100.0}, {"a": 100.1, "b": 99.9}, Z)
    assert cmp["delta_abs"]["mean"] == 0 and cmp["p_better"] == 0.5


def test_proposal_is_never_worse_than_the_current_mix_scaled_to_the_budget():
    curves, days = _curves(), 10
    current = {"a": 60.0, "b": 140.0}
    out = ba.allocate(curves, 200.0, days, {}, reference=current)
    value = lambda a: sum(c.at(a[c.id] / days) * days for c in curves)  # noqa: E731
    assert value(out) >= value(current)
    assert sum(out.values()) == pytest.approx(200.0)


def test_scenario_total_must_match_budget():
    rows = [{"channel": "a", "manual": 600}, {"channel": "b", "manual": 400}]
    osv._check_allocation_total({"budget": 1000, "allocation": rows})
    osv._check_allocation_total({"name": "không có phân bổ"})
    with pytest.raises(ApiError) as e:
        osv._check_allocation_total({"budget": 2000, "allocation": rows})
    assert e.value.status_code == 400
    with pytest.raises(ApiError):
        osv._check_allocation_total({"budget": 1000, "allocation": [{"channel": "a", "manual": "x"}]})
