# Data Quality Control (DQC) Module

## Purpose

The Data Quality Control (DQC) module analyzes cleaned, normalized, and validated DataFrames prepared for Bayesian Hierarchical Marketing Mix Modeling (MMM).

Following **Architecture A: Check-only, no auto-fix**:
- **Read-only**: DQC never modifies or mutates the input DataFrame.
- **Non-blocking / Advisory**: DQC reports issues, warnings, and overall scores without terminating the pipeline.
- **Diagnostics**: Future remediation modules can consume the structured quality report (`DQCReport`) to guide automated data fixes.

---

## What It Checks

### 1. Completeness (`CompletenessChecker`)
- Missing value percentage per column (`warning >= 5.0%`, `critical >= 20.0%`).
- True `NaN` vs `0` separation (zeros are treated as observed values, not missing data).
- Temporal missing concentration (> 50% of missing values localized in a single month).

### 2. Consistency (`ConsistencyChecker`)
- Date continuity and gap detection (flags intervals exceeding `expected_interval_days * gap_tolerance_multiplier`, e.g. > 10.5 days for weekly data).
- Date range bounds (`date_range.min` and `date_range.max`).
- Cross-column constraints (e.g. non-negative spend `*_spend >= 0`, positive sales `all_purchases > 0`).

### 3. Distribution (`DistributionChecker`)
- Descriptive statistics (`mean`, `std`, `min`, `max`, `median`, `Q1`, `Q3`).
- Asymmetry & skewness (`|skew| >= 3.0` warning, `>= 5.0` critical).
- Zero-inflation / sparsity (flags `>= 80%` zeros, while recognizing expected sparse indicators like `holiday` or `promotion_flag` as informational).
- Volatility via Coefficient of Variation (`CV = std / |mean| > 3.0`).

---

## Usage Example

```python
import pandas as pd
from pipeline.ingestion.dqc import DQCPipeline

df = pd.read_csv("cleaned_mmm_data.csv")

# Initialize pipeline with default or custom configuration
dqc = DQCPipeline()

# Run non-blocking checks
report = dqc.run(df)

# Print human-readable report
print(report.summary())
print(f"Overall Quality Score: {report.overall_score:.1f}")

# Check passing criteria (overall_score >= 70.0 and 0 critical issues)
if report.passed():
    print("Dataset passed quality control!")
else:
    print(f"Attention needed: {len(report.critical_issues)} critical issues found.")
```

---

## Difference from Validation

| Dimension | Ingestion Validation (`validation/`) | DQC (`dqc/`) |
|---|---|---|
| **Role** | Structural & contract gatekeeper | Empirical data health analysis |
| **Pipeline Impact** | Blocking (raises error on required violations in strict mode) | Advisory & non-blocking |
| **Scope** | Schema, column names, datatypes, basic foreign keys | Data completeness, time continuity, distribution skewness |
| **Output** | `ValidationResult` (pass/fail status) | `DQCReport` (0-100 score, section breakdown, recommendations) |
