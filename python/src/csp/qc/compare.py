"""Double-programming comparison: production results vs independent QC results.

Both inputs use the shared long schema. Rows are matched on
(analysis_id, group, parameter, statistic). Numeric agreement is assessed with
``|a - b| <= abs_tol + rel_tol * |b|`` using per-analysis tolerances from the SAP.
Missing-in-both (NaN/NaN) is a match - e.g., a KM median not reached.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from csp.sap.schema import SAP

KEYS = ["analysis_id", "group", "parameter", "statistic"]


def compare_results(primary: pd.DataFrame, qc: pd.DataFrame, sap: SAP | None = None,
                    abs_tol: float = 1e-6, rel_tol: float = 1e-6) -> pd.DataFrame:
    """Row-level comparison table with a ``status`` column."""
    for name, df in (("primary", primary), ("qc", qc)):
        dup = df[df.duplicated(KEYS, keep=False)]
        if len(dup):
            raise ValueError(f"{name} results contain duplicate keys, e.g. {dup.iloc[0][KEYS].tolist()}")
    m = primary.merge(qc, on=KEYS, how="outer", suffixes=("_primary", "_qc"), indicator=True)
    a = pd.to_numeric(m["value_primary"].astype(str).str.strip(), errors="coerce")
    b = pd.to_numeric(m["value_qc"].astype(str).str.strip(), errors="coerce")
    if sap is not None:
        tol = m["analysis_id"].map(lambda x: sap.tolerance_for(x))
        at, rt = tol.map(lambda t: t.abs), tol.map(lambda t: t.rel)
    else:
        at, rt = pd.Series(abs_tol, index=m.index), pd.Series(rel_tol, index=m.index)
    m["abs_diff"] = (a - b).abs()
    m["tolerance"] = at + rt * b.abs()
    both_nan = a.isna() & b.isna()
    within = (m["abs_diff"] <= m["tolerance"]) | both_nan
    m["status"] = np.select(
        [m["_merge"] == "left_only", m["_merge"] == "right_only", within],
        ["ONLY_IN_PRIMARY", "ONLY_IN_QC", "MATCH"], default="MISMATCH")
    return m.drop(columns="_merge").sort_values(KEYS).reset_index(drop=True)


def summarise(cmp: pd.DataFrame) -> pd.DataFrame:
    """Counts of each status per analysis."""
    return (cmp.pivot_table(index="analysis_id", columns="status", values="value_primary", aggfunc="size",
                            fill_value=0).reset_index())


def qc_passed(cmp: pd.DataFrame) -> bool:
    """True when every compared row matches."""
    return bool((cmp["status"] == "MATCH").all())


def write_report(cmp: pd.DataFrame, path: str | Path, primary_label: str = "Python (production)",
                 qc_label: str = "R (QC)") -> Path:
    """Markdown QC report suitable for the TMF / study QC file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    summ = summarise(cmp)
    verdict = "PASS" if qc_passed(cmp) else "FAIL"
    issues = cmp[cmp["status"] != "MATCH"]
    lines = [
        "# Double Programming QC Report", "",
        f"- Production: **{primary_label}**", f"- Independent QC: **{qc_label}**",
        f"- Rows compared: **{len(cmp)}**", f"- Overall verdict: **{verdict}**", "",
        "## Summary by analysis", "", summ.to_markdown(index=False), "",
    ]
    if len(issues):
        lines += ["## Discrepancies", "", issues[KEYS + ["value_primary", "value_qc", "abs_diff", "tolerance",
                                                         "status"]].head(200).to_markdown(index=False), ""]
    else:
        lines += ["All values agree within the SAP-specified tolerances.", ""]
    lines += ["## Sign-off", "", "| Role | Name | Signature | Date |", "|---|---|---|---|",
              "| Production programmer | | | |", "| QC programmer | | | |", "| Project statistician | | | |"]
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
