"""Budget allocation on the stored response curves (pure numpy, no database).

Each channel is a monotone piecewise-linear curve ``spend per day -> revenue per day`` with a
posterior band, as saved by the fit. The curves only cover 0 to 2 times the spend seen in
training, so no channel is allocated beyond that: the model has no evidence there.

Uncertainty is propagated per channel from the width of its band and combined as independent
normal errors. This is an approximation: it ignores correlation between channels and the
uncertainty of the baseline.
"""
from __future__ import annotations

from dataclasses import dataclass
from statistics import NormalDist
from typing import Any

import numpy as np

GREEDY_STEPS = 600
IMPROVE_START_FRACTION = 20  # first transfer step is budget / this
IMPROVE_MIN_STEP_FRACTION = 20_000
IMPROVE_MAX_ROUNDS = 5_000
NO_CHANGE_FRACTION = 1e-5  # a revenue change below this share of the base is treated as no change


class Infeasible(ValueError):
    """The constraints cannot be satisfied; the message is shown to the user."""


@dataclass(frozen=True)
class Curve:
    id: str
    name: str
    spend: np.ndarray  # per day, ascending, starting at 0
    mean: np.ndarray
    low: np.ndarray
    high: np.ndarray

    @property
    def max_spend(self) -> float:
        return float(self.spend[-1])

    def at(self, x: float) -> float:
        return float(np.interp(x, self.spend, self.mean))

    def slope(self, x: float) -> float:
        """Marginal revenue per unit of spend at ``x`` (slope of the segment holding x)."""
        i = int(np.clip(np.searchsorted(self.spend, x, side="right") - 1, 0, len(self.spend) - 2))
        return float((self.mean[i + 1] - self.mean[i]) / (self.spend[i + 1] - self.spend[i]))

    def rel_sd(self, x: float, z: float) -> float:
        """Standard deviation of the channel's revenue as a fraction of its mean at ``x``."""
        mean = self.at(x)
        if mean <= 0:
            return 0.0
        return max(0.0, (float(np.interp(x, self.spend, self.high)) - float(np.interp(x, self.spend, self.low))) / (2 * z * mean))


def z_for(hdi_prob: float) -> float:
    return NormalDist().inv_cdf((1 + hdi_prob) / 2)


def _bounds(curves: list[Curve], budget: float, days: int, constraints: dict[str, tuple[float, float]]) -> dict[str, tuple[float, float]]:
    out = {}
    for c in curves:
        lo, hi = constraints.get(c.id, (0.0, budget))
        cap = c.max_spend * days
        if lo < 0 or hi < lo:
            raise Infeasible(f"Ràng buộc của {c.name} không hợp lệ: tối đa phải lớn hơn hoặc bằng tối thiểu.")
        if lo > cap:
            raise Infeasible(f"Không khả thi: mức tối thiểu của {c.name} vượt vùng mô hình có bằng chứng ({cap:,.0f}).")
        out[c.id] = (lo, min(hi, cap))
    total_min, total_max = sum(b[0] for b in out.values()), sum(b[1] for b in out.values())
    if total_min > budget:
        raise Infeasible(f"Không khả thi: tổng tối thiểu ({total_min:,.0f}) lớn hơn ngân sách ({budget:,.0f}).")
    if total_max < budget:
        raise Infeasible(f"Không khả thi: tổng tối đa ({total_max:,.0f}) nhỏ hơn ngân sách ({budget:,.0f}).")
    return out


def allocate(curves: list[Curve], budget: float, days: int, constraints: dict[str, tuple[float, float]],
             reference: dict[str, float] | None = None) -> dict[str, float]:
    """Greedy allocation refined by transfers; also refines the reference (current) mix scaled to the budget.

    The best of the candidates is returned, so the proposal is never worse than the scaled reference.
    """
    bounds = _bounds(curves, budget, days, constraints)
    alloc = {c.id: bounds[c.id][0] for c in curves}
    left = budget - sum(alloc.values())
    step = max(budget / GREEDY_STEPS, 1.0)
    while left > 1e-6:
        best, best_gain = None, -1.0
        for c in curves:
            room = bounds[c.id][1] - alloc[c.id]
            if room <= 1e-9:
                continue
            inc = min(step, left, room)
            gain = (c.at((alloc[c.id] + inc) / days) - c.at(alloc[c.id] / days)) / inc
            if gain > best_gain:
                best, best_gain = c, gain
        if best is None:
            break
        inc = min(step, left, bounds[best.id][1] - alloc[best.id])
        alloc[best.id] += inc
        left -= inc
    candidates = [alloc]
    if reference and sum(reference.values()) > 0:
        scale = budget / sum(reference.values())
        candidates.append(_repair({k: v * scale for k, v in reference.items()}, bounds, budget))

    def value(a: dict[str, float]) -> float:
        return sum(c.at(a[c.id] / days) * days for c in curves)

    best = max((_improve(curves, a, bounds, days, budget) for a in candidates), key=value)
    return _round_to_budget(best, budget, bounds)


