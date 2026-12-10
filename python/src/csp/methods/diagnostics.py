"""Assumption diagnostics that inform (and document) method selection.

Run on blinded or pooled data during DAP development, or on unblinded data
after database lock as pre-specified checks of model assumptions.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from csp.stats.ancova import fit_ancova
from csp.stats.design import build_design


def normality(resid: np.ndarray) -> dict:
    """Shapiro-Wilk (n <= 5000) plus skewness / excess kurtosis."""
    r = np.asarray(resid, float)
    r = r[np.isfinite(r)]
    w, p = stats.shapiro(r[:5000])
    return {"test": "Shapiro-Wilk", "W": float(w), "pvalue": float(p),
            "skewness": float(stats.skew(r)), "excess_kurtosis": float(stats.kurtosis(r)), "n": len(r)}


def homogeneity_of_variance(df: pd.DataFrame, response: str, group: str) -> dict:
    """Brown-Forsythe (median-centred Levene) test."""
    samples = [g[response].dropna().to_numpy(float) for _, g in df.groupby(group)]
    stat, p = stats.levene(*samples, center="median")
    return {"test": "Brown-Forsythe", "statistic": float(stat), "pvalue": float(p)}


def slope_homogeneity(df: pd.DataFrame, response: str, treatment: str, arms: list[str], reference: str,
                      covariate: str, categorical: list[str] | None = None) -> dict:
    """F-test of treatment x covariate interaction (ANCOVA parallel-slopes assumption)."""
    d = df.dropna(subset=[response, treatment, covariate, *(categorical or [])]).reset_index(drop=True)
    full = build_design(d, treatment, arms, reference, [covariate], categorical)
    inter = np.column_stack([(d[treatment] == a).to_numpy(float) * d[covariate].to_numpy(float)
                             for a in arms if a != reference])
    y = d[response].to_numpy(float)
    rss = lambda X: float(np.sum((y - X @ np.linalg.lstsq(X, y, rcond=None)[0]) ** 2))  # noqa: E731
    X0, X1 = full.X, np.column_stack([full.X, inter])
    q, dfd = inter.shape[1], len(y) - X1.shape[1]
    F = ((rss(X0) - rss(X1)) / q) / (rss(X1) / dfd)
    return {"test": "treatment x covariate interaction", "F": F, "df1": q, "df2": dfd,
            "pvalue": float(stats.f.sf(F, q, dfd))}


def ancova_diagnostics(df: pd.DataFrame, response: str, treatment: str, arms: list[str], reference: str,
                       covariate: str, categorical: list[str] | None = None) -> dict:
    """Bundle of ANCOVA assumption checks with a plain-language verdict."""
    fit = fit_ancova(df, response, treatment, arms, reference, [covariate], categorical)
    d = df.dropna(subset=[response, treatment, covariate, *(categorical or [])]).reset_index(drop=True)
    des = build_design(d, treatment, arms, reference, [covariate], categorical)
    resid = d[response].to_numpy(float) - des.X @ np.array([fit["coef"][c] for c in des.columns])
    out = {"normality": normality(resid), "variance": homogeneity_of_variance(d.assign(_r=resid), "_r", treatment),
           "slopes": slope_homogeneity(df, response, treatment, arms, reference, covariate, categorical)}
    flags = []
    if out["normality"]["pvalue"] < 0.01 and abs(out["normality"]["skewness"]) > 1:
        flags.append("Residuals markedly non-normal: consider transformation or nonparametric sensitivity analysis")
    if out["variance"]["pvalue"] < 0.01:
        flags.append("Heterogeneous variances: consider robust (HC3) standard errors")
    if out["slopes"]["pvalue"] < 0.05:
        flags.append("Non-parallel slopes: report treatment x baseline interaction; interpret LS means with care")
    out["verdict"] = flags or ["No material departures from ANCOVA assumptions detected"]
    return out
