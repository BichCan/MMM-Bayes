# Aggregation Module — MMM Ingestion Pipeline

The `aggregation/` package detects and resolves **double-counting risks** when
a CSV contains both aggregate spend columns (e.g. `meta_spend`) and their
component columns (e.g. `meta_facebook_spend`, `meta_instagram_spend`).

---

## Architecture

```
CSV (mapped columns)
    │
    ▼
AggregationDetector          ← reads aggregate_rules.yaml
    │  4 detection rules
    ▼
DecisionEngine               ← produces drop / review / error per candidate
    │  respects strict_mode + default_action from YAML
    ▼
AggregationExecutor          ← applies decisions to df copy (never in-place)
    │  supports dry_run=True
    ▼
AggregationReport            ← human-readable report grouped by severity

VIFAnalyzer                  ← optional data quality validation (independent step)
```

---

## The 4 Detection Rules

| # | Rule | Severity | Trigger | Default Outcome |
|---|------|----------|---------|-----------------|
| 1 | Aggregate vs Component | **ERROR** | Both `meta_spend` AND `meta_facebook_spend` present | `drop` components (or raise) |
| 2 | Same Target Field | WARNING | Two CSV columns map to same schema field | `review` |
| 3 | True Duplicate | WARNING | Pearson correlation ≥ 0.99 | `drop` second column |
| 4 | Subset / Superset | INFO | Column A is mathematically contained in Column B | `review` |

---

## File Structure

```
aggregation/
├── __init__.py                 # Public API
├── aggregation_detector.py     # AggregationDetector (4 rules)
├── decision_engine.py          # DecisionEngine → AggregationDecision
├── aggregation_executor.py     # AggregationExecutor → ExecutionResult
├── aggregation_report.py       # AggregationReport
├── vif_analyzer.py             # VIFAnalyzer (data quality check)
├── exceptions.py               # AggregationError
└── config/
    └── aggregate_rules.yaml    # All aggregate→component mappings
```

---

## How to Add New Aggregate Rules

Edit `config/aggregate_rules.yaml`:

```yaml
aggregates:
  snapchat_total_spend:          # aggregate column name (schema field)
    components:
      - snapchat_video_spend     # component column names (schema fields)
      - snapchat_story_spend
    default_action: "keep_aggregate"   # or "keep_components"
```

**Rules:**
- Use **schema field names** (not raw CSV column names) — mapping happens before detection.
- `default_action: "keep_aggregate"` → drop components, keep the total.
- `default_action: "keep_components"` → drop the aggregate, keep granular data.

---

## How to Override Default Behavior

### Per-run override via `strict_mode`

```python
from src.pipeline.ingestion.ingestion_pipeline import IngestionPipeline

# Strict mode: raise AggregationError on Rule-1 violations
pipeline = IngestionPipeline(strict_mode=True)

# Non-strict: auto-resolve using default_action from YAML
pipeline = IngestionPipeline(strict_mode=False)

# Dry-run: show what would happen, don't modify data
pipeline = IngestionPipeline(strict_mode=False, dry_run=True)
result = pipeline.run("data/my_data.csv")
print(result.report_text)
```

### Override `default_action` in YAML

Change `default_action` from `"keep_aggregate"` to `"keep_components"` for any
aggregate entry. This controls what happens in non-strict mode.

---

## Quick Usage

```python
import pandas as pd
from src.pipeline.ingestion.aggregation import (
    AggregationDetector,
    DecisionEngine,
    AggregationExecutor,
    AggregationReport,
)

df = pd.read_csv("data/company_spend.csv")  # already column-mapped

detector = AggregationDetector()
candidates = detector.detect(df, mapping=mapping)   # mapping from map_dataframe()

engine = DecisionEngine()
decisions = engine.decide(candidates, strict_mode=False)

executor = AggregationExecutor()
result = executor.execute(df, decisions, dry_run=False)

report = AggregationReport(candidates, decisions, result)
print(report.build())

df_clean = result.df_clean   # ready for MMM
```

---

## Tests

The manual script `src/test_aggregation.py` was removed on 2026-11-26 (it is still in git history). This module has no pytest suite under `src/tests/` yet.

---

## VIFAnalyzer — Data Quality Check

After the structural aggregation step, `VIFAnalyzer` validates whether the
retained aggregate is arithmetically consistent with its components:

```python
from src.pipeline.ingestion.aggregation import VIFAnalyzer

analyzer = VIFAnalyzer(tolerance=0.01)
report = analyzer.validate_aggregate_sum(
    df=df_original,               # before dropping components
    aggregate_col="meta_spend",
    component_cols=["meta_facebook_spend", "meta_instagram_spend"],
)
print(report.is_consistent)       # True if MAPE <= 1%
print(report.discrepancy_pct)     # Mean absolute % error
print(report.max_vif)             # Component collinearity check
```

If `is_consistent=False`, the aggregate does not equal the sum of its
components — indicating a data quality problem in the source system.
