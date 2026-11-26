import numpy as np
import pandas as pd

from src.pipeline.ingestion.feature_engineering.date_features import DateFeatureExtractor
from src.pipeline.ingestion.normalization.column_rules import apply_column_rules, load_rules


def test_drops_clicks_and_fills_spend_and_discount_with_zero():
    df = pd.DataFrame({
        "direct_clicks": [1.0, 2.0], "email_clicks": [np.nan, 3.0],
        "google_shopping_spend": [np.nan, 5.0], "all_purchases_gross_discount": [np.nan, 1.0],
        "all_purchases": [np.nan, 7.0],
    })
    out, report = apply_column_rules(df, load_rules())
    assert list(out.columns) == ["google_shopping_spend", "all_purchases_gross_discount", "all_purchases"]
    assert out["google_shopping_spend"].tolist() == [0.0, 5.0]
    assert out["all_purchases_gross_discount"].tolist() == [0.0, 1.0]
    assert out["all_purchases"].isna().sum() == 1  # other columns untouched
    assert sorted(report["dropped"]) == ["direct_clicks", "email_clicks"]
    assert df["direct_clicks"].notna().all()  # input not mutated


def test_dom_cyclical_features_are_never_produced():
    cfg = {"features": {"dom_sin": True, "dom_cos": True, "dow_sin": True, "doy_cos": True}}
    df = pd.DataFrame({"date": pd.date_range("2022-01-01", periods=5), "dom_sin": 0.0})
    out, added, _, _ = DateFeatureExtractor(cfg).extract(df)
    assert "dom_sin" not in out.columns and "dom_cos" not in out.columns
    assert {"dow_sin", "doy_cos"} <= set(added)
