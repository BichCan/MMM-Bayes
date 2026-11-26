from __future__ import annotations

import pytest

from src.api.errors import ApiError
from src.services import report_service as rs

DATES = ["2025-01-06", "2025-01-07", "2025-01-13", "2025-01-14"]
CHANNELS = [{"id": "ch1", "name": "Meta", "group": False}, {"id": "g1", "name": "Search", "group": True}]
DECOMP = {
    "dates": DATES, "step_days": 1, "actual": [100.0, 100.0, 100.0, 100.0], "fitted": [98.0, 99.0, 101.0, 100.0],
    "baseline": [60.0, 60.0, 60.0, 60.0], "controls": [10.0, 10.0, 10.0, 10.0],
    "channels": {"Meta": [20.0, 20.0, 10.0, 10.0], "Search": [10.0, 10.0, 20.0, 20.0]},
}
CURVES = {"multipliers": [0.0, 1.0, 2.0], "channels": {
    "Meta": {"spend": [0.0, 40.0, 80.0], "revenue_mean": [0.0, 60.0, 90.0], "revenue_lower": [0.0, 50.0, 70.0], "revenue_upper": [0.0, 70.0, 110.0]},
    "Search": {"spend": [0.0, 40.0, 80.0], "revenue_mean": [0.0, 60.0, 90.0], "revenue_lower": [0.0, 50.0, 70.0], "revenue_upper": [0.0, 70.0, 110.0]},
}}


def _roi(name, mean, lo, hi, p, share):
    return {"channel_name": name, "roi_mean": mean, "roi_ci_lower": lo, "roi_ci_upper": hi, "prob_roi_gt_1": p, "spend": 40.0,
            "mroi_mean": 1.0, "mroi_ci_lower": 0.5, "mroi_ci_upper": 1.5,
            "contribution_pct_mean": share, "contribution_pct_ci_lower": share * 0.8, "contribution_pct_ci_upper": share * 1.2}


@pytest.fixture
def fake(monkeypatch):
    monkeypatch.setattr(rs, "_fit", lambda u, f: {"project_id": 1, "status": "ready"})
    monkeypatch.setattr(rs, "_channels", lambda fit: CHANNELS)
    monkeypatch.setattr(rs, "_roi_rows", lambda m: {"Meta": _roi("Meta", 1.5, 1.1, 2.0, 0.99, 30.0), "Search": _roi("Search", 1.0, 0.6, 1.5, 0.5, 30.0)})
    monkeypatch.setattr(rs, "_artifact", lambda m, kind: DECOMP if kind == "decomposition" else CURVES)


def test_roi_marks_channel_with_interval_around_one_as_insufficient(fake):
    table = rs.get_roi(1, 1)
    assert [t["evidence"] for t in table] == ["sufficient", "insufficient"]
    assert table[0]["roi"] == {"mean": 1.5, "hdi_low": 1.1, "hdi_high": 2.0}


def test_roi_period_rescales_contribution_to_period_share(fake):
    table = rs.get_roi(1, 1, "2025-01-13", "2025-01-14")
    assert table[0]["contribution_pct"]["mean"] == pytest.approx(10.0)
    assert table[0]["roi"]["mean"] == 1.5


TOTAL = {"channel_name": "__total__", "roi_mean": 1.25, "roi_ci_lower": 1.0, "roi_ci_upper": 1.5, "spend": 80.0,
         "contribution_pct_mean": 60.0, "contribution_pct_ci_lower": 55.0, "contribution_pct_ci_upper": 66.0}


def test_summary_of_an_old_fit_adds_channel_bounds_and_says_so(fake, monkeypatch):
    monkeypatch.setattr(rs, "_total_row", lambda m: None)
    s = rs.get_summary(1, 1)
    assert s["roi_total"]["mean"] == pytest.approx(1.25)
    assert s["revenue_from_ads_pct"] == {"mean": pytest.approx(60.0), "hdi_low": pytest.approx(48.0), "hdi_high": pytest.approx(72.0)}
    assert s["hdi_method"] == "sum_of_bounds"
    assert s["insufficient_channels"] == ["Search"] and s["total_channels"] == 2


