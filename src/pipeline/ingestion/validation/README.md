# MMM Data Validation Module (Architecture A: Check-Only)

The `validation` module validates normalized datasets against schema definitions, structural integrity, business logic, and statistical distributions for Bayesian Hierarchical Marketing Mix Modeling (Google Meridian).

---

## 1. Architecture A: Separated Check and Fix

This module follows **Architecture A**:
- **Check-Only**: Inspects, checks, audits, and reports issues.
- **Strict Immutability**: NEVER modifies the input DataFrame (no `drop()`, `fillna()`, `dropna()`, or in-place assignments).
- **Auditability & Reproducibility**: Downstream consumers have full transparency over every warning and error without hidden transformations. Remediation, if required, is a completely separate module.

---

## 2. Phase-Aware Validation (`partial` vs `full`)

To avoid false duplicate or missing-column errors on multi-organisation datasets before database metadata injection, the pipeline supports two validation phases:

```
                  Raw CSV
                     │
                     ▼ (Load & Map & Aggregate & Normalize)
             Normalized DataFrame
                     │
                     ▼
    [Phase: 'partial' - Pre-Metadata]
       • Key checked on: [date]
       • Database-sourced fields (e.g. organisation_id) allowed absent
                     │
                     ▼
             Metadata Injection (DB)
                     │
                     ▼
    [Phase: 'full' - Post-Metadata]
       • Key checked on: [organisation_id, date]
       • ALL required fields must be present
       • Final gate before Bayesian Hierarchical modeling
```

---

## 3. Validators Overview

| Validator | File | Key Checks & Severity |
|---|---|---|
| **`SchemaValidator`** | `schema_validator.py` | Required fields present (`ERROR`), unknown columns (`WARNING`), dtype conformance (`ERROR`). |
| **`IntegrityValidator`** | `integrity_validator.py` | Phase-aware unique key duplicates (`ERROR`), weekly date continuity gaps (`WARNING`), temporal date bounds (`WARNING`). |
| **`BusinessValidator`** | `business_validator.py` | Required fields missing rate $>5\%$ (`ERROR`), negative media spend (`ERROR`), non-positive revenue (`ERROR`), aggregate vs components sum consistency (`WARNING`). |
| **`StatisticalValidator`** | `statistical_validator.py` | IQR outliers outside $3\times IQR$ (`WARNING`), severe correlation $\ge 0.99$ (`ERROR`) or $\ge 0.95$ (`WARNING`), zero-inflation $\ge 80\%$ (`INFO`), skewness $|skew| > 5$ (`INFO`). |

---

## 4. Configuration & Adjusting Thresholds

All thresholds and business rules are externalized in `config/validation_rules.yaml`:

```yaml
thresholds:
  max_missing_pct_required: 5   # Error if required field missing > 5%
  max_missing_pct_optional: 50
  outlier_iqr_multiplier: 3     # IQR multiplier for outlier detection
  correlation_warning: 0.95     # Warning threshold for collinearity
  correlation_error: 0.99       # Error threshold for severe multicollinearity
  zero_inflation_warning: 80    # Info threshold for sparsity
  skewness_warning: 5           # Info threshold for extreme skewness

unique_key:
  full:
    - organisation_id
    - date
  partial:
    - date
  missing_key_behavior: "skip_with_warning"

date_validation:
  column: "date"
  min_date: "2015-01-01"
  max_date: "2030-12-31"
  expected_interval_days: 7
  gap_tolerance_multiplier: 1.5

business_rules:
  non_negative_fields:
    - "*_spend"
    - "all_purchases"
  positive_fields:
    - "all_purchases"
  aggregate_consistency:
    - aggregate: "meta_spend"
      components:
        - meta_facebook_spend
        - meta_instagram_spend
      tolerance: 0.10
```

### Adding New Rules
- **Add non-negative fields**: Add pattern (e.g. `competitor_spend`) under `business_rules.non_negative_fields`.
- **Add aggregate checks**: Add an entry under `business_rules.aggregate_consistency` specifying `aggregate`, `components`, and `tolerance`.
- **Adjust keys**: Modify `unique_key.full` or `unique_key.partial`.
