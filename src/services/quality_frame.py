from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from src.services.csv_inspect import to_dates

ROW = "__row"
OUTLIER_WINDOW = 14
MIN_LENGTH_DAYS = 365
MIN_USABLE_SPEND_SHARE = 0.01


@dataclass
class Roles:
    date: str
    revenue: str
    discount: str | None = None
    channels: list[tuple[str, str]] = field(default_factory=list)

    @property
    def spend_cols(self) -> list[str]:
        return [c for c, _ in self.channels]

    @property
    def numeric_cols(self) -> list[str]:
        return [self.revenue] + ([self.discount] if self.discount else []) + self.spend_cols

    def label(self, col: str) -> str:
        if col == self.revenue:
            return "Doanh thu"
        if col == self.discount:
            return "Giảm giá"
        return next((n for c, n in self.channels if c == col), col)

    def kind(self, col: str) -> str:
        if col == self.date:
            return "date"
        return "revenue" if col == self.revenue else "spend"


def prepare_original(df: pd.DataFrame, roles: Roles) -> pd.DataFrame:
    out = df.copy()
    out.insert(0, ROW, np.arange(1, len(out) + 1))
    out[roles.date] = to_dates(out[roles.date]).dt.strftime("%Y-%m-%d")
    for col in roles.numeric_cols:
        out[col] = pd.to_numeric(out[col], errors="coerce")
    return out


def clean(v: Any) -> Any:
    if v is None:
        return None
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating, float)):
        return None if math.isnan(v) or math.isinf(v) else float(v)
    return v


def r2(v: float) -> float:
    return round(float(v) + 0.0, 2)


def ordered(df: pd.DataFrame, roles: Roles) -> pd.DataFrame:
    return df.sort_values([roles.date, ROW], kind="stable", na_position="last").reset_index(drop=True)


def dmy(s: str) -> str:
    return f"{s[8:10]}/{s[5:7]}/{s[0:4]}"


def dm(s: str) -> str:
    return f"{s[8:10]}/{s[5:7]}"


def infer_step(df: pd.DataFrame, roles: Roles) -> int:
    days = pd.to_datetime(pd.Series(sorted(set(df[roles.date].dropna()))))
    if len(days) < 2:
        return 1
    return max(int(days.diff().dropna().dt.days.mode().iat[0]), 1)


def period_name(step: int) -> str:
    return "ngày" if step == 1 else "tuần" if step == 7 else f"kỳ {step} ngày"


def longest_range(dates: list[str], step: int = 1) -> str | None:
    if not dates:
        return None
    ts = pd.to_datetime(pd.Series(dates))
    best = cur = (0, 0)
    for i in range(1, len(ts)):
        cur = (cur[0], i) if (ts[i] - ts[i - 1]).days == step else (i, i)
        if cur[1] - cur[0] > best[1] - best[0]:
            best = cur
    a, b = dates[best[0]], dates[best[1]]
    return dmy(a) if a == b else f"{dm(a)}–{dmy(b)}"


def missing_dates(df: pd.DataFrame, roles: Roles) -> list[str]:
    days = sorted(set(df[roles.date].dropna()))
    if len(days) < 2:
        return []
    full = pd.date_range(days[0], days[-1], freq=f"{infer_step(df, roles)}D").strftime("%Y-%m-%d")
    have = set(days)
    return [d for d in full if d not in have]


def structural_issues(df: pd.DataFrame, roles: Roles) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    dated = df.dropna(subset=[roles.date])
    for date, ids in dated.groupby(roles.date)[ROW].apply(list).sort_index().items():
        if len(ids) > 1:
            issues.append({"kind": "duplicate", "date": date, "count": len(ids), "row_ids": [int(i) for i in ids]})
    for _, row in ordered(df, roles).iterrows():
        for col in roles.spend_cols + ([roles.discount] if roles.discount else []):
            v = row[col]
            if pd.notna(v) and v < 0:
                issues.append({"kind": "negative", "col": col, "date": clean(row[roles.date]), "row_id": int(row[ROW]), "value": clean(v), "label": roles.label(col)})
    return issues


