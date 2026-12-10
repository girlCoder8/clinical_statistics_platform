"""Safety summaries: TEAE overview and incidence by SOC / PT (subject counts)."""

from __future__ import annotations

import pandas as pd

OVERVIEW_CATEGORIES = {
    "Any TEAE": lambda ae: ae,
    "Any serious TEAE": lambda ae: ae[ae["AESER"] == "Y"],
    "Any drug-related TEAE": lambda ae: ae[ae["AEREL"] == "RELATED"],
    "Any severe TEAE": lambda ae: ae[ae["AESEV"] == "SEVERE"],
    "TEAE leading to study drug discontinuation": lambda ae: ae[ae["AEACN"] == "DRUG WITHDRAWN"],
}


def _n_pct(subjects: pd.Series, adsl_pop: pd.DataFrame, treatment: str, arm: str) -> tuple[int, int, float]:
    denom = int((adsl_pop[treatment] == arm).sum())
    pop_arm = set(adsl_pop.loc[adsl_pop[treatment] == arm, "USUBJID"])
    n = len(set(subjects) & pop_arm)
    return n, denom, (100.0 * n / denom if denom else float("nan"))


def ae_overview(adae: pd.DataFrame, adsl_pop: pd.DataFrame, treatment: str, arms: list[str]) -> pd.DataFrame:
    """Number (%) of subjects with at least one TEAE in each category."""
    teae = adae[adae["TRTEMFL"] == "Y"]
    rows = []
    for cat, f in OVERVIEW_CATEGORIES.items():
        subs = f(teae)["USUBJID"]
        for arm in arms:
            n, N, pct = _n_pct(subs, adsl_pop, treatment, arm)
            rows.append(dict(category=cat, arm=arm, n=n, N=N, pct=pct))
    return pd.DataFrame(rows)


def ae_soc_pt(adae: pd.DataFrame, adsl_pop: pd.DataFrame, treatment: str, arms: list[str]) -> pd.DataFrame:
    """Subject incidence by SOC and PT; sorted by descending overall frequency then alphabetically."""
    teae = adae[(adae["TRTEMFL"] == "Y") & adae["USUBJID"].isin(adsl_pop["USUBJID"])]
    rows = []
    for (soc, pt), g in [((s, None), g) for s, g in teae.groupby("AEBODSYS")] + \
                        [((s, p), g) for (s, p), g in teae.groupby(["AEBODSYS", "AEDECOD"])]:
        for arm in arms:
            n, N, pct = _n_pct(g["USUBJID"], adsl_pop, treatment, arm)
            rows.append(dict(soc=soc, pt=pt or "", arm=arm, n=n, N=N, pct=pct))
    out = pd.DataFrame(rows)
    if out.empty:
        return out
    tot = out.groupby(["soc", "pt"])["n"].sum().rename("total").reset_index()
    soc_tot = tot[tot["pt"] == ""][["soc", "total"]].rename(columns={"total": "soc_total"})
    out = out.merge(tot, on=["soc", "pt"]).merge(soc_tot, on="soc")
    out["is_pt"] = out["pt"] != ""
    return (out.sort_values(["soc_total", "soc", "is_pt", "total", "pt"], ascending=[False, True, True, False, True])
            .drop(columns=["is_pt"]).reset_index(drop=True))
