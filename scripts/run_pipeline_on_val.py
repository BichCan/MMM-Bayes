"""
Chạy ingestion pipeline trên validation set và lưu kết quả.
Usage: python -X utf8 scripts/run_pipeline_on_val.py
"""

from __future__ import annotations

import sys
import traceback
from pathlib import Path

import pandas as pd

# Thêm src/ vào sys.path để import pipeline
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pipeline.ingestion import IngestionPipeline  # noqa: E402

# ── Paths ──────────────────────────────────────────────────────────────────────
INPUT_PATH  = Path("data/splits/val.csv")
OUTPUT_PATH = Path("data/processed/val_processed.csv")

# Các cột bắt buộc phải có trong output
REQUIRED_COLUMNS = [
    "date",
    "all_purchases",
    "organisation_id",
    "vertical",
    "subvertical",
    "currency",
    "day_of_week",
    "month",
    "trend",
]


def print_sep(char: str = "=", width: int = 70) -> None:
    print(char * width)


def main() -> int:
    print_sep()
    print("CHẠY PIPELINE TRÊN VALIDATION SET")
    print_sep()

    # 1. Đọc file đầu vào -------------------------------------------------------
    print(f"\n📖 Đọc: {INPUT_PATH}")
    if not INPUT_PATH.exists():
        print(f"   ❌ Không tìm thấy file: {INPUT_PATH}")
        return 1

    df_raw = pd.read_csv(INPUT_PATH)
    print(f"   → {len(df_raw):,} rows, {len(df_raw.columns)} cols")
    ts_col = "MMM_TIMESERIES_ID" if "MMM_TIMESERIES_ID" in df_raw.columns else None
    if ts_col:
        print(f"   → {df_raw[ts_col].nunique()} timeseries")

    # 2. Chạy pipeline ----------------------------------------------------------
    print("\n🔄 Chạy ingestion pipeline...")
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    try:
        pipeline = IngestionPipeline(
            enable_feature_engineering=True,
        )

        # ── Phase 1: Draft (auto-mapping, no transforms) ──────────────────
        print("\n[Phase 1] Generating mapping draft...")
        draft = pipeline.generate_mapping_draft(csv_path=str(INPUT_PATH))
        print(f"   → Mapped columns  : {len(draft.suggested_mapping)}")
        print(f"   → Unmapped columns: {len(draft.unmapped)} → {draft.unmapped}")
        print(f"   → Conflicts       : {len(draft.aggregation_conflicts)}")
        for w in draft.warnings:
            print(f"   ⚠ {w}")

        # ── Phase 2: Execute (user accepted all auto-suggestions) ─────────
        print("\n[Phase 2] Executing pipeline with confirmed mapping...")
        result = pipeline.execute_pipeline(
            df_raw=draft.df_raw,
            user_mapping=draft.suggested_mapping,
            organisation_id=None,  # Metadata đã có sẵn trong file
        )
    except Exception:
        print("\n❌ Pipeline thất bại với lỗi:")
        traceback.print_exc()
        return 1

    out_df = result.df_clean

    # 3. In kết quả columns -----------------------------------------------------
    print("\n✅ Pipeline hoàn tất")
    print(f"   → Output shape: {out_df.shape}")
    print(f"   → Output columns ({len(out_df.columns)}):")
    for col in out_df.columns:
        print(f"      • {col}")

    # 4. Lưu file ---------------------------------------------------------------
    out_df.to_csv(OUTPUT_PATH, index=False, encoding="utf-8")
    print(f"\n💾 Đã lưu: {OUTPUT_PATH}")

    # 5. Kiểm tra kết quả -------------------------------------------------------
    print()
    print_sep()
    print("KIỂM TRA KẾT QUẢ")
    print_sep()

    cols_lower = {c.lower() for c in out_df.columns}

    print(f"✓ Shape: {out_df.shape}")
    print(f"✓ Số cột: {len(out_df.columns)}")

    if ts_col and ts_col in out_df.columns:
        print(f"✓ Số timeseries: {out_df[ts_col].nunique()}")

    # Metadata columns
    meta_cols = ["organisation_id", "vertical", "subvertical", "currency"]
    found_meta = [c for c in meta_cols if c in cols_lower]
    miss_meta  = [c for c in meta_cols if c not in cols_lower]
    print(f"✓ Cột metadata: {', '.join(found_meta) if found_meta else '(none)'}")
    if miss_meta:
        print(f"  ⚠ Thiếu metadata: {', '.join(miss_meta)}")

    # Feature columns
    feature_candidates = ["day_of_week", "month", "quarter", "trend",
                          "days_since_start", "weeks_since_start", "is_weekend"]
    found_feat = [c for c in feature_candidates if c in cols_lower]
    print(f"✓ Cột feature: {', '.join(found_feat) if found_feat else '(none found)'}")

    # Required columns check
    print("\nRequired columns check:")
    all_ok = True
    for col in REQUIRED_COLUMNS:
        if col in cols_lower:
            print(f"   ✓ {col}")
        else:
            print(f"   ⚠ MISSING: {col}")
            all_ok = False

    if not all_ok:
        print("\n⚠ Một số required columns bị thiếu — kiểm tra mapping/pipeline.")
    else:
        print("\n✅ Tất cả required columns có mặt.")

    print()
    print("✅ HOÀN TẤT")
    print_sep()
    return 0


if __name__ == "__main__":
    sys.exit(main())
