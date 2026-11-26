from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.services import quality_frame as q

ROLES = q.Roles("date", "rev", None, [("meta", "Meta"), ("tv", "TV")])


def make(days=60, step=1, **over) -> pd.DataFrame:
    dates = pd.date_range("2025-01-01", periods=days, freq=f"{step}D").strftime("%d-%m-%Y")
    rng = np.random.default_rng(1)
    df = pd.DataFrame({"date": dates, "rev": 1000 + rng.normal(0, 20, days), "meta": 100 + rng.normal(0, 5, days), "tv": 50 + rng.normal(0, 3, days)})
    for k, v in over.items():
        for i, x in v.items():
            df.loc[i, k] = x
    return q.prepare_original(df, ROLES)


def test_prepare_assigns_stable_ids_and_iso_dates():
    df = make(5)
    assert df[q.ROW].tolist() == [1, 2, 3, 4, 5]
    assert df["date"].iloc[0] == "2025-01-01"


def test_structural_duplicate_and_negative():
    df = make(30, meta={3: -1})
    dup = pd.concat([df, df.iloc[[5]].assign(**{q.ROW: 99})], ignore_index=True)
    kinds = {(i["kind"], i.get("col")) for i in q.structural_issues(dup, ROLES)}
    assert kinds == {("duplicate", None), ("negative", "meta")}


def test_revenue_readiness_blocks_without_positive_revenue_and_on_gaps():
    assert q.revenue_readiness(make(30), ROLES) == (None, [])
    blocking, warnings = q.revenue_readiness(make(30, rev={3: np.nan, 7: np.nan}), ROLES)
    assert blocking and "2 kỳ" in blocking and warnings == []
    empty = make(30)
    empty["rev"] = 0.0
    blocking, warnings = q.revenue_readiness(empty, ROLES)
    assert blocking and "dương" in blocking and warnings == []
    empty["rev"] = np.nan
    assert q.revenue_readiness(empty, ROLES)[0]


def test_missing_dates_follow_the_data_granularity():
    weekly = make(20, step=7)
    assert q.infer_step(weekly, ROLES) == 7 and q.missing_dates(weekly, ROLES) == []
    gap = weekly.drop(index=[5, 6])
    assert len(q.missing_dates(gap, ROLES)) == 2
    daily = make(30).drop(index=[10])
    assert q.infer_step(daily, ROLES) == 1 and q.missing_dates(daily, ROLES) == ["2025-01-11"]


def test_net_revenue_uses_discount_only_when_mapped():
    df = make(10)
    with_discount = q.Roles("date", "rev", "disc", [("meta", "Meta")])
    df["disc"] = df["rev"] + 1
    assert (q.net_revenue(df, with_discount) < 0).all()
    assert (q.net_revenue(df, ROLES) > 0).all()


def test_outlier_detects_typo_and_negative_revenue():
    df = make(60, meta={20: 5000}, rev={30: -50})
    found = {(o["row_id"], o["col"]) for o in q.outliers(df, ROLES)}
    assert (21, "meta") in found and (31, "rev") in found


def test_fill_and_apply_do_not_touch_original():
    df = make(30, tv={4: np.nan, 5: np.nan})
    plan = q.plan_action(df, ROLES, {"type": "fill_zero", "columns": ["tv"]})
    assert plan["affected_cells"] == 2
    out = q.apply_patch(df, plan["patch"])
    assert out["tv"].isna().sum() == 0 and df["tv"].isna().sum() == 2


def test_interpolate_and_median_fill():
    df = make(10, rev={3: np.nan})
    pl = q.plan_action(df, ROLES, {"type": "interpolate", "columns": ["rev"]})
    assert pl["patch"]["cells"][0]["after"] == pytest.approx((df["rev"].iat[2] + df["rev"].iat[4]) / 2, abs=0.01)
    pl = q.plan_action(df, ROLES, {"type": "fill_median", "columns": ["rev"]})
    assert pl["patch"]["cells"][0]["after"] == pytest.approx(df["rev"].median(), abs=0.01)


def test_merge_duplicates_sums_and_removes_extra_row():
    df = make(10)
    dup = pd.concat([df, df.iloc[[2]].assign(**{q.ROW: 50, "meta": 10.0})], ignore_index=True)
    date = dup["date"].iat[2]
    pl = q.plan_action(dup, ROLES, {"type": "merge_duplicates", "dates": [date]})
    out = q.apply_patch(dup, pl["patch"])
    assert len(out) == 10 and out.loc[out[q.ROW] == 3, "meta"].iat[0] == pytest.approx(dup["meta"].iat[2] + 10.0, abs=0.01)


def test_fill_missing_dates_inserts_with_unreused_ids():
    df = make(30).drop(index=[10, 11])
    pl = q.plan_action(df, ROLES, {"type": "fill_missing_dates"}, next_row_id=500)
    assert [r[q.ROW] for r in pl["patch"]["inserted"]] == [500, 501]
    out = q.apply_patch(df, pl["patch"])
    assert len(out) == 30 and q.missing_dates(out, ROLES) == []
    assert all(r["tv"] == 0.0 for r in pl["patch"]["inserted"])


