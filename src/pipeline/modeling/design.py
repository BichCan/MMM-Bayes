"""Turn the confirmed configuration and the prepared series into model inputs (pure numpy).

Revenue is scaled by the median of its positive values and each channel's spend by its peak,
so parameters are comparable across companies. Each channel keeps a matrix of lagged spend so the
adstock is a product with weights that depend on the sampled decay.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

import numpy as np
import pandas as pd

from src.pipeline.modeling import distributions, registry
from src.pipeline.modeling.engine import FitData, FitError
from src.services import features_frame as ff

MIN_PERIODS = 20
TREND_NODE_DAYS = 120  # spacing of the trend nodes
YEARLY_ORDER_TWO_YEARS = 3
YEARLY_ORDER_ONE_YEAR = 2
WEEKLY_ORDER = 2
SEASONALITY_SD = 0.1  # prior sd of the Fourier seasonality weights
EVENT_SD = 0.3  # prior sd of event and regime effects
MIN_SPEND_SHARE = 0.001  # channels below this share of total spend are left out of the fit (D50)


@dataclass(frozen=True)
class ChannelDesign:
    id: str
    name: str
    adstock: str
    saturation: str
    max_lag: int
    lagged: np.ndarray  # (n, max_lag): spend shifted by 0..max_lag-1 periods, zero padded
    total_spend: float
    peak_spend: float
    prior_mu: float
    prior_sigma: float
    manual_prior: bool
    # parameter name -> {distribution, params}: priors of the adstock and saturation parameters
    param_priors: dict[str, dict[str, Any]] = field(default_factory=dict)

    def param_prior(self, name: str) -> dict[str, Any]:
        """Prior of one adstock/saturation parameter; the registry default when the design carries none."""
        if name in self.param_priors:
            return self.param_priors[name]
        for kind, code in (("adstock", self.adstock), ("saturation", self.saturation)):
            defaults = registry.default_priors(kind, code)
            if name in defaults:
                return defaults[name]
        raise KeyError(name)


@dataclass(frozen=True)
class Design:
    dates: list[str]
    step_days: int
    y: np.ndarray  # revenue / y_scale
    y_scale: float
    trend_basis: np.ndarray  # (n, nodes): linear interpolation between trend nodes, flat after the last
    controls: np.ndarray  # (n, m)
    control_names: list[str]
    control_sd: np.ndarray  # (m,) prior sd of each control
    channels: list[ChannelDesign]
    skipped: list[str] = field(default_factory=list)  # configured components that fall outside the data


def _lagged(x: np.ndarray, max_lag: int) -> np.ndarray:
    out = np.zeros((len(x), max_lag))
    for lag in range(max_lag):
        out[lag:, lag] = x[: len(x) - lag]
    return out


def _yearly_order(span_days: int) -> int:
    years = span_days / 365.25
    return YEARLY_ORDER_TWO_YEARS if years >= 2 else YEARLY_ORDER_ONE_YEAR if years >= 1 else 0


def _covers(periods: pd.DatetimeIndex, step: int, days: set[date]) -> np.ndarray:
    """1 where a period [d, d + step) contains one of the given days."""
    hit = np.zeros(len(periods))
    for i, start in enumerate(periods.date):
        if any((start + timedelta(days=k)) in days for k in range(step)):
            hit[i] = 1.0
    return hit


def _calendar_days(rule: dict[str, Any], first_year: int, last_year: int) -> set[date]:
    out: set[date] = set()
    for year in range(first_year, last_year + 1):
        out.update(date.fromisoformat(d) for d in ff.rule_dates(rule, year) or [])
    return out


def _trend_basis(n: int, step: int) -> np.ndarray:
    """Hat functions on nodes about every ``TREND_NODE_DAYS`` days; the trend stays flat after the last node."""
    cutoff = n - 1
    n_nodes = max(2, int(np.ceil(cutoff * step / TREND_NODE_DAYS)) + 1)
    nodes = np.linspace(0, cutoff, n_nodes)
    t = np.arange(n, dtype=float)
    return np.column_stack([np.interp(t, nodes, np.eye(n_nodes)[j]) for j in range(n_nodes)])


def _fourier(index: np.ndarray, period: float, order: int, label: str) -> tuple[list[np.ndarray], list[str]]:
    cols, names = [], []
    for k in range(1, order + 1):
        angle = 2 * np.pi * k * index / period
        cols += [np.sin(angle), np.cos(angle)]
        names += [f"{label} · sin {k}", f"{label} · cos {k}"]
    return cols, names


def _controls(config: dict[str, Any], dates: pd.DatetimeIndex, step: int) -> tuple[list[np.ndarray], list[str], list[float], list[str]]:
    cols: list[np.ndarray] = []
    names: list[str] = []
    sds: list[float] = []
    skipped: list[str] = []

    def add(new_cols: list[np.ndarray], new_names: list[str], sd: float) -> None:
        cols.extend(new_cols), names.extend(new_names), sds.extend([sd] * len(new_cols))

    span = int((dates[-1] - dates[0]).days)
    days = np.asarray((dates - dates[0]).days, dtype=float)
    add(*_fourier(dates.dayofyear.to_numpy(), 365.25, _yearly_order(span), "Mùa vụ năm"), SEASONALITY_SD)
    if step == 1:
        add(*_fourier(days, 7.0, WEEKLY_ORDER, "Mùa vụ tuần"), SEASONALITY_SD)
    for ev in config.get("calendar") or []:
        hit = _covers(dates, step, _calendar_days(ev["rule"], dates[0].year - 1, dates[-1].year + 1))
        if hit.any():
            add([hit], [f"Sự kiện lịch · {ev['name']}"], EVENT_SD)
        else:
            skipped.append(ev["name"])
    assigned: dict[str, set[date]] = {}
    for ev in config.get("events") or []:
        assigned.setdefault(ev["name"], set()).add(date.fromisoformat(ev["date"]))
    for name, event_days in assigned.items():
        add([_covers(dates, step, event_days)], [f"Sự kiện · {name}"], EVENT_SD)
    regime = config.get("regime")
    if regime:
        shift = (dates >= pd.Timestamp(regime["start_date"])).astype(float)
        if 0 < shift.sum() < len(shift):
            add([shift], ["Đổi chế độ doanh thu"], EVENT_SD)
        else:
            skipped.append("Đổi chế độ doanh thu")
    return cols, names, sds, skipped


def _param_priors(c: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Priors of the channel's adstock and saturation parameters: the ones captured in the configuration
    (``param_priors``), else the registry defaults (configurations confirmed before priors were captured)."""
    stored = c.get("param_priors") or {}
    out: dict[str, dict[str, Any]] = {}
    for kind in registry.KINDS:
        if not registry.has(kind, c[kind]):
            raise FitError("features", f"Kênh {c['name']} dùng hàm {kind} không có trong engine",
                           f"Hàm “{c[kind]}” chưa được cài trong engine. Hãy chọn lại ở bước 3.", step="features", target=c["name"])
        for p in registry.get(kind, c[kind]).params:
            prior = stored.get(p.name) or p.default_prior()
            try:
                params = distributions.validate(prior.get("distribution"), prior.get("params"))
            except distributions.DistributionError as exc:
                raise FitError("features", f"Prior của tham số {p.name} (kênh {c['name']}) không hợp lệ", str(exc), step="features", target=c["name"]) from None
            if not distributions.fits_domain(prior["distribution"], p.domain):
                raise FitError("features", f"Prior của tham số {p.name} (kênh {c['name']}) không hợp lệ",
                               f"Phân phối {prior['distribution']} không phù hợp miền giá trị của {p.name}.", step="features", target=c["name"])
            out[p.name] = {"distribution": prior["distribution"], "params": params}
    return out


