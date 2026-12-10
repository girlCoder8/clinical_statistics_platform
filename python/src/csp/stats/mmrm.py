"""Mixed Model for Repeated Measures (MMRM) via REML with unstructured covariance.

Model (per subject i, visit j):

    y_ij = mu_{arm(i), j} + gamma_j * BASE_i + sum_c delta_c * X_ic + e_ij
    e_i ~ N(0, Sigma_i),  Sigma_i = rows/cols of an unstructured V x V Sigma
                                     for the visits subject i attended

This is the standard regulatory MMRM (treatment-by-visit and
baseline-by-visit interactions, categorical covariates as main effects).
Parameters are estimated by maximising the restricted likelihood over the
Cholesky factor of Sigma; fixed effects are the GLS solution. The model-based
covariance of beta is (X' V^-1 X)^-1 and inference uses residual degrees of
freedom (N_obs - p), matching ``nlme::gls`` used in the R QC implementation.
Kenward-Roger df are available in R via the ``mmrm`` package.
"""

from __future__ import annotations

from collections import defaultdict

import numpy as np
import pandas as pd
from scipy import optimize

from csp.stats.design import contrast


class MMRMConvergenceError(RuntimeError):
    """Raised when the REML optimiser fails to converge."""


def _design(d: pd.DataFrame, treatment: str, arms: list[str], visit: str, visits: list[str],
            baseline: str, categorical: list[str]) -> tuple[np.ndarray, list[str], dict[str, list[str]]]:
    cols, mats = [], []
    for a in arms:
        for v in visits:
            cols.append(f"{a}:{v}")
            mats.append(((d[treatment] == a) & (d[visit] == v)).to_numpy(float))
    for v in visits:
        cols.append(f"{baseline}:{v}")
        mats.append(d[baseline].to_numpy(float) * (d[visit] == v).to_numpy(float))
    cat_levels = {}
    for c in categorical:
        levels = sorted(d[c].unique().tolist())
        cat_levels[c] = levels
        for lev in levels[1:]:
            cols.append(f"{c}[{lev}]")
            mats.append((d[c] == lev).to_numpy(float))
    return np.column_stack(mats), cols, cat_levels


def _unpack(theta: np.ndarray, V: int) -> np.ndarray:
    L = np.zeros((V, V))
    L[np.tril_indices(V)] = theta
    L[np.diag_indices(V)] = np.exp(np.diag(L))
    return L @ L.T