def test_summary_reads_the_total_row_instead_of_adding_bounds(fake, monkeypatch):
    monkeypatch.setattr(rs, "_total_row", lambda m: TOTAL)
    s = rs.get_summary(1, 1)
    assert s["roi_total"] == {"mean": 1.25, "hdi_low": 1.0, "hdi_high": 1.5}
    assert s["revenue_from_ads_pct"] == {"mean": 60.0, "hdi_low": 55.0, "hdi_high": 66.0}
    assert s["hdi_method"] == "per_draw"
    assert s["insufficient_channels"] == ["Search"] and s["total_channels"] == 2


def test_summary_for_a_period_rescales_the_total_row(fake, monkeypatch):
    monkeypatch.setattr(rs, "_total_row", lambda m: TOTAL)
    s = rs.get_summary(1, 1, "2025-01-13", "2025-01-14")
    assert s["revenue_from_ads_pct"]["mean"] == pytest.approx(30.0)
    assert s["revenue_from_ads_pct"]["hdi_low"] == pytest.approx(27.5) and s["revenue_from_ads_pct"]["hdi_high"] == pytest.approx(33.0)
    assert s["roi_total"]["mean"] == 1.25
    assert s["hdi_method"] == "per_draw_scaled"


def test_fit_vs_actual_filters_period_and_has_no_band(fake):
    d = rs.get_fit_vs_actual(1, 1, "2025-01-13", None)
    assert [p["date"] for p in d["points"]] == ["2025-01-13", "2025-01-14"]
    assert d["points"][0]["pred_low"] is None and d["coverage"] is None


def test_decomposition_groups_by_week_and_gives_channel_bands(fake):
    d = rs.get_decomposition(1, 1)
    assert [w["week"] for w in d["weeks"]] == ["2025-01-06", "2025-01-13"]
    assert d["weeks"][0]["channels"]["ch1"] == 40.0
    assert d["totals"]["ch1"]["mean"] == 60.0
    assert d["totals"]["ch1"]["hdi_low"] == pytest.approx(48.0) and d["totals"]["base"]["hdi_low"] is None


def test_response_curves_are_per_day(fake):
    c = rs.get_response_curves(1, 1)[0]
    assert c["current_spend"] == pytest.approx(10.0) and c["current_response"] == pytest.approx(15.0)
    assert c["curve"][0]["spend"] == 0.0


@pytest.mark.parametrize("model,ok", [
    ({"status": "ready", "unreliable_acknowledged_at": None}, True),
    ({"status": "not_converged", "unreliable_acknowledged_at": "2026-11-15"}, True),
    ({"status": "not_converged", "unreliable_acknowledged_at": None}, False),
    (None, False),
])
def test_complete_marks_reporting_done_when_the_report_has_a_fit(monkeypatch, model, ok):
    calls = []

    class Db:
        def execute_one(self, sql, params=()):
            assert "FROM models" in sql
            return model

    class Repo:
        def __init__(self, db):
            pass

        def set_status(self, project_id, step, status, **kw):
            calls.append((project_id, step, status))

    monkeypatch.setattr(rs, "get_db", lambda: Db())
    monkeypatch.setattr(rs, "get_project", lambda user_id, project_id: {})
    monkeypatch.setattr(rs, "ProjectStepRepository", Repo)
    monkeypatch.setattr(rs, "log_activity", lambda *a, **k: None)
    if ok:
        assert rs.complete(1, 7) == {"ok": True} and calls == [(7, "reporting", "done")]
    else:
        with pytest.raises(rs.ApiError):
            rs.complete(1, 7)
        assert calls == []


