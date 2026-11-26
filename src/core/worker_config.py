from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

DEFAULT_PATH = Path(__file__).resolve().parents[2] / "configs" / "worker.yaml"


@dataclass(frozen=True)
class WorkerConfig:
    heartbeat_interval_seconds: int
    stale_after_seconds: int


def load_worker_config(path: Path = DEFAULT_PATH) -> WorkerConfig:
    with path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    try:
        cfg = WorkerConfig(
            heartbeat_interval_seconds=int(data["heartbeat_interval_seconds"]),
            stale_after_seconds=int(data["stale_after_seconds"]),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"Invalid worker config {path}: {exc}") from exc
    if cfg.heartbeat_interval_seconds <= 0 or cfg.stale_after_seconds <= 0:
        raise ValueError("Worker timings must be positive")
    if cfg.stale_after_seconds <= cfg.heartbeat_interval_seconds:
        raise ValueError("stale_after_seconds must be larger than heartbeat_interval_seconds")
    return cfg
