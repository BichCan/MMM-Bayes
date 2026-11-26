from __future__ import annotations

from src.services import report_pdf as rp


def _report(n_channels: int) -> dict:
    channels = [{"id": f"c{i}", "name": f"Kênh {i}", "group": i == 0} for i in range(n_channels)]
    band = {"mean": 1.2, "hdi_low": 0.8, "hdi_high": 1.6}
    weeks = [{"week": f"2025-01-{d:02d}", "base": 50.0, "seasonality": 5.0, "events": 0.0, "channels": {c["id"]: 3.0 for c in channels}} for d in (6, 13, 20)]
    curve = [{"spend": s, "mean": s * 1.2, "low": s, "high": s * 1.4} for s in (0.0, 10.0, 20.0)]
    return {
        "meta": {"number": 1, "company": None, "project_name": "Dự án", "channels": channels, "reliable": False, "hdi_prob": 0.9},
        "summary": {"revenue_from_ads_pct": {"mean": 30.0, "hdi_low": None, "hdi_high": None}, "roi_total": band,
                    "insufficient_channels": ["Kênh 1"], "total_channels": n_channels},
        "roi": [{**c, "index": i, "roi": band, "mroi": band, "contribution_pct": band, "p_gt_1": 0.7,
                 "evidence": "insufficient" if i == 1 else "sufficient"} for i, c in enumerate(channels)],
        "fit_vs_actual": {"points": [{"date": "2025-01-06", "actual": 10.0, "pred_mean": 9.0, "pred_low": None, "pred_high": None},
                                     {"date": "2025-01-07", "actual": 11.0, "pred_mean": 10.5, "pred_low": None, "pred_high": None}], "coverage": None},
        "decomposition": {"weeks": weeks, "components": ["base", "seasonality", "events", *[c["id"] for c in channels]]},
        "response_curves": [{**c, "index": i, "curve": curve, "current_spend": 10.0, "current_response": 12.0, "mroi": band,
                             "evidence": "sufficient"} for i, c in enumerate(channels)],
        "period_label": "toàn bộ dữ liệu", "generated_at": "29/11/2026",
    }


def test_fmt_uses_vietnamese_separators_and_dash_for_missing():
    assert rp.fmt(1234567.891, 2) == "1.234.567,89"
    assert rp.fmt(None) == "—"
    assert rp.band({"mean": 1.5, "hdi_low": None, "hdi_high": None}, 1, "%") == "1,5%"


def test_many_channels_spill_curves_onto_extra_pages():
    assert len(rp.curves_pages(_report(13), 3)) == 3
    assert rp.render_report_pdf(_report(13)).startswith(b"%PDF")


def test_report_without_channels_or_points_still_renders():
    report = _report(0)
    report["fit_vs_actual"] = {"points": [], "coverage": None}
    report["decomposition"] = {"weeks": [], "components": []}
    assert rp.render_report_pdf(report).startswith(b"%PDF")
