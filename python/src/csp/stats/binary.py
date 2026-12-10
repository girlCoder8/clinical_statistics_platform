"""Binary endpoints: logistic regression (Newton-Raphson / IRLS) and response rates."""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from csp.stats.design import build_design


def fit_logistic(df: pd.DataFrame, response: str, treatment: str, arms: list[str], reference: str,
                 continuous: list[str] | None = None, categorical: list[str] | None = None,
                 alpha: float = 0.05, tol: float = 1e-10, max_iter: int = 100) -> dict:
    """Maximum-likelihood logistic regression; Wald inference on log-odds ratios.

    ``response`` must be coded 0/1. Returns odds ratios (arm vs reference)
    and observed response rates per arm.
    """
    cols = [response, treatment, *(continuous or []), *(categorical or [])]
    d = df.dropna(subset=cols).reset_index(drop=True)
    des = build_design(d, treatment, arms, reference, continuous, categorical)
    X, y = des.X, d[response].to_numpy(float)
    beta = np.zeros(X.shape[1])
    it = 0
    for it in range(max_iter):  # noqa: B007 - iteration count is reported
        eta = X @ beta
        mu = 1 / (1 + np.exp(-eta))
        W = mu * (1 - mu)
        H = X.T @ (X * W[:, None])
        step = np.linalg.solve(H, X.T @ (y - mu))
        beta += step
        if np.max(np.abs(step)) < tol:
            break
    else:
        raise RuntimeError("Logistic regression did not converge")
    mu = 1 / (1 + np.exp(-(X @ beta)))
    cov = np.linalg.inv(X.T @ (X * (mu * (1 - mu))[:, None]))
    z = stats.norm.ppf(1 - alpha / 2)
    out = {"n_obs": len(d), "iterations": it + 1, "coef": dict(zip(des.columns, beta, strict=True)), "odds_ratios": {},
           "rates": {}}
    for arm in arms:
        sub = d[d[treatment] == arm]
        out["rates"][arm] = {"n": int(sub[response].sum()), "N": len(sub),
                             "pct": 100 * float(sub[response].mean()) if len(sub) else np.nan}
        if arm != reference:
            j = des.columns.index(f"trt[{arm}]")
            b, se = beta[j], float(np.sqrt(cov[j, j]))
            out["odds_ratios"][arm] = {"estimate": float(np.exp(b)), "lcl": float(np.exp(b - z * se)),
                                       "ucl": float(np.exp(b + z * se)), "log_or": float(b), "se": se,
                                       "pvalue": float(2 * stats.norm.sf(abs(b / se)))}
    return out
