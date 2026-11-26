from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.services import features_frame as ff
from src.services.lunar import lunar_to_solar


@pytest.mark.parametrize(
    "lunar, solar",
    [((1, 1, 2023), "2023-01-22"), ((1, 1, 2024), "2024-02-10"), ((1, 1, 2025), "2025-01-29"), ((1, 1, 2026), "2026-02-17"),
     ((15, 8, 2024), "2024-09-17"), ((15, 8, 2025), "2025-10-06"), ((10, 3, 2025), "2025-04-07")],
)
def test_lunar_to_solar_known_dates(lunar, solar):
    assert lunar_to_solar(*lunar).isoformat() == solar


def test_default_events_match_black_friday_and_thanksgiving_to_cyber_monday():
    assert [name for name, _ in ff.RESEARCH_EVENTS] == ["Black Friday", "Thanksgiving – Cyber Monday"]
    bf, cyber = (rule for _, rule in ff.RESEARCH_EVENTS)
    assert ff.rule_dates(bf, 2025) == ["2025-11-28"]
    assert ff.rule_dates(cyber, 2025) == ["2025-11-27", "2025-11-28", "2025-11-29", "2025-11-30", "2025-12-01"]


@pytest.mark.parametrize("year", range(2015, 2031))
def test_default_events_cover_one_and_five_days_every_year(year):
    from datetime import date

    bf, cyber = (ff.rule_dates(rule, year) for _, rule in ff.RESEARCH_EVENTS)
    assert len(bf) == 1 and len(cyber) == 5
    assert bf[0] == cyber[1]
    assert [date.fromisoformat(d).weekday() for d in cyber] == [3, 4, 5, 6, 0]
    assert date.fromisoformat(cyber[0]).month == 11 and 22 <= date.fromisoformat(cyber[0]).day <= 28


def test_example_events_are_valid_and_match_the_study_windows():
    rules = dict(ff.EXAMPLE_EVENTS)
    for rule in rules.values():
        assert ff.validate_rule(rule) is rule
    christmas = ff.rule_dates(rules["Christmas (1/12 – 26/12)"], 2025)
    assert (christmas[0], christmas[-1], len(christmas)) == ("2025-12-01", "2025-12-26", 26)
    assert ff.rule_dates(rules["Memorial Day"], 2025) == ["2025-05-24", "2025-05-25", "2025-05-26"]
    assert ff.rule_dates(rules["Labor Day"], 2025) == ["2025-08-30", "2025-08-31", "2025-09-01"]
    assert ff.rule_dates(rules["Quốc khánh Mỹ (4/7)"], 2025) == ["2025-07-04"]


def test_rule_dates_fixed_last_weekday_lunar_and_invalid_day():
    assert ff.rule_dates({"type": "fixed", "day": 14, "month": 2, "duration_days": 2}, 2025) == ["2025-02-14", "2025-02-15"]
    assert ff.rule_dates({"type": "nth_weekday", "weekday": 0, "nth": "last", "month": 5, "offset_days": 0, "duration_days": 1}, 2024) == ["2024-05-26"]
    assert ff.rule_dates({"type": "lunar", "day": 1, "month": 1, "duration_days": 3}, 2026) == ["2026-02-17", "2026-02-18", "2026-02-19"]
    assert ff.rule_dates({"type": "fixed", "day": 30, "month": 2, "duration_days": 1}, 2025) is None


@pytest.mark.parametrize(
    "rule",
    [None, {}, {"type": "x"}, {"type": "fixed", "day": 40, "month": 1, "duration_days": 1}, {"type": "fixed", "day": 1, "month": 13, "duration_days": 1},
     {"type": "fixed", "day": 1, "month": 1, "duration_days": 31}, {"type": "nth_weekday", "weekday": 9, "nth": 1, "month": 1, "duration_days": 1},
     {"type": "nth_weekday", "weekday": 1, "nth": 5, "month": 1, "duration_days": 1}],
)
def test_invalid_rules_are_rejected(rule):
    with pytest.raises(ff.RuleError):
        ff.validate_rule(rule)


def test_describe_rule_texts():
    assert ff.describe_rule({"type": "lunar", "day": 15, "month": 8, "duration_days": 1}) == "Ngày 15/8 âm lịch hằng năm"
    assert "Thứ Năm thứ 4 của tháng 11 + 1 ngày" == ff.describe_rule(ff.RESEARCH_EVENTS[0][1])


def series(n=300, shift_at=None, spike_at=None, seed=3) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rev = 1000 + rng.normal(0, 30, n)
    if shift_at:
        rev[shift_at:] *= 1.6
    if spike_at:
        rev[spike_at] *= 2.0
    dates = pd.date_range("2024-01-01", periods=n, freq="D").strftime("%Y-%m-%d")
    return pd.DataFrame({"date": dates, "revenue": rev, "spend": 200 + rng.normal(0, 5, n)})


