"""Time-to-event: Kaplan-Meier (Greenwood, log-log CI), stratified log-rank, stratified Cox PH."""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.duration.hazard_regression import PHReg


def kaplan_meier(time: np.ndarray, event: np.ndarray, alpha: float = 0.05) -> pd.DataFrame:
    """Product-limit estimate with Greenwood variance and log(-log) CIs.

    Matches ``survival::survfit(conf.type = "log-log")``.
    """
    time, event = np.asarray(time, float), np.asarray(event, int)
    z = stats.norm.ppf(1 - alpha / 2)
    rows, S, gw = [], 1.0, 0.0
    for t in np.unique(time):
        n_risk = int(np.sum(time >= t))
        d = int(np.sum((time == t) & (event == 1)))
        if d == 0:
            continue
        S *= 1 - d / n_risk
        gw += d / (n_risk * (n_risk - d)) if n_risk > d else np.inf
        if 0 < S < 1 and np.isfinite(gw):
            se_ll = np.sqrt(gw) / abs(np.log(S))
            lo, hi = np.exp(-np.exp(np.log(-np.log(S)) + z * se_ll)), np.exp(-np.exp(np.log(-np.log(S)) - z * se_ll))
        else:
            lo, hi = (np.nan, np.nan) if S == 0 else (1.0, 1.0)
        rows.append(dict(time=t, n_risk=n_risk, n_event=d, surv=S, lower=lo, upper=hi))
    return pd.DataFrame(rows, columns=["time", "n_risk", "n_event", "surv", "lower", "upper"])


def km_median(km: pd.DataFrame) -> dict:
    """Median and Brookmeyer-Crowley-type CI from a KM table (NaN = not estimable).

    median = first t with S(t) <= 0.5; lower limit = first t with lower(t) <= 0.5;
    upper limit = first t with upper(t) <= 0.5 (equals survival::print.survfit).
    """
    def first(col: str) -> float:
        hit = km.loc[km[col] <= 0.5, "time"]
        return float(hit.iloc[0]) if len(hit) else np.nan
    return {"median": first("surv"), "lcl": first("lower"), "ucl": first("upper")}


def logrank(time: np.ndarray, event: np.ndarray, group: np.ndarray, strata: np.ndarray | None = None) -> dict:
    """(Stratified) k-sample log-rank test; equals ``survival::survdiff``."""
    time, event, group = np.asarray(time, float), np.asarray(event, int), np.asarray(group)
    strata = np.zeros(len(time)) if strata is None else np.asarray(strata)
    levels = list(pd.unique(group))
    k = len(levels)
    O_E, Var = np.zeros(k), np.zeros((k, k))
    for s in pd.unique(strata):
        m = strata == s
        t_s, e_s, g_s = time[m], event[m], group[m]
        for t in np.unique(t_s[e_s == 1]):
            at_risk = t_s >= t
            n = np.array([np.sum(at_risk & (g_s == g)) for g in levels], float)
            d = np.array([np.sum((t_s == t) & (e_s == 1) & (g_s == g)) for g in levels], float)
            N, D = n.sum(), d.sum()
            O_E += d - D * n / N
            if N > 1:
                Var += D * (N - D) / (N - 1) * (np.diag(n / N) - np.outer(n, n) / N**2)
    oe, v = O_E[:-1], Var[:-1, :-1]
    chisq = float(oe @ np.linalg.solve(v, oe))
    return {"chisq": chisq, "df": k - 1, "pvalue": float(stats.chi2.sf(chisq, k - 1))}


def fit_cox_km(df: pd.DataFrame, time: str, cnsr: str, treatment: str, arms: list[str], reference: str,
               strata: list[str] | None = None, alpha: float = 0.05) -> dict:
    """Stratified Cox PH (Efron ties) + KM medians + pairwise stratified log-rank.

    ``cnsr`` follows ADaM convention (1 = censored, 0 = event).
    """
    d = df.dropna(subset=[time, cnsr, treatment]).reset_index(drop=True)
    ev = (d[cnsr] == 0).astype(int).to_numpy()
    st = d[strata].astype(str).agg("|".join, axis=1).to_numpy() if strata else None
    dummies = np.column_stack([(d[treatment] == a).to_numpy(float) for a in arms if a != reference])
    model = PHReg(d[time].to_numpy(float), dummies, status=ev, strata=st, ties="efron").fit()
    z = stats.norm.ppf(1 - alpha / 2)
    out = {"n_obs": len(d), "hazard_ratios": {}, "km": {}, "logrank": {}, "events": {}}
    for j, arm in enumerate(a for a in arms if a != reference):
        b, se = float(model.params[j]), float(model.bse[j])
        out["hazard_ratios"][arm] = {"estimate": float(np.exp(b)), "lcl": float(np.exp(b - z * se)),
                                     "ucl": float(np.exp(b + z * se)), "log_hr": b, "se": se,
                                     "pvalue": float(2 * stats.norm.sf(abs(b / se)))}
        pair = d[treatment].isin([arm, reference]).to_numpy()
        out["logrank"][arm] = logrank(d.loc[pair, time], ev[pair], d.loc[pair, treatment],
                                      st[pair] if st is not None else None)
    for arm in arms:
        m = (d[treatment] == arm).to_numpy()
        out["km"][arm] = km_median(kaplan_meier(d.loc[m, time], ev[m], alpha))
        out["events"][arm] = {"n_events": int(ev[m].sum()), "N": int(m.sum())}
    return out
