# Metadata Injector Module

Injects hierarchical business metadata (`organisation_id`, `vertical`, `subvertical`, `currency`) from the database into raw CSV time-series data for Bayesian Hierarchical Marketing Mix Modeling (Google Meridian).

---

## 1. Why this module is needed

CSV files uploaded by users contain only temporal advertising spend and sales observations:
```csv
date, google_ads_spend, facebook_spend, sales
2024-01-01, 5000, 3000, 15000
```

However, a **Bayesian Hierarchical MMM** models cross-learning and priors across 3 structured tiers:
```
Industry (vertical)
  └── Sub-industry (subvertical)
        └── Company (organisation_id)
              └── Time (date)
```

Because clients do not write their internal organisation ID or industry classifications inside their marketing CSVs, `MetadataInjector` retrieves the verified metadata from SQLite and injects it as constant, broadcast columns into the DataFrame before final modeling validation.

---

## 2. Usage Examples

### Basic Metadata Injection
```python
import pandas as pd
from src.pipeline.ingestion.metadata import MetadataInjector

df_spend = pd.DataFrame({
    "date": ["2024-01-01", "2024-01-08"],
    "sales": [10000, 12000],
})

injector = MetadataInjector()
df_with_meta, meta = injector.inject(df_spend, organisation_id=1)

print(df_with_meta.columns)
# ['date', 'sales', 'organisation_id', 'vertical', 'subvertical', 'currency']

print(meta.to_dict())
# {'organisation_id': 1, 'vertical': 'retail', 'subvertical': 'fashion', 'currency': 'USD', ...}
```

### Pre-fetched Metadata (Batch Caching)
```python
# Inject cached metadata across multiple files without repeated DB queries
df_batch_1 = injector.inject_from_metadata(df_1, meta)
df_batch_2 = injector.inject_from_metadata(df_2, meta)
```

### Listing Available Organisations
```python
orgs = injector.list_available_organisations()
for org in orgs:
    print(f"ID: {org['organisation_id']} | {org['name']} ({org['vertical']} - {org['subvertical']})")
```

---

## 3. Integration with Ingestion Pipeline

`MetadataInjector` runs in **Step 6** of `IngestionPipeline`, situated immediately between pre-metadata validation (`phase='partial'`) and final full validation (`phase='full'`):

```python
from src.pipeline.ingestion.ingestion_pipeline import IngestionPipeline

pipeline = IngestionPipeline()
result = pipeline.run("data/weekly_spend.csv", organisation_id=1)

print(result.df_clean.columns)
print(result.injected_metadata)
```

If `organisation_id` is omitted (`None`), metadata injection is skipped and a descriptive warning is logged.

---

## 4. Troubleshooting

### 1. `OrganisationNotFoundError`
- **Symptom**: `Organisation 999 not found in database. Database has no organisations yet...`
- **Fix**: Seed the database with demo accounts and client organisations using the CLI:
  ```bash
  python -m src.database.setup_database --seed
  ```

### 2. `MetadataInjectionError`
- **Symptom**: `Failed to fetch organisation from database: database is locked / disk I/O error`
- **Fix**: Ensure no external SQLite browser or lock process holds exclusive write locks on `data/mmm.db`. Check `DatabaseConnection` timeout parameters.

### 3. How to verify metadata was injected
- Check that `result.injected_metadata is not None` and inspect column headers:
  ```python
  assert {"organisation_id", "vertical", "subvertical", "currency"}.issubset(df.columns)
  ```