def test_replay_skips_cells_of_missing_rows():
    df = make(10)
    out = q.apply_patch(df, {"cells": [{"row_id": 999, "col": "meta", "before": None, "after": 1.0}], "deleted": [], "inserted": []})
    assert len(out) == 10


def test_invalid_requests_raise_plan_error():
    df = make(10)
    for body in ({"type": "nope"}, {"type": "fill_zero", "columns": ["other"]}, {"type": "set_value", "value": "x", "cells": []}):
        with pytest.raises(q.PlanError):
            q.plan_action(df, ROLES, body)
    with pytest.raises(q.PlanError):
        q.parse_cell_value("abc")
    assert q.parse_cell_value("1,5") == 1.5 and q.parse_cell_value("") is None


def test_incomplete_reason_blocks_on_any_gap():
    assert q.incomplete_reason(make(30), ROLES) is None
    reason = q.incomplete_reason(make(30, rev={3: np.nan, 7: np.nan}), ROLES)
    assert reason and "2 ô trống" in reason


def _outliers_reference(df, roles, method="iqr", k=3.0):
    W = q.OUTLIER_WINDOW
    view = q.ordered(df, roles)
    out = []
    for col in roles.numeric_cols:
        values = view[col].to_numpy(dtype=float)
        for i, v in enumerate(values):
            if np.isnan(v):
                continue
            row_id, date = int(view[q.ROW].iat[i]), q.clean(view[roles.date].iat[i])
            if col == roles.revenue:
                if v < 0:
                    pos = values[max(0, i - W): i + W + 1]
                    pos = pos[~np.isnan(pos) & (pos > 0)]
                    out.append({"row_id": row_id, "date": date, "col": col, "label": roles.label(col), "value": q.clean(v),
                                "typical": q.clean(np.median(pos)) if len(pos) else None, "ratio": None,
                                "hint": "Hoàn hàng lớn? Thay bằng trung vị hoặc giữ"})
                continue
            if col == roles.discount:
                continue
            win = values[max(0, i - W): i + W + 1]
            win = win[~np.isnan(win) & (win >= 0)]
            if len(win) < 10:
                continue
            med = float(np.median(win))
            if method == "mad":
                mad = float(np.median(np.abs(win - med))) * 1.4826 or 1e-9
                bad = abs(v - med) / mad > k
            else:
                q1, q3 = np.percentile(win, [25, 75])
                bad = v > q3 + k * (q3 - q1) and v > med * 1.5
            if bad and v >= 0:
                ratio = v / med if med > 0 else None
                out.append({"row_id": row_id, "date": date, "col": col, "label": roles.label(col), "value": q.clean(v), "typical": med, "ratio": ratio,
                            "hint": "Nhiều khả năng lỗi nhập (thừa số 0)" if ratio and ratio >= 20 else "Kiểm tra lại nguồn"})
    return out


@pytest.mark.parametrize("seed", [0, 1, 2])
@pytest.mark.parametrize("method,k", [("iqr", 3.0), ("iqr", 1.5), ("mad", 3.0)])
def test_vectorized_outliers_match_the_cell_by_cell_version(seed, method, k):
    rng = np.random.default_rng(seed)
    n = 200
    df = make(n)
    df["meta"] = np.where(rng.random(n) < 0.05, rng.normal(100, 5, n) * 15, df["meta"])
    df["tv"] = np.where(rng.random(n) < 0.03, 0.0, df["tv"])
    df.loc[rng.choice(n, 12, replace=False), "meta"] = np.nan
    df.loc[rng.choice(n, 4, replace=False), "tv"] = -3.0
    df.loc[rng.choice(n, 3, replace=False), "rev"] = -50.0
    df.loc[rng.choice(n, 2, replace=False), "rev"] = np.nan
    got = q.outliers(df, ROLES, method, k)
    want = _outliers_reference(df, ROLES, method, k)
    assert [(o["row_id"], o["col"]) for o in got] == [(o["row_id"], o["col"]) for o in want]
    assert len(want) > 0
    for g, w in zip(got, want):
        assert g == pytest.approx(w)


def test_usable_channels_need_more_than_one_percent_of_total_spend():
    df = make(days=10)
    df["meta"], df["tv"] = 100.0, 0.5
    assert q.usable_channels(df, ROLES) == ["meta"]
    channels = next(r for r in q.reliability(df, ROLES) if r["id"] == "channels")
    assert channels["status"] == "ok" and channels["value"] == "1 / 2 kênh"


def test_no_usable_channel_and_short_series_warn():
    df = make(days=10)
    df["meta"], df["tv"] = 0.0, 0.0
    items = {r["id"]: r for r in q.reliability(df, ROLES)}
    assert items["channels"]["status"] == "warn"
    assert items["length"]["status"] == "warn" and "365" in items["length"]["note"]
