"""ANCOVA (ordinary least squares) with emmeans-style LS means."""

from __future__ import annotations

import numpy as np
import pandas as pd

from csp.stats.design import build_design, contrast


def fit_ancova(df: pd.DataFrame, response: str, treatment: str, arms: list[str], reference: str,
               continuous: list[str] | None = None, categorical: list[str] | None = None,
               alpha: float = 0.05) -> dict:
    """Fit ``response ~ treatment + covariates`` by OLS.

    Returns per-arm LS means and per-comparison differences (arm - reference)
    with t-based CIs on residual degrees of freedom.
    """
    cols = [response, treatment, *(continuous or []), *(categorical or [])]
    d = df.dropna(subset=cols).reset_index(drop=True)
    des = build_design(d, treatment, arms, reference, continuous, categorical)
    y = d[response].to_numpy(float)
    XtX_inv = np.linalg.inv(des.X.T @ des.X)
    beta = XtX_inv @ des.X.T @ y
    resid = y - des.X @ beta
    n, p = des.X.shape
    dfree = n - p
    sigma2 = float(resid @ resid / dfree)
    cov = sigma2 * XtX_inv
    out = {"n_obs": n, "df": dfree, "sigma": float(np.sqrt(sigma2)), "coef": dict(zip(des.columns, beta, strict=True)),
           "lsmeans": {}, "diffs": {}, "n_by_arm": d[treatment].value_counts().to_dict()}
    for arm in arms:
        out["lsmeans"][arm] = contrast(beta, cov, des.lsmean_vector(arm), dfree, alpha)
        if arm != reference:
            out["diffs"][arm] = contrast(beta, cov, des.diff_vector(arm), dfree, alpha)
    return out
