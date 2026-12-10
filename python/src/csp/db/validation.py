"""Conformance & integrity rules for ADaM datasets (Pinnacle-21-style, lightweight).

Each rule returns the offending rows; the runner aggregates them into a
findings table that is stored in the reporting DB and blocks downstream
analysis when any ERROR-severity rule fails.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
import pandas as pd

from csp.adam.derive import ADAM_SPEC


@dataclass(frozen=True)
class Rule:
    """A single validation rule."""

    rule_id: str
    dataset: str
    severity: str  # ERROR | WARNING
    description: str
    check: Callable[[dict[str, pd.DataFrame]], pd.DataFrame]


def _dups(df: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    return df[df.duplicated(keys, keep=False)]


def _required_vars(dataset: str) -> Callable[[dict[str, pd.DataFrame]], pd.DataFrame]:
    def check(adam: dict[str, pd.DataFrame]) -> pd.DataFrame:
        missing = [v for v, _, _ in ADAM_SPEC[dataset] if v not in adam[dataset].columns]
        return pd.DataFrame({"missing_variable": missing})
    return check


RULES: list[Rule] = [
    *[Rule(f"{ds}-000", ds, "ERROR", f"All specified variables present in {ds}", _required_vars(ds))
      for ds in ADAM_SPEC],
    Rule("ADSL-001", "ADSL", "ERROR", "USUBJID is unique",
         lambda a: _dups(a["ADSL"], ["USUBJID"])),
    Rule("ADSL-002", "ADSL", "ERROR", "TRT01P populated for all randomized subjects",
         lambda a: a["ADSL"].query("RANDFL == 'Y' and (TRT01P.isna() or TRT01P == '')", engine="python")),
    Rule("ADSL-003", "ADSL", "ERROR", "SAFFL='Y' implies TRTSDT is non-missing",
         lambda a: a["ADSL"][(a["ADSL"]["SAFFL"] == "Y") & a["ADSL"]["TRTSDT"].isna()]),
    Rule("ADSL-004", "ADSL", "WARNING", "AGE between 18 and 100",
         lambda a: a["ADSL"][~a["ADSL"]["AGE"].between(18, 100)]),
    Rule("ADSL-005", "ADSL", "ERROR", "TRTEDT >= TRTSDT",
         lambda a: a["ADSL"][a["ADSL"]["TRTEDT"] < a["ADSL"]["TRTSDT"]]),
    Rule("ADLB-001", "ADLB", "ERROR", "At most one baseline record per USUBJID/PARAMCD",
         lambda a: _dups(a["ADLB"][a["ADLB"]["ABLFL"] == "Y"], ["USUBJID", "PARAMCD"])),
    Rule("ADLB-002", "ADLB", "ERROR", "CHG = AVAL - BASE for post-baseline records",
         lambda a: a["ADLB"][(a["ADLB"]["ANL01FL"] == "Y")
                             & ~np.isclose(a["ADLB"]["CHG"], a["ADLB"]["AVAL"] - a["ADLB"]["BASE"])]),
    Rule("ADLB-003", "ADLB", "ERROR", "One analysis record per USUBJID/PARAMCD/AVISIT (ANL01FL='Y')",
         lambda a: _dups(a["ADLB"][a["ADLB"]["ANL01FL"] == "Y"], ["USUBJID", "PARAMCD", "AVISIT"])),
    Rule("ADLB-004", "ADLB", "WARNING", "Post-baseline records have a baseline value",
         lambda a: a["ADLB"][(a["ADLB"]["ANL01FL"] == "Y") & a["ADLB"]["BASE"].isna()]),
    Rule("ADTTE-001", "ADTTE", "ERROR", "CNSR in {0,1} and AVAL > 0",
         lambda a: a["ADTTE"][~a["ADTTE"]["CNSR"].isin([0, 1]) | (a["ADTTE"]["AVAL"] <= 0)]),
    Rule("ADTTE-002", "ADTTE", "ERROR", "One record per USUBJID/PARAMCD",
         lambda a: _dups(a["ADTTE"], ["USUBJID", "PARAMCD"])),
    Rule("ADAE-001", "ADAE", "ERROR", "TRTEMFL='Y' only when ASTDT >= TRTSDT",
         lambda a: a["ADAE"][(a["ADAE"]["TRTEMFL"] == "Y") & (a["ADAE"]["ASTDT"] < a["ADAE"]["TRTSDT"])]),
    Rule("XDS-001", "ALL", "ERROR", "Every USUBJID in BDS/OCCDS datasets exists in ADSL",
         lambda a: pd.concat([a[d][~a[d]["USUBJID"].isin(a["ADSL"]["USUBJID"])].assign(DATASET=d)
                              for d in ("ADLB", "ADTTE", "ADAE")])),
]


def validate(adam: dict[str, pd.DataFrame], rules: list[Rule] | None = None) -> pd.DataFrame:
    """Run all rules; returns one row per rule with status and failure count."""
    rows = []
    for rule in rules or RULES:
        try:
            bad = rule.check(adam)
            n_bad, err = len(bad), ""
        except Exception as exc:  # noqa: BLE001 - a broken rule must surface, not crash the build
            n_bad, err = -1, f"{type(exc).__name__}: {exc}"
        status = "PASS" if n_bad == 0 else ("ERROR_IN_RULE" if n_bad < 0 else "FAIL")
        rows.append(dict(rule_id=rule.rule_id, dataset=rule.dataset, severity=rule.severity,
                         description=rule.description, n_failures=n_bad, status=status, detail=err))
    return pd.DataFrame(rows)


def blocking_failures(results: pd.DataFrame) -> pd.DataFrame:
    """ERROR-severity rules that failed (or could not run)."""
    return results[(results["severity"] == "ERROR") & (results["status"] != "PASS")]
