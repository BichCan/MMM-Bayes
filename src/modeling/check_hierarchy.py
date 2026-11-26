# src/modeling/check_hierarchy.py
"""
Statistical check of the hierarchical structure (Industry → Sub‑industry → Company)
for the target variable ``all_purchases``.

The script:
1. Loads the processed training data.
2. Drops rows where ``all_purchases`` is missing.
3. Fits a mixed‑effects model with random intercepts for
   - ``vertical`` (industry)
   - ``subvertical`` (sub‑industry, nested in industry)
   - ``organisation_id`` (company, nested in sub‑industry)
4. Extracts variance components, computes variance‑partition coefficients (VPC)
   and intraclass correlation coefficients (ICC).
5. Prints a markdown table and the ICC values.
6. Saves a bar‑chart of the VPCs to ``data/processed/variance_decomposition.png``.

Dependencies: pandas, statsmodels, matplotlib, seaborn
"""

import pathlib
import pandas as pd
import numpy as np
import statsmodels.api as sm
import matplotlib.pyplot as plt
import seaborn as sns

# ---------------------------------------------------------------------------
# 1. Load data
# ---------------------------------------------------------------------------
DATA_PATH = pathlib.Path("data/processed/train_processed.csv")
if not DATA_PATH.exists():
    raise FileNotFoundError(f"Training data not found at {DATA_PATH}")

df = pd.read_csv(DATA_PATH)
# ---------------------------------------------------------------------------
# 2. Clean target and hierarchy identifiers
# ---------------------------------------------------------------------------
# Remove rows where the target or any of the grouping columns are missing.
# This avoids errors in the mixed‑effects model (statsmodels cannot handle NaN in the
# random‑effects design matrices).

df = df.dropna(subset=["all_purchases", "vertical", "subvertical", "organisation_id"]).reset_index(drop=True)

# ---------------------------------------------------------------------------
# 3. Fit mixed‑effects model
# ---------------------------------------------------------------------------
# Random intercepts for organisation (company) – groups argument
# Variance components for subvertical and vertical via ``vc_formula``
vc_formula = {
    "subvertical": "0 + C(subvertical)",
    "vertical": "0 + C(vertical)",
}

# ---------------------------------------------------------------------------
# 3. Manual variance decomposition (no mixed model)
# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# 3. Log‑transform target variable
# ---------------------------------------------------------------------------
# Create log‑scaled purchases to reduce skewness
# Create log‑scaled purchases and normalize
df["log_purchases"] = np.log1p(df["all_purchases"])
# Normalize the log‑scaled purchases (z‑score)
df["norm_log_purchases"] = (df["log_purchases"] - df["log_purchases"].mean()) / df["log_purchases"].std()

# ---------------------------------------------------------------------------
# 4. Manual variance decomposition on log scale
# ---------------------------------------------------------------------------
grand_mean = df["norm_log_purchases"].mean()
N = len(df)

# Industry (vertical) variance component
vertical_means = df.groupby("vertical")["norm_log_purchases"].mean()
vertical_counts = df.groupby("vertical")["norm_log_purchases"].size()
var_industry = (vertical_counts * (vertical_means - grand_mean) ** 2).sum() / N

# Sub‑industry (subvertical) variance component
sub_means = df.groupby(["vertical", "subvertical"])["norm_log_purchases"].mean()
sub_counts = df.groupby(["vertical", "subvertical"])["norm_log_purchases"].size()
# Compute variance contribution of sub‑industry within each industry
vertical_for_sub = sub_means.index.get_level_values('vertical')
vertical_means_for_sub = vertical_means[vertical_for_sub].values
var_sub = (sub_counts * (sub_means - vertical_means_for_sub) ** 2).sum() / N

# Company (organisation_id) variance component
company_means = df.groupby("organisation_id")["norm_log_purchases"].mean()
company_counts = df.groupby("organisation_id")["norm_log_purchases"].size()
# Map each company to its sub‑industry mean
org_sub = df.drop_duplicates('organisation_id')[['organisation_id', 'vertical', 'subvertical']]
org_sub_index = org_sub.set_index('organisation_id')
sub_mean_for_org = org_sub_index.apply(lambda row: sub_means.loc[(row['vertical'], row['subvertical'])], axis=1)
var_company = (company_counts * (company_means - sub_mean_for_org) ** 2).sum() / N

# Residual variance (within‑company)
residuals = df["norm_log_purchases"] - df["organisation_id"].map(company_means)
var_residual = residuals.var(ddof=0)

# Total variance
total_var = var_industry + var_sub + var_company + var_residual

# VPC percentages
vpc_industry = var_industry / total_var * 100
vpc_sub = var_sub / total_var * 100
vpc_company = var_company / total_var * 100
vpc_residual = var_residual / total_var * 100

# ICC calculations (cumulative)
icc_industry = var_industry / total_var
icc_sub = (var_industry + var_sub) / total_var
icc_company = (var_industry + var_sub + var_company) / total_var

# ---------------------------------------------------------------------------
# 5. Print results (markdown table + ICC values)
# ---------------------------------------------------------------------------
print("## Variance Decomposition (VPC %)")
print()
print("| Level      | Variance | VPC (%) |")
print("|------------|----------|---------|")
print(f"| Industry   | {var_industry:.4f} | {vpc_industry:6.2f} |")
print(f"| Sub‑industry| {var_sub:.4f} | {vpc_sub:6.2f} |")
print(f"| Company    | {var_company:.4f} | {vpc_company:6.2f} |")
print(f"| Residual   | {var_residual:.4f} | {vpc_residual:6.2f} |")

print("\n## Intraclass Correlation Coefficients (ICC)")
print(f"ICC_industry : {icc_industry:.4f}")
print(f"ICC_sub      : {icc_sub:.4f}")
print(f"ICC_company  : {icc_company:.4f}")

# ---------------------------------------------------------------------------
# 6. Visualise VPC and log‑scale boxplot
# ---------------------------------------------------------------------------
# VPC bar chart
vpc_df = pd.DataFrame({
    "Level": ["Industry", "Sub‑industry", "Company", "Residual"],
    "VPC": [vpc_industry, vpc_sub, vpc_company, vpc_residual],
})

plt.figure(figsize=(8, 5))
sns.barplot(data=vpc_df, x="Level", y="VPC", palette="viridis")
plt.title("Variance Partition Coefficient (VPC) by Hierarchy Level (log purchases)")
plt.ylabel("VPC (%)")
plt.ylim(0, 100)
plt.tight_layout()
plt.savefig(pathlib.Path("data/processed/variance_decomposition_log.png"))
print(f"\nSaved VPC plot to data/processed/variance_decomposition_log.png")

# Boxplot of log purchases by industry
plt.figure(figsize=(10, 6))
sns.boxplot(data=df, x="vertical", y="log_purchases", palette="coolwarm")
plt.title("Log‑transformed Purchases by Industry (Vertical)")
plt.ylabel("log1p(all_purchases)")
plt.xticks(rotation=45)
plt.tight_layout()
plt.savefig(pathlib.Path("data/processed/log_purchases_by_vertical.png"))
print(f"Saved boxplot to data/processed/log_purchases_by_vertical.png")
output_path = pathlib.Path("data/processed/variance_decomposition_log.png")
plt.tight_layout()
plt.savefig(output_path)
print(f"\nSaved VPC plot to {output_path}")

# End of script