def missing_summary(df: pd.DataFrame, roles: Roles, handled_cols: set[str]) -> list[dict[str, Any]]:
    total = int(df[roles.date].nunique())
    step = infer_step(df, roles)
    rows = []
    view = ordered(df, roles)
    for col in roles.numeric_cols:
        miss = view[view[col].isna()]
        if miss.empty:
            continue
        is_revenue = col == roles.revenue
        rows.append(
            {
                "key": col,
                "col": col,
                "label": roles.label(col),
                "kind": "revenue" if is_revenue else "spend",
                "count": int(len(miss)),
                "ratio": len(miss) / max(total, 1),
                "longest": longest_range([d for d in miss[roles.date] if isinstance(d, str)], step),
                "suggestion": "interpolate" if is_revenue else "fill_zero",
                "hint": None if is_revenue else ("giảm giá trống thường là không giảm" if col == roles.discount else "kênh có thể chưa chạy"),
                "handled": col in handled_cols,
            }
        )
    md = missing_dates(df, roles)
    if md:
        rows.append(
            {
                "key": "__dates__", "col": None, "label": f"{period_name(step).capitalize()} bị thiếu", "kind": "dates", "count": len(md),
                "ratio": len(md) / (total + len(md)), "longest": longest_range(md, step),
                "suggestion": "fill_missing_dates", "hint": "chi tiêu điền 0", "handled": False,
            }
        )
    return sorted(rows, key=lambda r: -r["count"])


def net_revenue(df: pd.DataFrame, roles: Roles) -> pd.Series:
    if roles.discount:
        return df[roles.revenue] - df[roles.discount].fillna(0)
    return df[roles.revenue]


def revenue_readiness(df: pd.DataFrame, roles: Roles) -> tuple[str | None, list[str]]:
    net = pd.DataFrame({"date": df[roles.date], "revenue": net_revenue(df, roles)}).dropna(subset=["date"])
    by_period = net.groupby("date")["revenue"].sum(min_count=1)
    if not (by_period > 0).any():
        return "Cột doanh thu không có giá trị dương nào, nên không thể huấn luyện mô hình.", []
    missing = int(by_period.isna().sum())
    if missing:
        return f"Còn {missing} kỳ chưa có doanh thu. Hãy điền hoặc loại bỏ các kỳ này trước khi sang bước sau, vì mô hình không huấn luyện được khi doanh thu còn thiếu.", []
    return None, []


def incomplete_reason(df: pd.DataFrame, roles: Roles) -> str | None:
    parts = []
    cells = {roles.label(c): int(df[c].isna().sum()) for c in roles.numeric_cols}
    cells = {name: n for name, n in cells.items() if n}
    if cells:
        parts.append(f"{sum(cells.values())} ô trống ({', '.join(f'{k}: {v}' for k, v in cells.items())})")
    md = missing_dates(df, roles)
    if md:
        parts.append(f"{len(md)} {period_name(infer_step(df, roles))} bị thiếu")
    if not parts:
        return None
    return "Còn dữ liệu chưa điền: " + "; ".join(parts) + ". Hãy điền hoặc xóa các dòng này ở mục “Giá trị thiếu” trước khi sang bước sau."


def usable_channels(df: pd.DataFrame, roles: Roles) -> list[str]:
    totals = {c: float(df[c].clip(lower=0).sum()) for c in roles.spend_cols}
    grand = sum(totals.values())
    if grand <= 0:
        return []
    return [c for c, v in totals.items() if v / grand > MIN_USABLE_SPEND_SHARE]