def test_spike_found_and_flat_series_has_none():
    assert ff.detect_spikes(series()) == []
    found = ff.detect_spikes(series(spike_at=100))
    assert [s["date"] for s in found] == ["2024-04-10"] and found[0]["uplift_pct"] > 0.8


def test_spike_marks_high_spend():
    s = series(spike_at=100)
    s.loc[100, "spend"] = 1000
    assert ff.detect_spikes(s)[0]["spend_high"] is True


def test_regime_shift_found_but_spike_is_not_a_regime():
    shifted = ff.detect_regimes(series(shift_at=150))
    assert len(shifted) == 1 and abs(pd.Timestamp(shifted[0]["start_date"]) - pd.Timestamp("2024-05-30")).days <= 3
    assert shifted[0]["level_pct"] > 0.4 and shifted[0]["letter"] == "A"
    assert ff.detect_regimes(series(spike_at=100)) == []
    assert ff.detect_regimes(series(n=10)) == []


def test_period_series_sums_duplicate_dates_and_drops_spend_noise():
    s = ff.period_series(pd.Series(["2025-01-01", "2025-01-01", "2025-01-02"]), pd.Series([1.0, 2.0, np.nan]), pd.Series([5.0, -3.0, np.nan]))
    assert s["revenue"].iloc[0] == 3.0 and s["spend"].iloc[0] == 5.0 and pd.isna(s["revenue"].iloc[1])


def test_default_transform_is_geometric_28_days_for_every_channel():
    expected = {"adstock": "geometric", "max_lag": 28, "saturation": "hill", "roi_prior": {"source": "learned"}}
    assert ff.default_transform("meta_facebook_spend", False) == expected
    assert ff.default_transform("google_spend", False) == expected
    assert ff.default_transform("video_spend", True) == expected


@pytest.mark.parametrize(
    "t",
    [{"adstock": "geometric", "max_lag": 0, "saturation": "hill"}, {"adstock": "geometric", "max_lag": 61, "saturation": "hill"},
     {"adstock": "geometric", "max_lag": 1.5, "saturation": "hill"}, {"adstock": "x", "max_lag": 5, "saturation": "hill"},
     {"adstock": "geometric", "max_lag": 5, "saturation": "x"},
     {"adstock": "geometric", "max_lag": 5, "saturation": "hill", "roi_prior": {"source": "manual", "median": 2, "hdi_low": 3, "hdi_high": 4}},
     {"adstock": "geometric", "max_lag": 5, "saturation": "hill", "roi_prior": {"source": "manual", "median": -1, "hdi_low": -2, "hdi_high": 1}}],
)
def test_invalid_transforms_are_rejected(t):
    with pytest.raises(ff.TransformError):
        ff.validate_transform(t)


def test_valid_transform_normalises_prior():
    out = ff.validate_transform({"adstock": "weibull", "max_lag": 10, "saturation": "logistic",
                                 "roi_prior": {"source": "manual", "median": 2, "hdi_low": 1, "hdi_high": 4, "junk": 1}})
    assert out["roi_prior"] == {"source": "manual", "median": 2.0, "hdi_low": 1.0, "hdi_high": 4.0}


def test_lognormal_peaks_below_median_and_integrates_to_one():
    mu, sigma = ff.lognormal_from(2.5, 1.5, 4)
    assert mu == pytest.approx(np.log(2.5))
    pdf = ff.lognormal_pdf(mu, sigma, x_max=30, n=3000)
    xs, ys = np.array([p["x"] for p in pdf]), np.array([p["y"] for p in pdf])
    assert xs[ys.argmax()] < 2.5 and np.trapezoid(ys, xs) == pytest.approx(1.0, abs=0.02)


def test_prior_view_gives_both_axes_with_median_and_hdi():
    import math

    manual = {"median": 2.0, "hdi_low": 1.2, "hdi_high": 3.1}
    mu, sigma = ff.lognormal_from(**manual)
    wide = {"median": 2.4, "hdi_low": 0.3, "hdi_high": 20.0, "mu": math.log(2.4), "sigma": 1.2}
    view = ff.prior_view({"manual": {**manual, "mu": mu, "sigma": sigma}, "reference": wide})

    lin, log = view["linear"], view["log"]
    assert lin["x_min"] == 0 and lin["x_max"] == pytest.approx(25.0)
    assert log["x_min"] == pytest.approx(0.15) and log["x_max"] == pytest.approx(40.0)
    for axis in (lin, log):
        for curve in axis["curves"].values():
            assert len(curve) == ff.PREVIEW_POINTS + 1 and all(p["y"] >= 0 for p in curve)
    xs = [p["x"] for p in log["curves"]["manual"]]
    ratios = {round(b / a, 9) for a, b in zip(xs, xs[1:])}
    assert len(ratios) == 1
    peak = max(log["curves"]["reference"], key=lambda p: p["y"])["x"]
    assert math.log(peak) == pytest.approx(math.log(2.4), abs=(math.log(40) - math.log(0.15)) / ff.PREVIEW_POINTS)
    area = sum((math.log(b["x"]) - math.log(a["x"])) * (a["y"] + b["y"]) / 2 for a, b in zip(log["curves"]["manual"], log["curves"]["manual"][1:]))
    assert area == pytest.approx(1.0, abs=0.01)
    assert view["summary"]["manual"] == manual
    assert view["summary"]["reference"] == {"median": 2.4, "hdi_low": 0.3, "hdi_high": 20.0}


