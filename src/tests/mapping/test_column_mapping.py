"""Tests cho mapping hai tầng và kiểm tra tên cột trùng.

Dùng header thật của conjura_mmm_data_cleaned.csv (30 cột) để kiểm tra
các lỗi đã gặp: META_OTHER_SPEND gán nhầm vào meta_spend, và các cột click
gộp ngầm vào other_traffic_clicks.
"""

from __future__ import annotations

import pandas as pd
import pytest

from src.pipeline.ingestion.mapping.simple_mapper import map_dataframe_detailed
from src.pipeline.ingestion.normalization.value_cleaner import ValueCleaner


CLEANED_HEADER = [
    "MMM_TIMESERIES_ID", "ORGANISATION_ID", "ORGANISATION_VERTICAL",
    "ORGANISATION_SUBVERTICAL", "TERRITORY_NAME", "DATE_DAY", "CURRENCY_CODE",
    "FIRST_PURCHASES", "FIRST_PURCHASES_UNITS", "FIRST_PURCHASES_ORIGINAL_PRICE",
    "FIRST_PURCHASES_GROSS_DISCOUNT", "ALL_PURCHASES", "ALL_PURCHASES_UNITS",
    "ALL_PURCHASES_ORIGINAL_PRICE", "ALL_PURCHASES_GROSS_DISCOUNT",
    "GOOGLE_PAID_SEARCH_SPEND", "GOOGLE_SHOPPING_SPEND", "GOOGLE_PMAX_SPEND",
    "GOOGLE_DISPLAY_SPEND", "GOOGLE_VIDEO_SPEND", "META_FACEBOOK_SPEND",
    "META_INSTAGRAM_SPEND", "META_OTHER_SPEND", "TIKTOK_SPEND",
    "DIRECT_CLICKS", "BRANDED_SEARCH_CLICKS", "ORGANIC_SEARCH_CLICKS",
    "EMAIL_CLICKS", "REFERRAL_CLICKS", "ALL_OTHER_CLICKS",
]

CLICK_COLUMNS = [
    "DIRECT_CLICKS", "BRANDED_SEARCH_CLICKS", "ORGANIC_SEARCH_CLICKS",
    "EMAIL_CLICKS", "REFERRAL_CLICKS", "ALL_OTHER_CLICKS",
]


@pytest.fixture(scope="module")
def mapping_result():
    df = pd.DataFrame(columns=CLEANED_HEADER)
    return map_dataframe_detailed(df)


def test_meta_other_spend_not_mapped_to_meta_spend(mapping_result) -> None:
    """Lỗi cũ: META_OTHER_SPEND không được thành tổng meta_spend."""
    assert mapping_result.mapping.get("META_OTHER_SPEND") != "meta_spend"
    assert mapping_result.mapping.get("META_OTHER_SPEND") == "meta_other_spend"


def test_meta_facebook_and_instagram_map_to_own_fields(mapping_result) -> None:
    assert mapping_result.mapping["META_FACEBOOK_SPEND"] == "meta_facebook_spend"
    assert mapping_result.mapping["META_INSTAGRAM_SPEND"] == "meta_instagram_spend"


@pytest.mark.parametrize("col", CLICK_COLUMNS)
def test_click_columns_are_excluded(mapping_result, col: str) -> None:
    """Các cột click bị loại có chủ đích: không gán, không đi vào df_mapped."""
    assert col not in mapping_result.mapping
    assert col in mapping_result.excluded
    assert col not in mapping_result.df_mapped.columns


def test_no_click_field_left_in_schema(mapping_result) -> None:
    assert not any("click" in f for f in mapping_result.mapping.values())


def test_timeseries_id_mapped_from_source_name(mapping_result) -> None:
    """Lỗi hồi quy: MMM_TIMESERIES_ID phải tự gán vào timeseries_id, nếu không validation báo lỗi trùng khóa."""
    assert mapping_result.mapping.get("MMM_TIMESERIES_ID") == "timeseries_id"


def test_units_column_not_auto_mapped_to_revenue(mapping_result) -> None:
    """ALL_PURCHASES_UNITS (đơn vị) không được tự gán vào all_purchases (doanh thu)."""
    assert mapping_result.mapping.get("ALL_PURCHASES_UNITS") != "all_purchases"
    assert "ALL_PURCHASES_UNITS" in mapping_result.review or "ALL_PURCHASES_UNITS" in mapping_result.unmapped


def test_first_purchases_original_price_goes_to_review(mapping_result) -> None:
    """Điểm 0.85 nhưng khác nghĩa (first vs all): phải vào vùng nghi ngờ, không tự gán."""
    assert "FIRST_PURCHASES_ORIGINAL_PRICE" not in mapping_result.mapping
    assert "FIRST_PURCHASES_ORIGINAL_PRICE" in mapping_result.review


def test_unmatched_columns_keep_original_name(mapping_result) -> None:
    """Cột không tự gán giữ nguyên tên gốc, không bị đổi âm thầm."""
    df = pd.DataFrame(columns=CLEANED_HEADER)
    mapped = mapping_result.df_mapped
    for col in mapping_result.unmapped:
        assert col in mapped.columns


def test_low_score_column_is_unmapped_and_not_in_review() -> None:
    df = pd.DataFrame(columns=["XYZ_UNKNOWN_COLUMN"])
    result = map_dataframe_detailed(df)
    assert result.mapping == {}
    assert result.review == {}
    assert result.unmapped == ["XYZ_UNKNOWN_COLUMN"]


def test_two_columns_for_same_field_both_go_to_review() -> None:
    """Một trường chỉ nhận một cột: hai cột cùng đòi một trường đều vào review."""
    aliases = {"target_field": ["sharedname"]}
    df = pd.DataFrame(columns=["SharedName", "shared_name"])
    result = map_dataframe_detailed(df, aliases=aliases)
    assert result.mapping == {}
    assert set(result.review) == {"SharedName", "shared_name"}
    assert set(result.unmapped) == {"SharedName", "shared_name"}


def test_margin_blocks_auto_map_when_second_field_is_close() -> None:
    """Điểm cao nhưng trường nhì cách quá gần: không tự gán."""
    aliases = {"field_a": ["metaspend"], "field_b": ["metaspend"]}
    df = pd.DataFrame(columns=["META_SPEND"])
    result = map_dataframe_detailed(df, aliases=aliases)
    assert result.mapping == {}
    assert "META_SPEND" in result.review


def test_deduplicate_raises_on_duplicate_columns() -> None:
    """Không cộng ngầm: tên cột trùng phải báo lỗi."""
    df = pd.DataFrame([[1, 2]], columns=["x", "x"])
    with pytest.raises(ValueError, match="trùng"):
        ValueCleaner._deduplicate_columns(df)


def test_deduplicate_passes_unique_columns_through() -> None:
    df = pd.DataFrame([[1, 2]], columns=["x", "y"])
    out = ValueCleaner._deduplicate_columns(df)
    assert list(out.columns) == ["x", "y"]