def _channel(c: dict[str, Any], x: np.ndarray, n: int) -> ChannelDesign:
    if x.sum() <= 0 or np.ptp(x) == 0:
        raise FitError(
            "data", f"Kênh {c['name']} không có biến động chi tiêu",
            "Chi tiêu của kênh này bằng 0 hoặc không đổi ở mọi kỳ, nên mô hình không ước lượng được tác động.",
            step="data_quality", target=c["name"],
        )
    resolved = c.get("roi_prior_resolved")
    if resolved:  # chosen when the configuration was confirmed (manual, learned or default)
        mu, sigma = float(resolved["mu"]), float(resolved["sigma"])
    else:  # snapshots stored before priors were resolved in the configuration
        prior = c["roi_prior"] if c["roi_prior"].get("source") == "manual" else ff.DEFAULT_ROI_PRIOR
        mu, sigma = ff.lognormal_from(prior["median"], prior["hdi_low"], prior["hdi_high"])
    if not np.isfinite(mu) or not np.isfinite(sigma) or sigma <= 0:
        raise FitError("features", f"Prior ROI của kênh {c['name']} không hợp lệ", "Prior phải có μ hữu hạn và σ dương. Hãy kiểm tra lại prior ở bước 3.", step="features", target=c["name"])
    lag = max(1, min(int(c["max_lag"]), n))
    return ChannelDesign(
        id=c["id"], name=c["name"], adstock=c["adstock"], saturation=c["saturation"], max_lag=lag,
        lagged=_lagged(x, lag), total_spend=float(x.sum()), peak_spend=float(x.max()),
        prior_mu=mu, prior_sigma=sigma, manual_prior=c["roi_prior"].get("source") == "manual",
        param_priors=_param_priors(c),
    )


