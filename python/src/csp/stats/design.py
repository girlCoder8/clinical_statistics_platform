"""Explicit design-matrix construction and linear-contrast inference.

Building the design matrix explicitly (rather than via formula parsing) makes
the parameterisation transparent and identical to the R QC implementation:
treatment coded as dummies against the reference arm, categorical covariates
coded against their first level in sorted order, continuous covariates as-is.
LS means follow the emmeans convention: continuous covariates at their mean,
equal weights across levels of each categorical covariate.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import stats


@dataclass
class Design:
    """Design matrix plus the bookkeeping needed to build contrasts."""

    X: np.ndarray
    columns: list[str]
    arms: list[str]
    reference: str
    cont_means: dict[str, float]
    cat_levels: dict[str, list[str]]

    def lsmean_vector(self, arm: str) -> np.ndarray:
        """Contrast vector giving the emmeans-style LS mean for ``arm``."""
        L = np.zeros(len(self.columns))
        L[self.columns.index("(Intercept)")] = 1.0
        if arm != self.reference:
            L[self.columns.index(f"trt[{arm}]")] = 1.0
        for c, m in self.cont_means.items():
            L[self.columns.index(c)] = m
        for c, levels in self.cat_levels.items():
            for lev in levels[1:]:
                L[self.columns.index(f"{c}[{lev}]")] = 1.0 / len(levels)
        return L

    def diff_vector(self, arm: str) -> np.ndarray:
        """Contrast vector for ``arm`` minus reference."""
        return self.lsmean_vector(arm) - self.lsmean_vector(self.reference)


def build_design(df: pd.DataFrame, treatment: str, arms: list[str], reference: str,
                 continuous: list[str] | None = None, categorical: list[str] | None = None) -> Design:
    """Construct an intercept + treatment + covariate design matrix."""
    continuous, categorical = continuous or [], categorical or []
    cols, mats = ["(Intercept)"], [np.ones(len(df))]
    for arm in arms:
        if arm != reference:
            cols.append(f"trt[{arm}]")
            mats.append((df[treatment] == arm).to_numpy(float))
    for c in continuous:
        cols.append(c)
        mats.append(df[c].to_numpy(float))
    cat_levels = {}
    for c in categorical:
        levels = sorted(df[c].dropna().unique().tolist())
        cat_levels[c] = levels
        for lev in levels[1:]:
            cols.append(f"{c}[{lev}]")
            mats.append((df[c] == lev).to_numpy(float))
    return Design(X=np.column_stack(mats), columns=cols, arms=arms, reference=reference,
                  cont_means={c: float(df[c].mean()) for c in continuous}, cat_levels=cat_levels)


def contrast(beta: np.ndarray, cov: np.ndarray, L: np.ndarray, df: float | None, alpha: float = 0.05) -> dict:
    """Estimate, SE, CI and two-sided p-value for L'beta (t if df given, else z)."""
    est = float(L @ beta)
    se = float(np.sqrt(L @ cov @ L))
    if df is None:
        q, p = stats.norm.ppf(1 - alpha / 2), 2 * stats.norm.sf(abs(est / se))
    else:
        q, p = stats.t.ppf(1 - alpha / 2, df), 2 * stats.t.sf(abs(est / se), df)
    return {"estimate": est, "se": se, "lcl": est - q * se, "ucl": est + q * se, "pvalue": float(p)}
