"""Engine that fits nothing: walks through the stages and returns synthetic diagnostics.

Used by tests and by ``MMM_ENGINE=fake`` to exercise the queue, worker, progress
and cancel paths without PyMC. It stores no coefficients or ROI, so it can never
feed a report.
"""
from __future__ import annotations

import os
import time
from typing import Any

import numpy as np

from src.pipeline.modeling import diagnostics
from src.pipeline.modeling.engine import STAGES, FitData, FitError, FitResult, ProgressFn

TICKS_PER_STAGE = 4


class FakeEngine:
    """Deterministic stand-in for the sampler.

    ``config["fake"]`` may hold ``tick_seconds`` (delay per tick), ``fail`` (raise a
    data error) or ``unreliable`` (return diagnostics that miss the thresholds).
    """

    name = "fake"

    def fit(self, config: dict[str, Any], data: FitData, progress: ProgressFn, seed: int | None) -> FitResult:
        options = config.get("fake") or {}
        tick = float(options.get("tick_seconds", os.getenv("MMM_FAKE_TICK_SECONDS", 0)))
        rng = np.random.default_rng(seed or 0)
        channels = config.get("channels") or []
        for stage, (_, _) in enumerate(STAGES):
            if options.get("fail") and stage == 1:
                raise FitError("data", "Kênh không có biến động chi tiêu", "Chi tiêu bằng 0 ở mọi kỳ.", step="data_quality", target=(channels[0]["name"] if channels else None))
            for i in range(TICKS_PER_STAGE):
                progress(stage, i / TICKS_PER_STAGE, {})
                if tick:
                    time.sleep(tick)
            progress(stage, 1.0, {"divergences": 0})
        unreliable = bool(options.get("unreliable"))
        params = [
            {
                "name": f"ROI · {c['name']}",
                "rhat": 1.03 if unreliable else 1.0 + rng.random() * 0.005,
                "ess_bulk": 200 if unreliable else int(600 + rng.random() * 1500),
                "ess_tail": 220 if unreliable else int(600 + rng.random() * 1500),
            }
            for c in channels
        ]
        thresholds = config.get("thresholds") or {"rhat_max": 1.01, "ess_min": 400, "divergences_max": 0}
        return FitResult(
            diagnostics=diagnostics.evaluate(params, 7 if unreliable else 0, thresholds),
            n_observations=len(data.dates),
            n_parameters=len(params),
            library_versions={"engine": "fake"},
        )