def _repair(alloc: dict[str, float], bounds: dict[str, tuple[float, float]], budget: float) -> dict[str, float]:
    """Clip to the bounds, then spread the remaining difference over the channels with room."""
    out = {k: min(max(alloc.get(k, 0.0), lo), hi) for k, (lo, hi) in bounds.items()}
    diff = budget - sum(out.values())
    room = {k: (bounds[k][1] - v) if diff > 0 else (v - bounds[k][0]) for k, v in out.items()}
    total = sum(room.values())
    if total > 0:
        out = {k: v + diff * room[k] / total for k, v in out.items()}
    return out


def _improve(curves: list[Curve], alloc: dict[str, float], bounds: dict[str, tuple[float, float]], days: int, budget: float) -> dict[str, float]:
    """Move money between channel pairs while that raises expected revenue, with shrinking steps.

    The greedy pass can stall on S-shaped curves (flat at low spend); transfers escape that.
    """
    def value(a: dict[str, float]) -> float:
        return sum(c.at(a[c.id] / days) * days for c in curves)

    step = budget / IMPROVE_START_FRACTION
    floor = max(budget / IMPROVE_MIN_STEP_FRACTION, 1.0)
    rounds = 0
    while step >= floor and rounds < IMPROVE_MAX_ROUNDS:
        improved = False
        for src in curves:
            for dst in curves:
                move = min(step, alloc[src.id] - bounds[src.id][0], bounds[dst.id][1] - alloc[dst.id]) if src is not dst else 0.0
                if move <= 1e-9:
                    continue
                trial = {**alloc, src.id: alloc[src.id] - move, dst.id: alloc[dst.id] + move}
                if value(trial) > value(alloc) + 1e-9:
                    alloc, improved, rounds = trial, True, rounds + 1
        if not improved:
            step /= 2
    return alloc


def _round_to_budget(alloc: dict[str, float], budget: float, bounds: dict[str, tuple[float, float]]) -> dict[str, float]:
    """Whole numbers that still sum to the budget; the rounding gap goes to the channel with most room."""
    rounded = {k: float(round(v)) for k, v in alloc.items()}
    gap = round(budget) - sum(rounded.values())
    if gap:
        k = max(rounded, key=lambda key: (bounds[key][1] - rounded[key]) if gap > 0 else (rounded[key] - bounds[key][0]))
        rounded[k] += gap
    return rounded


def _band(mean: float, sd: float, z: float) -> dict[str, float]:
    return {"mean": mean, "hdi_low": max(0.0, mean - z * sd), "hdi_high": mean + z * sd}


def expected(curves: list[Curve], base_daily: float, days: int, amounts: dict[str, float], z: float) -> dict[str, float]:
    """Expected revenue over the period: baseline (no band) plus each channel's response."""
    parts = [(c.at(amounts.get(c.id, 0.0) / days) * days, c.rel_sd(amounts.get(c.id, 0.0) / days, z)) for c in curves]
    sd = float(np.sqrt(sum((v * r) ** 2 for v, r in parts)))
    return _band(base_daily * days + sum(v for v, _ in parts), sd, z)


def compare(curves: list[Curve], base_daily: float, days: int, before: dict[str, float], after: dict[str, float], z: float) -> dict[str, Any]:
    """Revenue before and after, the difference with its band and P(after > before)."""
    now, new = expected(curves, base_daily, days, before, z), expected(curves, base_daily, days, after, z)
    deltas = []
    for c in curves:
        d = (c.at(after.get(c.id, 0.0) / days) - c.at(before.get(c.id, 0.0) / days)) * days
        ref = max(c.rel_sd(after.get(c.id, 0.0) / days, z), c.rel_sd(before.get(c.id, 0.0) / days, z))
        deltas.append((d, ref))
    mean = sum(d for d, _ in deltas)
    sd = float(np.sqrt(sum((d * r) ** 2 for d, r in deltas)))
    base = now["mean"] or 1.0
    if abs(mean) <= NO_CHANGE_FRACTION * abs(base):  # rounding noise, not a real change
        mean, sd = 0.0, 0.0
    p_better = 1.0 if sd == 0 and mean > 0 else 0.0 if sd == 0 and mean < 0 else 0.5 if sd == 0 else NormalDist().cdf(mean / sd)
    delta_abs = {"mean": mean, "hdi_low": mean - z * sd, "hdi_high": mean + z * sd}
    return {
        "current": now, "proposed": new, "delta_abs": delta_abs,
        "delta_pct": {k: v / base for k, v in delta_abs.items()},
        "p_better": float(min(0.99, max(0.01, p_better))),
    }