def reliability(df: pd.DataFrame, roles: Roles) -> list[dict[str, Any]]:
    days = int(df[roles.date].nunique())
    md = missing_dates(df, roles)
    step = infer_step(df, roles)
    unit = period_name(step)
    span = (pd.Timestamp(df[roles.date].max()) - pd.Timestamp(df[roles.date].min())).days + 1 if days else 0
    total = span
    usable = usable_channels(df, roles)
    view = ordered(df, roles)
    non_pos = view[net_revenue(view, roles) <= 0]
    note = (
        "Doanh thu thực thu = doanh thu gộp − giảm giá"
        if roles.discount
        else "Chưa ánh xạ cột giảm giá nên mọi ngày doanh thu ≤ 0 đều bị cảnh báo"
    )
    return [
        {"id": "length", "label": "Độ dài chuỗi", "status": "ok" if total >= MIN_LENGTH_DAYS else "warn", "value": f"{total} ngày", "note": f"Khuyến nghị ≥ {MIN_LENGTH_DAYS} ngày"},
        {
            "id": "channels", "label": "Kênh dùng được", "status": "ok" if usable else "warn",
            "value": f"{len(usable)} / {len(roles.spend_cols)} kênh",
            "note": f"Kênh chiếm > {MIN_USABLE_SPEND_SHARE:.0%} tổng chi; cần ≥ 1 kênh",
        },
        {
            "id": "continuity", "label": "Liên tục theo ngày", "status": "warn" if md else "ok",
            "value": f"Thiếu {len(md)} {unit}" if md else f"Đủ {unit}",
            "note": f"{longest_range(md, step)}, xem Giá trị thiếu" if md else f"Không có {unit} nào bị thiếu",
        },
        {
            "id": "revenue", "label": "Doanh thu ≤ 0", "status": "warn" if len(non_pos) else "ok",
            "value": f"{len(non_pos)} ngày, {len(non_pos) / max(days, 1) * 100:.1f}%".replace(".", ",") if len(non_pos) else "Không có",
            "note": note,
            "fix": {"focus": int(non_pos[ROW].iloc[0]), "label": f"Sửa {len(non_pos)} ngày trong bảng →"} if len(non_pos) else None,
        },
    ]


def _outlier_item(roles: Roles, col: str, row_id: Any, date: Any, value: float, typical: Any, ratio: Any, hint: str) -> dict[str, Any]:
    return {"row_id": int(row_id), "date": clean(date), "col": col, "label": roles.label(col), "value": clean(value),
            "typical": typical, "ratio": ratio, "hint": hint}


def _mad(window: np.ndarray) -> float:
    w = window[~np.isnan(window)]
    return float(np.median(np.abs(w - np.median(w))))


def outliers(df: pd.DataFrame, roles: Roles, method: str = "iqr", k: float = 3.0) -> list[dict[str, Any]]:
    view = ordered(df, roles)
    row_ids = view[ROW].to_numpy()
    dates = view[roles.date].to_numpy()
    span = 2 * OUTLIER_WINDOW + 1
    out: list[dict[str, Any]] = []
    for col in roles.numeric_cols:
        series = view[col].astype(float).reset_index(drop=True)
        values = series.to_numpy()
        if col == roles.revenue:
            typical = series.where(series > 0).rolling(span, center=True, min_periods=1).median().to_numpy()
            for i in np.flatnonzero(values < 0):
                t = typical[i]
                out.append(_outlier_item(roles, col, row_ids[i], dates[i], values[i], None if np.isnan(t) else clean(t), None,
                                         "Hoàn hàng lớn? Thay bằng trung vị hoặc giữ"))
            continue
        if col == roles.discount:
            continue
        window = series.where(series >= 0).rolling(span, center=True, min_periods=10)
        med = window.median().to_numpy()
        if method == "mad":
            mad = window.apply(_mad, raw=True).to_numpy() * 1.4826
            mad = np.where(mad == 0, 1e-9, mad)
            with np.errstate(invalid="ignore"):
                bad = np.abs(values - med) / mad > k
        else:
            q1 = window.quantile(0.25).to_numpy()
            q3 = window.quantile(0.75).to_numpy()
            with np.errstate(invalid="ignore"):
                bad = (values > q3 + k * (q3 - q1)) & (values > med * 1.5)
        with np.errstate(invalid="ignore"):
            bad &= ~np.isnan(med) & (values >= 0)
        for i in np.flatnonzero(bad):
            v, m = float(values[i]), float(med[i])
            ratio = v / m if m > 0 else None
            out.append(_outlier_item(roles, col, row_ids[i], dates[i], v, m, ratio,
                                     "Nhiều khả năng lỗi nhập (thừa số 0)" if ratio and ratio >= 20 else "Kiểm tra lại nguồn"))
    return out