def test_unfinished_fit_is_not_reportable(monkeypatch):
    class Db:
        def execute_one(self, *a, **k):
            return {"status": "training"}

    monkeypatch.setattr(rs, "get_db", lambda: Db())
    with pytest.raises(ApiError) as e:
        rs.get_roi(1, 1)
    assert e.value.status_code == 404


def test_new_fits_keep_the_prediction_band_and_split_seasonality_from_events(fake, monkeypatch):
    new = {**DECOMP, "pred_low": [90.0, 96.0, 99.5, 98.0], "pred_high": [105.0, 105.0, 102.0, 99.0], "coverage": 0.75,
           "seasonality": [6.0, 6.0, 6.0, 6.0], "events": [4.0, 4.0, 4.0, 4.0],
           "totals": {"baseline": {"mean": 240.0, "ci_lower": 200.0, "ci_upper": 280.0},
                      "seasonality": {"mean": 24.0, "ci_lower": 20.0, "ci_upper": 28.0},
                      "events": {"mean": 16.0, "ci_lower": 10.0, "ci_upper": 22.0},
                      "channels": {"Meta": {"mean": 60.0, "ci_lower": 50.0, "ci_upper": 70.0}, "Search": {"mean": 60.0, "ci_lower": 50.0, "ci_upper": 70.0}}}}
    monkeypatch.setattr(rs, "_artifact", lambda m, kind: new if kind == "decomposition" else CURVES)
    fv = rs.get_fit_vs_actual(1, 1)
    assert fv["points"][0]["pred_low"] == 90.0 and fv["coverage"] == pytest.approx(0.75)
    d = rs.get_decomposition(1, 1)
    assert d["weeks"][0]["seasonality"] == 12.0 and d["weeks"][0]["events"] == 8.0
    assert d["totals"]["events"] == {"mean": 16.0, "hdi_low": 10.0, "hdi_high": 22.0}
    half = rs.get_decomposition(1, 1, "2025-01-13", None)["totals"]["base"]
    assert half["mean"] == 120.0 and half["hdi_low"] == pytest.approx(100.0)


META = {"fit_id": 1, "number": 3, "project_name": "Dự án thử", "company": "Công ty Ánh Dương", "industry": "Bán lẻ",
        "subindustry": "Thời trang", "currency": "VND", "hdi_prob": 0.94, "reliable": True, "acknowledged_unreliable": False,
        "date_from": DATES[0], "date_to": DATES[-1], "step_days": 1, "channels": CHANNELS}


@pytest.fixture
def fake_pdf(fake, monkeypatch):
    logged = []
    monkeypatch.setattr(rs, "get_meta", lambda u, f: dict(META))
    monkeypatch.setattr(rs, "_total_row", lambda m: None)
    monkeypatch.setattr(rs, "log_activity", lambda *a, **k: logged.append((a, k)))
    return logged


def test_report_pdf_is_a_pdf_named_after_the_company_and_logged(fake_pdf):
    data, name = rs.build_report_pdf(1, 1)
    assert data.startswith(b"%PDF") and len(data) > 5_000
    assert name == "Bao cao MMM - Công ty Ánh Dương - fit 3.pdf"
    assert fake_pdf[0][0][1:3] == ("export", "report_pdf")


def test_report_pdf_for_a_period_and_an_acknowledged_unreliable_fit(fake_pdf, monkeypatch):
    monkeypatch.setattr(rs, "get_meta", lambda u, f: {**META, "reliable": False, "acknowledged_unreliable": True})
    data, _ = rs.build_report_pdf(1, 1, "2025-01-13", "2025-01-14")
    assert data.startswith(b"%PDF")


def test_report_pdf_refuses_an_unreliable_fit_the_user_did_not_acknowledge(fake_pdf, monkeypatch):
    monkeypatch.setattr(rs, "get_meta", lambda u, f: {**META, "reliable": False})
    with pytest.raises(ApiError) as err:
        rs.build_report_pdf(1, 1)
    assert err.value.status_code == 409 and not fake_pdf
