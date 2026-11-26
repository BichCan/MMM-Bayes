"""Script chia dữ liệu theo cơ chế anchored per-timeseries cho Bayesian Hierarchical MMM."""

from __future__ import annotations

import sys
from pathlib import Path
import pandas as pd


def anchored_per_timeseries_split(
    df: pd.DataFrame,
    timeseries_col: str = "MMM_TIMESERIES_ID",
    date_col: str = "DATE_DAY",
    test_days: int = 180,
    val_days: int = 90,
    min_train_rows: int = 100,
    min_val_rows: int = 20,
    min_test_rows: int = 20,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Split mỗi timeseries theo cơ chế neo thời gian (anchored split).

    Với mỗi timeseries:
      - Test  = N ngày cuối của chuỗi
      - Val   = M ngày liền trước test
      - Train = phần còn lại

    Timeseries không đủ dữ liệu theo ngưỡng tối thiểu sẽ bị loại bỏ.

    Args:
        df: DataFrame raw đầu vào.
        timeseries_col: Cột định danh timeseries.
        date_col: Cột date (chuỗi hoặc datetime).
        test_days: Số ngày cho tập test (mặc định 180).
        val_days: Số ngày cho tập validation (mặc định 90).
        min_train_rows: Số dòng tối thiểu cho train (mặc định 100).
        min_val_rows: Số dòng tối thiểu cho val (mặc định 20).
        min_test_rows: Số dòng tối thiểu cho test (mặc định 20).

    Returns:
        (train_df, val_df, test_df)

    Raises:
        ValueError: Nếu df rỗng, thiếu cột, hoặc tham số không hợp lệ.
    """
    # ── Bước 1: Validate input ──────────────────────────────────────────────
    if df is None or df.empty:
        raise ValueError("DataFrame đầu vào rỗng (empty DataFrame).")
    if timeseries_col not in df.columns:
        raise ValueError(f"Không tìm thấy cột timeseries '{timeseries_col}' trong DataFrame.")
    if date_col not in df.columns:
        raise ValueError(f"Không tìm thấy cột ngày '{date_col}' trong DataFrame.")
    if test_days <= 0 or val_days <= 0:
        raise ValueError("test_days và val_days phải là số nguyên dương > 0.")
    if min_train_rows < 0 or min_val_rows < 0 or min_test_rows < 0:
        raise ValueError("Các ngưỡng dòng tối thiểu không được âm.")

    # ── Bước 2: Parse date & dọn dẹp NaT ─────────────────────────────────────
    work_df = df.copy()
    work_df[date_col] = pd.to_datetime(work_df[date_col], errors="coerce")
    nat_count = work_df[date_col].isna().sum()
    if nat_count > 0:
        print(f"⚠️  Cảnh báo: Đã loại bỏ {nat_count:,} dòng có ngày bị lỗi (NaT).")
        work_df = work_df.dropna(subset=[date_col])

    if work_df.empty:
        raise ValueError("Không còn dữ liệu hợp lệ sau khi loại bỏ NaT.")

    # ── Bước 3: Split từng timeseries ────────────────────────────────────────
    train_parts: list[pd.DataFrame] = []
    val_parts: list[pd.DataFrame] = []
    test_parts: list[pd.DataFrame] = []

    stats_list: list[dict] = []
    skipped_list: list[dict] = []

    # Nhóm theo timeseries_col
    for ts_id, group in work_df.groupby(timeseries_col, sort=False):
        group_sorted = group.sort_values(by=date_col)
        date_max = group_sorted[date_col].max()

        test_start = date_max - pd.Timedelta(days=test_days)
        val_start = test_start - pd.Timedelta(days=val_days)

        test_df_part = group_sorted[group_sorted[date_col] >= test_start]
        val_df_part = group_sorted[
            (group_sorted[date_col] >= val_start) & (group_sorted[date_col] < test_start)
        ]
        train_df_part = group_sorted[group_sorted[date_col] < val_start]

        n_train = len(train_df_part)
        n_val = len(val_df_part)
        n_test = len(test_df_part)

        # Kiểm tra điều kiện ngưỡng dòng tối thiểu
        reasons = []
        if n_train < min_train_rows:
            reasons.append(f"train={n_train} < {min_train_rows}")
        if n_val < min_val_rows:
            reasons.append(f"val={n_val} < {min_val_rows}")
        if n_test < min_test_rows:
            reasons.append(f"test={n_test} < {min_test_rows}")

        if reasons:
            skipped_list.append({
                "ts_id": ts_id,
                "train": n_train,
                "val": n_val,
                "test": n_test,
                "reason": ", ".join(reasons),
            })
            continue

        train_parts.append(train_df_part)
        val_parts.append(val_df_part)
        test_parts.append(test_df_part)
        stats_list.append({"ts_id": ts_id, "train": n_train, "val": n_val, "test": n_test})

    # Lưu lại thông tin thống kê vào attribute nội bộ phục vụ CLI/logging nếu cần
    anchored_per_timeseries_split.last_stats = stats_list
    anchored_per_timeseries_split.last_skipped = skipped_list

    # ── Bước 4: Gộp các tập dữ liệu ─────────────────────────────────────────
    train_df = pd.concat(train_parts, ignore_index=True) if train_parts else pd.DataFrame(columns=df.columns)
    val_df = pd.concat(val_parts, ignore_index=True) if val_parts else pd.DataFrame(columns=df.columns)
    test_df = pd.concat(test_parts, ignore_index=True) if test_parts else pd.DataFrame(columns=df.columns)

    return train_df, val_df, test_df


def _pick_column(df: pd.DataFrame, candidates: tuple[str, ...]) -> str:
    """Tên cột đầu tiên trong ``candidates`` có mặt trong df (không phân biệt hoa/thường)."""
    by_lower = {c.lower(): c for c in df.columns}
    for name in candidates:
        if name.lower() in by_lower:
            return by_lower[name.lower()]
    raise ValueError(f"Không tìm thấy cột nào trong {candidates}. Cột hiện có: {list(df.columns)[:10]}...")


def read_input(path: Path) -> pd.DataFrame:
    """Đọc một file CSV, hoặc gộp mọi file *.csv trong một thư mục (mỗi file là một timeseries)."""
    if path.is_dir():
        files = sorted(path.glob("*.csv"))
        if not files:
            raise ValueError(f"Thư mục '{path}' không có file .csv nào.")
        print(f"   → Gộp {len(files)} file trong thư mục")
        return pd.concat((pd.read_csv(f) for f in files), ignore_index=True)
    return pd.read_csv(path)


def main():
    """Hàm chạy từ giao diện dòng lệnh (CLI)."""
    if len(sys.argv) < 2:
        print("Sử dụng: python scripts/split_data_anchored.py <input.csv | thư_mục_csv> [output_dir]")
        sys.exit(1)

    input_file = Path(sys.argv[1])
    output_dir = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("data/splits")

    if not input_file.exists():
        print(f"❌ Lỗi: '{input_file}' không tồn tại.")
        sys.exit(1)

    print(f"📖 Đọc: {input_file}")
    df = read_input(input_file)
    n_rows, n_cols = df.shape
    ts_col = _pick_column(df, ("MMM_TIMESERIES_ID", "timeseries_id"))
    date_col = _pick_column(df, ("DATE_DAY", "date"))
    n_ts = df[ts_col].nunique()

    print(f"   → {n_rows:,} rows, {n_cols} cols")
    print(f"   → {n_ts} timeseries")
    print("\n🔄 Đang chia theo anchored per-timeseries...")

    train_df, val_df, test_df = anchored_per_timeseries_split(
        df,
        timeseries_col=ts_col,
        date_col=date_col,
        test_days=180,
        val_days=90,
    )

    total_valid_rows = len(train_df) + len(val_df) + len(test_df)
    stats_list = getattr(anchored_per_timeseries_split, "last_stats", [])
    skipped_list = getattr(anchored_per_timeseries_split, "last_skipped", [])

    print("\n✅ Đã split:")
    pct_train = (len(train_df) / total_valid_rows * 100.0) if total_valid_rows else 0
    pct_val = (len(val_df) / total_valid_rows * 100.0) if total_valid_rows else 0
    pct_test = (len(test_df) / total_valid_rows * 100.0) if total_valid_rows else 0

    print(f"   Train:  {len(train_df):,} rows ({pct_train:.1f}%)")
    print(f"   Val:    {len(val_df):,} rows ({pct_val:.1f}%)")
    print(f"   Test:   {len(test_df):,} rows ({pct_test:.1f}%)")
    print()
    print(f"   Tổng số timeseries: {n_ts}")
    print(f"   Timeseries được split: {len(stats_list)}/{n_ts}")
    print(f"   Timeseries bị loại bỏ: {len(skipped_list)}/{n_ts} (< ngưỡng dữ liệu)")

    if stats_list:
        print("\n📊 Sample per-timeseries stats (5 đầu tiên):")
        for item in stats_list[:5]:
            print(f"   TS {item['ts_id']}: train={item['train']}, val={item['val']}, test={item['test']}")

    if skipped_list:
        print("\n⚠️  Timeseries bị loại bỏ:")
        for item in skipped_list:
            print(f"   TS {item['ts_id']}: train={item['train']}, val={item['val']}, test={item['test']} ({item['reason']})")

    print("\n📅 Date ranges:")
    if not train_df.empty:
        print(f"   Train: {train_df[date_col].min().date()} → {train_df[date_col].max().date()}")
    if not val_df.empty:
        print(f"   Val:   {val_df[date_col].min().date()} → {val_df[date_col].max().date()}")
    if not test_df.empty:
        print(f"   Test:  {test_df[date_col].min().date()} → {test_df[date_col].max().date()}")

    # Lưu 3 files
    output_dir.mkdir(parents=True, exist_ok=True)
    train_df.to_csv(output_dir / "train.csv", index=False)
    val_df.to_csv(output_dir / "val.csv", index=False)
    test_df.to_csv(output_dir / "test.csv", index=False)
    print(f"\n💾 Đã lưu 3 files vào: {output_dir}/ (train.csv, val.csv, test.csv)")


if __name__ == "__main__":
    main()