def issue_row_ids(df: pd.DataFrame, roles: Roles, kept: set[str]) -> dict[str, set[int]]:
    ids: dict[str, set[int]] = {"structural": set(), "missing": set(), "outlier": set()}
    for i in structural_issues(df, roles):
        ids["structural"].update(i.get("row_ids") or [i["row_id"]])
    miss = df[df[roles.numeric_cols].isna().any(axis=1)]
    ids["missing"].update(int(x) for x in miss[ROW])
    for o in outliers(df, roles):
        if f"{o['row_id']}:{o['col']}" not in kept:
            ids["outlier"].add(o["row_id"])
    ids["outlier"].update(int(x) for x in df[net_revenue(df, roles) <= 0][ROW])
    return ids


def col_stats(df: pd.DataFrame, col: str) -> dict[str, float]:
    s = df[col].dropna()
    return {"mean": float(s.mean()) if len(s) else 0.0, "median": float(s.median()) if len(s) else 0.0}


class PlanError(ValueError):
    pass


def _interpolate(view: pd.DataFrame, col: str) -> list[dict[str, Any]]:
    s = view[col].astype(float)
    filled = s.interpolate(method="linear", limit_direction="both")
    return [
        {"row_id": int(view[ROW].iat[i]), "col": col, "before": None, "after": r2(filled.iat[i])}
        for i in range(len(view)) if np.isnan(s.iat[i]) and not np.isnan(filled.iat[i])
    ]


