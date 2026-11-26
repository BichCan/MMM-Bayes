# MMM Data Normalization Module

The `normalization` module converts raw mapped DataFrames into clean, strongly typed, and missing-handled DataFrames suitable for Bayesian Hierarchical Marketing Mix Modeling (Google Meridian).

---

## 1. Architecture Overview

```
DataFrame (post-aggregation, raw strings / mixed types)
    │
    ▼
[ValueCleaner]
    ├─ Trims whitespace & collapses repeated spaces
    ├─ Converts null markers ("", "None", "nan", "N/A", "-", etc.) to pd.NA
    └─ Strips currency symbols (₫, $, €, VND, USD) and handles thousands separators
    │
    ▼
[TypeCaster]
    ├─ Reads target schema definitions from schema.yaml
    ├─ date      → datetime64[ns] (multiple format fallbacks)
    ├─ float     → float64
    ├─ integer   → Int64 (nullable integer)
    ├─ boolean   → Int64 (0/1 for Meridian regressors) or boolean
    ├─ string    → pd.StringDtype()
    ├─ category  → pd.CategoricalDtype()
    └─ Validates cast failure rates (raises TypeCastError if > 20% fail)
    │
    ▼
[MissingHandler]
    ├─ Generates missing value summary per column
    ├─ Raises warnings (missing > 0%) and errors (missing > 5%) for required fields
    └─ Applies configured strategy: 'report', 'drop_rows', 'drop_columns', 'ffill', 'error'
    │
    ▼
NormalizationResult(df, cast_result, missing_result)
```

---

## 2. Module Descriptions

| Module | Key Class / Dataclass | Purpose |
|---|---|---|
| `value_cleaner.py` | `ValueCleaner` | Stateless string and currency pre-cleaner that prepares columns before type casting without modifying existing data in-place. |
| `type_caster.py` | `TypeCaster`, `CastResult` | Casts columns according to schema specifications, supporting date formats, nullable numbers, and 20% failure threshold checks. |
| `missing_handler.py` | `MissingHandler`, `MissingResult` | Audits missingness, warns on missing required fields, and executes data resolution strategies. |
| `normalization_pipeline.py` | `NormalizationPipeline`, `NormalizationResult` | High-level orchestrator executing the 3-step normalization flow with execution timers and logging. |
| `exceptions.py` | `NormalizationError`, `TypeCastError` | Custom exceptions for catastrophic type conversion or required field absence errors. |

---

## 3. How to Change Missing Strategy

Configure `missing_strategy` during pipeline instantiation or call:

```python
from src.pipeline.ingestion.normalization import NormalizationPipeline

# Options: 'report' (default), 'drop_rows', 'drop_columns', 'ffill', 'error'
pipeline = NormalizationPipeline(
    schema_path="src/pipeline/ingestion/schemas_mmm/schema.yaml",
    missing_strategy="drop_rows",  # Drops rows missing required fields
)

result = pipeline.run(df_mapped)
print(result.summary())
```

Available strategies:
- `"report"`: Audits and generates report; leaves DataFrame untouched.
- `"drop_rows"`: Drops rows where any required field is missing.
- `"drop_columns"`: Drops columns where missingness exceeds 50% (configurable via `drop_col_threshold`).
- `"ffill"`: Forward-fills missing values (convenient for continuous time-series series).
- `"error"`: Raises `NormalizationError` immediately if any required field contains missing values.

---

## 4. How to Add New Types to Schema

1. Open `src/pipeline/ingestion/schemas_mmm/schema.yaml`.
2. Add your field with the desired type:
   ```yaml
   fields:
     new_field:
       type: float  # or date, integer, boolean, string, category
       required: false
       description: "Field description"
   ```
3. To add a completely new fundamental type (e.g., `json` or `percentage`):
   - Add the type description to `schema.yaml` under `types:`.
   - Update `TypeCaster._cast_column` in `type_caster.py` to route the new type name to a specialized helper method `_cast_<type>`.
