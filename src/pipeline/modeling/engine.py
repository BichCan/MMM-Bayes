"""Contract between the fit job runner and a model engine.

An engine takes the confirmed configuration and the prepared data, reports
progress through a callback and returns a ``FitResult``. The runner owns
everything around it (queue, heartbeat, cancel, storing results), so engines
stay free of database code and can be tested on their own.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

import numpy as np

# Fixed stages shown on the training screen: (name, share of total progress in %).
STAGES: tuple[tuple[str, int], ...] = (
    ("Chuẩn bị dữ liệu", 10),
    ("Khởi động sampler", 15),
    ("Lấy mẫu", 55),
    ("Tính kết quả", 10),
    ("Chẩn đoán", 10),
)


class FitCancelled(Exception):
    """The user asked to stop, or this worker no longer owns the job."""


class FitError(Exception):
    """A fit failed for a reason the user can act on.

    ``category`` is ``data`` (fix a step before this one) or ``model`` (the
    sampler failed); ``step`` is the earlier step to go back to, if any.
    """

    def __init__(self, category: str, title: str, message: str, *, step: str | None = None, target: str | None = None) -> None:
        super().__init__(message)
        self.category = category
        self.title = title
        self.message = message
        self.step = step
        self.target = target


@dataclass(frozen=True)
class FitData:
    """Prepared series: net revenue and spend per effective channel, one value per period."""

    dates: list[str]
    revenue: np.ndarray
    spend: dict[str, np.ndarray]  # channel id -> spend
    step_days: int


@dataclass(frozen=True)
class FitResult:
    """Everything the runner stores after a successful fit."""

    diagnostics: dict[str, Any]
    n_observations: int
    n_parameters: int
    library_versions: dict[str, str] = field(default_factory=dict)
    coefficients: list[dict[str, Any]] = field(default_factory=list)
    roi: list[dict[str, Any]] = field(default_factory=list)
    trace: bytes | None = None
    artifacts: dict[str, bytes] = field(default_factory=dict)  # model_artifacts kind -> JSON bytes


# progress(stage_index, fraction_of_stage 0..1, extra) — raises FitCancelled when the job must stop.
ProgressFn = Callable[[int, float, dict[str, Any]], None]


class ModelEngine(Protocol):
    """A way to fit the configured model."""

    name: str

    def fit(self, config: dict[str, Any], data: FitData, progress: ProgressFn, seed: int | None) -> FitResult: ...


def overall_percent(stage: int, fraction: float) -> float:
    """Overall progress (0..100) when ``fraction`` of stage ``stage`` is done."""
    done = sum(share for _, share in STAGES[:stage])
    return min(100.0, done + STAGES[stage][1] * max(0.0, min(1.0, fraction)))
