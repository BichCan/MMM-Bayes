from __future__ import annotations
import yaml
import os
from pathlib import Path
from typing import Any, Optional
from dataclasses import dataclass,field

DEFAULT_POLICY = {
    "method": "auto",
    "vif_threshold": 10,
    "correlation_threshold": 0.8,
    "min_data_points_per_column": 30,
    "user_preference": "auto",
}

REQUIRED_TEMPLATE_KEYS = ["mapping", "required"]