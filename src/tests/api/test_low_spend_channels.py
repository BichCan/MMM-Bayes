from __future__ import annotations

import pandas as pd
import pytest

from src.pipeline.modeling import design as dz
from src.services import datasets_service as ds


def test_pure_rule_lists_positive_shares_below_the_threshold():
    shares = dz.low_spend_channels({"a": 9990.0, "b": 9.0, "c": 0.0, "d": -5.0, "e": 1.0}, 0.001)
    assert set(shares) == {"b", "e"}
    assert shares["e"] == pytest.approx(1 / 10000)
    assert dz.low_spend_channels({"a": 0.0}, 0.001) == {}


def test_mapping_check_reads_columns_and_keeps_the_mapped_names():
    frame = pd.DataFrame({"fb": [5000.0, 4999.0], "tv": ["1", "x"], "big": [1.0, 2.0]})
    channels = [{"name": "Facebook", "column": "fb"}, {"name": "TV", "column": "tv"}, {"name": "Big", "column": "big"}]
    out = ds.low_spend_channels(frame, channels, 0.001)
    assert [c["name"] for c in out] == ["TV", "Big"]
    assert out[0]["column"] == "tv" and out[0]["share"] == pytest.approx(1 / 10003)


def test_same_threshold_drops_the_channel_in_build_design():
    import numpy as np

    from src.pipeline.modeling.engine import FitData

    n = 40
    data = FitData(dates=[str(np.datetime64("2025-01-01") + np.timedelta64(i, "D")) for i in range(n)],
                   revenue=np.full(n, 100.0), spend={"a": 1000.0 + np.arange(n), "b": np.r_[np.zeros(n - 1), 1.0]}, step_days=1)
    config = {"channels": [{"id": "a", "name": "A"}, {"id": "b", "name": "B"}]}
    kept, dropped = dz.drop_negligible_channels(config, data, 0.001)
    assert dropped == ["B"] and [c["id"] for c in kept["channels"]] == ["a"]


def test_get_dataset_reports_low_spend_only_for_a_saved_mapping(monkeypatch):
    seen = []
    monkeypatch.setattr(ds, "_project_dataset_row", lambda user_id, project_id: {"storage_key": "k"})
    monkeypatch.setattr(ds, "_low_spend_warning", lambda row, named: seen.append(named) or [{"name": "TV", "column": "tv", "share": 0.0004}])
    channels = [{"id": 1, "name": "TV", "column": "tv"}, {"id": 2, "name": "Trống", "column": None}]

    assert ds.mapping_low_spend(1, 1, {"channels": channels}) == []
    assert seen == []

    out = ds.mapping_low_spend(1, 1, {"channels": channels, "saved_at": "2026-11-15T00:00:00"})
    assert out == [{"name": "TV", "column": "tv", "share": 0.0004}]
    assert seen == [[{"name": "TV", "column": "tv"}]]