def plan_action(df: pd.DataFrame, roles: Roles, body: dict[str, Any], next_row_id: int | None = None) -> dict[str, Any]:
    view = ordered(df, roles)
    patch: dict[str, Any] = {"cells": [], "deleted": [], "inserted": []}
    kind = body.get("type")
    columns = [c for c in (body.get("columns") or [])]
    for c in columns:
        if c not in roles.numeric_cols:
            raise PlanError(f"Cột “{c}” không nằm trong các cột đã ánh xạ.")
    cells = body.get("cells") or []
    value_of = lambda row_id, col: clean(df.loc[df[ROW] == row_id, col].iloc[0]) if (df[ROW] == row_id).any() else None  # noqa: E731
    lab = lambda cols: ", ".join(roles.label(c) for c in cols)  # noqa: E731

    if kind in ("fill_zero", "fill_mean", "fill_median", "interpolate"):
        for col in columns:
            if kind == "interpolate":
                patch["cells"] += _interpolate(view, col)
                continue
            st = col_stats(df, col)
            val = 0.0 if kind == "fill_zero" else r2(st["mean"] if kind == "fill_mean" else st["median"])
            patch["cells"] += [{"row_id": int(r), "col": col, "before": None, "after": val} for r in view.loc[view[col].isna(), ROW]]
        how = {"fill_zero": "Điền 0", "fill_mean": "Điền trung bình", "fill_median": "Điền trung vị", "interpolate": "Nội suy tuyến tính"}[kind]
        summary = f"{how} cho {len(patch['cells'])} ô trong {lab(columns)}"
    elif kind == "keep":
        summary = f"Giữ nguyên {len(cells)} giá trị ngoại lai" if cells else f"Giữ trống {lab(columns)}"
    elif kind == "delete_rows":
        ids = set(int(i) for i in (body.get("row_ids") or []))
        for col in columns:
            ids.update(int(r) for r in view.loc[view[col].isna(), ROW])
        ids.update(int(c["row_id"]) for c in cells)
        patch["deleted"] = sorted(i for i in ids if (df[ROW] == i).any())
        summary = f"Xóa {len(patch['deleted'])} dòng"
    elif kind in ("merge_duplicates", "keep_first"):
        dates = body.get("dates") or []
        for date in dates:
            group = view[view[roles.date] == date]
            if len(group) < 2:
                continue
            first = group.iloc[0]
            if kind == "merge_duplicates":
                for col in roles.numeric_cols:
                    total = group[col].fillna(0).sum() if group[col].notna().any() else np.nan
                    if not (pd.isna(total) and pd.isna(first[col])) and total != first[col]:
                        patch["cells"].append({"row_id": int(first[ROW]), "col": col, "before": clean(first[col]), "after": None if pd.isna(total) else r2(total)})
            patch["deleted"] += [int(x) for x in group[ROW].iloc[1:]]
        summary = f"{'Cộng gộp' if kind == 'merge_duplicates' else 'Xóa, giữ dòng đầu'} cho {len(dates)} ngày trùng ({len(patch['deleted'])} dòng bị loại)"
    elif kind == "set_value":
        try:
            val = float(body.get("value"))
        except (TypeError, ValueError):
            raise PlanError("Giá trị cần đặt phải là số.") from None
        for c in cells:
            _check_cell(roles, c)
            patch["cells"].append({"row_id": int(c["row_id"]), "col": c["col"], "before": value_of(int(c["row_id"]), c["col"]), "after": val})
        summary = f"Đặt {len(patch['cells'])} ô về {body.get('value')}"
    elif kind in ("replace_median", "clip"):
        for c in cells:
            _check_cell(roles, c)
            o = next((x for x in (body.get("outliers") or []) if x.get("row_id") == c["row_id"] and x.get("col") == c["col"]), None)
            if o is None or o.get("typical") is None:
                continue
            target = o["typical"] if kind == "replace_median" else o["typical"] * float(body.get("clip_factor") or 3)
            patch["cells"].append({"row_id": int(c["row_id"]), "col": c["col"], "before": value_of(int(c["row_id"]), c["col"]), "after": r2(target)})
        summary = f"{'Thay bằng trung vị' if kind == 'replace_median' else 'Cắt về ngưỡng'} cho {len(patch['cells'])} giá trị"
    elif kind == "fill_missing_dates":
        next_id = next_row_id if next_row_id is not None else int(df[ROW].max()) + 1
        known = view.dropna(subset=[roles.date])
        for date in missing_dates(df, roles):
            before = known[known[roles.date] < date].tail(1)
            after = known[known[roles.date] > date].head(1)
            row: dict[str, Any] = {ROW: next_id, roles.date: date}
            next_id += 1
            for col in roles.numeric_cols:
                if col == roles.revenue and len(before) and len(after) and pd.notna(before[col].iat[0]) and pd.notna(after[col].iat[0]):
                    d0, d1, d = (pd.Timestamp(x) for x in (before[roles.date].iat[0], after[roles.date].iat[0], date))
                    frac = (d - d0).days / (d1 - d0).days
                    row[col] = r2(before[col].iat[0] + (after[col].iat[0] - before[col].iat[0]) * frac)
                elif col == roles.revenue:
                    row[col] = clean(before[col].iat[0]) if len(before) else 0.0
                else:
                    row[col] = 0.0
            patch["inserted"].append(row)
        summary = f"Thêm {len(patch['inserted'])} {period_name(infer_step(df, roles))} bị thiếu (nội suy doanh thu, điền 0 chi tiêu)"
    else:
        raise PlanError(f"Thao tác không hỗ trợ: {kind}")

    touched = {c["row_id"] for c in patch["cells"]} | set(patch["deleted"])
    return {
        "patch": patch,
        "summary": summary,
        "affected_cells": len(patch["cells"]),
        "affected_rows": len(touched) + len(patch["inserted"]),
    }


def _check_cell(roles: Roles, c: dict[str, Any]) -> None:
    if c.get("col") not in roles.numeric_cols:
        raise PlanError(f"Cột “{c.get('col')}” không nằm trong các cột đã ánh xạ.")


def apply_patch(df: pd.DataFrame, patch: dict[str, Any]) -> pd.DataFrame:
    out = df.copy().reset_index(drop=True)
    pos = {int(r): i for i, r in enumerate(out[ROW])}
    for c in patch.get("cells", []):
        i = pos.get(int(c["row_id"]))
        if i is not None:
            out.at[i, c["col"]] = np.nan if c["after"] is None else c["after"]
    if patch.get("deleted"):
        out = out[~out[ROW].isin(patch["deleted"])]
    if patch.get("inserted"):
        add = pd.DataFrame(patch["inserted"])
        out = pd.concat([out, add], ignore_index=True)
    return out.reset_index(drop=True)


def parse_cell_value(raw: Any) -> float | None:
    if raw is None or raw == "":
        return None
    try:
        return float(str(raw).replace(",", "."))
    except ValueError:
        raise PlanError(f"Giá trị “{raw}” không phải số.") from None