def _spikes_reference(series):
    rev = series["revenue"].to_numpy(dtype=float)
    spend = series["spend"].to_numpy(dtype=float)
    W, out = ff.SPIKE_WINDOW, []
    for i in range(W, len(rev) - W):
        v = rev[i]
        if np.isnan(v) or v <= 0:
            continue
        around = np.concatenate([rev[i - W: i], rev[i + 1: i + W + 1]])
        around = around[~np.isnan(around) & (around > 0)]
        if len(around) < 10:
            continue
        base = float(np.median(around))
        uplift = v / base - 1
        if uplift < ff.SPIKE_UPLIFT:
            continue
        mad = float(np.median(np.abs(around - base))) * 1.4826 or 1e-9
        prev = spend[max(0, i - ff.SPEND_WINDOW): i]
        ratio = float(spend[i] / prev.mean()) if len(prev) and prev.mean() > 0 else 1.0
        out.append({"date": series["date"].iat[i], "uplift_pct": float(uplift), "ratio": float(v / base), "robust_z": float((v - base) / mad),
                    "spend_ratio": ratio, "spend_high": ratio >= ff.SPEND_HIGH_RATIO})
    return out


def _regime_scores_reference(y, w):
    score = np.full(len(y), np.nan)
    for k in range(w, len(y) - w + 1):
        left, right = y[k - w: k], y[k: k + w]
        left, right = left[~np.isnan(left)], right[~np.isnan(right)]
        if len(left) < w // 2 or len(right) < w // 2 or np.median(left) <= 0:
            continue
        score[k] = np.median(right) / np.median(left) - 1
    return score


def _noisy_series(seed, n=400):
    rng = np.random.default_rng(seed)
    rev = 1000 + rng.normal(0, 60, n)
    rev[rng.random(n) < 0.04] *= 2.2
    rev[n // 2:] *= 1.6
    rev[rng.choice(n, 15, replace=False)] = np.nan
    rev[rng.choice(n, 5, replace=False)] = -20.0
    spend = np.abs(rng.normal(200, 40, n))
    dates = pd.date_range("2024-01-01", periods=n).strftime("%Y-%m-%d")
    return pd.DataFrame({"date": dates, "revenue": rev, "spend": spend})


@pytest.mark.parametrize("seed", [0, 1, 2, 3])
def test_vectorized_spikes_match_the_loop_version(seed):
    s = _noisy_series(seed)
    got, want = ff.detect_spikes(s), _spikes_reference(s)
    assert len(want) > 0
    assert [g["date"] for g in got] == [x["date"] for x in want]
    for g, x in zip(got, want):
        assert g == pytest.approx(x)


@pytest.mark.parametrize("seed", [0, 1, 2, 3])
def test_vectorized_regimes_match_the_loop_version(seed, monkeypatch):
    s = _noisy_series(seed)
    y = s["revenue"].to_numpy(dtype=float)
    w = max(6, min(26, len(y) // 6))
    seen = {}
    real_argsort = np.argsort
    monkeypatch.setattr(ff.np, "argsort", lambda a, *k, **kw: (seen.setdefault("score", -a), real_argsort(a, *k, **kw))[1])
    regimes = ff.detect_regimes(s)
    np.testing.assert_allclose(np.nan_to_num(np.abs(_regime_scores_reference(y, w)), nan=0.0), seen["score"], rtol=1e-12)
    assert regimes and regimes[0]["letter"] == "A"


def test_period_series_keeps_missing_revenue_and_sums_duplicates():
    dates = pd.Series(["2025-01-02", "2025-01-01", "2025-01-01", "2025-01-03"])
    out = ff.period_series(dates, pd.Series([5.0, 1.0, 2.0, np.nan]), pd.Series([1.0, np.nan, 3.0, -2.0]))
    assert out["date"].tolist() == ["2025-01-01", "2025-01-02", "2025-01-03"]
    assert out["revenue"].tolist()[:2] == [3.0, 5.0] and np.isnan(out["revenue"].iat[2])
    assert out["spend"].tolist() == [3.0, 1.0, 0.0]
