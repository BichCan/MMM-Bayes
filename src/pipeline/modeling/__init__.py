"""Model fitting: engines and convergence diagnostics."""
from __future__ import annotations

import os

from src.pipeline.modeling.engine import FitCancelled, FitData, FitError, FitResult, ModelEngine

DEFAULT_ENGINE = "pymc"


class EngineUnavailable(Exception):
    """The configured engine does not exist or cannot be loaded."""


def get_engine(name: str | None = None) -> ModelEngine:
    """Engine named ``name``, or the one in the ``MMM_ENGINE`` environment variable."""
    name = (name or os.getenv("MMM_ENGINE") or DEFAULT_ENGINE).lower()
    if name == "fake":
        from src.pipeline.modeling.fake_engine import FakeEngine

        return FakeEngine()
    if name == "pymc":
        try:
            from src.pipeline.modeling.pymc_engine import PyMCEngine
        except ImportError as exc:
            raise EngineUnavailable(f"Chưa cài được PyMC: {exc}") from exc
        return PyMCEngine()
    raise EngineUnavailable(f"Engine “{name}” không tồn tại. Dùng pymc, hoặc MMM_ENGINE=fake để chạy thử hàng đợi.")


__all__ = ["EngineUnavailable", "FitCancelled", "FitData", "FitError", "FitResult", "ModelEngine", "get_engine"]
