# src/modeling/mmm_model.py
"""
Hierarchical Bayesian Marketing Mix Model (MMM) using PyMC.
The model is defined but **not fit** to keep execution fast.
It demonstrates:
* Log‑transform of the target (all_purchases)
* Geometric ad‑stock for each media spend column
* Hill (saturation) transformation of ad‑stocked spend
* Hierarchical coefficients for media effects across Industry → Sub‑industry → Company
* Varying intercepts at the same three levels
* Linear controls (trend, month_sin, month_cos, dow_sin, dow_cos)
"""

import pathlib
import pandas as pd
import numpy as np
import pymc as pm
import aesara.tensor as at

# ---------------------------------------------------------------------------
# 1. Load data (sample a few companies to keep the model light)
# ---------------------------------------------------------------------------
DATA_PATH = pathlib.Path("data/processed/train_processed.csv")
if not DATA_PATH.exists():
    raise FileNotFoundError(f"Training data not found at {DATA_PATH}")

df = pd.read_csv(DATA_PATH)
# keep only rows with required columns
required_cols = [
    "all_purchases",
    "vertical",
    "subvertical",
    "organisation_id",
    "trend",
    "month_sin",
    "month_cos",
    "dow_sin",
    "dow_cos",
]
# media spend columns end with "_spend"
media_cols = [c for c in df.columns if c.endswith("_spend")]
required_cols += media_cols
df = df[required_cols]

# Log‑transform the target
df["log_purchases"] = np.log1p(df["all_purchases"])

# Sample three distinct companies (organisation_id) to keep the model tiny
sample_orgs = df["organisation_id"].drop_duplicates().sample(n=3, random_state=42)
df_sample = df[df["organisation_id"].isin(sample_orgs)].reset_index(drop=True)

# Encode categorical levels as integer indices for PyMC
vertical_codes, vertical_uniques = pd.factorize(df_sample["vertical"], sort=True)
subvertical_codes, subvertical_uniques = pd.factorize(df_sample["subvertical"], sort=True)
org_codes, org_uniques = pd.factorize(df_sample["organisation_id"], sort=True)

# ---------------------------------------------------------------------------
# 2. Helper functions: ad‑stock and Hill saturation
# ---------------------------------------------------------------------------
def adstock(x, alpha):
    """Geometric ad‑stock.
    x – 1‑D array of spend
    alpha – decay rate between 0 and 1
    Returns the ad‑stocked series of the same length.
    """
    out = at.zeros_like(x)
    # use scan to compute recursively: out[t] = x[t] + alpha * out[t-1]
    def step(cur_spend, prev_ad):
        cur_ad = cur_spend + alpha * prev_ad
        return cur_ad, cur_ad
    _, results, _ = at.scan(fn=step,
                           sequences=x,
                           outputs_info=at.as_tensor_variable(0.0))
    return results

def hill(x, kappa, lam):
    """Hill (logistic) saturation function.
    kappa – slope, lam – half‑saturation point.
    """
    return (x ** kappa) / (lam ** kappa + x ** kappa)

# ---------------------------------------------------------------------------
# 3. Build PyMC model (no sampling)
# ---------------------------------------------------------------------------
with pm.Model() as mmm:
    # --- Hyper‑priors ------------------------------------------------------
    sigma_beta_industry = pm.HalfNormal("sigma_beta_industry", sigma=1.0)
    sigma_beta_sub = pm.HalfNormal("sigma_beta_sub", sigma=1.0)
    sigma_beta_company = pm.HalfNormal("sigma_beta_company", sigma=1.0)
    sigma_intercept = pm.HalfNormal("sigma_intercept", sigma=1.0)
    sigma = pm.HalfNormal("sigma", sigma=1.0)

    # --- Global media coefficients ------------------------------------------
    beta_global = pm.Normal("beta_global", mu=0.0, sigma=1.0, shape=len(media_cols))

    # --- Industry level ----------------------------------------------------
    beta_industry = pm.Normal(
        "beta_industry",
        mu=beta_global,
        sigma=sigma_beta_industry,
        shape=(len(vertical_uniques), len(media_cols)),
    )

    # --- Sub‑industry level ------------------------------------------------
    beta_sub = pm.Normal(
        "beta_sub",
        mu=beta_industry[vertical_codes],  # map each row to its industry coefficient vector
        sigma=sigma_beta_sub,
        shape=(len(subvertical_uniques), len(media_cols)),
    )

    # --- Company level ------------------------------------------------------
    beta_company = pm.Normal(
        "beta_company",
        mu=beta_sub[subvertical_codes],  # map each row to its sub‑industry coefficient vector
        sigma=sigma_beta_company,
        shape=(len(org_uniques), len(media_cols)),
    )

    # --- Varying intercepts ------------------------------------------------
    intercept_global = pm.Normal("intercept_global", mu=0.0, sigma=1.0)
    intercept_industry = pm.Normal(
        "intercept_industry",
        mu=intercept_global,
        sigma=sigma_intercept,
        shape=len(vertical_uniques),
    )
    intercept_sub = pm.Normal(
        "intercept_sub",
        mu=intercept_industry[vertical_codes],
        sigma=sigma_intercept,
        shape=len(subvertical_uniques),
    )
    intercept_company = pm.Normal(
        "intercept_company",
        mu=intercept_sub[subvertical_codes],
        sigma=sigma_intercept,
        shape=len(org_uniques),
    )

    # --- Media transformations --------------------------------------------
    # Global ad‑stock decay and Hill parameters (bounded)
    alpha = pm.Beta("alpha", alpha=2, beta=2)  # 0‑1 decay
    kappa = pm.HalfNormal("kappa", sigma=1.0)
    lam = pm.HalfNormal("lam", sigma=10.0)

    # Apply ad‑stock and hill to each media column
    media_transformed = []
    for i, col in enumerate(media_cols):
        spend = at.as_tensor_variable(df_sample[col].values)
        stocked = adstock(spend, alpha)
        saturated = hill(stocked, kappa, lam)
        # pick the coefficient for the current row's company
        coeff = beta_company[org_codes, i]
        media_transformed.append(coeff * saturated)

    media_effect = at.stack(media_transformed).sum(axis=0)

    # --- Linear controls ---------------------------------------------------
    controls = (
        df_sample[["trend", "month_sin", "month_cos", "dow_sin", "dow_cos"]].values
        @ pm.Normal("beta_controls", mu=0.0, sigma=1.0, shape=5)
    )

    # --- Expected value ----------------------------------------------------
    mu = (
        intercept_company[org_codes]
        + media_effect
        + controls
    )

    # --- Likelihood --------------------------------------------------------
    pm.Normal("obs", mu=mu, sigma=sigma, observed=df_sample["log_purchases"].values)

    # -----------------------------------------------------------------------
    # 4. Print model summary (compiles the graph but does not sample)
    # -----------------------------------------------------------------------
    print("\n--- PyMC Hierarchical MMM model compiled successfully ---\n")
    print(mmm)

if __name__ == "__main__":
    # The script intentionally does not run inference to keep execution fast.
    pass
