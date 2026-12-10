"""Descriptive summaries for demographic / baseline tables."""

from __future__ import annotations

import numpy as np
import pandas as pd


def summarise_continuous(df: pd.DataFrame, var: str, treatment: str, arms: list[str]) -> pd.DataFrame:
    """n, mean, SD (n-1), median, min, max per arm and overall."""
    rows = []
    for arm in [*arms, "Total"]:
        x = (df[var] if arm == "Total" else df.loc[df[treatment] == arm, var]).dropna().astype(float)
        rows.append(dict(variable=var, arm=arm, n=len(x), mean=x.mean(), sd=x.std(ddof=1),
                         median=x.median(), min=x.min(), max=x.max()))
    return pd.DataFrame(rows)


def summarise_categorical(df: pd.DataFrame, var: str, treatment: str, arms: list[str]) -> pd.DataFrame:
    """n (%) per category per arm and overall; denominator = subjects in arm."""
    rows = []
    for arm in [*arms, "Total"]:
        sub = df if arm == "Total" else df[df[treatment] == arm]
        N = len(sub)
        for lev in sorted(df[var].dropna().unique()):
            n = int((sub[var] == lev).sum())
            rows.append(dict(variable=var, level=lev, arm=arm, n=n, N=N, pct=100 * n / N if N else np.nan))
    return pd.DataFrame(rows)
