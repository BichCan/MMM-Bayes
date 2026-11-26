from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Any

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
import pandas as pd

from src.pipeline.modeling import registry
from src.services.lunar import lunar_to_solar

WEEKDAYS = ["Chủ Nhật", "Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy"]
SPIKE_UPLIFT = 0.45
SPIKE_WINDOW = 14
SPEND_WINDOW = 28
SPEND_HIGH_RATIO = 2.5
REGIME_SHIFT = 0.25
DEFAULT_ROI_PRIOR = {"median": 2.0, "hdi_low": 1.2, "hdi_high": 3.1}
HDI_Z = 1.881


class RuleError(ValueError):
    pass


def validate_rule(rule: Any) -> dict[str, Any]:
    if not isinstance(rule, dict) or not rule.get("type"):
        raise RuleError("Hãy chọn cách xác định ngày.")
    t = rule["type"]
    if t not in ("fixed", "nth_weekday", "lunar", "once"):
        raise RuleError("Kiểu quy tắc không hợp lệ.")
    num = lambda k: rule.get(k) if isinstance(rule.get(k), (int, float)) and not isinstance(rule.get(k), bool) else None  # noqa: E731
    if t in ("fixed", "lunar"):
        if num("day") is None or not 1 <= num("day") <= 31 or num("month") is None or not 1 <= num("month") <= 12:
            raise RuleError("Ngày hoặc tháng không hợp lệ.")
    if t == "lunar" and num("month") is not None and rule["month"] > 12:
        raise RuleError("Ngày hoặc tháng không hợp lệ.")
    if t == "once" and _once_start(rule) is None:
        raise RuleError("Ngày bắt đầu không hợp lệ (dạng YYYY-MM-DD).")
    if t == "nth_weekday":
        if num("month") is None or not 1 <= num("month") <= 12:
            raise RuleError("Tháng không hợp lệ.")
        if num("weekday") is None or not 0 <= num("weekday") <= 6:
            raise RuleError("Thứ trong tuần không hợp lệ.")
        if rule.get("nth") != "last" and (num("nth") is None or not 1 <= num("nth") <= 4):
            raise RuleError("Thứ tự trong tháng không hợp lệ.")
    if num("duration_days") is None or not 1 <= num("duration_days") <= 30:
        raise RuleError("Số ngày kéo dài phải từ 1 đến 30.")
    return rule


def _once_start(rule: dict[str, Any]) -> date | None:
    value = rule.get("start_date")
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value) if len(value) == 10 else None
    except ValueError:
        return None