def trend_columns(design: Design, n_weights: int) -> np.ndarray:
    """Columns of the trend basis that ``n_weights`` weights multiply (the first node is left out when it is anchored at 0)."""
    return design.trend_basis[:, design.trend_basis.shape[1] - n_weights:]


def low_spend_channels(totals: dict[str, float], min_share: float = MIN_SPEND_SHARE) -> dict[str, float]:
    """Channels (key → share of total spend) whose spend is positive but below ``min_share`` of the total.

    Negative totals count as 0. A channel with no spend at all is not listed: it is a data problem, not a small channel.
    """
    clean = {k: max(float(v), 0.0) for k, v in totals.items()}
    grand = sum(clean.values())
    if grand <= 0:
        return {}
    return {k: v / grand for k, v in clean.items() if 0 < v / grand < min_share}


def drop_negligible_channels(config: dict[str, Any], data: FitData, min_share: float = MIN_SPEND_SHARE) -> tuple[dict[str, Any], list[str]]:
    """Configuration without the channels whose share of total spend is below ``min_share``, and their names.

    A channel with no spend at all is kept, so it still raises the "no spend variation" error the user must fix.
    """
    totals = {c["id"]: float(np.nansum(np.asarray(data.spend[c["id"]], dtype=float))) for c in config["channels"]}
    low = low_spend_channels(totals, min_share)
    dropped = [c for c in config["channels"] if c["id"] in low]
    if not dropped:
        return config, []
    ids = {c["id"] for c in dropped}
    return {**config, "channels": [c for c in config["channels"] if c["id"] not in ids]}, [c["name"] for c in dropped]


def build_design(config: dict[str, Any], data: FitData, min_spend_share: float = MIN_SPEND_SHARE) -> Design:
    """Model inputs for a fit.

    Raises:
        FitError: the series is too short, revenue is not positive, or a channel has no spend variation.
    """
    n = len(data.dates)
    if n < MIN_PERIODS:
        raise FitError("data", "Chuỗi dữ liệu quá ngắn", f"Chỉ có {n} kỳ; cần ít nhất {MIN_PERIODS} kỳ để ước lượng.", step="data_quality")
    missing = int(np.isnan(data.revenue).sum())
    if missing:
        raise FitError(
            "data", "Doanh thu còn giá trị thiếu",
            f"{missing} kỳ chưa có doanh thu. Hãy xử lý giá trị thiếu ở bước Chất lượng dữ liệu rồi xác nhận lại cấu hình.",
            step="data_quality", target="Doanh thu",
        )
    positive = np.asarray(data.revenue, dtype=float)
    positive = positive[positive > 0]
    if not len(positive):
        raise FitError("data", "Không có doanh thu dương", "Mọi kỳ đều có doanh thu thực thu ≤ 0, không thể ước lượng.", step="data_quality")
    y_scale = float(np.median(positive))
    dates = pd.DatetimeIndex(pd.to_datetime(data.dates))
    cols, names, sds, skipped = _controls(config, dates, data.step_days)
    config, dropped = drop_negligible_channels(config, data, min_spend_share)
    skipped = skipped + [f"Kênh {name} (chi dưới {min_spend_share * 100:g}% tổng chi, bị loại khỏi mô hình)" for name in dropped]
    return Design(
        dates=list(data.dates), step_days=data.step_days, y=np.asarray(data.revenue, dtype=float) / y_scale, y_scale=y_scale,
        trend_basis=_trend_basis(n, data.step_days),
        controls=np.column_stack(cols) if cols else np.zeros((n, 0)), control_names=names, control_sd=np.asarray(sds, dtype=float),
        channels=[_channel(c, np.asarray(data.spend[c["id"]], dtype=float), n) for c in config["channels"]],
        skipped=skipped,
    )
