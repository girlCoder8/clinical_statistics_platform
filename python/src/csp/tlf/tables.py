"""Tables (TLF) rendered from the QC'd long-format results.

Rendering from ``results.csv`` (not re-computing) guarantees that every number
in a table is a number that passed double programming.
"""

from __future__ import annotations

import html
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from csp.sap.schema import SAP


def _fmt(x: float | None, d: int) -> str:
    return "NE" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:.{d}f}"


def _p(x: float | None) -> str:
    if x is None or np.isnan(x):
        return "—"
    return "<0.0001" if x < 1e-4 else f"{x:.4f}"


class Results:
    """Convenience accessor over the long results table."""

    def __init__(self, df: pd.DataFrame):
        self.df = df
        self._idx = df.set_index(["analysis_id", "group", "parameter", "statistic"])["value"]

    def get(self, aid: str, group: str, param: str, stat: str) -> float | None:
        """Single value or None when absent."""
        try:
            return float(self._idx.loc[(aid, group, param, stat)])
        except KeyError:
            return None


def demographics_table(r: Results, sap: SAP, aid: str) -> pd.DataFrame:
    """Table 14.1.1-style demographics."""
    a = sap.analysis(aid)
    cols = [*sap.treatments.arms, "Total"]
    rows = []
    for v in a.continuous:
        rows.append([v] + [""] * len(cols))
        rows.append(["  n"] + [_fmt(r.get(aid, c, v, "n"), 0) for c in cols])
        rows.append(["  Mean (SD)"] + [f"{_fmt(r.get(aid, c, v, 'mean'), 1)} ({_fmt(r.get(aid, c, v, 'sd'), 2)})"
                                       for c in cols])
        rows.append(["  Median"] + [_fmt(r.get(aid, c, v, "median"), 1) for c in cols])
        rows.append(["  Min, Max"] + [f"{_fmt(r.get(aid, c, v, 'min'), 1)}, {_fmt(r.get(aid, c, v, 'max'), 1)}"
                                      for c in cols])
    for v in a.categorical:
        rows.append([v] + [""] * len(cols))
        levels = sorted({p.split("=", 1)[1] for p in r.df.loc[r.df["analysis_id"] == aid, "parameter"]
                         if p.startswith(f"{v}=")})
        for lev in levels:
            rows.append([f"  {lev}"] + [f"{_fmt(r.get(aid, c, f'{v}={lev}', 'n'), 0)} "
                                        f"({_fmt(r.get(aid, c, f'{v}={lev}', 'pct'), 1)}%)" for c in cols])
    return pd.DataFrame(rows, columns=["Characteristic", *cols])


def continuous_efficacy_table(r: Results, sap: SAP, aid: str) -> pd.DataFrame:
    """LS means and differences at the target visit (MMRM or ANCOVA)."""
    a, ref = sap.analysis(aid), sap.treatments.reference
    sfx = f" @ {a.target_visit}" if a.type == "mmrm" else ""
    nparam = "N_SUBJECTS" if a.type == "mmrm" else "N"
    rows = []
    for arm in sap.treatments.arms:
        g = f"{arm}{sfx}"
        comp = f"{arm} vs {ref}"
        row = [arm, _fmt(r.get(aid, arm, nparam, "n"), 0),
               f"{_fmt(r.get(aid, g, 'LSMEAN', 'estimate'), 2)} ({_fmt(r.get(aid, g, 'LSMEAN', 'se'), 3)})"]
        if arm == ref:
            row += ["", "", ""]
        else:
            dg = f"{comp}{sfx}"
            row += [f"{_fmt(r.get(aid, dg, 'LSMEAN_DIFF', 'estimate'), 2)} "
                    f"({_fmt(r.get(aid, dg, 'LSMEAN_DIFF', 'lcl'), 2)}, {_fmt(r.get(aid, dg, 'LSMEAN_DIFF', 'ucl'), 2)})",
                    _p(r.get(aid, dg, "LSMEAN_DIFF", "pvalue")), _p(r.get(aid, comp, "MULTIPLICITY", "adj_pvalue"))]
        rows.append(row)
    return pd.DataFrame(rows, columns=["Treatment", "N", "LS Mean (SE)", "Difference vs Placebo (95% CI)",
                                       "p-value", "Adjusted p-value"])


def binary_table(r: Results, sap: SAP, aid: str) -> pd.DataFrame:
    """Responder rates and odds ratios."""
    ref = sap.treatments.reference
    rows = []
    for arm in sap.treatments.arms:
        comp = f"{arm} vs {ref}"
        row = [arm, f"{_fmt(r.get(aid, arm, 'RESPONDERS', 'n'), 0)}/{_fmt(r.get(aid, arm, 'RESPONDERS', 'N'), 0)} "
                    f"({_fmt(r.get(aid, arm, 'RESPONDERS', 'pct'), 1)}%)"]
        row += ["", "", ""] if arm == ref else [
            f"{_fmt(r.get(aid, comp, 'ODDS_RATIO', 'estimate'), 2)} ({_fmt(r.get(aid, comp, 'ODDS_RATIO', 'lcl'), 2)}, "
            f"{_fmt(r.get(aid, comp, 'ODDS_RATIO', 'ucl'), 2)})",
            _p(r.get(aid, comp, "ODDS_RATIO", "pvalue")), _p(r.get(aid, comp, "MULTIPLICITY", "adj_pvalue"))]
        rows.append(row)
    return pd.DataFrame(rows, columns=["Treatment", "Responders n/N (%)", "Odds Ratio (95% CI)", "p-value",
                                       "Adjusted p-value"])