def rule_dates(rule: dict[str, Any], year: int) -> list[str] | None:
    span = lambda start: [(start + timedelta(days=i)).isoformat() for i in range(max(1, int(rule.get("duration_days") or 1)))]  # noqa: E731
    t = rule["type"]
    if t == "once":
        start = _once_start(rule)
        if start is None:
            return None
        return [d for d in span(start) if d.startswith(f"{year:04d}-")]
    try:
        if t == "fixed":
            return span(date(year, int(rule["month"]), int(rule["day"])))
        if t == "lunar":
            start = lunar_to_solar(int(rule["day"]), int(rule["month"]), year)
            return span(start) if start else None
        month, weekday = int(rule["month"]), int(rule["weekday"])
        if rule["nth"] == "last":
            last = (date(year + month // 12, month % 12 + 1, 1) - timedelta(days=1))
            day = last - timedelta(days=((last.weekday() + 1) % 7 - weekday) % 7)
        else:
            first = date(year, month, 1)
            day = first + timedelta(days=(weekday - (first.weekday() + 1) % 7) % 7 + (int(rule["nth"]) - 1) * 7)
        return span(day + timedelta(days=int(rule.get("offset_days") or 0)))
    except ValueError:
        return None


def describe_rule(rule: dict[str, Any]) -> str:
    if rule["type"] == "once":
        start = _once_start(rule)
        day = start.strftime("%d/%m/%Y") if start else str(rule.get("start_date"))
        return f"Một lần: {day}, kéo dài {int(rule.get('duration_days') or 1)} ngày"
    if rule["type"] == "fixed":
        return f"Ngày {int(rule['day']):02d}/{int(rule['month']):02d} hằng năm"
    if rule["type"] == "lunar":
        return f"Ngày {rule['day']}/{rule['month']} âm lịch hằng năm"
    nth = "cuối" if rule["nth"] == "last" else f"thứ {rule['nth']}"
    off = rule.get("offset_days") or 0
    off_text = f" {'+' if off > 0 else '−'} {abs(off)} ngày" if off else ""
    dur = f", kéo dài {rule['duration_days']} ngày" if rule.get("duration_days", 1) > 1 else ""
    return f"{WEEKDAYS[int(rule['weekday'])]} {nth} của tháng {rule['month']}{off_text}{dur}"


RESEARCH_EVENTS = [
    ("Black Friday", {"type": "nth_weekday", "weekday": 4, "nth": 4, "month": 11, "offset_days": 1, "duration_days": 1}),
    ("Thanksgiving – Cyber Monday", {"type": "nth_weekday", "weekday": 4, "nth": 4, "month": 11, "offset_days": 0, "duration_days": 5}),
]
EXAMPLE_EVENTS = [
    ("Christmas (1/12 – 26/12)", {"type": "fixed", "day": 1, "month": 12, "duration_days": 26}),
    ("Memorial Day", {"type": "nth_weekday", "weekday": 1, "nth": "last", "month": 5, "offset_days": -2, "duration_days": 3}),
    ("Labor Day", {"type": "nth_weekday", "weekday": 1, "nth": 1, "month": 9, "offset_days": -2, "duration_days": 3}),
    ("Quốc khánh Mỹ (4/7)", {"type": "fixed", "day": 4, "month": 7, "duration_days": 1}),
]


def period_series(dates: pd.Series, revenue: pd.Series, spend: pd.Series) -> pd.DataFrame:
    df = pd.DataFrame({"date": dates, "revenue": revenue, "spend": spend.fillna(0).clip(lower=0)}).dropna(subset=["date"])
    grouped = df.groupby("date", sort=True)
    return pd.DataFrame({"revenue": grouped["revenue"].sum(min_count=1), "spend": grouped["spend"].sum()}).reset_index()


def _window_medians(windows: np.ndarray, min_count: int) -> np.ndarray:
    count = (~np.isnan(windows)).sum(axis=1)
    out = np.full(len(windows), np.nan)
    ok = count >= min_count
    if ok.any():
        out[ok] = np.nanmedian(windows[ok], axis=1)
    return out


def detect_spikes(series: pd.DataFrame) -> list[dict[str, Any]]:
    rev = series["revenue"].to_numpy(dtype=float)
    spend = series["spend"].to_numpy(dtype=float)
    n, w = len(rev), SPIKE_WINDOW
    if n <= 2 * w:
        return []
    windows = sliding_window_view(rev, 2 * w + 1)
    around = np.delete(windows, w, axis=1)
    around = np.where(np.isnan(around) | (around <= 0), np.nan, around)
    base = _window_medians(around, 10)
    centre = rev[w: n - w]
    with np.errstate(invalid="ignore", divide="ignore"):
        hit = (centre > 0) & ~np.isnan(base) & (centre / base - 1 >= SPIKE_UPLIFT)
    out = []
    for j in np.flatnonzero(hit):
        i, v, b = j + w, float(centre[j]), float(base[j])
        near = around[j][~np.isnan(around[j])]
        mad = float(np.median(np.abs(near - b))) * 1.4826 or 1e-9
        prev = spend[max(0, i - SPEND_WINDOW): i]
        ratio = float(spend[i] / prev.mean()) if len(prev) and prev.mean() > 0 else 1.0
        out.append({"date": series["date"].iat[i], "uplift_pct": float(v / b - 1), "ratio": float(v / b), "robust_z": float((v - b) / mad),
                    "spend_ratio": ratio, "spend_high": ratio >= SPEND_HIGH_RATIO})
    return out


def detect_regimes(series: pd.DataFrame, step: int = 1) -> list[dict[str, Any]]:
    y = series["revenue"].to_numpy(dtype=float)
    n = len(y)
    w = max(6, min(26, n // 6))
    if n < 3 * w:
        return []
    medians = _window_medians(sliding_window_view(y, w), w // 2)
    left, right = medians[: n - 2 * w + 1], medians[w: n - w + 1]
    score = np.full(n, np.nan)
    with np.errstate(invalid="ignore", divide="ignore"):
        score[w: n - w + 1] = np.where(left > 0, right / left - 1, np.nan)
    picked: list[int] = []
    for k in np.argsort(-np.nan_to_num(np.abs(score), nan=0.0)):
        if np.isnan(score[k]) or abs(score[k]) < REGIME_SHIFT:
            break
        if all(abs(int(k) - p) >= 2 * w for p in picked):
            wide_l, wide_r = y[max(0, k - 2 * w): k], y[k: k + 2 * w]
            wl, wr = wide_l[~np.isnan(wide_l)], wide_r[~np.isnan(wide_r)]
            if len(wl) and len(wr) and np.median(wl) > 0 and np.sign(np.median(wr) / np.median(wl) - 1) == np.sign(score[k]) and abs(np.median(wr) / np.median(wl) - 1) >= REGIME_SHIFT * 0.8:
                picked.append(int(k))
        if len(picked) >= 3:
            break
    out = []
    for letter, k in zip("ABC", sorted(picked)):
        start = series["date"].iat[k]
        out.append({"start_date": start, "level_pct": float(score[k]), "letter": letter, **_regime_context(series, k, w)})
    return out


def _regime_context(series: pd.DataFrame, k: int, w: int) -> dict[str, float]:
    dates = pd.to_datetime(series["date"])
    after = series.iloc[k: k + w]
    last = dates.iat[min(k + w, len(series)) - 1]
    year_ago = series[(dates >= dates.iat[k] - pd.Timedelta(days=365)) & (dates <= last - pd.Timedelta(days=365))]
    base = year_ago if len(year_ago) >= max(3, w // 2) else series.iloc[max(0, k - w): k]
    rev_b, rev_a = base["revenue"].mean(), after["revenue"].mean()
    sp_b, sp_a = base["spend"].mean(), after["spend"].mean()
    return {
        "yoy_pct": float(rev_a / rev_b - 1) if rev_b and not math.isnan(rev_b) else 0.0,
        "spend_pct": float(sp_a / sp_b - 1) if sp_b and not math.isnan(sp_b) else 0.0,
    }


DEFAULT_ADSTOCK = "geometric"
DEFAULT_MAX_LAG = 28


DEFAULT_SATURATION = "hill"


def default_transform(column: str, is_group: bool, defaults: dict[str, str] | None = None) -> dict[str, Any]:
    d = defaults or {}
    return {"adstock": d.get("adstock", DEFAULT_ADSTOCK), "max_lag": DEFAULT_MAX_LAG,
            "saturation": d.get("saturation", DEFAULT_SATURATION), "roi_prior": {"source": "learned"}}


class TransformError(ValueError):
    pass


def validate_prior(prior: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(prior, dict) or prior.get("source") not in ("learned", "default", "manual"):
        raise TransformError("Nguồn prior ROI không hợp lệ.")
    if prior["source"] != "manual":
        return {"source": "default" if prior["source"] == "default" else "learned"}
    vals = [prior.get(k) for k in ("median", "hdi_low", "hdi_high")]
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 for v in vals):
        raise TransformError("Prior ROI phải gồm các số dương.")
    if not prior["hdi_low"] < prior["median"] < prior["hdi_high"]:
        raise TransformError("Cần cận dưới < trung vị < cận trên.")
    return {"source": "manual", "median": float(prior["median"]), "hdi_low": float(prior["hdi_low"]), "hdi_high": float(prior["hdi_high"])}


def stored_prior(prior: dict[str, Any]) -> dict[str, Any]:
    if prior.get("source") in ("manual", "default"):
        return prior
    return {"source": "learned"}


def validate_transform(t: dict[str, Any], allowed: dict[str, set[str]] | None = None) -> dict[str, Any]:
    lag = t.get("max_lag")
    if not isinstance(lag, (int, float)) or isinstance(lag, bool) or int(lag) != lag or not 1 <= lag <= 60:
        raise TransformError("Lag tối đa phải từ 1 đến 60 ngày.")
    codes = allowed or {kind: set(registry.codes(kind)) for kind in registry.KINDS}
    if t.get("adstock") not in codes.get("adstock", set()):
        raise TransformError("Kiểu adstock không hợp lệ hoặc đang tắt.")
    if t.get("saturation") not in codes.get("saturation", set()):
        raise TransformError("Kiểu bão hòa không hợp lệ hoặc đang tắt.")
    return {"adstock": t["adstock"], "max_lag": int(lag), "saturation": t["saturation"], "roi_prior": validate_prior(t.get("roi_prior") or {"source": "learned"})}


def lognormal_from(median: float, hdi_low: float, hdi_high: float) -> tuple[float, float]:
    return math.log(median), (math.log(hdi_high) - math.log(hdi_low)) / (2 * HDI_Z)


PREVIEW_POINTS = 60
LINEAR_MARGIN = 1.25
LOG_MARGIN = 2.0


def lognormal_log_pdf(mu: float, sigma: float, x_min: float, x_max: float, n: int = PREVIEW_POINTS) -> list[dict[str, float]]:
    lo, hi = math.log(x_min), math.log(x_max)
    out = []
    for i in range(n + 1):
        t = lo + (hi - lo) * i / n
        out.append({"x": math.exp(t), "y": math.exp(-((t - mu) ** 2) / (2 * sigma ** 2)) / (sigma * math.sqrt(2 * math.pi))})
    return out


def prior_view(curves: dict[str, dict[str, Any]]) -> dict[str, Any]:
    top = max(float(c["hdi_high"]) for c in curves.values())
    bottom = min(float(c["hdi_low"]) for c in curves.values())
    linear_max = top * LINEAR_MARGIN
    log_min, log_max = bottom / LOG_MARGIN, top * LOG_MARGIN
    return {
        "linear": {"x_min": 0.0, "x_max": linear_max,
                   "curves": {k: lognormal_pdf(c["mu"], c["sigma"], x_max=linear_max) for k, c in curves.items()}},
        "log": {"x_min": log_min, "x_max": log_max,
                "curves": {k: lognormal_log_pdf(c["mu"], c["sigma"], log_min, log_max) for k, c in curves.items()}},
        "summary": {k: {"median": float(c["median"]), "hdi_low": float(c["hdi_low"]), "hdi_high": float(c["hdi_high"])} for k, c in curves.items()},
    }


def lognormal_pdf(mu: float, sigma: float, x_max: float = 6, n: int = 60) -> list[dict[str, float]]:
    out = []
    for i in range(n + 1):
        x = x_max * i / n
        y = 0.0 if x <= 0 else math.exp(-((math.log(x) - mu) ** 2) / (2 * sigma ** 2)) / (x * sigma * math.sqrt(2 * math.pi))
        out.append({"x": x, "y": y})
    return out
