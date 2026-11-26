from __future__ import annotations

from datetime import date

import numpy as np
import pytest

from src.pipeline.modeling import design as dz
from src.pipeline.modeling.engine import FitData
from src.services import features_frame as ff
from src.services import features_service as fs
from src.services import model_config
from src.api.errors import ApiError

ONCE = {"type": "once", "start_date": "2025-03-10", "duration_days": 3}


def test_once_rule_is_valid_and_described():
    assert ff.validate_rule(dict(ONCE)) == ONCE
    assert ff.describe_rule(ONCE) == "Một lần: 10/03/2025, kéo dài 3 ngày"


@pytest.mark.parametrize("bad", [
    {"type": "once", "start_date": "10/03/2025", "duration_days": 3},
    {"type": "once", "start_date": "2025-02-30", "duration_days": 1},
    {"type": "once", "start_date": 20250310, "duration_days": 1},
    {"type": "once", "duration_days": 1},
    {"type": "once", "start_date": "2025-03-10", "duration_days": 0},
    {"type": "once", "start_date": "2025-03-10", "duration_days": 31},
    {"type": "once", "start_date": "2025-03-10"},
])
def test_once_rule_rejects_bad_input(bad):
    with pytest.raises(ff.RuleError):
        ff.validate_rule(bad)


def test_once_rule_dates_only_in_the_requested_year():
    assert ff.rule_dates(ONCE, 2025) == ["2025-03-10", "2025-03-11", "2025-03-12"]
    assert ff.rule_dates(ONCE, 2024) == []
    assert ff.rule_dates(ONCE, 2026) == []


def test_once_rule_spanning_new_year_is_split_by_year():
    rule = {"type": "once", "start_date": "2024-12-30", "duration_days": 4}
    assert ff.rule_dates(rule, 2024) == ["2024-12-30", "2024-12-31"]
    assert ff.rule_dates(rule, 2025) == ["2025-01-01", "2025-01-02"]


def test_design_flags_every_day_of_a_once_event():
    n = 60
    dates = [str(np.datetime64("2025-03-01") + np.timedelta64(i, "D")) for i in range(n)]
    data = FitData(dates=dates, revenue=1000 + np.arange(n, dtype=float), spend={"ch1": 10.0 + np.arange(n) % 5}, step_days=1)
    config = {
        "channels": [{"id": "ch1", "name": "Meta", "max_lag": 3, "adstock": "geometric", "saturation": "hill", "roi_prior": {"source": "learned"}}],
        "calendar": [{"name": "Viral", "rule": ONCE}], "events": [], "regime": None,
    }
    d = dz.build_design(config, data)
    col = d.controls[:, d.control_names.index("Sự kiện lịch · Viral")]
    assert col.sum() == 3
    assert [dates[i] for i in np.flatnonzero(col)] == ["2025-03-10", "2025-03-11", "2025-03-12"]


def test_once_preview_uses_the_event_years():
    rule = {"type": "once", "start_date": "2021-12-31", "duration_days": 2}
    assert fs._preview_years(rule) == (2021, 2022)


class _Db:
    def __init__(self, rows):
        self.rows = rows

    def execute(self, sql, params=()):
        return self.rows


def test_old_spike_decisions_are_ignored_by_the_model(monkeypatch):
    rows = [
        {"kind": "spike", "decision": "event", "event_name": "Viral", "day": date(2025, 3, 10), "start_date": None, "reason": None},
        {"kind": "regime", "decision": "regime_shift", "event_name": None, "day": date(2025, 6, 2), "start_date": date(2025, 6, 2), "reason": "Mở cửa hàng"},
    ]
    monkeypatch.setattr(model_config, "get_db", lambda: _Db(rows))
    assert model_config._decisions(1) == {"start_date": "2025-06-02", "reason": "Mở cửa hàng"}


@pytest.mark.parametrize("aid", ["spike-2025-03-10"])
def test_decide_rejects_spikes(aid):
    with pytest.raises(ApiError) as err:
        fs.decide(1, 1, aid, {"decision": "event", "name": "Viral", "event_type": "promo"})
    assert err.value.status_code == 400


def test_complete_does_not_block_on_undecided_spikes(monkeypatch):
    calls = []

    class State:
        def __init__(self, user_id, project_id):
            self.working_id = 7

    class Steps:
        def __init__(self, db):
            pass

        def set_status(self, *a, **k):
            calls.append(a)

    monkeypatch.setattr(fs, "anomalies", lambda *a: pytest.fail("complete must not look at spikes"))
    monkeypatch.setattr(fs, "_State", State)
    monkeypatch.setattr(fs, "ProjectStepRepository", Steps)
    monkeypatch.setattr(fs, "get_db", lambda: None)
    monkeypatch.setattr(fs, "log_activity", lambda *a, **k: None)
    assert fs.complete(1, 1) == {"ok": True}
    assert calls == [(1, "feature_engineering", "done")]