def fit_mmrm(df: pd.DataFrame, subject: str, visit: str, visits: list[str], response: str,
             treatment: str, arms: list[str], reference: str, baseline: str,
             categorical: list[str] | None = None, alpha: float = 0.05, max_iter: int = 2000) -> dict:
    """Fit an unstructured-covariance MMRM by REML.

    Returns LS means per arm/visit, differences vs reference per visit, the
    estimated covariance matrix and convergence diagnostics.
    """
    categorical = categorical or []
    vpos = {v: i for i, v in enumerate(visits)}
    d = (df[df[visit].isin(visits)]
         .dropna(subset=[response, baseline, treatment, *categorical])
         .assign(_v=lambda x: x[visit].map(vpos))
         .sort_values([subject, "_v"]).reset_index(drop=True))
    X, cols, cat_levels = _design(d, treatment, arms, visit, visits, baseline, categorical)
    y = d[response].to_numpy(float)
    V, (N, p) = len(visits), X.shape
    if np.linalg.matrix_rank(X) < p:
        raise ValueError("MMRM design matrix is rank deficient (empty treatment x visit cell?)")

    # group subjects by missing-data pattern for vectorised likelihood evaluation
    groups: dict[tuple[int, ...], list[np.ndarray]] = defaultdict(list)
    for _, idx in d.groupby(subject, sort=False).indices.items():
        groups[tuple(d["_v"].to_numpy()[idx])].append(idx)
    patterns = [(np.array(pat), np.stack([X[i] for i in idxs]), np.stack([y[i] for i in idxs]))
                for pat, idxs in groups.items()]

    def pieces(theta: np.ndarray):
        S = _unpack(theta, V)
        XtVX, XtVy, logdet, cache = np.zeros((p, p)), np.zeros(p), 0.0, []
        for o, Xp, Yp in patterns:
            So = S[np.ix_(o, o)]
            Si = np.linalg.inv(So)
            logdet += Xp.shape[0] * np.linalg.slogdet(So)[1]
            XtVX += np.einsum("nkp,kl,nlq->pq", Xp, Si, Xp)
            XtVy += np.einsum("nkp,kl,nl->p", Xp, Si, Yp)
            cache.append(Si)
        return S, XtVX, XtVy, logdet, cache

    def neg_reml(theta: np.ndarray) -> float:
        try:
            _, XtVX, XtVy, logdet, cache = pieces(theta)
            beta = np.linalg.solve(XtVX, XtVy)
        except np.linalg.LinAlgError:
            return 1e12
        quad = 0.0
        for (_o, Xp, Yp), Si in zip(patterns, cache, strict=True):
            R = Yp - Xp @ beta
            quad += np.einsum("nk,kl,nl->", R, Si, R)
        return 0.5 * (logdet + np.linalg.slogdet(XtVX)[1] + quad)

    # starting values: OLS residual covariance by visit (pairwise), forced PD
    beta_ols = np.linalg.lstsq(X, y, rcond=None)[0]
    wide = d.assign(_r=y - X @ beta_ols).pivot(index=subject, columns="_v", values="_r")
    S0 = wide.cov(min_periods=5).to_numpy()
    if not np.all(np.isfinite(S0)) or np.min(np.linalg.eigvalsh(S0)) <= 0:
        S0 = np.diag(np.nanvar(wide.to_numpy(), axis=0))
    L0 = np.linalg.cholesky(S0)
    L0[np.diag_indices(V)] = np.log(np.diag(L0))
    theta0 = L0[np.tril_indices(V)]

    res = optimize.minimize(neg_reml, theta0, method="BFGS",
                            options={"gtol": 1e-7, "maxiter": max_iter})
    grad_norm = float(np.linalg.norm(res.jac, np.inf))
    # BFGS often stops with "precision loss" at the optimum; accept when the gradient is negligible
    converged = bool(res.success or grad_norm < 1e-3)
    if not converged:
        raise MMRMConvergenceError(f"REML did not converge: {res.message} (|grad|={grad_norm:.2e})")

    S, XtVX, XtVy, _, _ = pieces(res.x)
    cov = np.linalg.inv(XtVX)
    beta = cov @ XtVy
    dfree = N - p
    base_mean = float(d.drop_duplicates(subject)[baseline].mean())  # subject-level mean

    def lsmean_vec(arm: str, v: str) -> np.ndarray:
        L = np.zeros(p)
        L[cols.index(f"{arm}:{v}")] = 1.0
        L[cols.index(f"{baseline}:{v}")] = base_mean
        for c, levels in cat_levels.items():
            for lev in levels[1:]:
                L[cols.index(f"{c}[{lev}]")] = 1.0 / len(levels)
        return L

    lsmeans, diffs = {}, {}
    for v in visits:
        for arm in arms:
            lsmeans[(arm, v)] = contrast(beta, cov, lsmean_vec(arm, v), dfree, alpha)
            if arm != reference:
                diffs[(arm, v)] = contrast(beta, cov, lsmean_vec(arm, v) - lsmean_vec(reference, v), dfree, alpha)

    n_by_arm = d.drop_duplicates(subject)[treatment].value_counts().to_dict()
    return {"n_subjects": int(d[subject].nunique()), "n_obs": N, "df": dfree, "coef": dict(zip(cols, beta, strict=True)),
            "sigma": S, "lsmeans": lsmeans, "diffs": diffs, "n_by_arm": n_by_arm,
            "converged": converged, "grad_norm": grad_norm, "iterations": int(res.nit), "neg_reml": float(res.fun),
            "n_patterns": len(patterns), "baseline_mean": base_mean}