def tte_table(r: Results, sap: SAP, aid: str) -> pd.DataFrame:
    """Events, KM medians, hazard ratios, log-rank."""
    ref = sap.treatments.reference
    rows = []
    for arm in sap.treatments.arms:
        comp = f"{arm} vs {ref}"
        row = [arm, f"{_fmt(r.get(aid, arm, 'EVENTS', 'n'), 0)}/{_fmt(r.get(aid, arm, 'EVENTS', 'N'), 0)}",
               f"{_fmt(r.get(aid, arm, 'KM_MEDIAN', 'median'), 0)} ({_fmt(r.get(aid, arm, 'KM_MEDIAN', 'lcl'), 0)}, "
               f"{_fmt(r.get(aid, arm, 'KM_MEDIAN', 'ucl'), 0)})"]
        row += ["", ""] if arm == ref else [
            f"{_fmt(r.get(aid, comp, 'HAZARD_RATIO', 'estimate'), 2)} ({_fmt(r.get(aid, comp, 'HAZARD_RATIO', 'lcl'), 2)}, "
            f"{_fmt(r.get(aid, comp, 'HAZARD_RATIO', 'ucl'), 2)})", _p(r.get(aid, comp, "LOGRANK", "pvalue"))]
        rows.append(row)
    return pd.DataFrame(rows, columns=["Treatment", "Events/N", "KM Median, days (95% CI)", "Hazard Ratio (95% CI)",
                                       "Stratified log-rank p"])


def ae_table(r: Results, sap: SAP, aid: str) -> pd.DataFrame:
    """AE overview or SOC/PT table (n (%)), preserving the results ordering."""
    sub = r.df[(r.df["analysis_id"] == aid) & (r.df["statistic"] == "n")]
    terms = list(dict.fromkeys(sub["parameter"]))
    rows = []
    for t in terms:
        label = ("    " + t.split(" | ", 1)[1]) if " | " in t else t
        rows.append([label] + [f"{_fmt(r.get(aid, arm, t, 'n'), 0)} ({_fmt(r.get(aid, arm, t, 'pct'), 1)}%)"
                               for arm in sap.treatments.arms])
    return pd.DataFrame(rows, columns=["", *sap.treatments.arms])


BUILDERS = {"demographics": demographics_table, "mmrm": continuous_efficacy_table, "ancova": continuous_efficacy_table,
            "logistic": binary_table, "cox_km": tte_table, "ae_overview": ae_table, "ae_soc_pt": ae_table}
NUMBERING = {"descriptive": "14.1", "primary": "14.2", "key_secondary": "14.2", "secondary": "14.2",
             "sensitivity": "14.2", "supportive": "14.2", "safety": "14.3"}


def render_tlfs(results: pd.DataFrame, sap: SAP, out_dir: str | Path, source: str = "results.csv") -> Path:
    """Write one CSV per table and a combined HTML TLF package."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    r = Results(results)
    counters: dict[str, int] = {}
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    parts = [f"<html><head><meta charset='utf-8'><title>{html.escape(sap.study.id)} TLFs</title><style>"
             "body{font-family:Courier New,monospace;font-size:12px;margin:2em}"
             "table{border-collapse:collapse;margin:0.5em 0 0.3em}"
             "th{border-top:1px solid #000;border-bottom:1px solid #000;padding:3px 10px;text-align:center}"
             "td{padding:2px 10px;white-space:pre}tr:last-child td{border-bottom:1px solid #000}"
             ".t{font-weight:bold;text-align:center}.f{font-size:11px;color:#333}</style></head><body>"]
    for a in sap.analyses:
        if a.id not in set(results["analysis_id"]):
            continue
        sec = NUMBERING[a.role]
        counters[sec] = counters.get(sec, 0) + 1
        num = f"Table {sec}.{counters[sec]}"
        tab = BUILDERS[a.type](r, sap, a.id)
        tab.to_csv(out_dir / f"{num.replace(' ', '_')}_{a.id}.csv", index=False)
        pop = sap.populations[a.population]
        parts.append(f"<div class='t'>{sap.study.id}<br>{num}<br>{html.escape(a.title)}<br>"
                     f"{html.escape(pop.label)}</div>")
        parts.append(tab.to_html(index=False, border=0, escape=True))
        notes = [f"Analysis ID: {a.id}. Source: {source}. Generated {stamp} by csp."]
        if a.type == "mmrm":
            notes.insert(0, "MMRM with unstructured covariance (REML); fixed effects treatment-by-visit, "
                            "baseline-by-visit and " + ", ".join(a.categorical_covariates) + ".")
        if a.type == "logistic" and a.missing_strategy == "non_responder":
            notes.insert(0, "Subjects with missing response at the target visit are counted as non-responders.")
        parts.append("".join(f"<div class='f'>{html.escape(n)}</div>" for n in notes) + "<hr>")
    parts.append("</body></html>")
    out = out_dir / f"{sap.study.id}_TLFs.html"
    out.write_text("\n".join(parts), encoding="utf-8")
    return out
