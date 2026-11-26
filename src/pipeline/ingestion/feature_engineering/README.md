# Deterministic Feature Engineering Module

## Purpose

Time-series Marketing Mix Models (MMM) require calendar-based features (e.g. trend, seasonality) to accurately decompose baseline sales from media-driven lift.

These features are **deterministic**:
- Derived entirely from the `date` column and observation indices.
- No dependence on sales or marketing spend.
- No risk of data leakage across train/test splits.
- Safe to compute during the final ingestion stage.

---

## Features Implemented

### Group A: Date Derivatives (Calendar Parts)
- `day_of_week`: `date.dt.dayofweek` (0=Monday, 6=Sunday)
- `week_of_year`: `date.dt.isocalendar().week` (1-53)
- `month`: `date.dt.month` (1-12)
- `quarter`: `date.dt.quarter` (1-4)
- `year`: `date.dt.year`
- `day_of_month`: `date.dt.day` (1-31)
- `day_of_year`: `date.dt.dayofyear` (1-366)

### Group B: Derived Features
- `is_weekend`: `1` if Saturday or Sunday, `0` otherwise
- `trend`: Sequential integer index (`0, 1, 2, ...`)
- `days_since_start`: Days elapsed since the earliest observation (`date - date.min()`)
- `weeks_since_start`: Weeks elapsed since the earliest observation

### Group C: Cyclical Encoding
Trigonometric transformations that eliminate artificial boundary discontinuities (e.g., Dec 31 to Jan 1, or Sunday to Monday):
- `month_sin` / `month_cos`: $\sin, \cos(2\pi \cdot \text{month} / 12)$
- `dow_sin` / `dow_cos`: $\sin, \cos(2\pi \cdot \text{day\_of\_week} / 7)$
- `woy_sin` / `woy_cos`: $\sin, \cos(2\pi \cdot \text{week\_of\_year} / 52)$

---

## Usage Example

```python
import pandas as pd
from pipeline.ingestion.feature_engineering import FeatureEngineeringPipeline

df = pd.DataFrame({
    "date": pd.date_range("2024-01-01", periods=10, freq="7D"),
    "all_purchases": range(10),
})

pipeline = FeatureEngineeringPipeline()
result = pipeline.run(df)

print(result.summary())
print("New columns:", result.features_added)
df_with_features = result.df
```
