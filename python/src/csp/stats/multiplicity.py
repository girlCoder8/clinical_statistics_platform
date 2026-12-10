"""Multiplicity adjustment.

Adjusted p-values replicate ``stats::p.adjust`` exactly. ``hierarchical_by_comparison``
implements dose-wise sequential testing across ordered families: a hypothesis
in family k is tested only if the same comparison was rejected in family k-1;
within a family the chosen adjustment is applied to the testable hypotheses.

NOTE: Strong FWER control for a given configuration must be justified in the
SAP (e.g., via the graphical approach of Bretz et al. 2009 and simulation).
For complex graphs use ``graphicalMCP`` (R) and record the graph in the SAP.
"""

from __future__ import annotations

import numpy as np


def p_adjust(p: list[float] | np.ndarray, method: str) -> np.ndarray:
    """Adjusted p-values: bonferroni | holm | hochberg | none."""
    p = np.asarray(p, float)
    m = len(p)
    if m == 0 or method == "none":
        return p.copy()
    if method == "bonferroni":
        return np.minimum(1.0, m * p)
    if method == "holm":
        o = np.argsort(p, kind="stable")
        adj = np.minimum(1.0, np.maximum.accumulate((m - np.arange(m)) * p[o]))
        out = np.empty(m)
        out[o] = adj
        return out
    if method == "hochberg":
        o = np.argsort(-p, kind="stable")
        i = np.arange(m, 0, -1)
        adj = np.minimum(1.0, np.minimum.accumulate((m - i + 1) * p[o]))
        out = np.empty(m)
        out[o] = adj
        return out
    raise ValueError(f"Unknown multiplicity method: {method}")


def hierarchical_by_comparison(families: list[dict], pvalues: dict[tuple[str, str], float],
                               alpha: float = 0.05) -> list[dict]:
    """Test ordered families of hypotheses.

    Parameters
    ----------
    families : list of {"name", "method", "analyses": [analysis_id, ...]}
    pvalues  : {(analysis_id, comparison): raw p}
    Returns one dict per hypothesis with raw/adjusted p and rejection status.
    """
    results, passed_prev = [], None
    for fam in families:
        hyps = [(a, c) for (a, c) in pvalues if a in fam["analyses"]]
        testable = [h for h in hyps if passed_prev is None or h[1] in passed_prev]
        adj = dict(zip(testable, p_adjust([pvalues[h] for h in testable], fam["method"]), strict=True)) if testable else {}
        passed = set()
        for h in hyps:
            if h in adj:
                rej = bool(adj[h] <= alpha)
                if rej:
                    passed.add(h[1])
            # a comparison passes the family gate if it is rejected in any analysis of that family
            results.append(dict(family=fam["name"], analysis_id=h[0], comparison=h[1], method=fam["method"],
                                raw_p=pvalues[h], adj_p=float(adj[h]) if h in adj else np.nan,
                                tested=h in adj, rejected=bool(h in adj and adj[h] <= alpha)))
        # gate requires rejection in ALL analyses of the family for that comparison
        passed_prev = {c for c in passed
                       if all(r["rejected"] for r in results if r["family"] == fam["name"] and r["comparison"] == c)}
    return results
